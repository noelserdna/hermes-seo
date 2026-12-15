"""Vigilancia de una web, sin modelo: detecta incidencias, intenta UN arreglo y solo avisa si no se arregla.

Lo lanza un cron --no-agent cada 5 min en el perfil del encargado; su salida es el aviso (vacía = silencio).

  hseo_vigilancia.py ciclo <web>               detecta, intenta, avisa (lo que imprime llega a la persona)
  hseo_vigilancia.py arreglar <web> <firma>    el intento de arreglo (lo lanza ciclo, desacoplado)
  hseo_vigilancia.py ver <web>                 las incidencias y su estado

Cada incidencia vive en clientes/<web>/incidencias/<firma>.json (firma = clase + recurso):
  viva → (intentando → ) avisada → resuelta.   Lo resuelto sale como una línea en el parte, no como mensaje.
Lo que es del servidor (disco, copia, servicios) no es de una web: lo vigila el sistema (latido/sistema.sh).

Etapas: una etapa se da por colgada cuando lleva más que su max_runtime × 1,5 sin terminar ni escribir nada (no a un
umbral fijo), y por cortada cuando su tarjeta quedó bloqueada o su cerrojo huérfano. Si el corte coincide con un
reinicio del gateway o con una instalación del plugin es un corte de infraestructura: se relanza sola (arreglo
«reintentar-corte», como mucho 2 veces por etapa), queda apuntado en clientes/<web>/cortes.jsonl y NO gasta el
reintento «una vez por etapa», que es para los fallos del trabajo. Las piezas comunes están en hseo_quieto.py.
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import re
import subprocess
import sys
import time
from datetime import timedelta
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
ES = _cargar("hseo_estado")
Q = _cargar("hseo_quieto")
ESPERA_ARREGLO = 15 * 60   # tras el intento, cuánto se espera antes de avisar si sigue


def _dir(slug: str) -> Path:
    return C.carpeta(slug) / "incidencias"


def _firma(clase: str, recurso: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", f"{clase}-{recurso}".lower()).strip("-")[:90]


def _caida_clics(slug: str) -> str:
    """Dos semanas seguidas por debajo del 60 % de la media de las 4 anteriores (con ≥30 clics/semana de media)."""
    try:
        D = _cargar("hseo_datos")
        con = D._db(slug)
        fin = D._ultimo(con)
        if not fin:
            con.close()
            return ""
        semanas = []
        for i in range(6):
            b = fin - timedelta(days=7 * i)
            a = b - timedelta(days=6)
            semanas.append(D._suma(con, a.isoformat(), b.isoformat())["clics"])
        con.close()
    except Exception:   # noqa: BLE001
        return ""
    recientes, previas = semanas[:2], semanas[2:]
    media = sum(previas) / len(previas)
    if media >= 30 and all(s < 0.6 * media for s in recientes):
        return f"los clics de las dos últimas semanas ({recientes[1]} y {recientes[0]}) están por debajo del 60 % de la media de las 4 anteriores ({media:.0f})"
    return ""


def _tablero(slug: str) -> dict:
    """id de tarjeta → estado, de una sola llamada al tablero. {} si el tablero no responde: sin datos no se inventa."""
    try:
        lista = json.loads(E.kanban(slug, "list", "--json"))
    except Exception:   # noqa: BLE001
        return {}
    return {t.get("id"): t.get("status") for t in lista if isinstance(t, dict)} if isinstance(lista, list) else {}


def _causa(corte: dict | None) -> str:
    return f"{corte['causa']} ({Q.hora(corte['ts'])})" if corte else ""


def _incidencia_corte(slug: str, e: dict, etapa: str, texto: str, corte: dict | None, clase: str = "parada") -> dict:
    """La incidencia de una etapa que hay que volver a lanzar. Con un corte de infraestructura (y sin haber agotado
    los relanzamientos por corte) el arreglo es «reintentar-corte», que no gasta el reintento de la etapa."""
    infra = bool(corte) and Q.cortes_previos(slug, e["id"], etapa) < Q.MAX_CORTES
    datos = {"encargo": e["id"], "etapa": etapa}
    if infra:
        datos.update(causa=corte["causa"], causa_ts=corte["ts"])
        texto += f" por un corte de infraestructura: {_causa(corte)}"
    return {"clase": clase, "recurso": e["id"], "arreglo": "reintentar-corte" if infra else "reintentar",
            "datos": datos, "texto": texto}


def _en_curso(slug: str, e: dict, etapas: list, tablero: dict, ahora: float, lista: list) -> dict | None:
    """Lo que le pasa a un encargo «en curso» cuya etapa no avanza (None si va bien o aún es pronto para saberlo)."""
    a = Q.actividad(slug, e, etapas, ahora, lista)
    if not a:
        return None
    nombre, etapa, tarjetas = e.get("nombre"), a["etapa"], e.get("tarjetas") or {}
    callada = ahora - a["ultima"]
    # la etapa anterior terminó y lo apuntó, pero su tarjeta quedó bloqueada (el trabajador perdió la conexión al
    # reiniciar o instalar: 03-12-2026): la siguiente no arranca nunca. No es un fallo del trabajo.
    ids = [s["id"] for s in e.get("etapas") or []]
    previa = ids[ids.index(etapa) - 1] if ids.index(etapa) > 0 else ""
    if previa in a["hechas"] and tablero.get(tarjetas.get(previa)) == "blocked" and not a["vivo"] and callada > 120:
        corte = Q.corte_infra(a["desde"] - Q.MARGEN_CORTE, a["desde"], ahora) or {"causa": f"la tarjeta de «{previa}» quedó bloqueada aunque la etapa terminó", "ts": a["desde"]}
        return _incidencia_corte(slug, e, etapa, f"«{nombre}» no pasó de {previa} a {etapa}", corte)
    estado = tablero.get(tarjetas.get(etapa))
    if a["vivo"]:
        if callada > a["max_s"] * Q.MARGEN:      # sigue vivo pero fuera de tiempo: no se relanza encima, se avisa
            return {"clase": "sin-avanzar", "recurso": e["id"], "arreglo": None,
                    "texto": f"«{nombre}» lleva {Q.minutos(callada)} en {etapa} sin terminar ni escribir nada "
                             f"(su máximo son {Q.minutos(a['max_s'])}) y el proceso sigue vivo"}
        return None
    corte = Q.corte_infra(a["desde"], a["ultima"], ahora)
    # tarjeta bloqueada sin que nadie apuntara un fallo (12-12-2026: «la última línea no trae outcome») o cerrojo de un
    # proceso que ya no existe: la etapa murió. Se espera un rato por si el tablero la reintenta él.
    if callada > Q.GRACIA and (estado == "blocked" or (a["cerrojo"] == "muerto" and estado != "running")):
        return _incidencia_corte(slug, e, etapa, f"«{nombre}» se cortó en {etapa}: la tarea se interrumpió sin terminar", corte)
    espera = Q.esperando_cuota(slug, ahora)
    if espera > ahora or callada - max(0.0, espera - a["ultima"]) <= a["max_s"] * Q.MARGEN:
        return None                               # en pausa, esperando la cuota, o aún dentro de su tiempo
    if estado not in (None, "running", "blocked", "done", "archived"):   # espera turno en el tablero: relanzar no arregla nada
        return {"clase": "sin-avanzar", "recurso": e["id"], "arreglo": None,
                "texto": f"«{nombre}» lleva {Q.minutos(callada)} esperando a que arranque {etapa} (su tarjeta está «{estado}» en el tablero)"}
    return _incidencia_corte(slug, e, etapa, f"«{nombre}» no avanza: lleva {Q.minutos(callada)} en {etapa} sin terminar ni escribir "
                             f"nada (su máximo son {Q.minutos(a['max_s'])})", corte, clase="sin-avanzar")


def _cortada(slug: str, enc: dict, tablero: dict) -> str:
    """La etapa de un encargo en curso cuya tarjeta se rindió sin dejar resultado: el proceso murió antes de que
    etapa.sh apuntara nada (un reinicio del gateway, una caída). El encargo sigue «en curso» y nadie lo retoma; sin
    esto solo salía como «no avanza desde hace 12 h», sin arreglo. Con «gave_up» no hay que esperar: el tablero ya la
    reintentó y se rindió. (Una tarjeta bloqueada sin «gave_up» la mira _en_curso, con un rato de gracia.)"""
    for etapa, tid in (enc.get("tarjetas") or {}).items():
        if tablero.get(tid) != "blocked":
            continue
        try:
            sucesos = [s.get("kind") for s in json.loads(E.kanban(slug, "show", tid, "--json")).get("events") or []]
        except Exception:   # noqa: BLE001
            return ""
        return etapa if "gave_up" in sucesos else ""
    return ""


def detectar(slug: str, ahora: float | None = None) -> list:
    ahora = ahora or time.time()
    d = C.carpeta(slug)
    out = []
    etapas = ES._jsonl(d / "etapas.jsonl")
    tablero = lista = None
    # con una instalación a medias no se relanza nada: la volvería a cortar. Se mira en el ciclo siguiente.
    instalando = bool(Q.instalando(ahora))
    for e in E.listar(slug, abiertos=True):
        if e.get("estado") == "parado":
            fallo = next((r for r in reversed(etapas) if r.get("encargo") == e["id"] and r.get("resultado") not in ("done", "cambios")), {})
            x = {"clase": "parada", "recurso": e["id"], "arreglo": "reintentar",
                 "datos": {"encargo": e["id"], "etapa": fallo.get("etapa")},
                 "texto": f"«{e.get('nombre')}» está parado en {fallo.get('etapa', '?')}: {str(fallo.get('motivo', ''))[:120]}"}
            # el fallo cayó justo en un reinicio del gateway o una instalación, con la etapa ya empezada: no es culpa
            # del trabajo y no debe gastar su único reintento
            fin = ES._ts(fallo.get("ts"))
            corte = Q.corte_infra(fin - float(fallo.get("minutos") or 0) * 60, fin, ahora) if fallo.get("etapa") and fin else None
            if corte:
                if instalando:
                    continue
                x = _incidencia_corte(slug, e, fallo["etapa"], f"«{e.get('nombre')}» se cortó en {fallo['etapa']}", corte)
            out.append(x)
        elif e.get("estado") == "en-curso" and not instalando:
            if tablero is None:
                tablero, lista = _tablero(slug), Q.procesos()
            cortada = _cortada(slug, e, tablero)
            if cortada:
                a = Q.actividad(slug, e, etapas, ahora, lista) or {}
                corte = Q.corte_infra(a["desde"], a["ultima"], ahora) if a.get("etapa") == cortada else None
                out.append(_incidencia_corte(slug, e, cortada, f"«{e.get('nombre')}» se cortó en {cortada}: la tarea se interrumpió sin terminar", corte))
                continue
            try:
                x = _en_curso(slug, e, etapas, tablero, ahora, lista)
            except Exception:   # noqa: BLE001 — un encargo con datos raros no para la vigilancia de los demás
                x = None
            if x:
                out.append(x)
    for p in PU.puertas(("decidida", "error")):
        if p.get("cliente") != slug:
            continue
        if p["estado"] == "error":
            out.append({"clase": "puerta-error", "recurso": p["id"], "arreglo": None,
                        "texto": f"la puerta «{p['titulo'][:60]}» no se pudo completar: {str(p.get('error', ''))[:120]}"})
        elif ahora > float(p.get("firmar_en") or 0) + 600:
            out.append({"clase": "sin-firmar", "recurso": p["id"], "arreglo": "firmar",
                        "texto": f"la puerta «{p['titulo'][:60]}» está decidida pero sin ejecutar"})
    caps = C.capacidades(C.leer(slug))
    if "gsc" in caps:
        rec = ES._jsonl(d / "datos" / "recogidas.jsonl")
        ultima = rec[-1] if rec else {}
        caducado = next((f for f in ultima.get("fallos") or [] if "caducado" in f or "reconectar" in f), "")
        if caducado:
            out.append({"clase": "acceso", "recurso": "search-console", "arreglo": "recoger",
                        "texto": "el acceso a Search Console ha caducado", "mano": "reconectar Search Console (hermes -p seo-analista mcp login seo)"})
        fotos = sorted((d / "datos" / "gsc").glob("*.json")) if (d / "datos" / "gsc").is_dir() else []
        if fotos and ahora - fotos[-1].stat().st_mtime > 3 * 86400 and not caducado:
            out.append({"clase": "datos", "recurso": "search-console", "arreglo": "recoger",
                        "texto": f"los datos de Search Console no se actualizan desde hace {ES._edad(ahora - fotos[-1].stat().st_mtime)}"})
        # cualquier herramienta que falla dos recogidas seguidas (de días distintos), aunque el mensaje no diga «caducado»
        previa = next((x for x in reversed(rec[:-1]) if ES._ts(ultima.get("ts")) - ES._ts(x.get("ts")) > 12 * 3600), {})
        for fallo in ultima.get("fallos") or []:
            herramienta = str(fallo).split(":", 1)[0].strip()
            if fallo == caducado or not herramienta:
                continue
            if any(str(x).split(":", 1)[0].strip() == herramienta for x in previa.get("fallos") or []):
                out.append({"clase": "recogida", "recurso": herramienta, "arreglo": None,
                            "texto": f"la recogida de datos falla dos días seguidos en {herramienta}: {str(fallo)[:140]}"})
        caida = _caida_clics(slug)
        if caida:
            out.append({"clase": "caida-clics", "recurso": "google", "arreglo": None, "texto": caida})
    try:   # lo grave que ven los módulos fuera (la web publicada, la indexación): se avisa el mismo día, una vez
        for s in _cargar("hseo_senales").externas(slug):
            if s["gravedad"] == "grave":
                out.append({"clase": "senal", "recurso": s["clave"], "arreglo": None, "texto": s["linea"].rstrip("."),
                            **({"mano": s["orden"]} if s["toca_a"] == "persona" and s["orden"] else {})})
    except Exception:   # noqa: BLE001 — un módulo de señales roto no para la vigilancia
        pass
    for x in out:
        x["firma"] = _firma(x["clase"], x["recurso"])
    return out


REAVISO = 24 * 3600


def vivas(slug: str) -> list:
    """Las incidencias sin resolver de una web (para el parte y el estado): la más antigua primero."""
    d = _dir(slug)
    inc = [B.leer(f) or {} for f in sorted(d.glob("*.json"))] if d.is_dir() else []
    return sorted([i for i in inc if i.get("estado") in ("viva", "intentando", "avisada")], key=lambda i: str(i.get("creada")))


DESCRIBE = {"reintentar": "reintenté la etapa", "reintentar-corte": "relancé la etapa (sin gastar su reintento)",
            "firmar": "volví a intentar ejecutarla",
            "recoger": "volví a recoger los datos (y a renovar el acceso)"}


def ciclo(slug: str, ahora: float | None = None, lanzar=None) -> list:
    """Devuelve las líneas de aviso (vacía = nada que contar). `lanzar(slug, firma)` lanza el arreglo (desacoplado)."""
    ahora = ahora or time.time()
    lanzar = lanzar or _lanzar_arreglo
    dd = _dir(slug)
    dd.mkdir(parents=True, exist_ok=True)
    detectadas = {x["firma"]: x for x in detectar(slug, ahora)}
    avisos = []
    for firma, x in detectadas.items():
        f = dd / f"{firma}.json"
        inc = B.leer(f) or {}
        if not inc or inc.get("estado") == "resuelta":
            inc = {**x, "estado": "viva", "creada": B.ahora(), "intentos": 0}
        inc["texto"] = x["texto"]
        if inc["estado"] == "viva":
            if x.get("arreglo") and inc.get("intentos", 0) == 0:
                inc.update(estado="intentando", intentos=1, intento_ts=ahora)
                B.escribir(f, inc)
                lanzar(slug, firma)
                continue
            inc.update(estado="avisada", aviso_ts=ahora, avisos=1)
            avisos.append(_aviso(inc))
        elif inc["estado"] == "intentando" and ahora - float(inc.get("intento_ts") or 0) > ESPERA_ARREGLO:
            inc.update(estado="avisada", aviso_ts=ahora, avisos=1)
            avisos.append(_aviso(inc))
        elif inc["estado"] == "avisada" and ahora - float(inc.get("aviso_ts") or ES._ts(inc.get("creada"))) >= REAVISO:
            # sigue viva un día después: se recuerda cada día hasta que se resuelva (un solo aviso se pierde)
            inc.update(aviso_ts=ahora, avisos=int(inc.get("avisos") or 1) + 1)
            avisos.append(_aviso(inc, recordatorio=True))
        B.escribir(f, inc)
    instalando = bool(Q.instalando(ahora))
    for f in dd.glob("*.json"):
        inc = B.leer(f) or {}
        if instalando and inc.get("clase") in ("parada", "sin-avanzar"):
            continue      # con una instalación a medias no se miran las etapas: que no se vean no es que se arreglaran
        if inc.get("estado") in ("viva", "intentando", "avisada") and f.stem not in detectadas:
            inc.update(estado="resuelta", resuelta=B.ahora(), sola=inc.get("estado") != "avisada")
            B.escribir(f, inc)
    B.escribir(C.carpeta(slug) / "vigilancia.json", {"ts": B.ahora(), "vivas": len(detectadas)})
    return avisos


def _aviso(inc: dict, recordatorio: bool = False) -> str:
    l = f"⚠️ {inc['texto']}."
    if recordatorio:
        l = f"⏰ Sigue sin resolver desde el {str(inc.get('creada', ''))[:10]} (aviso n.º {inc.get('avisos')}): {inc['texto']}."
    if inc.get("intentos"):
        l += f" Ya {DESCRIBE.get(inc.get('arreglo'), 'lo intenté')}" + (f" ({inc['probado']})" if inc.get("probado") else "") + " y sigue igual."
    if inc.get("mano"):
        l += f" Hace falta tu mano: {inc['mano']}."
    return l


def _lanzar_arreglo(slug: str, firma: str) -> None:
    log = C.carpeta(slug) / "logs" / f"arreglo-{firma}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(B.desacoplar([sys.executable, str(Path(__file__)), "arreglar", slug, firma]), start_new_session=True,
                     stdout=open(log, "w"), stderr=subprocess.STDOUT)


def relanzar_corte(slug: str, datos: dict) -> str:
    """Vuelve a lanzar una etapa que murió por un reinicio del gateway o una instalación. Queda en el historial del
    encargo como «reintentar-corte» (hseo reintentar solo cuenta los «reintentar»: el reintento de la etapa sigue
    disponible para un fallo del trabajo) y en clientes/<web>/cortes.jsonl, con su causa."""
    eid, etapa = datos["encargo"], datos["etapa"]
    reg = {"ts": B.ahora(), "encargo": eid, "etapa": etapa, "causa": datos.get("causa", ""),
           "causa_ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(datos.get("causa_ts") or time.time())))}
    previos = Q.cortes_previos(slug, eid, etapa)
    if Q.instalando():
        r = "hay una instalación a medias: se relanzará cuando acabe"
    elif previos >= Q.MAX_CORTES:      # demasiados cortes seguidos: a partir de aquí cuenta como un fallo cualquiera
        _cargar("hseo_cli").reintentar(slug, eid, etapa)
        r = f"reintentada (ya llevaba {previos} relanzamientos por corte: este gasta su reintento)"
    elif E.leer(slug, eid).get("estado") not in ("parado", "en-curso"):
        r = f"el encargo está «{E.leer(slug, eid).get('estado')}»: nada que relanzar"
    else:
        extra = {}
        saltar = [s for s in Q.saltadas_de_la_ronda(slug, eid) if s != etapa]
        if saltar and "saltar" in inspect.signature(E.rehacer_desde).parameters:   # la ronda cortada no repetía esas etapas
            extra["saltar"] = saltar
        E.rehacer_desde(slug, eid, etapa, "", "vigilancia", accion="reintentar-corte", **extra)
        r = f"relanzada sin gastar su reintento (corte n.º {previos + 1} de {Q.MAX_CORTES}: {datos.get('causa') or 'infraestructura'})"
    B.anotar(C.carpeta(slug) / "cortes.jsonl", {**reg, "resultado": r, "relanzada": r.startswith(("relanzada", "reintentada"))})
    return r


def arreglar(slug: str, firma: str) -> str:
    f = _dir(slug) / f"{firma}.json"
    inc = B.leer(f) or {}
    a, datos = inc.get("arreglo"), inc.get("datos") or {}
    try:
        if a == "reintentar":
            _cargar("hseo_cli").reintentar(slug, datos["encargo"], datos.get("etapa") or E.leer(slug, datos["encargo"])["etapas"][-1]["id"])
            r = "reintentada"
        elif a == "reintentar-corte":
            r = relanzar_corte(slug, datos)
        elif a == "firmar":
            r = "; ".join(f"{g}: {'ok' if ok_ else m}" for g, ok_, m in PU.vencidas()) or "nada que firmar"
        elif a == "recoger":
            fallos = _cargar("hseo_datos").recoger(slug)
            r = "sin fallos" if not fallos else "; ".join(fallos)[:200]
        else:
            r = "sin arreglo automático"
    except Exception as e:   # noqa: BLE001
        r = f"falló: {str(e)[:200]}"
    inc = B.leer(f) or inc
    inc["probado"] = r
    B.escribir(f, inc)
    return r


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if a[:1] == ["ciclo"] and len(a) == 2:
        for l in ciclo(a[1]):
            print(l)
    elif a[:1] == ["arreglar"] and len(a) == 3:
        print(arreglar(a[1], a[2]))
    elif a[:1] == ["ver"] and len(a) == 2:
        for f in sorted(_dir(a[1]).glob("*.json")):
            i = B.leer(f) or {}
            print(f"{i.get('estado', '?'):10} {f.stem}: {i.get('texto', '')}")
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
