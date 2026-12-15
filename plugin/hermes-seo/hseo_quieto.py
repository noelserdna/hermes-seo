"""¿Se puede instalar el plugin o reiniciar el gateway ahora? Sin modelo: solo mira lo que hay vivo.

Instalar reescribe el plugin y la configuración de los perfiles, y reiniciar el gateway mata a los trabajadores del
tablero: la etapa que esté en marcha se queda sin resultado (02-12, 03-12 y 12-12-2026). Antes de tocar nada:

  hseo quieto [--esperar <minutos>] [--json]

Sale con 0 si todo está parado y con 1 si hay algo en marcha (y lo lista, con lo que le queda si se puede saber).
Con --esperar vuelve a mirar cada 30 s hasta que quede quieto o se agote el tiempo. Mira, en todas las webs:
  · tarjetas «running» del tablero (y las que están a punto de arrancar, salvo con todo en pausa)
  · cerrojos vivos (<encargo>/.estado/lock/pid) y procesos de etapa
  · despliegues en curso (logs/desplegar-<encargo>.log sin su línea final)
  · rondas de visibilidad (chatgpt-busca, claude-busca, brave-busca) y crons con modelo corriendo
  · otra instalación a medias

Aquí viven también las piezas que comparte la vigilancia (hseo_vigilancia.py): qué etapa toca en un encargo y cuánto
lleva callada, cuándo arrancó el gateway, cuándo se instaló y si un corte coincide con una de esas dos cosas.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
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

MARGEN = 1.5                  # una etapa se da por colgada pasado su max_runtime × esto sin terminar ni escribir nada
GRACIA = 15 * 60              # tarjeta bloqueada o cerrojo huérfano: lo que se espera antes de darla por cortada
MARGEN_CORTE = 10 * 60        # un corte «coincide» con un reinicio o una instalación si cae a menos de esto
MAX_CORTES = 2                # relanzamientos por corte de infraestructura, por etapa y encargo (no gastan su reintento)
INSTALACION_MAX = 30 * 60     # una instalación sin marca de fin se da por abandonada pasado esto
DESPLIEGUE_MAX = 60 * 60      # un registro de despliegue sin línea final y sin tocar en este tiempo ya no cuenta
CRON_MAX = 3 * 3600           # una ejecución de cron «running» más vieja que esto es un resto, no algo vivo
FIN_DESPLIEGUE = ("DESPLIEGUE_OK", "DESPLIEGUE_FALLO", "DESPLIEGUE_MODO_LIGA")
PAUSA_ESPERA = 30             # segundos entre miradas con --esperar (HSEO_QUIETO_PAUSA lo cambia: las pruebas)


# ── utilidades ───────────────────────────────────────────────────────────────────────────────────────────────────────
def duracion(txt) -> int:
    """«40m» o «2h» → segundos (60 min si no se entiende: el valor por defecto de una etapa)."""
    m = re.fullmatch(r"(\d{1,4})([mh])", str(txt or "").strip())
    return int(m.group(1)) * (3600 if m.group(2) == "h" else 60) if m else 3600


def epoca(v) -> float:
    """Segundos desde 1970 de lo que venga: número (también en ms), «@1700000000» o fecha ISO. 0 si no se entiende."""
    if isinstance(v, (int, float)):
        return float(v) / 1000 if v > 1e12 else float(v)
    s = str(v or "").strip().lstrip("@")
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return epoca(float(s))
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        return 0.0


def minutos(segundos: float) -> str:
    m = max(0, int(segundos // 60))
    return f"{m} min" if m < 120 else f"{m // 60} h {m % 60:02d} min"


def hora(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d-%m %H:%M") + " UTC"


def _jsonl(p: Path) -> list:
    out = []
    try:
        for l in Path(p).read_text().splitlines():
            if l.strip():
                try:
                    out.append(json.loads(l))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def _pid_vivo(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False


def procesos() -> list:
    """[(pid, orden)] de los procesos del sistema. HSEO_PS = fichero con esa lista (las pruebas no miran los reales)."""
    falso = os.environ.get("HSEO_PS")
    try:
        if falso is not None:
            txt = Path(falso).read_text() if falso and Path(falso).exists() else ""
        else:
            txt = subprocess.run(["ps", "-A", "-o", "pid=,args="], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for l in txt.splitlines():
        p = l.strip().split(None, 1)
        if len(p) == 2 and p[0].isdigit():
            out.append((int(p[0]), p[1]))
    return out


def hermes_home() -> Path:
    """El HOME de Hermes del gateway (no el de un perfil: los crons de un encargado corren con el de su perfil)."""
    h = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
    return h.parent.parent if h.parent.name == "profiles" else h


# ── reinicios del gateway e instalaciones ────────────────────────────────────────────────────────────────────────────
def arranques() -> list:
    """Cuándo arrancó el gateway (segundos desde 1970, de menor a mayor). Hermes lo apunta en gateway-starts.log (una
    línea por arranque); si no existe, se pregunta a systemd por el servicio (HSEO_GATEWAY_SERVICIO)."""
    out = []
    try:
        for l in (hermes_home() / "gateway-starts.log").read_text().splitlines():
            t = epoca(l.strip())
            if t:
                out.append(t)
    except OSError:
        pass
    if not out:
        servicio = os.environ.get("HSEO_GATEWAY_SERVICIO", "hermes-gateway")
        for extra in ([], ["--user"]):
            try:
                r = subprocess.run(["systemctl", *extra, "show", servicio, "--property=ActiveEnterTimestamp", "--timestamp=unix"],
                                   capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.SubprocessError):
                break
            t = epoca(r.stdout.strip().partition("=")[2])
            if r.returncode == 0 and t:
                out.append(t)
                break
    return sorted(out)


def instalaciones() -> list:
    """[(inicio, fin)] de cada instalación del plugin (instalaciones.jsonl y, si hay una a medias, instalacion.json)."""
    out = []
    for r in _jsonl(B.home() / "instalaciones.jsonl"):
        a, b = epoca(r.get("empezada")), epoca(r.get("instalada"))
        if a or b:
            out.append((a or b, b or a))
    inst = B.leer(B.home() / "instalacion.json") or {}
    a, b = epoca(inst.get("empezada")), epoca(inst.get("instalada"))
    if a and not b:
        out.append((a, a + INSTALACION_MAX))
    return sorted(set(out))


def instalando(ahora: float | None = None) -> float:
    """Cuándo empezó la instalación que sigue a medias (0 si no hay ninguna, o si se abandonó hace rato)."""
    ahora = ahora or time.time()
    inst = B.leer(B.home() / "instalacion.json") or {}
    a = epoca(inst.get("empezada"))
    return a if a and not epoca(inst.get("instalada")) and 0 <= ahora - a < INSTALACION_MAX else 0.0


def corte_infra(desde: float, hasta: float, ahora: float | None = None) -> dict | None:
    """¿Lo que estuvo vivo entre `desde` y `hasta` (su última señal) murió por un reinicio del gateway o una
    instalación? Sí cuando una de esas cosas pasó con la etapa ya empezada y la última señal cae a menos de
    MARGEN_CORTE de ella. Devuelve {causa, ts} (la más reciente) o None: sin coincidencia, es un fallo cualquiera."""
    ahora = ahora or time.time()
    sucesos = [(t, t, "reinicio del gateway") for t in arranques()] + [(a, b, "instalación del plugin") for a, b in instalaciones()]
    for a, b, causa in sorted(sucesos, reverse=True):
        if a > ahora + 60 or b < desde:      # aún no ha pasado, o pasó antes de que la etapa empezara
            continue
        if a - MARGEN_CORTE <= hasta <= b + MARGEN_CORTE:
            return {"causa": causa, "ts": a}
    return None


def saltadas_de_la_ronda(slug: str, eid: str) -> list:
    """Las etapas que la ronda en curso del encargo no repite (las apunta rehacer_desde en el historial)."""
    rondas = [r for r in _jsonl(E.carpeta(slug, eid) / ".estado" / "historial.jsonl") if r.get("desde")]
    return list(rondas[-1].get("saltadas") or []) if rondas else []


def cortes_previos(slug: str, eid: str, etapa: str) -> int:
    """Veces que esta etapa ya se relanzó por un corte de infraestructura (historial del encargo)."""
    return sum(1 for r in _jsonl(E.carpeta(slug, eid) / ".estado" / "historial.jsonl")
               if r.get("accion") == "reintentar-corte" and r.get("desde") == etapa)


# ── la etapa que toca en un encargo ──────────────────────────────────────────────────────────────────────────────────
def cerrojo(d: Path) -> tuple:
    """(estado, pid, desde) del cerrojo de un encargo: estado = "vivo" | "muerto" (quedó el pid de un proceso que ya
    no existe: lo mataron sin dejarle limpiar) | "" (no hay)."""
    f = Path(d) / ".estado" / "lock" / "pid"
    try:
        pid, desde = f.read_text().strip(), f.stat().st_mtime
    except OSError:
        return ("", 0, 0.0)
    return ("vivo" if _pid_vivo(pid) else "muerto", int(pid) if pid.isdigit() else 0, desde)


def _ultima_escritura(d: Path, tope: int = 4000) -> float:
    """El fichero tocado más tarde dentro del encargo (sus salidas y .estado/runs): la última señal de vida."""
    ultimo, n = 0.0, 0
    for raiz, carpetas, ficheros in os.walk(d):
        carpetas[:] = [c for c in carpetas if c not in ("node_modules", ".git", "__pycache__")]
        for f in ficheros:
            n += 1
            try:
                ultimo = max(ultimo, os.stat(os.path.join(raiz, f)).st_mtime)
            except OSError:
                pass
        if n > tope:
            break
    return ultimo


def _proceso_de_etapa(slug: str, eid: str, lista: list) -> int:
    patron = re.compile(rf"(hseo_etapa\.py|etapa\.sh)\s+{re.escape(slug)}\s+{re.escape(eid)}(\s|$)")
    return next((pid for pid, orden in lista if patron.search(orden)), 0)


def actividad(slug: str, enc: dict, registros: list | None = None, ahora: float | None = None, lista: list | None = None) -> dict | None:
    """La etapa que toca ahora en un encargo y cuánto lleva: {etapa, titulo, max_s, desde, ultima, vivo, cerrojo,
    hechas}. `desde` = cuándo le tocó (terminó la anterior, se lanzó o se rehízo); `ultima` = su última señal de vida
    (un apunte en etapas.jsonl o un fichero escrito en el encargo). None si ya no queda ninguna por hacer."""
    ahora = ahora or time.time()
    eid = enc["id"]
    d = E.carpeta(slug, eid)
    registros = _jsonl(C.carpeta(slug) / "etapas.jsonl") if registros is None else registros
    ids = [s["id"] for s in enc.get("etapas") or []]
    reinicio, indice, saltadas = epoca(enc.get("creado")), 0, set()
    for r in _jsonl(d / ".estado" / "historial.jsonl"):     # «cambios», reintentos y vueltas: se rehace desde ahí
        if r.get("desde") in ids:
            reinicio, indice, saltadas = epoca(r.get("ts")), ids.index(r["desde"]), set(r.get("saltadas") or [])
    mios = [r for r in registros if r.get("encargo") == eid and epoca(r.get("ts")) >= reinicio]
    hechas = {r.get("etapa") for r in mios if r.get("resultado") == "done"}
    s = next((x for x in (enc.get("etapas") or [])[indice:] if x["id"] not in hechas | saltadas), None)
    if not s:
        return None
    desde = max([reinicio] + [epoca(r.get("ts")) for r in mios])
    est, pid, _ = cerrojo(d)
    vivo = est == "vivo" or bool(_proceso_de_etapa(slug, eid, procesos() if lista is None else lista))
    ultima = max(desde, min(_ultima_escritura(d), ahora))
    return {"etapa": s["id"], "titulo": s.get("titulo") or s["id"], "max_s": duracion(s.get("max_runtime")),
            "desde": desde, "ultima": ultima, "vivo": vivo, "cerrojo": est, "hechas": hechas}


def esperando_cuota(slug: str, ahora: float | None = None) -> float:
    """Hasta cuándo esperan las etapas por la cuota o por una pausa (0 si no esperan; infinito con la pausa puesta)."""
    ahora = ahora or time.time()
    try:
        pausada = bool((C.leer(slug).get("politicas") or {}).get("pausado"))
    except B.Rechazo:
        pausada = False
    if pausada or (B.home() / "pausa").exists():
        return float("inf")
    return epoca((B.leer(B.home() / "cuota.json", {}) or {}).get("reset_at"))


# ── qué hay en marcha ────────────────────────────────────────────────────────────────────────────────────────────────
def _queda(inicio: float, max_s: float, ahora: float) -> tuple:
    """(segundos que le quedan como mucho | None, texto)"""
    if not inicio or not max_s:
        return (None, "")
    q = inicio + max_s - ahora
    return (q, f"le quedan como mucho {minutos(q)}" if q > 0 else f"ya pasó su tiempo máximo ({minutos(max_s)})")


def _crons_vivos(ahora: float) -> list:
    """Crons con modelo que Hermes tiene corriendo ahora (su registro de ejecuciones). Los que no usan modelo
    (--no-agent) son scripts de segundos y no cuentan. Si el registro no existe o no se entiende, no se inventa."""
    out = []
    raiz = hermes_home()
    for base in [raiz] + (sorted((raiz / "profiles").iterdir()) if (raiz / "profiles").is_dir() else []):
        db = base / "cron" / "executions.db"
        if not db.is_file():
            continue
        trabajos = B.leer(base / "cron" / "jobs.json") or {}
        trabajos = {j.get("id"): j for j in (trabajos.get("jobs") if isinstance(trabajos, dict) else trabajos) or [] if isinstance(j, dict)}
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
            filas = con.execute("SELECT job_id, pid, claimed_at, started_at FROM executions WHERE status IN ('claimed','running')").fetchall()
            con.close()
        except sqlite3.Error:
            continue
        for job_id, pid, reclamada, empezada in filas:
            t = epoca(empezada) or epoca(reclamada)
            j = trabajos.get(job_id) or {}
            if j.get("no_agent") or not t or ahora - t > CRON_MAX or not _pid_vivo(pid):
                continue
            perfil = "principal" if base == raiz else base.name
            out.append({"clase": "cron", "web": "", "recurso": f"{perfil}:{j.get('name') or job_id}", "queda_s": None,
                        "linea": f"tarea programada con modelo «{j.get('name') or job_id}» (perfil {perfil}) corriendo desde hace {minutos(ahora - t)}"})
    return out


def ocupado(ahora: float | None = None) -> list:
    """Todo lo que hay en marcha: [{clase, web, recurso, linea, queda_s}]. Lista vacía = quieto."""
    ahora = ahora or time.time()
    out, vistos = [], set()
    lista = procesos()
    pausa_global = (B.home() / "pausa").exists()

    empezada = instalando(ahora)
    if empezada:
        out.append({"clase": "instalacion", "web": "", "recurso": "instalacion", "queda_s": None,
                    "linea": f"hay otra instalación del plugin a medias (empezó hace {minutos(ahora - empezada)})"})

    for slug in C.listar():
        encargos = E.listar(slug)
        de_tarjeta = {tid: (e, etapa) for e in encargos for etapa, tid in (e.get("tarjetas") or {}).items()}
        try:
            tarjetas = json.loads(E.kanban(slug, "list", "--json"))
            tarjetas = [t for t in tarjetas if isinstance(t, dict)] if isinstance(tarjetas, list) else []
        except Exception as x:   # noqa: BLE001 — sin tablero no se sabe: no se da por quieto
            tarjetas = []
            if encargos:
                out.append({"clase": "tablero", "web": slug, "recurso": "tablero", "queda_s": None,
                            "linea": f"{slug} · no pude mirar su tablero ({str(x)[:100]}): no sé si hay tarjetas en marcha"})
        try:
            pausada = pausa_global or bool((C.leer(slug).get("politicas") or {}).get("pausado"))
        except B.Rechazo:
            pausada = pausa_global
        for t in tarjetas:
            st = t.get("status")
            if st != "running" and (st != "ready" or pausada):
                continue
            e, etapa = de_tarjeta.get(t.get("id"), (None, None))
            if st == "ready" and not (e and e.get("estado") in ("en-curso", "en-vuelta")):
                continue      # una tarjeta lista de un encargo ya cerrado o parado no va a arrancar nada nuestro
            if e:
                s = next((x for x in e.get("etapas") or [] if x["id"] == etapa), {})
                que = f"etapa «{etapa}» de «{e.get('nombre', '')}» [{e['id']}]"
                max_s = float(t.get("max_runtime_seconds") or 0) or duracion(s.get("max_runtime"))
                vistos.add((slug, e["id"]))
            else:
                que = f"tarjeta «{str(t.get('title') or t.get('id'))[:60]}» [{t.get('id')}]"
                max_s = float(t.get("max_runtime_seconds") or 0)
            if st == "ready":
                out.append({"clase": "a-punto", "web": slug, "recurso": str(t.get("id")), "queda_s": None,
                            "linea": f"{slug} · {que} a punto de arrancar (tarjeta lista en el tablero)"})
                continue
            inicio = epoca(t.get("started_at"))
            queda, txt = _queda(inicio, max_s, ahora)
            out.append({"clase": "tarjeta", "web": slug, "recurso": str(t.get("id")), "queda_s": queda,
                        "linea": f"{slug} · {que} en marcha" + (f" desde hace {minutos(ahora - inicio)}" if inicio else "")
                                 + (f" · {txt}" if txt else "")})
        for e in encargos:
            if e.get("estado") == "en-vuelta" and not pausada and (slug, e["id"]) not in vistos:
                vistos.add((slug, e["id"]))
                out.append({"clase": "a-punto", "web": slug, "recurso": e["id"], "queda_s": None,
                            "linea": f"{slug} · «{e.get('nombre', '')}» [{e['id']}] vuelve a rehacerse en menos de un minuto (la verificación pidió cambios)"})

    # cerrojos y procesos de etapa: aunque el tablero no los tenga como «running» o la web ya no esté en la lista
    cdir = B.home() / "clientes"
    for f in sorted(cdir.glob("*/encargos/*/.estado/lock/pid")) if cdir.is_dir() else []:
        d = f.parent.parent.parent
        slug, eid = d.parent.parent.name, d.name
        est, pid, desde = cerrojo(d)
        if est != "vivo" or (slug, eid) in vistos:
            continue
        vistos.add((slug, eid))
        enc = B.leer(d / "encargo.json") or {}
        a = None
        try:
            a = actividad(slug, enc, ahora=ahora, lista=lista) if enc.get("id") else None
        except Exception:   # noqa: BLE001
            pass
        queda, txt = _queda(desde, (a or {}).get("max_s") or 0, ahora)
        out.append({"clase": "cerrojo", "web": slug, "recurso": eid, "queda_s": queda,
                    "linea": f"{slug} · etapa {('«' + a['etapa'] + '» ') if a else ''}viva en [{eid}] (pid {pid}) desde hace {minutos(ahora - desde)}"
                             + (f" · {txt}" if txt else "")})
    for pid, orden in lista:
        m = re.search(r"(?:hseo_etapa\.py|etapa\.sh)\s+(\S+)\s+(\S+)\s+(\S+)", orden)
        if m and (m.group(1), m.group(2)) not in vistos and (cdir / m.group(1) / "encargos" / m.group(2)).is_dir():
            vistos.add((m.group(1), m.group(2)))
            out.append({"clase": "proceso", "web": m.group(1), "recurso": m.group(2), "queda_s": None,
                        "linea": f"{m.group(1)} · proceso de la etapa «{m.group(3)}» de [{m.group(2)}] vivo (pid {pid})"})

    # despliegues: registro sin su línea final y tocado hace poco
    for log in sorted(cdir.glob("*/logs/desplegar-*.log")) if cdir.is_dir() else []:
        try:
            edad = ahora - log.stat().st_mtime
            ultima = next((l.strip() for l in reversed(log.read_text(errors="replace").splitlines()) if l.strip()), "")
        except OSError:
            continue
        if edad < DESPLIEGUE_MAX and not ultima.startswith(FIN_DESPLIEGUE):
            slug, eid = log.parent.parent.name, log.stem[len("desplegar-"):]
            out.append({"clase": "despliegue", "web": slug, "recurso": eid, "queda_s": None,
                        "linea": f"{slug} · despliegue de [{eid}] en curso (su registro se movió hace {minutos(edad)}; suele tardar unos 10 min)"})

    # rondas de visibilidad lanzadas a mano o por una etapa
    for pid, orden in lista:
        m = re.search(r"herramientas/((?:chatgpt|claude|brave)-busca)(?:\s|$)", orden)
        if m:
            web = (re.search(r"--cliente[ =](\S+)", orden) or [None, ""])[1]
            out.append({"clase": "ronda", "web": web, "recurso": f"{m.group(1)}-{pid}", "queda_s": None,
                        "linea": f"{web or '?'} · ronda de visibilidad en IA en marcha ({m.group(1)}, pid {pid})"})

    return out + _crons_vivos(ahora)


def texto(cosas: list) -> str:
    if not cosas:
        nota = "" if (B.home() / "pausa").exists() else \
            "\n(Para que no arranque nada mientras tanto: hseo pausar todo, y hseo reanudar todo al acabar.)"
        return "✅ Todo parado: se puede instalar o reiniciar ahora." + nota
    quedan = [c["queda_s"] for c in cosas if c.get("queda_s") is not None]
    l = [f"⏳ No está quieto: hay {len(cosas)} cosa(s) en marcha."] + [f"- {c['linea']}" for c in cosas]
    if quedan and len(quedan) == len(cosas) and max(quedan) > 0:
        l.append(f"Como mucho en {minutos(max(quedan))} debería quedar libre.")
    return "\n".join(l)


def esperar(mins: float, pausa: float | None = None) -> list:
    """Mira hasta que quede quieto o pasen `mins` minutos; devuelve lo que siga en marcha."""
    pausa = float(os.environ.get("HSEO_QUIETO_PAUSA") or PAUSA_ESPERA) if pausa is None else pausa
    fin = time.time() + mins * 60
    while True:
        cosas = ocupado()
        if not cosas or time.time() + pausa > fin:
            return cosas
        time.sleep(pausa)


def main(argv=None) -> int:
    a = list(argv if argv is not None else sys.argv[1:])
    en_json = "--json" in a
    a = [x for x in a if x != "--json"]
    mins = 0.0
    if a[:1] == ["--esperar"] and len(a) == 2 and re.fullmatch(r"\d+(\.\d+)?", a[1]):
        mins = float(a[1])
    elif a:
        print(__doc__, file=sys.stderr)
        return 2
    cosas = esperar(mins) if mins else ocupado()
    if en_json:
        print(json.dumps({"quieto": not cosas, "en_marcha": cosas}, ensure_ascii=False, indent=1))
    else:
        print(texto(cosas))
        if cosas and mins:
            print(f"(Esperé {minutos(mins * 60)} y sigue habiendo cosas en marcha.)")
    return 1 if cosas else 0


if __name__ == "__main__":
    sys.exit(main())
