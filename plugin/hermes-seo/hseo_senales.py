"""Un solo sitio donde mirar: lo que necesita atención en una web, sin modelo.

Cada módulo que sabe algo exporta `senales(slug) -> [{gravedad, linea, orden, toca_a}]` (y, si quiere, `clave`):
  gravedad  "grave" | "aviso" | "info"
  linea     una línea en claro, sin jerga
  orden     la orden de hseo con la que se ve más
  toca_a    "persona" (alguien tiene que hacer algo) | "sistema" (se arregla solo o lo arregla un agente) | None
  clave     identificador estable de la señal (para no avisar dos veces de lo mismo); sin ella, sale de la línea
Las señales solo leen lo ya guardado: nunca salen a la red ni llaman a un modelo. Sin nada que contar, lista vacía.

Aquí se juntan las de los módulos (FUENTES) con las que salen del propio estado (puertas que no se pueden aprobar,
encargos en marcha y cuánto llevan, incidencias vivas, la cuota en pausa y lo que el alta espera de la persona). El
estado por turno, el parte del lunes y la vigilancia leen de aquí; nadie más decide qué es urgente.

  hseo_senales.py ver <web>      todas, por gravedad
  hseo_senales.py bloque <web>   el bloque «Necesita atención» (máx. 5 líneas)
"""
from __future__ import annotations

import importlib.util
import re
import sys
import time
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _cargar(nombre: str):
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, AQUI / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


B = _cargar("hseo_base")
C = _cargar("hseo_clientes")
E = _cargar("hseo_encargos")
PU = _cargar("hseo_puertas")

# módulos que aportan señales de lo que ven (la web publicada, la indexación…). Uno que falte o falle no rompe nada.
FUENTES = ("hseo_web", "hseo_indexacion")
ORDEN = {"grave": 0, "aviso": 1, "info": 2}
MARCA = {"grave": "🔴", "aviso": "🟠", "info": "·"}
MAX_BLOQUE = 5


def _firma(texto: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", texto.lower()).strip("-")[:70]


def _limpia(s: dict, fuente: str) -> dict | None:
    """Una señal con la forma del contrato, o None si no vale (un módulo no puede colar otra cosa en el estado)."""
    if not isinstance(s, dict) or not str(s.get("linea") or "").strip():
        return None
    linea = " ".join(str(s["linea"]).split())[:240]
    return {"gravedad": s.get("gravedad") if s.get("gravedad") in ORDEN else "aviso", "linea": linea,
            "orden": str(s.get("orden") or "")[:120], "toca_a": s.get("toca_a") if s.get("toca_a") in ("persona", "sistema") else None,
            "clave": _firma(f"{fuente}-{s.get('clave') or linea}"), "fuente": fuente}


def externas(slug: str) -> list:
    """Las señales de los módulos de FUENTES (lo que ven fuera: la web, Google). Las usa también la vigilancia."""
    out = []
    for nombre in FUENTES:
        if not (AQUI / f"{nombre}.py").exists():
            continue
        try:
            crudas = _cargar(nombre).senales(slug) or []
        except Exception as e:   # noqa: BLE001 — un módulo roto se dice, no tumba el estado
            crudas = [{"gravedad": "aviso", "linea": f"No puedo leer las señales de {nombre.replace('hseo_', '')}: {str(e)[:100]}",
                       "orden": "", "toca_a": "sistema", "clave": "roto"}]
        for s in crudas:
            s = _limpia(s, nombre.replace("hseo_", ""))
            if s:
                out.append(s)
    return out


def _edad(segundos: float) -> str:
    h = max(0.0, segundos) / 3600
    if h < 1:
        return f"{int(h * 60)} min"
    return f"{int(h)} h" if h < 48 else f"{int(h // 24)} días"


def _puertas(slug: str) -> list:
    out = []
    for p in PU.puertas(("abierta", "error")):
        if p.get("cliente") != slug:
            continue
        if p.get("estado") == "error":
            continue   # ya es una incidencia de la vigilancia (puerta-error): no se cuenta dos veces
        if PU.graves(p):
            motivos = [str(a.get("texto") or a.get("clase") or "") for a in (p.get("revision") or {}).get("avisos") or [] if a.get("grave")]
            motivo = motivos[0][:110] if motivos else "tiene un aviso grave"
            mas = f" (y {len(motivos) - 1} más)" if len(motivos) > 1 else ""
            out.append({"gravedad": "grave", "toca_a": "persona", "clave": f"puerta-{p['id']}", "orden": f"hseo puerta {p['id']}",
                        "linea": f"La puerta «{p['titulo'][:60]}» no se puede aprobar: {motivo}{mas}. Hay que pedir cambios, descartarla o arreglarlo a mano"})
    return out


def _encargos(slug: str, ahora: float) -> list:
    out = []
    Q = _cargar("hseo_quieto")
    for e in E.listar(slug, abiertos=True):
        if e.get("estado") != "en-curso":
            continue
        try:
            a = Q.actividad(slug, e, None, ahora, []) or {}
        except Exception:   # noqa: BLE001
            a = {}
        if not a.get("etapa"):
            continue
        lleva = ahora - float(a.get("desde") or ahora)
        tope = float(a.get("max_s") or 0)
        gastadas = not E.puede_reescribir(e) if hasattr(E, "puede_reescribir") else False
        extra = " · sin vueltas automáticas: si falla, llega a la puerta con aviso grave" if gastadas else ""
        out.append({"gravedad": "aviso" if (tope and lleva > tope) else "info", "toca_a": "sistema", "clave": f"encargo-{e['id']}",
                    "orden": f"hseo encargo {slug} {e['id']}",
                    "linea": f"«{str(e.get('nombre') or e['id'])[:60]}» va por {a['etapa']} desde hace {_edad(lleva)}"
                             + (f" (su tope es {_edad(tope)})" if tope and lleva > tope else "") + extra})
    return out


def _incidencias(slug: str) -> list:
    d = C.carpeta(slug) / "incidencias"
    out = []
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        i = B.leer(f) or {}
        if i.get("estado") not in ("viva", "intentando", "avisada") or i.get("clase") == "senal":
            continue   # las de clase «senal» nacen de una señal externa: ya salen por su módulo
        mano = f" Tu mano: {i['mano']}" if i.get("mano") else ""
        out.append({"gravedad": "grave", "toca_a": "persona" if i.get("mano") or i.get("estado") == "avisada" else "sistema",
                    "clave": f"incidencia-{f.stem}", "orden": f"hseo vigilancia {slug}",
                    "linea": f"Sin resolver desde el {str(i.get('creada', ''))[:10]}: {str(i.get('texto', ''))[:140]}.{mano}"})
    return out


def _cuota(slug: str, ahora: float) -> list:
    try:
        hasta = _cargar("hseo_quieto").esperando_cuota(slug, ahora)
    except Exception:   # noqa: BLE001
        return []
    if hasta == float("inf"):
        return [{"gravedad": "aviso", "toca_a": "persona", "clave": "pausa", "orden": f"hseo reanudar {slug}",
                 "linea": "En pausa: no arranca ninguna etapa hasta que se reanude"}]
    if hasta and hasta > ahora:
        return [{"gravedad": "aviso", "toca_a": "sistema", "clave": "cuota", "orden": "hseo quieto",
                 "linea": f"Cuota del modelo agotada: las etapas esperan hasta las {datetime.fromtimestamp(hasta).strftime('%H:%M del %d-%m')}"}]
    return []


def _alta(slug: str) -> list:
    try:
        persona = _cargar("hseo_aterrizaje").pendientes_persona(slug)
    except Exception:   # noqa: BLE001
        return []
    return [{"gravedad": "aviso", "toca_a": "persona", "clave": f"alta-{n}", "orden": f"hseo aterrizaje ver {slug}",
             "linea": f"Alta, paso {n} ({t}): {d[:120]}"} for n, t, d in persona]


def reunir(slug: str, ahora: float | None = None) -> list:
    """Todas las señales de una web, lo grave primero y, a igual gravedad, antes lo que espera a una persona."""
    ahora = ahora or time.time()
    crudas = []
    for nombre, f in (("puertas", lambda: _puertas(slug)), ("incidencias", lambda: _incidencias(slug)),
                      ("encargos", lambda: _encargos(slug, ahora)), ("cuota", lambda: _cuota(slug, ahora)), ("alta", lambda: _alta(slug))):
        try:
            crudas += [(nombre, s) for s in f()]
        except Exception:   # noqa: BLE001 — una parte del estado con datos raros no esconde las demás
            pass
    out = [s for s in (_limpia(s, n) for n, s in crudas) if s] + externas(slug)
    vistas, unicas = set(), []
    for s in out:
        if s["clave"] not in vistas:
            vistas.add(s["clave"])
            unicas.append(s)
    return sorted(unicas, key=lambda s: (ORDEN[s["gravedad"]], 0 if s["toca_a"] == "persona" else 1))


def bloque(slug: str, ahora: float | None = None, maximo: int = MAX_BLOQUE, minimo: str = "aviso") -> list:
    """Las líneas del bloque «Necesita atención» (sin el título). Vacío si no hay nada de gravedad `minimo` o peor;
    cuando lo hay, se rellena con lo informativo hasta `maximo` y se dice cuántas quedan fuera."""
    todas = reunir(slug, ahora)
    if not any(ORDEN[s["gravedad"]] <= ORDEN[minimo] for s in todas):
        return []
    lineas = [f"{MARCA[s['gravedad']]} {s['linea']}" + (" — TE TOCA" if s["toca_a"] == "persona" else "")
              + (f" → {s['orden']}" if s["orden"] else "") for s in todas[:maximo]]
    if len(todas) > maximo:
        lineas.append(f"… y {len(todas) - maximo} más: hseo atencion {slug}")
    return lineas


def texto(slug: str, ahora: float | None = None) -> str:
    todas = reunir(slug, ahora)
    if not todas:
        return "Nada que necesite atención."
    return "\n".join(f"{MARCA[s['gravedad']]} {s['linea']}" + (" — TE TOCA" if s["toca_a"] == "persona" else "")
                     + (f"\n   → {s['orden']}" if s["orden"] else "") for s in todas)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) == 2 and a[0] in ("ver", "bloque"):
        try:
            C.leer(a[1])
        except B.Rechazo as e:
            print(str(e), file=sys.stderr)
            return 1
        print(texto(a[1]) if a[0] == "ver" else "\n".join(bloque(a[1])))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
