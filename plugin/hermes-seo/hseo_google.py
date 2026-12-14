"""Calendario de actualizaciones de Google Search (core, spam…), sin modelo, para no atribuir a nuestros cambios lo
que movió Google. Fuente oficial: el panel de estado de Google Search, que publica sus incidentes en JSON
(https://status.search.google.com/incidents.json; servicio «Ranking»).

Son globales (no de una web): viven en HERMES_SEO_HOME/google/actualizaciones.json. La recogida diaria de cada web
llama a actualizar(), que solo descarga si la copia tiene más de 20 h; si la red falla, se queda la copia anterior.

  hseo_google.py actualizar [--forzar]          descarga y guarda el calendario
  hseo_google.py ver                            el calendario guardado
  hseo_google.py solapes AAAA-MM-DD AAAA-MM-DD  actualizaciones que se solapan con ese periodo
  hseo_google.py freno                          ¿hay que frenar los cambios de búsqueda hoy? (y por qué)
  hseo_google.py docs [--dias N] [--forzar]     cambios recientes de la documentación de Google Search

El registro de cambios de la documentación (https://developers.google.com/search/updates) es la fuente de «qué ha
cambiado Google este mes» para el repaso de novedades: con fecha, qué, por qué y enlace, para que el modelo no cite de
memoria cambios que no están ahí. Se lee la página y no su RSS, que va con días de retraso.

Estados: «terminada» (con fin), «en curso» (empezó y no ha terminado) y «anunciada» (Google la preanuncia: su
«begin» es la fecha del anuncio, no del despliegue, y no cuenta como solape hasta que empiece de verdad).

Freno: mientras hay una «en curso», los DIAS_FRENO días siguientes a que termine, o con una «anunciada», no se lanzan
tandas ni se proponen cambios de búsqueda: lo que se mueva puede ser de Google y no se podría medir. freno() solo
informa; quien frena es hseo_tandas.lanzar() (con salida --forzar "<motivo>") y hseo_parte.propuestas().
"""
from __future__ import annotations

import importlib.util
import json
import html
import os
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
URL = "https://status.search.google.com/incidents.json"
FRESCO_S = 20 * 3600
DIAS_FRENO = 7   # días que se espera tras terminar una actualización: los resultados tardan en asentarse
URL_DOCS = "https://developers.google.com/search/updates"
MESES = {m: i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                         "September", "October", "November", "December"])}


def _cargar(nombre: str):
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, AQUI / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


B = _cargar("hseo_base")


def fichero() -> Path:
    return B.home() / "google" / "actualizaciones.json"


def _dia(s) -> str | None:
    return str(s)[:10] if s else None


def _de_incidente(i: dict) -> dict | None:
    if i.get("service_name") != "Ranking" and not any(p.get("title") == "Ranking" for p in i.get("affected_products") or []):
        return None
    texto = str((i.get("most_recent_update") or {}).get("text") or "")
    if i.get("end"):
        estado = "terminada"
    elif texto.lower().startswith(("preannounced", "pre-announced")) or "is scheduled to be released" in texto.lower():
        estado = "anunciada"
    else:
        estado = "en curso"
    return {"id": i.get("id"), "nombre": i.get("external_desc") or "actualización de Google", "inicio": _dia(i.get("begin")),
            "fin": _dia(i.get("end")), "estado": estado,
            "url": "https://status.search.google.com" + i["uri"] if str(i.get("uri") or "").startswith("/") else URL}


def actualizar(forzar: bool = False) -> str:
    """Descarga el calendario si la copia es vieja. Devuelve "" si todo bien (o no hacía falta) o el motivo del fallo.
    Nunca lanza: un fallo de red deja la copia anterior."""
    f = fichero()
    if not forzar and f.exists() and time.time() - f.stat().st_mtime < FRESCO_S:
        return ""
    url = os.environ.get("HSEO_URL_GOOGLE_ESTADO") or URL
    if os.environ.get("HSEO_SIN_RED") and not url.startswith("/"):
        return ""
    try:
        if url.startswith("/"):
            datos = json.loads(Path(url).read_text())
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "hermes-seo/0.1 (+https://github.com/noelserdna/hermes-seo)"})
            datos = json.load(urllib.request.urlopen(req, timeout=30))
        lista = [x for x in (_de_incidente(i) for i in datos if isinstance(i, dict)) if x and x["inicio"]]
    except Exception as e:   # noqa: BLE001
        return f"calendario de actualizaciones de Google: {str(e)[:150]}"
    lista.sort(key=lambda x: x["inicio"], reverse=True)
    B.escribir(f, {"ts": B.ahora(), "fuente": url if not url.startswith("/") else URL, "actualizaciones": lista})
    return ""


def fichero_docs() -> Path:
    return B.home() / "google" / "documentacion.json"


def _texto(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _de_pagina(h: str) -> list:
    """Las entradas del registro: <h2>Mes Año</h2> → <dt>Mes día</dt><dd> → <h3>título</h3> + «What» y «Why»."""
    out = []
    for m in re.finditer(r"<h2[^>]*>\s*([A-Z][a-z]+)\s+(\d{4})\s*</h2>(.*?)(?=<h2[\s>]|\Z)", h, re.S):
        mes = MESES.get(m.group(1))
        if not mes:
            continue
        for d in re.finditer(r"<dt[^>]*>\s*[A-Z][a-z]+\s+(\d{1,2})\s*</dt>\s*<dd[^>]*>(.*?)</dd>", m.group(3), re.S):
            fecha = f"{int(m.group(2)):04d}-{mes:02d}-{int(d.group(1)):02d}"
            for e in re.finditer(r"<h3([^>]*)>(.*?)</h3>(.*?)(?=<h3[\s>]|\Z)", d.group(2), re.S):
                cuerpo = _texto(e.group(3))
                que = re.search(r"What\s*:\s*(.*?)(?=\s*Why\s*:|$)", cuerpo, re.S)
                por = re.search(r"Why\s*:\s*(.*)$", cuerpo, re.S)
                ancla = re.search(r'\bid="([^"]+)"', e.group(1))
                enlaces = []
                for u in re.findall(r'href="([^"#]+)', e.group(3)):
                    u = "https://developers.google.com" + u if u.startswith("/") else u
                    if u not in enlaces:
                        enlaces.append(u)
                out.append({"fecha": fecha, "titulo": _texto(e.group(2)), "que": (que.group(1) if que else cuerpo)[:700],
                            "por_que": (por.group(1) if por else "")[:400], "enlaces": enlaces[:4],
                            "url": URL_DOCS + (f"#{ancla.group(1)}" if ancla else "")})
    return sorted(out, key=lambda x: x["fecha"], reverse=True)


def docs_actualizar(forzar: bool = False) -> str:
    """Como actualizar(): "" si todo bien o no hacía falta; el motivo si falla (y se queda la copia anterior)."""
    f = fichero_docs()
    if not forzar and f.exists() and time.time() - f.stat().st_mtime < FRESCO_S:
        return ""
    url = os.environ.get("HSEO_URL_GOOGLE_DOCS") or URL_DOCS
    if os.environ.get("HSEO_SIN_RED") and not url.startswith("/"):
        return ""
    try:
        if url.startswith("/"):
            pagina = Path(url).read_text()
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "hermes-seo/0.1 (+https://github.com/noelserdna/hermes-seo)"})
            pagina = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        lista = _de_pagina(pagina)
        if not lista:
            return "registro de cambios de la documentación de Google: la página no trae entradas (¿cambió su formato?)"
    except Exception as e:   # noqa: BLE001
        return f"registro de cambios de la documentación de Google: {str(e)[:150]}"
    B.escribir(f, {"ts": B.ahora(), "fuente": URL_DOCS, "cambios": lista[:200]})
    return ""


def docs_recientes(dias: int = 45, hoy: date | None = None) -> list:
    desde = ((hoy or datetime.now(timezone.utc).date()) - timedelta(days=dias)).isoformat()
    return [c for c in (B.leer(fichero_docs()) or {}).get("cambios") or [] if c.get("fecha", "") >= desde]


def calendario() -> list:
    return (B.leer(fichero()) or {}).get("actualizaciones") or []


def solapes(desde, hasta, hoy: date | None = None) -> list:
    """Las actualizaciones (no las solo anunciadas) que se solapan con [desde, hasta]. Una en curso dura hasta hoy."""
    d = str(desde)[:10]
    h = str(hasta)[:10]
    hoy_s = (hoy or datetime.now(timezone.utc).date()).isoformat()
    return [a for a in calendario() if a.get("estado") != "anunciada" and a["inicio"] <= h and (a.get("fin") or hoy_s) >= d]


def _rango(a: dict) -> str:
    return f"del {a['inicio']} al {a['fin']}" if a.get("fin") else f"desde el {a['inicio']}, aún en curso"


def aviso(desde, hasta, hoy: date | None = None) -> str:
    s = solapes(desde, hasta, hoy)
    if not s:
        return ""
    return ("Coincide con " + "; ".join(f"la actualización «{a['nombre']}» ({_rango(a)})" for a in s)
            + ": no atribuir el cambio a nuestras acciones.")


def anunciadas() -> list:
    return [a for a in calendario() if a.get("estado") == "anunciada"]


def freno(hoy: date | None = None) -> dict:
    """¿Se frenan hoy los cambios de búsqueda? {"frena", "motivo", "clase", "actualizacion"}. Frena con una
    actualización «en curso», con una terminada hace menos de DIAS_FRENO días o con una «anunciada» (decisión del
    dueño, 14-12: lanzar con el despliegue a punto de empezar es medir a ciegas). Sin calendario descargado no frena.
    No frena artículos nuevos ni arreglos técnicos: solo lo consultan las tandas y las propuestas de búsqueda."""
    hoy = hoy or datetime.now(timezone.utc).date()
    cal = calendario()
    for a in cal:
        if a.get("estado") == "en curso" and str(a.get("inicio") or "") <= hoy.isoformat():
            return {"frena": True, "clase": "en-curso", "actualizacion": a,
                    "motivo": f"Google está desplegando «{a['nombre']}» (desde el {a['inicio']}, aún en curso)"}
    for a in cal:
        if a.get("estado") == "terminada" and a.get("fin"):
            n = (hoy - date.fromisoformat(a["fin"])).days
            if 0 <= n < DIAS_FRENO:
                return {"frena": True, "clase": "reciente", "actualizacion": a,
                        "motivo": f"la actualización de Google «{a['nombre']}» terminó el {a['fin']}, hace {n} día{'s' if n != 1 else ''} "
                                  f"(se esperan {DIAS_FRENO} a que los resultados se asienten)"}
    for a in cal:
        if a.get("estado") == "anunciada":
            return {"frena": True, "clase": "anunciada", "actualizacion": a,
                    "motivo": f"Google ha anunciado «{a['nombre']}» (aviso del {a['inicio']}) y puede empezar en cualquier momento"}
    return {"frena": False, "clase": "", "actualizacion": None, "motivo": ""}


def wiki_texto(n: int = 12) -> str:
    """Cuerpo de la página de la memoria de cada web (la misma en todas: es global)."""
    cal = calendario()
    if not cal:
        return "Aún no hay calendario descargado."
    l = ["Fuente: panel de estado de Google Search (incidentes del servicio «Ranking»). Mientras una actualización está",
         "en curso, las subidas y bajadas no se atribuyen a nuestros cambios.", ""]
    for a in cal[:n]:
        l.append(f"- **{a['nombre']}** — {a['estado']}: " + (f"anunciada el {a['inicio']}" if a["estado"] == "anunciada" else _rango(a)))
    return "\n".join(l)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["docs"]:
        m = docs_actualizar("--forzar" in a)
        dias = int(a[a.index("--dias") + 1]) if "--dias" in a else 45
        print(json.dumps({"fallo": m, "cambios": docs_recientes(dias)}, ensure_ascii=False, indent=1))
        return 1 if m else 0
    if a[:1] == ["actualizar"]:
        m = actualizar("--forzar" in a)
        print(m or f"{len(calendario())} actualizaciones en {fichero()}")
        return 1 if m else 0
    if a[:1] == ["ver"]:
        print(json.dumps(calendario(), ensure_ascii=False, indent=1))
        return 0
    if a[:1] == ["solapes"] and len(a) == 3:
        print(json.dumps({"solapes": solapes(a[1], a[2]), "aviso": aviso(a[1], a[2])}, ensure_ascii=False, indent=1))
        return 0
    if a[:1] == ["freno"]:
        print(json.dumps(freno(), ensure_ascii=False, indent=1))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
