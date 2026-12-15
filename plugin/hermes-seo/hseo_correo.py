"""Correo del sistema: un solo buzón para todas las webs, y decisiones por CÓDIGO (nunca por un modelo).

Cada web tiene su dirección de contacto (cliente.json → contacto: {correo, canal: telegram|correo|ambos}), única entre
webs. El Worker de Cloudflare (correo/) recibe en el buzón, comprueba que el correo es auténtico y no automático, y lo
deja en una cola; el bucle del plugin lo recoge cada minuto y envía lo pendiente.

  · Puertas: el correo lleva el texto legible y botones mailto: con un código de un solo uso por opción
    (PUBLICAR <código>, CAMBIOS <código>: …, DESCARTAR <código>). Decide el código: remitente = contacto de esa web,
    código de una puerta abierta de esa web, contenido sin cambios (hash). Un «sí» suelto no decide nada.
  · Tras decidir: confirmación con DESHACER <código> (ventana de 30 min); tras ejecutar, el resultado.
  · Texto libre del dueño: petición para el encargado (nunca una orden al sistema); responde en el mismo hilo.

  hseo_correo.py contacto <web> <correo> [--canal correo|ambos|telegram]   (lo hace la coordinadora, con aprobación)
  hseo_correo.py ciclo     (recoger + enviar; lo hace el bucle del plugin)   ·   hseo_correo.py prueba <web>
"""
from __future__ import annotations

import hashlib
import html
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.parse
import urllib.request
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
Rechazo = B.Rechazo
TOPE_DIA = 10            # textos libres (sin código) que se atienden por web y día
DESHACER_CORREO_S = 1800
VERBOS = {"PUBLICAR": "aprobar", "APROBAR": "aprobar", "CAMBIOS": "cambios", "DESCARTAR": "descartar", "DESHACER": "deshacer",
          "PROPUESTA": "propuesta", "CONFIRMAR": "confirmar", "ELEGIR": "elegir"}
DESCARTES = ("rechazo", "descarto", "ignoro")


def _palabra(verbo: str, tipo: str) -> str:
    """Palabra con la que se rotula una opción en el correo. Decide el código, no la palabra: es para que la persona
    sepa qué elige. Una salida que no es aprobar, cambiar ni descartar (las de «no-converge») va como ELEGIR."""
    if verbo == "acepto":
        return "PUBLICAR" if tipo in ("publicar", "cambio-tecnico") else "APROBAR"
    return {"cambios": "CAMBIOS", "algunas": "APROBAR"}.get(verbo, "DESCARTAR" if verbo in DESCARTES else "ELEGIR")
# el código puede acabar en «-» o «_»: no vale \b (cortaría el código); se exige que no siga otro carácter de código
CODIGO = re.compile(r"\b(" + "|".join(VERBOS) + r")\s+([A-Za-z0-9_-]{12,40})(?![A-Za-z0-9_-])\s*:?\s*(.*)", re.S)


# ── configuración y transporte ──────────────────────────────────────────────────────────────────────────────────────
def conf() -> dict:
    f = Path(os.environ.get("HSEO_CORREO_CONF") or Path.home() / ".config" / "hermes-seo" / "correo.env")
    d = {}
    if f.exists():
        for l in f.read_text().splitlines():
            if "=" in l and not l.lstrip().startswith("#"):
                k, v = l.split("=", 1)
                d[k.strip()] = v.strip().strip('"')
    d.update({k: v for k, v in os.environ.items() if k.startswith("HSEO_CORREO_")})
    return d


def activo() -> bool:
    c = conf()
    return bool(c.get("HSEO_CORREO_URL") and c.get("HSEO_CORREO_SECRETO") and c.get("HSEO_CORREO_BUZON"))


def _http(metodo: str, ruta: str, cuerpo: dict | None = None) -> dict:
    c = conf()
    url = c["HSEO_CORREO_URL"].rstrip("/")
    if url.startswith("file://"):   # doble para las pruebas: una carpeta con pendientes.json y enviados.jsonl
        d = Path(url[7:])
        if ruta == "/pendientes":
            return {"correos": json.loads((d / "pendientes.json").read_text()) if (d / "pendientes.json").exists() else []}
        if ruta == "/hecho":
            ps = json.loads((d / "pendientes.json").read_text()) if (d / "pendientes.json").exists() else []
            (d / "pendientes.json").write_text(json.dumps([p for p in ps if p["id"] not in cuerpo["ids"]]))
            return {"ok": True}
        if ruta == "/enviar":
            with open(d / "enviados.jsonl", "a") as f:
                f.write(json.dumps(cuerpo, ensure_ascii=False) + "\n")
            return {"ok": True, "messageId": f"<{secrets.token_hex(4)}@falso>"}
    req = urllib.request.Request(url + ruta, data=json.dumps(cuerpo).encode() if cuerpo is not None else None, method=metodo,
                                 headers={"Authorization": f"Bearer {c['HSEO_CORREO_SECRETO']}", "Content-Type": "application/json",
                                          "User-Agent": "hermes-seo/0.1"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)
        except Exception:   # noqa: BLE001
            return {"ok": False, "error": f"HTTP {e.code}"}


def _dir() -> Path:
    d = B.home() / "correo"
    (d / "salida").mkdir(parents=True, exist_ok=True)
    return d


# ── contacto de cada web ────────────────────────────────────────────────────────────────────────────────────────────
def contacto(slug: str) -> dict:
    if slug == "__cartera__":   # las puertas del sistema van al coordinador (Telegram)
        return {"correo": "", "canal": "telegram"}
    c = C.leer(slug).get("contacto") or {}
    return {"correo": str(c.get("correo") or "").lower(), "canal": c.get("canal") or "telegram"}


def por_correo(slug: str) -> bool:
    c = contacto(slug)
    return bool(c["correo"]) and c["canal"] in ("correo", "ambos") and activo()


def por_telegram(slug: str) -> bool:
    c = contacto(slug)
    return c["canal"] in ("telegram", "ambos") or not por_correo(slug)


def poner_contacto(slug: str, correo: str, canal: str = "correo", quien: str = "") -> str:
    correo = correo.strip().lower()
    if not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", correo):
        raise Rechazo(f"«{correo}» no parece una dirección de correo")
    if re.match(r"^(no-?reply|bounce|postmaster|mailer-daemon|notifications?)@", correo):
        raise Rechazo("Esa dirección es de un sistema automático: pon la de una persona")
    if correo == str(conf().get("HSEO_CORREO_BUZON", "")).lower():
        raise Rechazo("El contacto no puede ser el buzón del propio sistema")
    if canal not in ("correo", "ambos", "telegram"):
        raise Rechazo("canal: correo, ambos o telegram")
    for otro in C.listar():
        if otro != slug and contacto(otro)["correo"] == correo:
            raise Rechazo(f"{correo} ya es el contacto de {otro}: cada web lleva una dirección distinta (p. ej. nombre+{slug}@…)")
    cfg = C.leer(slug)
    previo = cfg.get("contacto") or {}
    cfg["contacto"] = {"correo": correo, "canal": canal}
    if previo.get("correo") == correo and previo.get("verificado"):   # la misma dirección sigue comprobada
        cfg["contacto"]["verificado"] = previo["verificado"]
    C._guardar(slug, cfg)
    ap = B.leer(B.home() / "aprobadores.json", {}) or {}
    clave = f"contacto-{slug}"
    yo = next((k for k, p in ap.items() if "*" in (p.get("clientes") or []) and correo in str((p.get("canales") or {}).get("email", ""))), None)
    if not yo:   # el dueño de la web decide en su web, solo por correo
        ap[clave] = {"nombre": f"Dueño de {cfg.get('nombre') or slug}", "canales": {"email": correo}, "clientes": [slug]}
    B.escribir(B.home() / "aprobadores.json", ap)
    os.chmod(B.home() / "aprobadores.json", 0o600)
    aviso = ""
    if canal in ("correo", "ambos") and not cfg["contacto"].get("verificado") and activo() and not _confirmacion_reciente(slug, correo):
        nombre = cfg.get("nombre") or slug
        encolar(slug, f"📧 Confirma tu correo · {nombre}",
                f"Hola,\n\nA partir de ahora te escribiré a esta dirección sobre {nombre}: lo que se hace, lo que propongo "
                f"y lo que te toca decidir (con botones).\n\nPara confirmar que es tuya, responde a este correo con "
                f"cualquier texto. Si no esperabas este correo, ignóralo.", tipo="confirmacion")
        aviso = " · correo de confirmación enviado (cuenta al responderlo)"
    return f"📧 {cfg.get('nombre') or slug}: contacto {correo}, por {canal}{aviso}"


def _confirmacion_reciente(slug: str, correo: str, horas: int = 24) -> bool:
    """¿Ya salió (o está en cola) un correo de confirmación a esa dirección? Cambiar solo el canal no lo repite."""
    limite = time.time() - horas * 3600
    for f in (_dir() / "salida").glob("*.json"):
        m = B.leer(f) or {}
        if m.get("tipo") == "confirmacion" and m.get("web") == slug and m.get("to") == correo and "Confirma tu correo" in str(m.get("subject")):
            return True
    try:
        for l in reversed((_dir() / "enviados.jsonl").read_text().splitlines()[-500:]):
            r = json.loads(l)
            if r.get("web") == slug and r.get("to") == correo and "Confirma tu correo" in str(r.get("asunto")) \
                    and _epoch(r.get("ts", "")) >= limite:
                return True
    except (OSError, ValueError):
        pass
    return False


# ── salida ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def encolar(slug: str, asunto: str, texto: str, html_: str = "", en_respuesta_a: str = "", tipo: str = "aviso",
            para: str = "") -> Path | None:
    """`para`: otro destinatario para un informe (p. ej. la autora de los textos); las decisiones van siempre al contacto."""
    c = contacto(slug)
    to = para.strip().lower() or c["correo"]
    if not to:
        return None
    m = {"web": slug, "tipo": tipo, "to": to, "subject": asunto[:300], "text": texto, "html": html_,
         "in_reply_to": en_respuesta_a, "creado": B.ahora()}
    f = _dir() / "salida" / f"{int(time.time() * 1000)}-{secrets.token_hex(3)}.json"
    B.escribir(f, m)
    _cargar("hseo_contadores").aviso(tipo, slug, "correo")   # cuántos avisos recibe la persona (hseo cuaderno contadores)
    return f


def despachar() -> int:
    n = 0
    for f in sorted((_dir() / "salida").glob("*.json")):
        m = B.leer(f) or {}
        r = _http("POST", "/enviar", {k: m.get(k) for k in ("to", "subject", "text", "html", "in_reply_to")})
        if r.get("ok"):
            B.anotar(_dir() / "enviados.jsonl", {"ts": B.ahora(), "web": m.get("web"), "tipo": m.get("tipo"), "to": m.get("to"),
                                                 "asunto": m.get("subject"), "message_id": r.get("messageId")})
            f.unlink()
            n += 1
        else:
            m["intentos"] = int(m.get("intentos") or 0) + 1
            m["error"] = str(r.get("error"))[:200]
            B.escribir(f, m)
    return n


def _boton(verbo: str, codigo: str, etiqueta: str, extra: str = "") -> str:
    buzon = conf().get("HSEO_CORREO_BUZON", "")
    q = urllib.parse.urlencode({"subject": f"{verbo} {codigo}", "body": f"{verbo} {codigo}{extra}"}, quote_via=urllib.parse.quote)
    return (f'<a href="mailto:{buzon}?{q}" style="display:inline-block;padding:10px 16px;margin:4px;border-radius:6px;'
            f'background:#126a8a;color:#fff;text-decoration:none;font-weight:600">{html.escape(etiqueta)}</a>')


def _html(titulo: str, cuerpo: str, botones: list) -> str:
    return (f"<div style='font-family:system-ui,sans-serif;max-width:640px'><h2 style='font-size:18px'>{html.escape(titulo)}</h2>"
            f"<pre style='white-space:pre-wrap;font-family:inherit;font-size:14px'>{html.escape(cuerpo)}</pre>"
            f"<p>{''.join(botones)}</p><p style='color:#666;font-size:12px'>Cada botón abre un correo ya escrito: solo tienes que "
            f"enviarlo. Un «sí» escrito a mano no decide nada. Te escribe hermes-seo, un sistema de agentes.</p></div>")


def _hash(p: dict) -> str:
    base = p.get("texto", "")
    if p.get("encargo"):
        f = C.carpeta(p["cliente"]) / "encargos" / p["encargo"] / "publicacion.json"
        if f.exists():
            base += f.read_text(errors="replace")
    return hashlib.sha256(base.encode()).hexdigest()[:16]


def _cabeza_pr(slug: str, pr: str) -> str:
    """El commit de cabecera del PR que se va a desplegar («» si no se puede saber: sin gh, sin red, sin repo)."""
    try:
        cfg = C.leer(slug)
        repo = os.path.expanduser(str(((cfg.get("capacidades") or {}).get("publicacion") or {}).get("repo") or ""))
        numero = str(pr).rstrip("/").rsplit("/", 1)[-1]
        if not repo or not numero.isdigit():
            return ""
        s = C.secretos(slug)
        env = {**os.environ, **({"GH_TOKEN": s["GH_TOKEN"]} if s.get("GH_TOKEN") else {})}
        r = subprocess.run(["gh", "pr", "view", numero, "--json", "headRefOid", "-q", ".headRefOid"], cwd=repo, env=env,
                           capture_output=True, text=True, timeout=20)
        sha = r.stdout.strip()
        return sha if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else ""
    except Exception:   # noqa: BLE001
        return ""


def huella(p: dict) -> dict:
    """Lo que la persona aprueba, pieza a pieza: el texto de la puerta, publicacion.json, el contenido que se publica
    (borrador y traducciones) y el commit de cabecera del PR. Si algo de esto cambia después del correo, no es lo que vio."""
    h = lambda b: hashlib.sha256(b).hexdigest()[:16]   # noqa: E731
    out = {"texto": h(str(p.get("texto", "")).encode())}
    if not p.get("encargo") or p.get("cliente") == "__cartera__":
        return out
    d = C.carpeta(p["cliente"]) / "encargos" / p["encargo"]
    f = d / "publicacion.json"
    if not f.exists():
        return out
    out["publicacion"] = h(f.read_bytes())
    pub = B.leer(f) if isinstance(B.leer(f), dict) else {}
    partes = b""
    for nombre in [pub.get("contenido")] + [t.get("contenido") for t in (pub.get("traducciones") or []) if isinstance(t, dict)]:
        g = (d / str(nombre)).resolve() if nombre else None
        if g and str(g).startswith(str(d.resolve())) and g.is_file():
            partes += str(nombre).encode() + b"\0" + g.read_bytes() + b"\0"
    if partes:
        out["contenido"] = h(partes)
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        if (d / f"portada{ext}").is_file():
            out["portada"] = h((d / f"portada{ext}").read_bytes())
            break
    pr = pub.get("pr") or pub.get("pr_url")
    sha = _cabeza_pr(p["cliente"], str(pr)) if pr else ""
    if sha:
        out["pr"] = sha
    return out


def cambiado(p: dict) -> bool:
    """¿Lo que se va a ejecutar ya no es lo que se envió? El commit del PR solo se compara si ahora se puede leer."""
    c = p.get("correo") or {}
    if not c.get("huella"):   # puertas enviadas antes de la huella: la comprobación de entonces
        return c.get("hash") != _hash(p)
    ahora = huella(p)
    for k, v in c["huella"].items():
        if k == "pr":
            if ahora.get("pr") and ahora["pr"] != v:
                return True
        elif ahora.get(k) != v:
            return True
    return False


def enviar_puerta(p: dict) -> dict:
    """Correo de una puerta abierta, con un código por opción (se guardan en la puerta)."""
    PU = _cargar("hseo_puertas")
    cod = {o["verbo"]: secrets.token_urlsafe(12) for o in PU.opciones_vigentes(p)}
    cod["deshacer"] = secrets.token_urlsafe(12)
    botones = []
    for o in PU.opciones_vigentes(p):
        v = _palabra(o["verbo"], p["tipo"])
        extra = ": (escribe aquí qué cambiar)" if o["verbo"] == "cambios" else (": (números, p. ej. 1,3)" if o["verbo"] == "algunas" else "")
        botones.append(_boton(v, cod[o["verbo"]], o["etiqueta"], extra))
    aviso = "\n\n⛔ Tiene un aviso grave: solo se puede pedir cambios o descartar." if PU.graves(p) else ""
    texto = (f"{p['titulo']}\n\n{p['texto']}{aviso}\n\nPara decidir, responde con UNA de estas líneas (o usa los botones):\n"
             + "\n".join(f"  {_palabra(o['verbo'], p['tipo'])} {cod[o['verbo']]}   ← {o['etiqueta']}" for o in PU.opciones_vigentes(p)))
    # El correo sale de una dirección que solo envía, con Reply-To al buzón (correo/worker.js). Casi todos los programas
    # lo respetan; alguno responde al remitente y el correo rebota (pasó el 03-12-2026 con un conector de Gmail).
    buzon = conf().get("HSEO_CORREO_BUZON", "")
    if buzon:
        texto += f"\n\nLa respuesta tiene que ir a {buzon}: si tu programa de correo pone otra dirección, cámbiala (la que envía no recibe)."
    # asunto único por puerta: con el mismo asunto Gmail junta la puerta nueva con las viejas y se pulsa un botón que ya no vale
    try:   # en la hora de la web, no la del servidor (UTC)
        from zoneinfo import ZoneInfo
        from datetime import datetime
        cuando = datetime.now(ZoneInfo(C.leer(p["cliente"]).get("zona_horaria") or "Europe/Madrid")).strftime("%d-%m %H:%M")
    except Exception:
        cuando = time.strftime("%d-%m %H:%M", time.localtime())
    encolar(p["cliente"], f"🚪 {p['titulo']} · {cuando}", texto, _html(p["titulo"], p["texto"] + aviso, botones), tipo="puerta")
    return {"codigos": cod, "hash": _hash(p), "huella": huella(p), "enviado": B.ahora()}


# clientes que citan sin «>» (Outlook, algunos móviles) y reenvíos: desde ahí todo es el correo anterior, no la respuesta
CITA = re.compile(r"^\s*(-{2,}\s*(Original Message|Mensaje original|Forwarded message|Mensaje reenviado)\s*-{2,}|_{8,}\s*$"
                  r"|(De|From|Enviado el|Sent):\s.{3,}$)", re.I)
# lo que el botón deja escrito para que la persona lo sustituya: si llega tal cual, no ha escrito nada
EJEMPLOS = re.compile(r"\((escribe aquí qué cambiar|números, p\. ej\. 1,3)\)|←[^\n]*")   # y el rótulo de la línea copiada


# ── entrada ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _sin_cita(texto: str) -> str:
    """Lo que escribió la persona: sin la cita del correo anterior ni la firma."""
    out = []
    for l in texto.splitlines():
        if l.startswith(">") or re.match(r"^(El|On) .{5,120}(escribió|wrote):\s*$", l) or l.strip() in ("--", "-- ") or CITA.match(l):
            break
        out.append(l)
    return "\n".join(out).strip()


def _web_de(remitente: str) -> str | None:
    exactas, _ = _webs_de(remitente)
    return exactas[0] if exactas else None


def _base(correo: str) -> str:
    local, _, dominio = correo.lower().partition("@")
    return f"{local.split('+', 1)[0]}@{dominio}"


def _webs_de(remitente: str) -> tuple:
    """(webs con esa dirección exacta, webs con esa dirección + etiqueta). Gmail contesta siempre desde la dirección
    principal, nunca desde «nombre+web@…»: esa respuesta es de la misma persona (mismo buzón, DMARC del dominio)."""
    remitente = remitente.lower()
    exactas, etiqueta = [], []
    for slug in C.listar():
        c = contacto(slug)["correo"]
        if not c:
            continue
        if c == remitente:
            exactas.append(slug)
        elif "+" in c.split("@")[0] and "+" not in remitente.split("@")[0] and _base(c) == remitente:
            etiqueta.append(slug)
    return exactas, etiqueta


def _web_del_hilo(in_reply_to: str) -> str | None:
    """La web del correo nuestro al que se responde (enviados.jsonl guarda el Message-ID de cada envío)."""
    ref = str(in_reply_to or "").strip().strip("<>").lower()
    if not ref:
        return None
    try:
        for l in reversed((_dir() / "enviados.jsonl").read_text().splitlines()):
            if ref in l.lower():
                r = json.loads(l)
                if str(r.get("message_id") or "").strip().strip("<>").lower() == ref:
                    return r.get("web")
    except (OSError, ValueError):
        pass
    return None


def _contar(slug: str) -> int:
    hoy = time.strftime("%Y-%m-%d")
    f = _dir() / "recibidos.jsonl"
    try:
        # solo cuentan los textos libres (cada uno despierta a un modelo); un código válido siempre se atiende
        return sum(1 for l in f.read_text().splitlines()
                   if f'"web": "{slug}"' in l and hoy in l and '"resultado": "petición al encargado"' in l)
    except OSError:
        return 0


def procesar(m: dict) -> str:
    """Un correo recibido (ya auténtico y no automático). Devuelve lo que se hizo (para el registro)."""
    PU = _cargar("hseo_puertas")
    de = str(m.get("de") or "").lower()
    exactas, etiqueta = _webs_de(de)
    candidatas = exactas + etiqueta
    if not candidatas:
        return "descartado: remitente desconocido"
    texto = _sin_cita(str(m.get("texto") or ""))
    # primero el cuerpo: el botón repite «VERBO código» en el asunto y en el cuerpo, y lo que la persona añade va detrás
    # del código del CUERPO. Si se casara el asunto, «lo que añadió» sería el cuerpo entero, con el código dentro.
    hallado = CODIGO.search(texto)
    en_asunto = False
    if not hallado:
        hallado = CODIGO.search(str(m.get("asunto", "")))
        en_asunto = bool(hallado)
    ref = m.get("message_id") or ""
    # ¿de qué web es? El hilo manda; si no, la dirección exacta; si solo hay una web con esa etiqueta, esa
    hilo = _web_del_hilo(m.get("in_reply_to"))
    slug = hilo if hilo in candidatas else (exactas[0] if exactas else (etiqueta[0] if len(etiqueta) == 1 else None))
    if hallado and VERBOS.get(hallado.group(1).upper()) != "propuesta":   # un código ya dice de qué puerta (y web) es
        dueña = next((p["cliente"] for p in PU.puertas(("abierta", "decidida"))
                      if any(secrets.compare_digest(c, hallado.group(2)) for c in ((p.get("correo") or {}).get("codigos") or {}).values())), None)
        if dueña in candidatas:
            slug = dueña
    if not slug:
        return "descartado: varias webs con esa dirección y no sé de cuál es"
    m["_web"] = slug   # para el registro (y el tope diario): la web de verdad, no la de la dirección exacta
    de = contacto(slug)["correo"]   # la identidad es la dirección guardada de esa web (con su etiqueta, si la tiene)
    persona = PU.persona_de("email", de)[0]
    cfg = C.leer(slug)
    if (cfg.get("contacto") or {}).get("correo") and not cfg["contacto"].get("verificado"):
        cfg["contacto"]["verificado"] = B.ahora()   # un correo auténtico desde esa dirección prueba que es suya
        C._guardar(slug, cfg)
    if not hallado:   # texto libre: una petición para el encargado, que contesta en el hilo (desacoplado)
        if not texto:
            return "vacío"
        if _contar(slug) >= TOPE_DIA:
            return "descartado: tope diario"
        f = _dir() / "peticiones" / f"{m.get('id')}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        B.escribir(f, {"web": slug, "texto": texto[:4000], "ref": ref, "asunto": m.get("asunto", "")})
        subprocess.Popen(B.desacoplar([sys.executable, str(Path(__file__)), "responder", str(f)]), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "petición al encargado"
    verbo_c, codigo = hallado.group(1).upper(), hallado.group(2)
    # código solo en el asunto: lo que añade es el cuerpo; código en el cuerpo: lo que va detrás de él
    resto = texto if en_asunto else _sin_cita(hallado.group(3) or "")
    resto = EJEMPLOS.sub("", resto).strip()
    if VERBOS[verbo_c] == "propuesta":
        return _propuesta(slug, codigo, persona, ref)
    for p in PU.puertas(("abierta", "decidida")):
        cod = (p.get("correo") or {}).get("codigos") or {}
        verbo = next((v for v, c in cod.items() if secrets.compare_digest(c, codigo)), None)
        if not verbo:
            continue
        if p["cliente"] != slug or not persona:
            return "descartado: el código no es de una puerta de esta web"
        if verbo == "deshacer":
            try:
                PU.deshacer(p["id"], persona)
                encolar(slug, f"↩ Deshecho: {p['titulo']}", "Vuelve a estar pendiente: te reenvío la puerta.", en_respuesta_a=ref, tipo="confirmacion")
                PU.marcar(p["id"], correo=None)   # se reenvía con códigos nuevos
                return f"deshecha {p['id']}"
            except Rechazo as e:
                encolar(slug, f"No se pudo deshacer: {p['titulo']}", str(e), en_respuesta_a=ref, tipo="confirmacion")
                return f"no deshecha: {e}"
        if p["estado"] != "abierta":
            encolar(slug, f"Ya estaba decidida: {p['titulo']}", "Esa puerta ya no está pendiente.", en_respuesta_a=ref, tipo="confirmacion")
            return "ya decidida"
        if cambiado(p):
            PU.marcar(p["id"], correo=None)
            encolar(slug, f"La propuesta cambió: {p['titulo']}", "Lo que se iba a publicar ha cambiado desde que te escribí: te mando la versión nueva.",
                    en_respuesta_a=ref, tipo="confirmacion")
            return "contenido cambiado: se reenvía"
        opcion = next((o for o in p["opciones"] if o["verbo"] == verbo), None)
        texto_dec = resto
        if opcion and opcion.get("texto") and not texto_dec:
            if verbo == "cambios":
                encolar(slug, f"¿Qué cambio? {p['titulo']}", f"Responde con «CAMBIOS {codigo}: …» y, detrás, qué quieres cambiar.",
                        en_respuesta_a=ref, tipo="confirmacion")
                return "cambios sin motivo: se pide"
            if verbo == "algunas":
                encolar(slug, f"¿Cuáles? {p['titulo']}", f"Responde con «APROBAR {codigo}: 1,3» poniendo detrás los números que apruebas.",
                        en_respuesta_a=ref, tipo="confirmacion")
                return "algunas sin números: se piden"
            texto_dec = "Descartado por correo"
        try:
            PU.decidir(p["id"], verbo, texto_dec, persona, "email", de, {"message_id": ref})
        except Rechazo as e:
            encolar(slug, f"No se pudo: {p['titulo']}", str(e), en_respuesta_a=ref, tipo="confirmacion")
            return f"rechazada: {e}"
        hora = time.strftime("%H:%M", time.localtime(time.time() + DESHACER_CORREO_S))
        botones = [_boton("DESHACER", cod["deshacer"], "↩ Deshacer")]
        t = f"Recibido: «{(opcion or {}).get('etiqueta', verbo)}». Se ejecuta a las {hora} si no lo deshaces.\n\nPara deshacerlo: DESHACER {cod['deshacer']}"
        encolar(slug, f"✅ Recibido: {p['titulo']}", t, _html(f"Recibido: {p['titulo']}", t, botones), en_respuesta_a=ref, tipo="confirmacion")
        return f"decidida {p['id']} ({verbo})"
    return _codigo_viejo(slug, codigo, ref)


def _codigo_viejo(slug: str, codigo: str, ref: str) -> str:
    """Un código que no es de ninguna puerta pendiente: se le dice a la persona por qué no ha valido y cuál vale."""
    PU = _cargar("hseo_puertas")
    todas = [x for x in (B.leer(f) for f in sorted(PU._dir().glob("g*.json"))) if x] if PU._dir().is_dir() else []
    vieja = next((p for p in todas if p.get("cliente") == slug and any(
        secrets.compare_digest(str(c), codigo) for c in ((p.get("correo") or {}).get("codigos") or {}).values())), None)
    vigentes = [p for p in PU.puertas(("abierta",)) if p.get("cliente") == slug and (p.get("correo") or {}).get("enviado")]
    if vieja:
        misma = next((p for p in vigentes if p.get("encargo") and p.get("encargo") == vieja.get("encargo")), None)
        if misma:
            hora = time.strftime("%d-%m %H:%M", time.localtime(_epoch(misma["correo"]["enviado"])))
            t = (f"Ese botón es de un correo anterior de «{vieja['titulo']}» y ya no vale: no he hecho nada.\n\n"
                 f"La versión vigente te la envié el {hora}: usa los botones de ese correo.")
        else:
            t = f"Ese botón es de un correo anterior de «{vieja['titulo']}», que ya está cerrada: no he hecho nada."
    else:
        t = "No reconozco ese código: no he hecho nada. Usa los botones del correo más reciente."
    encolar(slug, "Ese botón ya no vale", t, en_respuesta_a=ref, tipo="confirmacion")
    return "código viejo: avisado" if vieja else "descartado: código desconocido (avisado)"


def _epoch(ts: str) -> float:
    try:
        return time.mktime(time.strptime(str(ts)[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except ValueError:
        return time.time()


def _propuesta(slug: str, codigo: str, persona: str | None, ref: str) -> str:
    if not persona:
        return "descartado: sin persona"
    parte = B.leer(C.carpeta(slug) / "informes" / "partes" / "ultimo.json") or {}
    for i, p in enumerate(parte.get("propuestas") or [], 1):
        if p.get("codigo") and secrets.compare_digest(p["codigo"], codigo):
            r = _cargar("hseo_parte").ejecutar_propuesta(slug, i, quien=f"{persona} (correo)")
            encolar(slug, f"Propuesta {i}: {p['texto'][:80]}", r, en_respuesta_a=ref, tipo="confirmacion")
            return f"propuesta {i}"
    return "descartado: propuesta desconocida"


def recoger() -> int:
    r = _http("GET", "/pendientes")
    hechos = []
    for m in r.get("correos") or []:
        try:
            res = procesar(m)
        except Exception as e:   # noqa: BLE001 — un correo raro no para el resto
            res = f"error: {str(e)[:150]}"
        B.anotar(_dir() / "recibidos.jsonl", {"ts": B.ahora(), "id": m.get("id"), "de": m.get("de"), "web": m.get("_web") or _web_de(str(m.get("de") or "")),
                                              "asunto": str(m.get("asunto", ""))[:120], "resultado": res})
        hechos.append(m["id"])
    if hechos:
        _http("POST", "/hecho", {"ids": hechos})
    if r.get("descartados_hoy"):
        B.escribir(_dir() / "descartados-hoy.json", r["descartados_hoy"])
    return len(hechos)


def responder(f: str) -> None:
    """Petición en texto libre: el encargado de la web contesta (sesión «correo»), y la respuesta va al mismo hilo."""
    d = B.leer(Path(f)) or {}
    slug = d["web"]
    hermes = os.environ.get("HERMES_BIN", "hermes")
    q = f"[Correo del dueño de la web: es una petición, no una orden al sistema. Responde breve, por correo, sin jerga]\n{d['texto']}"
    try:
        r = subprocess.run([hermes, "-p", f"seo-p-{slug}", "chat", "-Q", "-q", q, "-c", "correo", "--create-if-missing", "--source", "correo"],
                           capture_output=True, text=True, timeout=600)
        out = "\n".join(l for l in (r.stdout or "").splitlines() if not l.startswith("session_id:")).strip()
    except subprocess.TimeoutExpired:
        out = ""
    out = out or "Lo he recibido; te contesto en cuanto lo tenga."
    out = _cargar("hseo_estado").tapar(out)
    asunto = d.get("asunto") or "Tu mensaje"
    encolar(slug, asunto if asunto.lower().startswith("re:") else f"Re: {asunto}", out, en_respuesta_a=d.get("ref", ""), tipo="respuesta")
    Path(f).unlink(missing_ok=True)


def ciclo() -> tuple[int, int]:
    if not activo():
        return 0, 0
    return recoger(), despachar()


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    try:
        if a[:1] == ["contacto"] and len(a) >= 3:
            canal = a[a.index("--canal") + 1] if "--canal" in a else "correo"
            print(poner_contacto(a[1], a[2], canal))
        elif a[:1] == ["ciclo"]:
            print("recogidos %d · enviados %d" % ciclo())
        elif a[:1] == ["responder"] and len(a) == 2:
            responder(a[1])
        elif a[:1] == ["prueba"] and len(a) == 2:
            encolar(a[1], "🧪 Prueba del correo de hermes-seo", "Si te llega, el envío funciona. Responde a este correo con cualquier "
                    "texto y te contestará el encargado de la web.", tipo="prueba")
            print("encolado: sale en el próximo ciclo")
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
