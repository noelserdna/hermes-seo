"""Vídeos prácticos de una pieza (capacidades.video): lo que se hace sin modelo.

El guion (guion.txt, formato de tomas) lo escribe y lo verifica la pipeline «video»; cuando la persona lo aprueba, la
pipeline «video-producir» prepara el paquete para quien graba. De ese paquete, aquí sale lo mecánico: el texto que dice
la voz en cada toma (voz/toma-NN.txt), sin acciones ni notas, y el índice con sus medidas (voz/indice.json).

  === TOMA 3 · Tools por tarea (1/3) · demo ===     cabecera: número · etiqueta · plano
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
    nota = None   # una nota «(( … ))» puede ocupar varias líneas: nada de lo que hay dentro es voz

    def cierra():
        if t is not None and parrafo:
            t["parrafos"].append(list(parrafo))
        parrafo.clear()

    for linea in texto.splitlines():
        s = linea.strip()
        if nota is not None:
            nota.append(s.rstrip(") ").strip())
            if s.endswith("))"):
                if t is not None:
                    t["notas"].append(" ".join(x for x in nota if x))
                nota = None
            continue
        if s.startswith("((") and not s.endswith("))"):
            nota = [s.lstrip("( ").strip()]
            continue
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
    if nota is not None:
        raise Rechazo("Hay una nota «((» que no se cierra con «))»")
    if not out:
        raise Rechazo("No encuentro ninguna toma en el guion («=== TOMA 1 · etiqueta · plano ===»)")
    for i, t in enumerate(out, 1):
        if t["n"] != i:
            raise Rechazo(f"Las tomas no van seguidas: tras la {i - 1} viene la {t['n']}")
        t["frases"] = [f for p in t["parrafos"] for f in p]
        if not t["frases"]:
            raise Rechazo(f"La toma {i} no tiene texto para la voz")
    return out


PLANOS = ("cámara", "camara", "pantalla", "demo")   # los que entiende quien monta


def normalizar(texto: str) -> str:
    """El guion tal como lo lee el programa que monta, sin tocar una sola frase: el plano de cada cabecera es uno de
    los suyos (lo que no lo sea pasa a «demo», pantalla con acciones) y cada nota ocupa una línea «(( … ))»."""
    out, dentro = [], False
    for linea in texto.splitlines():
        s = linea.strip()
        m = CABECERA.match(s)
        if dentro:
            cierra = s.endswith("))")
            cuerpo = s[:-2].strip() if cierra else s
            if cuerpo:
                out.append(f"(( {cuerpo} ))")
            dentro = not cierra
        elif s.startswith("((") and not s.endswith("))"):
            dentro = True
            cuerpo = s[2:].strip()
            if cuerpo:
                out.append(f"(( {cuerpo} ))")
        elif m and m.group(3).strip().lower() not in PLANOS:
            out.append(f"=== TOMA {m.group(1)} · {m.group(2)} · demo ===")
        else:
            out.append(linea.rstrip())
    return "\n".join(out) + "\n"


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
    crudo = f.read_text(errors="replace")
    ts = tomas(crudo)
    limpio = normalizar(crudo)
    if limpio.strip() != crudo.strip():   # mismo guion, en la forma que lee quien monta; el aprobado se guarda
        if [t["frases"] for t in tomas(limpio)] != [t["frases"] for t in ts]:
            raise Rechazo("Al normalizar el guion cambian las frases: revísalo a mano")
        (d / "guion-aprobado.txt").write_text(crudo)
        f.write_text(limpio)
        ts = tomas(limpio)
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


# ── la voz (capacidades.video.voz) ──────────────────────────────────────────────────────────────────────────────────
# {"perfil": "seo-voz", "servidor": "artlist", "url": "https://…/mcp", "generar": "generate_voiceover",
#  "estado": "get_generation_status", "args": {…lo fijo de cada llamada: la voz, sus ajustes, la carpeta…}}
# El servicio de voz es un servidor MCP conectado a un perfil de Hermes (`hermes -p <perfil> mcp add <servidor> …`):
# de ahí sale el permiso, que renueva Hermes. Una llamada por toma; lo ya generado con el mismo texto no se repite
# (voz/audios.json), así que reintentar no gasta dos veces.
def conf_voz(cfg: dict) -> dict:
    v = conf(cfg).get("voz")
    return v if isinstance(v, dict) else {}


def _token_voz(v: dict) -> str:
    import os
    import shutil
    import subprocess
    import time
    base = Path.home() / ".hermes"
    f = (base if v["perfil"] == "default" else base / "profiles" / v["perfil"]) / "mcp-tokens" / f"{v['servidor']}.json"
    reconectar = f"hay que reconectar la voz: hermes -p {v['perfil']} mcp login {v['servidor']}"
    if not f.exists():
        raise Rechazo(f"No hay permiso del servicio de voz ({reconectar})")
    d = json.loads(f.read_text())
    if d.get("expires_at", 0) < time.time() + 300:
        try:
            subprocess.run([os.environ.get("HERMES_BIN") or shutil.which("hermes") or str(Path.home() / ".local" / "bin" / "hermes"), "-p", v["perfil"], "mcp", "test", v["servidor"]],
                           capture_output=True, timeout=180)
        except (OSError, subprocess.SubprocessError):
            pass
        d = json.loads(f.read_text())
        if d.get("expires_at", 0) < time.time() + 60:
            raise Rechazo(f"El permiso del servicio de voz ha caducado ({reconectar})")
    return d["access_token"]


class _Voz:
    """Cliente mínimo del servidor MCP de voz (HTTP con respuesta JSON o SSE)."""

    def __init__(self, v: dict):
        self.v, self.sid, self.n, self.token = v, None, 0, _token_voz(v)
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "hermes-seo-voz", "version": "0.1"}})
        self.rpc("notifications/initialized", aviso=True)

    def rpc(self, metodo: str, params: dict | None = None, aviso: bool = False) -> dict:
        import urllib.request
        cuerpo = {"jsonrpc": "2.0", "method": metodo, "params": params or {}}
        if not aviso:
            self.n += 1
            cuerpo["id"] = self.n
        cab = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream", "User-Agent": "hermes-seo-voz/0.1",
               "MCP-Protocol-Version": "2025-06-18"}
        if self.sid:
            cab["Mcp-Session-Id"] = self.sid
        with urllib.request.urlopen(urllib.request.Request(self.v["url"], json.dumps(cuerpo).encode(), cab), timeout=120) as r:
            texto = r.read().decode("utf-8", "replace")
            self.sid = r.headers.get("Mcp-Session-Id") or self.sid
        if aviso or not texto.strip():
            return {}
        if "data:" in texto and not texto.lstrip().startswith("{"):
            texto = [x[5:] for x in texto.splitlines() if x.startswith("data:")][-1]
        d = json.loads(texto)
        if d.get("error"):
            raise Rechazo(f"El servicio de voz respondió con un error: {str(d['error'])[:200]}")
        return d.get("result") or {}

    def llamar(self, herramienta: str, args: dict) -> dict:
        r = self.rpc("tools/call", {"name": herramienta, "arguments": args})
        texto = "".join(c.get("text", "") for c in r.get("content") or [] if c.get("type") == "text")
        if r.get("isError"):
            raise Rechazo(f"El servicio de voz no pudo con «{herramienta}»: {texto[:300]}")
        if isinstance(r.get("structuredContent"), dict):
            return r["structuredContent"]
        try:
            return json.loads(texto)
        except ValueError:
            return {"texto": texto}


def _busca(d, clave: str):
    """El primer valor de esa clave en cualquier nivel de la respuesta (los servicios anidan a su manera)."""
    if isinstance(d, dict):
        if d.get(clave):
            return d[clave]
        d = list(d.values())
    if isinstance(d, list):
        for x in d:
            r = _busca(x, clave)
            if r:
                return r
    return None


def _generar(cli, v: dict, texto: str, tope_s: int = 600) -> bytes:
    import time
    import urllib.request
    r = cli.llamar(v.get("generar") or "generate_voiceover", {**(v.get("args") or {}), "text": texto})
    gid = _busca(r, "generationId")
    if not gid:
        raise Rechazo(f"El servicio de voz no devolvió un identificador: {json.dumps(r, ensure_ascii=False)[:300]}")
    fin = time.time() + tope_s
    while True:
        url = _busca(r, "assetUrl") or _busca(r, "url")
        estado = str(_busca(r, "status") or "").lower()
        if url and estado not in ("queued", "pending", "processing", "running"):
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hermes-seo-voz/0.1"}), timeout=120) as f:
                return f.read()
        if estado in ("failed", "error", "canceled", "cancelled", "moderated"):
            raise Rechazo(f"El servicio de voz falló al generar ({estado}): {json.dumps(r, ensure_ascii=False)[:300]}")
        if time.time() > fin:
            raise Rechazo("El servicio de voz no terminó a tiempo")
        time.sleep(float(__import__("os").environ.get("HSEO_VOZ_ESPERA", "6")))
        r = cli.llamar(v.get("estado") or "get_generation_status", {"generationId": gid})


def audios(slug: str, eid: str, solo: list | None = None) -> dict:
    """Genera voz/toma-NN.mp3 de cada toma (o de las de `solo`) con la voz de la web. Lo ya hecho no se repite."""
    import hashlib
    import os
    cfg = C.leer(slug)
    v = conf_voz(cfg)
    if not v:
        raise Rechazo(f"{cfg['nombre']} no tiene la voz configurada (capacidades.video.voz)")
    d = E.carpeta(slug, eid)
    ind = B.leer(d / "voz" / "indice.json")
    if not ind:
        raise Rechazo("Antes hay que cortar el guion por tomas (hseo video textos)")
    reg_f = d / "voz" / "audios.json"
    reg = B.leer(reg_f) or {}
    cli, hechas, ya = None, [], []
    for t in ind["detalle"]:
        if solo and t["n"] not in solo:
            continue
        texto = (d / t["texto"]).read_text().strip()
        huella = hashlib.sha256((texto + json.dumps(v.get("args") or {}, sort_keys=True)).encode()).hexdigest()[:16]
        mp3 = d / t["audio"]
        if mp3.is_file() and mp3.stat().st_size > 0 and reg.get(str(t["n"])) == huella:
            ya.append(t["n"])
            continue
        if os.environ.get("HSEO_VOZ_FALSA"):   # pruebas: sin servicio
            datos = b"ID3" + texto.encode()[:64]
        else:
            cli = cli or _Voz(v)
            datos = _generar(cli, v, texto)
        if len(datos) < 3:
            raise Rechazo(f"El audio de la toma {t['n']} llegó vacío")
        mp3.write_bytes(datos)
        reg[str(t["n"])] = huella
        reg_f.write_text(json.dumps(reg, indent=1) + "\n")   # tras cada toma: si se corta, no se paga dos veces
        hechas.append(t["n"])
    return {"generadas": hechas, "ya_estaban": ya, "caracteres": sum(x["caracteres"] for x in ind["detalle"] if x["n"] in hechas)}
