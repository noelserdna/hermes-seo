"""Vídeos prácticos de una pieza (capacidades.video): lo que se hace sin modelo.

El guion (guion.txt, formato de tomas) lo escribe y lo verifica la pipeline «video»; cuando la persona lo aprueba, la
pipeline «video-producir» prepara el paquete para quien graba. De ese paquete, aquí sale lo mecánico: el texto que dice
la voz en cada toma (voz/toma-NN.txt), sin acciones ni notas, y el índice con sus medidas (voz/indice.json).

  === TOMA 3 · Tools por tarea (1/3) · completa ===     cabecera: número · etiqueta · plano
  >> Abre src/tools.ts                                   acción en pantalla (no se lee)
  >> teclear: npm run definiciones                       lo que se escribe (no se lee)
  (( reiniciar el servidor antes ))                      nota para quien graba (no se lee)
  Una frase por línea. LAS MAYÚSCULAS son énfasis.       la voz
  (línea en blanco = pausa)
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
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
Rechazo = B.Rechazo

CABECERA = re.compile(r"^===\s*TOMA\s+(\d+)\s*·\s*(.+?)\s*·\s*(.+?)\s*===\s*$")
MAYUS = re.compile(r"\b[A-ZÁÉÍÓÚÜÑ]{2,}\b")
PALABRAS_MIN = 150          # ritmo de una voz en off que explica
SIGLAS = ("API", "APIS", "URL", "HTTP", "HTTPS", "SDK", "MCP", "JSON", "SQL", "HTML", "CSS", "CLI", "SEO", "IA", "PDF", "ID")
MAX_CARACTERES = 1800       # por toma: por encima, la voz sintética pierde entonación y la toma se hace eterna


def conf(cfg: dict) -> dict:
    v = (cfg.get("capacidades") or {}).get("video")
    return v if isinstance(v, dict) else {}


def tomas(texto: str) -> list:
    """El guion, toma a toma: [{n, etiqueta, plano, frases, parrafos, acciones, notas}]. Rechazo si no es un guion."""
    out, t, parrafo = [], None, []

    def cierra():
        if t is not None and parrafo:
            t["parrafos"].append(list(parrafo))
        parrafo.clear()

    for linea in texto.splitlines():
        s = linea.strip()
        m = CABECERA.match(s)
        if m:
            cierra()
            t = {"n": int(m.group(1)), "etiqueta": m.group(2), "plano": m.group(3), "parrafos": [], "acciones": [], "notas": []}
            out.append(t)
        elif t is None:
            if s and not s.startswith("(("):
                raise Rechazo("El guion tiene texto antes de la primera cabecera «=== TOMA 1 · etiqueta · plano ===»")
        elif not s:
            cierra()
        elif s.startswith(">>"):
            ultima = parrafo[-1] if parrafo else (t["parrafos"][-1][-1] if t["parrafos"] else None)
            t["acciones"].append({"tras_frase": ultima, "accion": s[2:].strip()})
        elif s.startswith("(("):
            t["notas"].append(s.strip("() ").strip())
        else:
            parrafo.append(s)
    cierra()
    if not out:
        raise Rechazo("No encuentro ninguna toma en el guion («=== TOMA 1 · etiqueta · plano ===»)")
    for i, t in enumerate(out, 1):
        if t["n"] != i:
            raise Rechazo(f"Las tomas no van seguidas: tras la {i - 1} viene la {t['n']}")
        t["frases"] = [f for p in t["parrafos"] for f in p]
        if not t["frases"]:
            raise Rechazo(f"La toma {i} no tiene texto para la voz")
    return out


def texto_voz(toma: dict, siglas: list) -> str:
    """Lo que se manda a la voz: un párrafo por pausa; el énfasis en mayúsculas pasa a minúsculas salvo las siglas."""
    fijas = {s.upper() for s in siglas}
    baja = lambda m: m.group(0) if m.group(0) in fijas else m.group(0).lower()   # noqa: E731
    return "\n\n".join(MAYUS.sub(baja, " ".join(p)) for p in toma["parrafos"]) + "\n"


def textos(slug: str, eid: str) -> dict:
    """Escribe voz/toma-NN.txt y voz/indice.json en la carpeta del encargo a partir de guion.txt."""
    cfg = C.leer(slug)
    d = E.carpeta(slug, eid)
    f = d / "guion.txt"
    if not f.is_file():
        raise Rechazo(f"El encargo {eid} no tiene guion.txt")
    ts = tomas(f.read_text(errors="replace"))
    siglas = [*SIGLAS, *(conf(cfg).get("siglas") or [])]   # las de la web se suman a las habituales
    voz = d / "voz"
    voz.mkdir(exist_ok=True)
    for viejo in voz.glob("toma-*.txt"):
        viejo.unlink()
    indice, avisos = [], []
    for t in ts:
        txt = texto_voz(t, siglas)
        nombre = f"toma-{t['n']:02d}.txt"
        (voz / nombre).write_text(txt)
        palabras = len(txt.split())
        indice.append({"n": t["n"], "etiqueta": t["etiqueta"], "plano": t["plano"], "texto": f"voz/{nombre}",
                       "audio": f"voz/toma-{t['n']:02d}.mp3", "palabras": palabras, "caracteres": len(txt.strip()),
                       "segundos_estimados": round(palabras * 60 / PALABRAS_MIN), "frases": t["frases"],
                       "acciones": t["acciones"], "notas": t["notas"]})
        if len(txt.strip()) > MAX_CARACTERES:
            avisos.append(f"la toma {t['n']} tiene {len(txt.strip())} caracteres (más de {MAX_CARACTERES}): pártela")
    res = {"tomas": len(indice), "palabras": sum(x["palabras"] for x in indice),
           "caracteres": sum(x["caracteres"] for x in indice),
           "minutos_estimados": round(sum(x["segundos_estimados"] for x in indice) / 60, 1), "avisos": avisos}
    (voz / "indice.json").write_text(json.dumps({**res, "detalle": indice}, ensure_ascii=False, indent=1) + "\n")
    return res


def resumen(r: dict) -> str:
    return (f"🎙 {r['tomas']} tomas · {r['palabras']} palabras · {r['caracteres']} caracteres · unos {r['minutos_estimados']} min"
            + "".join(f"\n⚠️ {a}" for a in r["avisos"]))
