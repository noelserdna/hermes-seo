"""Calendario de actualizaciones de Google Search (core, spam…), sin modelo, para no atribuir a nuestros cambios lo
que movió Google. Fuente oficial: el panel de estado de Google Search, que publica sus incidentes en JSON
(https://status.search.google.com/incidents.json; servicio «Ranking»).

Son globales (no de una web): viven en HERMES_SEO_HOME/google/actualizaciones.json. La recogida diaria de cada web
llama a actualizar(), que solo descarga si la copia tiene más de 20 h; si la red falla, se queda la copia anterior.

  hseo_google.py actualizar [--forzar]          descarga y guarda el calendario
  hseo_google.py ver                            el calendario guardado
  hseo_google.py solapes AAAA-MM-DD AAAA-MM-DD  actualizaciones que se solapan con ese periodo

Estados: «terminada» (con fin), «en curso» (empezó y no ha terminado) y «anunciada» (Google la preanuncia: su
«begin» es la fecha del anuncio, no del despliegue, y no cuenta como solape hasta que empiece de verdad).
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
URL = "https://status.search.google.com/incidents.json"
FRESCO_S = 20 * 3600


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
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
