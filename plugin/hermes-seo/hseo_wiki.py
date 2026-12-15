"""La memoria de cada web (su wiki llm-wiki) se escribe SOLA, sin modelo, en momentos fijos, y cada etapa lee lo que
le toca. Las páginas fijas viven en wiki/concepts/:

  negocio.md               la web, su público, su voz, mercados y reglas          ← alta y cambios de configuración
  mapa-tematico.md         qué página responde a qué búsqueda                     ← al cerrar la estrategia
  linea-base.md            cómo estaba la web al empezar                           ← al cerrar la línea base
  decisiones.md            cada puerta decidida: qué, quién, resultado             ← al firmar una puerta
  correcciones.md          lo que la persona pidió cambiar o por qué descartó      ← al firmar una puerta con texto
  cambios-y-veredictos.md  lo publicado, su hipótesis y, a su tiempo, el veredicto ← al publicar y al dar veredicto
  hechos.md                los datos que no pueden bailar (cifras, precios…)       ← al cambiar hechos.json (hseo hechos)

Las páginas derivadas (decisiones, correcciones, cambios) se REGENERAN desde los registros (puertas.jsonl,
cambios.jsonl, tandas/): son idempotentes. Nada aquí frena al notario ni a una etapa: cualquier fallo se ignora.
Los números no se copian: se enlazan (datos/, informes, encargos).

Hechos sueltos (agentes, coordinadora), con reglas tomadas del quickstart Knowledge Wiki de Anthropic:
  hseo_wiki.py apuntar <web> <página> "<hecho>" --fuente <URL|encargo|decisión de <persona> por <canal>>
               [--sustituye "<texto anterior>"] [--conflicto "<fuente A frente a fuente B>"]
    · cada hecho lleva procedencia y fecha; al sustituir uno se conserva la historia («era así hasta <fecha>»);
    · una decisión registrada por una persona no la cambia una inferencia ni una búsqueda sin resultados: solo otra
      decisión de una persona o una marca «CONFLICTO:» con las dos fuentes (que no borra nada);
    · tras escribir se vuelve a leer, y la página queda en index.md.
  hseo_wiki.py revisar <web>   avisos sin modelo: hechos sin procedencia, páginas huérfanas o enlaces rotos en el índice
                               (las páginas antiguas solo dan aviso, nunca error)

  hseo_wiki.py sembrar <web>   ·   hseo_wiki.py para <web> <etapa>
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import time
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

PAGINAS = {   # nombre → (título, etiquetas)
    "negocio": ("Negocio, público y voz", ["publico", "voz", "objetivo"]),
    "mapa-tematico": ("Mapa temático", ["mapa-tematico", "canibalizacion"]),
    "linea-base": ("Línea base", ["indexacion", "rendimiento"]),
    "decisiones": ("Decisiones en las puertas", ["decision"]),
    "correcciones": ("Correcciones pedidas por la persona", ["decision", "leccion"]),
    "cambios-y-veredictos": ("Cambios publicados y veredictos", ["hipotesis", "resultado"]),
    "actualizaciones-google": ("Actualizaciones de Google", ["google", "algoritmo", "medicion"]),
    "hechos": ("Hechos canónicos", ["hechos", "cifras"]),
}
LEE = {   # qué páginas recibe cada etapa (por id de etapa); el resto, «negocio»
    "investigar": ["negocio", "mapa-tematico", "correcciones"], "redactar": ["negocio", "mapa-tematico", "correcciones"],
    "aplicar-cambio": ["negocio", "mapa-tematico", "correcciones"], "analizar-cambio": ["negocio", "mapa-tematico", "cambios-y-veredictos", "actualizaciones-google"],
    "plan-tanda": ["negocio", "mapa-tematico", "cambios-y-veredictos", "actualizaciones-google"],
    "verificar": ["negocio", "correcciones"], "revisar-lectura": ["negocio", "correcciones"],
    "metricas": ["cambios-y-veredictos", "decisiones", "mapa-tematico", "actualizaciones-google"], "revision-mensual": ["cambios-y-veredictos", "decisiones", "mapa-tematico", "actualizaciones-google"],
    "veredicto": ["cambios-y-veredictos", "actualizaciones-google"], "radar": ["mapa-tematico", "negocio"], "mapa-tematico": ["negocio", "cambios-y-veredictos"],
    "visibilidad": ["negocio", "cambios-y-veredictos"],
}
MAX_LEER = 6000
MAX_HECHOS = 2000   # los hechos canónicos van aparte de MAX_LEER y enteros: se cortan por hechos completos, nunca por la cola
MARCA = "_Página que escribe hermes-seo sola"


def _wiki(slug: str) -> Path:
    return C.carpeta(slug) / "wiki"


def _hoy() -> str:
    return time.strftime("%Y-%m-%d")


def _git(w: Path, mensaje: str) -> None:
    if not (w / ".git").exists():
        return
    try:
        subprocess.run(["git", "-C", str(w), "add", "-A"], capture_output=True, timeout=30)
        subprocess.run(["git", "-C", str(w), "-c", "user.name=hermes-seo", "-c", "user.email=hermes-seo@localhost",
                        "commit", "-q", "-m", mensaje], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def escribir(slug: str, nombre: str, cuerpo: str, fuentes: list | None = None, nota_log: str = "") -> bool:
    """(Re)escribe una página fija con su cabecera, la pone en index.md y apunta en log.md. Nunca lanza."""
    try:
        w = _wiki(slug)
        if not w.is_dir():
            return False
        titulo, tags = PAGINAS[nombre]
        f = w / "concepts" / f"{nombre}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        creado = _hoy()
        if f.exists():
            m = re.search(r"^created: (\S+)", f.read_text(errors="replace"), re.M)
            creado = m.group(1) if m else creado
        nuevo = (f"---\ntitle: {titulo}\ncreated: {creado}\nupdated: {_hoy()}\ntype: concept\ntags: [{', '.join(tags)}]\n"
                 f"sources: [{', '.join(fuentes or ['hermes-seo'])}]\nconfidence: high\n---\n\n# {titulo}\n\n"
                 f"{MARCA}; no la edites a mano (se regenera)._\n\n{cuerpo.strip()}\n")
        if f.exists() and f.read_text(errors="replace").split("\n---\n", 1)[-1] == nuevo.split("\n---\n", 1)[-1]:
            return True   # sin cambios
        f.write_text(nuevo)
        if f.read_text(errors="replace") != nuevo:   # se vuelve a leer: lo escrito es lo que queda
            return False
        idx = w / "index.md"
        s = idx.read_text(errors="replace") if idx.exists() else f"# Wiki\n\n## Concepts\n"
        if f"[[{nombre}]]" not in s:
            linea = f"- [[{nombre}]] — {titulo} (la escribe hermes-seo)"
            s = s.replace("## Concepts\n", f"## Concepts\n{linea}\n", 1) if "## Concepts\n" in s else s.rstrip() + f"\n\n## Concepts\n{linea}\n"
            idx.write_text(s)
        with open(w / "log.md", "a") as lg:
            lg.write(f"- {_hoy()} · {nota_log or 'actualizada'} → [[{nombre}]]\n")
        _git(w, f"hermes-seo: {nombre} ({nota_log or 'actualizada'})")
        return True
    except Exception:   # noqa: BLE001 — la memoria nunca frena el sistema
        return False


def _jsonl(p: Path) -> list:
    try:
        return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


# ── páginas derivadas de los registros (idempotentes) ───────────────────────────────────────────────────────────────
def regenerar_decisiones(slug: str) -> None:
    d = C.carpeta(slug)
    filas = _jsonl(d / "puertas.jsonl")
    dec = [f"- {str(r.get('ts'))[:10]} · {r.get('tipo')} · **{r.get('verbo')}** por {r.get('firma') or r.get('persona')}"
           f"{' (forzada: ' + r['forzado'] + ')' if r.get('forzado') else ''} → {str(r.get('resultado', ''))[:120]}"
           f" (encargo {r.get('encargo') or '—'}, puerta {r.get('puerta')})" for r in filas]
    escribir(slug, "decisiones", "\n".join(dec[-80:]) or "Aún no hay decisiones.", ["puertas.jsonl"], "decisión en una puerta")
    cor = [f"- {str(r.get('ts'))[:10]} · {r.get('tipo')} ({r.get('verbo')}, encargo {r.get('encargo') or '—'}): «{str(r.get('texto')).strip()[:500]}»"
           for r in filas if str(r.get("texto") or "").strip() and r.get("verbo") in ("cambios", "descarto", "rechazo", "ignoro")]
    if cor:
        escribir(slug, "correcciones", "Lo que la persona pidió cambiar o por qué descartó. **Tenlo en cuenta para no repetirlo.**\n\n"
                 + "\n".join(cor[-60:]), ["puertas.jsonl"], "corrección de la persona")


def regenerar_cambios(slug: str) -> None:
    d = C.carpeta(slug)
    l = []
    for r in _jsonl(d / "cambios.jsonl"):
        l.append(f"- {str(r.get('ts'))[:10]} · {r.get('clase') or '?'} · {r.get('url') or ', '.join(r.get('urls') or []) or '—'}"
                 f" · hipótesis: {str(r.get('hipotesis') or '—')[:200]} (cambio {r.get('id')})")
    for t in sorted((d / "tandas").glob("*-veredicto.json")) if (d / "tandas").is_dir() else []:
        v = B.leer(t) or {}
        l.append(f"- {str(v.get('ts', ''))[:10]} · **veredicto de la tanda {v.get('tanda')}: {v.get('salida')}** — {v.get('explicacion', '')[:200]}")
    escribir(slug, "cambios-y-veredictos", "\n".join(l[-80:]) or "Aún no hay cambios publicados.", ["cambios.jsonl", "tandas/"], "cambio o veredicto")


def _mercado(x) -> str:
    if isinstance(x, dict):
        return str(x.get("pais") or x.get("codigo") or x.get("bing") or json.dumps(x, ensure_ascii=False))
    return str(x)


def regenerar_negocio(slug: str) -> None:
    cfg = C.leer(slug)
    n = cfg.get("negocio") or {}
    l = [f"- Web: {cfg.get('nombre')} ({cfg.get('dominio')}), estado {cfg.get('estado_web')}",
         f"- Idioma y mercados: {cfg.get('idioma')} · {', '.join(_mercado(x) for x in cfg.get('mercados') or []) or '—'}"]
    for k, t in (("publico", "Público"), ("voz", "Voz"), ("objetivo", "Objetivo"), ("conversion", "Qué cuenta como conversión"),
                 ("tipo_web", "Tipo de web"), ("restricciones", "Qué no se puede decir"), ("historial", "Historial")):
        if n.get(k):
            l.append(f"- {t}: {n[k] if isinstance(n[k], str) else json.dumps(n[k], ensure_ascii=False)}")
    pol = cfg.get("politicas") or {}
    if pol:
        l.append(f"- Reglas: {json.dumps(pol, ensure_ascii=False)}")
    if cfg.get("competidores"):
        l.append(f"- Competidores: {', '.join(str(c) for c in cfg['competidores'])}")
    escribir(slug, "negocio", "\n".join(l), ["cliente.json"], "configuración de la web")


def regenerar_hechos(slug: str) -> bool:
    """La página «hechos» sale de clientes/<web>/hechos.json (hseo_hechos), nunca al revés. Sin hechos y sin página, no
    crea nada. Una página «hechos» escrita a mano antes de existir el fichero no se pisa: devuelve False."""
    try:
        H = _cargar("hseo_hechos")
        hechos = H.leer(slug)
        f = _wiki(slug) / "concepts" / "hechos.md"
        if f.exists() and MARCA not in f.read_text(errors="replace"):
            return False
        if not hechos and not f.exists():
            return True
        return escribir(slug, "hechos", H.texto_wiki(hechos), ["hechos.json"], "hechos canónicos")
    except Exception:   # noqa: BLE001 — la memoria nunca frena el sistema
        return False


def hechos_para_etapa(slug: str) -> str:
    """Los hechos canónicos en corto (nombre, id, valor y fuente), leídos del JSON. Enteros hasta MAX_HECHOS; si no
    caben todos, se dice cuántos faltan y dónde están."""
    try:
        H = _cargar("hseo_hechos")
        lineas = H.lineas_compactas(H.leer(slug))
    except Exception:   # noqa: BLE001
        return ""
    if not lineas:
        return ""
    cab = "### Hechos canónicos (usa estos valores tal cual; si otro texto dice otra cosa, manda esto)\n"
    caben, largo = [], len(cab)
    for l in lineas:
        if largo + len(l) + 1 > MAX_HECHOS:
            break
        caben.append(l)
        largo += len(l) + 1
    if len(caben) < len(lineas):
        caben.append(f"- … y {len(lineas) - len(caben)} más en {_cargar('hseo_hechos').ruta(slug)}")
    return cab + "\n".join(caben)


def de_salida(slug: str, eid: str, memoria: dict) -> None:
    """Fin de una pipeline que declara «memoria»: {pagina, de, seccion?}: copia esa sección de su salida (enlazada)."""
    try:
        f = C.carpeta(slug) / "encargos" / eid / memoria["de"]
        texto = f.read_text(errors="replace")
        sec = memoria.get("seccion")
        if sec:
            m = re.search(rf"^(#+)\s*{re.escape(sec)}.*?$\n(.*?)(?=^\1\s|\Z)", texto, re.M | re.S)
            texto = m.group(2) if m else texto
        cuerpo = f"Sale del encargo `{eid}` ({memoria['de']}). Ver el original para el detalle.\n\n{texto.strip()[:MAX_LEER]}"
        escribir(slug, memoria["pagina"], cuerpo, [f"encargo {eid}"], f"cierre de {eid}")
    except Exception:   # noqa: BLE001
        pass


def para_etapa(slug: str, etapa: str, lee: list | None = None) -> str:
    """Extractos de las páginas que le tocan a una etapa (≤ MAX_LEER). Las páginas-registro, por la cola. Quien recibe
    «negocio» (o pide «hechos») recibe además los hechos canónicos, aparte de ese tope y sin cortar por la cola."""
    w = _wiki(slug) / "concepts"
    nombres = list(lee or LEE.get(etapa) or ["negocio"])
    con_hechos = "negocio" in nombres or "hechos" in nombres
    nombres = [n for n in nombres if n != "hechos"]
    partes = []
    for nombre in nombres:
        f = w / f"{nombre}.md"
        if not f.exists():
            continue
        s = f.read_text(errors="replace").split("\n---\n", 1)[-1].strip()
        s = re.sub(r"^_Página que escribe.*?_\n+", "", re.sub(r"^# .*\n+", "", s), flags=re.S)
        tope = MAX_LEER // max(1, len(nombres))
        partes.append(f"### {PAGINAS.get(nombre, (nombre,))[0]}\n" + (s if len(s) <= tope else "…\n" + s[-tope:]))
    texto = "\n\n".join(partes)[:MAX_LEER]
    hechos = hechos_para_etapa(slug) if con_hechos else ""
    return "\n\n".join(x for x in (texto, hechos) if x)


def ultimas(slug: str, n: int = 4) -> list:
    try:
        return [l.strip() for l in (_wiki(slug) / "log.md").read_text().splitlines() if l.startswith("- ")][-n:]
    except OSError:
        return []


def sembrar(slug: str) -> list:
    """Primera siembra (idempotente): negocio, mapa de la última estrategia, decisiones, correcciones y cambios."""
    hecho = []
    try:   # el SCHEMA de la web conoce las páginas fijas
        sch = _wiki(slug) / "SCHEMA.md"
        plantilla = (AQUI.parent.parent / "encargado" / "wiki" / "SCHEMA.md").read_text()
        for cab, hasta in (("## Facts: provenance", "## Fixed pages"), ("## Fixed pages", None)):
            ini = plantilla.index(cab)
            seccion = plantilla[ini:plantilla.index(hasta)] if hasta else plantilla[ini:]
            if sch.exists() and cab not in sch.read_text():
                sch.write_text(sch.read_text().rstrip() + "\n\n" + seccion.rstrip() + "\n")
    except (OSError, ValueError):
        pass
    regenerar_negocio(slug); hecho.append("negocio")
    E = _cargar("hseo_encargos")
    est = [e for e in E.listar(slug) if e.get("pipeline") == "estrategia"]
    if est:
        de_salida(slug, est[-1]["id"], {"pagina": "mapa-tematico", "de": "plan-editorial.md", "seccion": "Mapa temático"})
        hecho.append("mapa-tematico")
    regenerar_decisiones(slug); hecho.append("decisiones/correcciones")
    regenerar_cambios(slug); hecho.append("cambios-y-veredictos")
    if regenerar_hechos(slug) and (_wiki(slug) / "concepts" / "hechos.md").exists():
        hecho.append("hechos")
    return hecho


# ── hechos sueltos con procedencia, historia y respeto a las decisiones humanas ────────────────────────────────────
HECHOS = "## Hechos"
_HUMANA = re.compile(r"^decisi[oó]n de \S.+", re.I)                   # «decisión de Andrés por correo»
_DEBIL = re.compile(r"inferencia|deducci[oó]n|b[uú]squeda sin resultados|no (se )?encontr|sin resultados", re.I)
_PROCEDENCIA = re.compile(r"_\(fuente: .+? · \d{4}-\d{2}-\d{2}\)_")
FIJAS_DE_PERSONA = {"decisiones", "correcciones"}


def _nombre(pagina: str) -> str:
    n = re.sub(r"[^a-z0-9-]+", "-", pagina.lower().removesuffix(".md").split("/")[-1]).strip("-")
    if not n:
        raise B.Rechazo("nombre de página vacío")
    return n


def _es_de_decision(nombre: str, texto: str) -> bool:
    """Página que guarda decisiones de una persona: las fijas de puertas, las «decision-*» o con la etiqueta decision."""
    if nombre in FIJAS_DE_PERSONA or nombre.startswith("decision"):
        return True
    m = re.search(r"^tags: \[(.*?)\]", texto, re.M)
    return bool(m and "decision" in [x.strip() for x in m.group(1).split(",")])


def apuntar(slug: str, pagina: str, hecho: str, fuente: str, sustituye: str = "", conflicto: str = "") -> str:
    """Añade un hecho con su procedencia y fecha a concepts/<página>.md. Devuelve qué hizo; lanza Rechazo si no debe."""
    w = _wiki(slug)
    if not w.is_dir():
        raise B.Rechazo(f"{slug} no tiene memoria (wiki/)")
    nombre, hecho, fuente = _nombre(pagina), " ".join(str(hecho).split()), " ".join(str(fuente).split())
    if nombre in PAGINAS:
        raise B.Rechazo(f"«{nombre}» la escribe hermes-seo sola (se regenera): apunta en una página propia y enlázala")
    if not hecho:
        raise B.Rechazo("falta el hecho")
    if not fuente:
        raise B.Rechazo("todo hecho necesita su procedencia (--fuente: URL, encargo, informe o «decisión de <persona> por <canal>»)")
    f = w / "concepts" / f"{nombre}.md"
    texto = f.read_text(errors="replace") if f.exists() else ""
    humana = bool(_HUMANA.match(fuente))
    linea = f"- {hecho} _(fuente: {fuente} · {_hoy()})_"
    if _es_de_decision(nombre, texto) and not humana and not conflicto:
        raise B.Rechazo(f"«{nombre}» guarda decisiones de una persona: solo la cambia otra decisión de una persona "
                        "(--fuente «decisión de <persona> por <canal>») o una marca --conflicto con las dos fuentes")
    if sustituye:
        viejas = [l for l in texto.splitlines() if l.startswith("- ") and sustituye in l and not l.startswith("- ~~")]
        if not viejas:
            raise B.Rechazo(f"no encuentro en «{nombre}» el hecho a sustituir: «{sustituye[:80]}»")
        vieja = viejas[0]
        if re.search(r"fuente: decisi[oó]n de ", vieja, re.I) and not humana and not conflicto:
            raise B.Rechazo("eso lo decidió una persona: no lo anula una inferencia ni una búsqueda; usa --conflicto con las dos fuentes")
        if _DEBIL.search(fuente) and not conflicto:
            raise B.Rechazo("una inferencia o una búsqueda sin resultados no sustituye un hecho con fuente: usa --conflicto")
    if conflicto:
        # un conflicto no borra nada: queda escrito al lado, con las dos fuentes, para que lo resuelva una persona
        linea = f"- CONFLICTO: {hecho} _(fuente: {fuente} · {_hoy()})_ — {' '.join(conflicto.split())}"
    if not texto:
        titulo = hecho[:60] if nombre.startswith("hecho") else nombre.replace("-", " ").capitalize()
        texto = (f"---\ntitle: {titulo}\ncreated: {_hoy()}\nupdated: {_hoy()}\ntype: concept\ntags: []\n"
                 f"sources: [{fuente}]\nconfidence: medium\n---\n\n# {titulo}\n\nEnlaces: [[index]] · [[negocio]]\n\n{HECHOS}\n")
    if HECHOS not in texto:
        texto = texto.rstrip() + f"\n\n{HECHOS}\n"
    if sustituye and not conflicto:
        texto = texto.replace(vieja, f"- ~~{vieja[2:]}~~ _(era así hasta {_hoy()}; lo sustituye el de abajo)_", 1)
    texto = re.sub(r"^updated: \S+", f"updated: {_hoy()}", texto, count=1, flags=re.M)
    cab, cuerpo = texto.split(HECHOS, 1)
    previas = cuerpo.strip("\n")
    texto = cab + HECHOS + "\n" + (previas + "\n" if previas else "") + linea + "\n"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texto)
    if linea not in f.read_text(errors="replace"):   # se vuelve a leer
        raise B.Rechazo(f"no se pudo comprobar lo escrito en «{nombre}»")
    idx = w / "index.md"
    s = idx.read_text(errors="replace") if idx.exists() else "# Wiki\n\n## Concepts\n"
    if f"[[{nombre}]]" not in s:
        l = f"- [[{nombre}]] — {nombre.replace('-', ' ')}"
        s = s.replace("## Concepts\n", f"## Concepts\n{l}\n", 1) if "## Concepts\n" in s else s.rstrip() + f"\n\n## Concepts\n{l}\n"
        idx.write_text(s)
    que = "conflicto" if conflicto else ("sustituido" if sustituye else "hecho")
    with open(w / "log.md", "a") as lg:
        lg.write(f"- {_hoy()} · {que} ({fuente[:60]}) → [[{nombre}]]\n")
    _git(w, f"hermes-seo: {que} en {nombre}")
    return f"{que} en {nombre}"


def revisar(slug: str) -> list:
    """Avisos (nunca errores): hechos sin procedencia, páginas fuera del índice y enlaces del índice que no existen."""
    w = _wiki(slug)
    if not w.is_dir():
        return []
    avisos = []
    idx = (w / "index.md").read_text(errors="replace") if (w / "index.md").exists() else ""
    enlazadas = set(re.findall(r"\[\[([^\]|#]+)", idx))
    paginas = {f.stem: f for f in (w / "concepts").glob("*.md")} if (w / "concepts").is_dir() else {}
    for n, f in sorted(paginas.items()):
        if n not in enlazadas:
            avisos.append(f"{n}: no está en index.md (página huérfana)")
        if n in PAGINAS:
            continue
        s = f.read_text(errors="replace")
        if not re.search(r"^sources: \[\s*\S", s, re.M):
            avisos.append(f"{n}: sin «sources» en la cabecera")
        if HECHOS in s:
            sin = [l for l in s.split(HECHOS, 1)[1].splitlines()
                   if l.startswith("- ") and not l.startswith("- ~~") and not _PROCEDENCIA.search(l)]
            if sin:
                avisos.append(f"{n}: {len(sin)} hecho(s) sin procedencia y fecha (p. ej. «{sin[0][2:70]}»)")
    for n in sorted(enlazadas - set(paginas) - {"index", "log"}):
        if not any((w / d / f"{n}.md").exists() for d in ("", "entities", "comparisons", "queries", "summaries", "_archive")):
            avisos.append(f"index.md enlaza [[{n}]], que no existe")
    return avisos


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["sembrar"] and len(a) == 2:
        print("Sembrado: " + ", ".join(sembrar(a[1])))
    elif a[:1] == ["para"] and len(a) == 3:
        print(para_etapa(a[1], a[2]))
    elif a[:1] == ["revisar"] and len(a) == 2:
        av = revisar(a[1])
        print("\n".join(f"⚠️ {x}" for x in av) or f"✅ memoria de {a[1]}: sin avisos")
    elif a[:1] == ["apuntar"] and len(a) >= 4:
        import argparse
        ap = argparse.ArgumentParser(prog="hseo_wiki.py apuntar")
        ap.add_argument("web"); ap.add_argument("pagina"); ap.add_argument("hecho")
        ap.add_argument("--fuente", required=True); ap.add_argument("--sustituye", default=""); ap.add_argument("--conflicto", default="")
        x = ap.parse_args(a[1:])
        try:
            print(apuntar(x.web, x.pagina, x.hecho, x.fuente, x.sustituye, x.conflicto))
        except B.Rechazo as e:
            print(f"⛔ {e}", file=sys.stderr)
            sys.exit(2)
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
