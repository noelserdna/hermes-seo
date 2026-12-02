"""Vigencia del contenido: cada día se revisa UNA pieza de la web (publicada o borrador) contra fuentes de hoy, y solo
si hay algo que actualizar se manda un correo con las recomendaciones. Nadie toca el texto: decide su autora.

Sin modelo (este módulo): el inventario, qué pieza toca, los datos de suministro de medicamentos de la AEMPS (CIMA) y
el correo. Con modelo: la etapa `vigencia` (skill del mismo nombre), que contrasta lo que dice la pieza.

Qué pieza toca cada día, por este orden:
  1. Las dedicadas al suministro o desabastecimiento (por su título o dirección, o en «prioritarias»): en cuanto cambia
     en la AEMPS un medicamento que mencionan, y aunque no cambie nada, cada 7 días como mucho. Las que solo lo
     mencionan de pasada, cada 30 días como mucho.
  2. Las que nunca se han revisado: primero las publicadas, después los borradores (los tocados más recientemente antes).
  3. La revisada hace más tiempo.

cliente.json → vigencia: {"farmacos": ["estradiol", "progesterona", …],   principios activos que se vigilan en la AEMPS
                          "correo": "persona@dominio",                    a quién va (por defecto, el contacto de la web)
                          "buzon": "seo@dominio",                         envía desde el buzón de la web por su MCP
                                                                          (emdash-buzon); si falla, por el sistema
                          "copia": "otra@dominio",                        copia (solo por el sistema: un segundo correo)
                          "prioritarias": ["slug", …]}                    además de las que hablan de desabastecimiento
cliente.json → crons.vigencia: "0 7 * * *"   (la activa; sin él no corre)

  hseo_vigencia.py dia <web>          (el cron) suministro de hoy + lanza la revisión de la pieza que toca
  hseo_vigencia.py inventario <web>   piezas con su estado y última revisión
  hseo_vigencia.py suministro <web>   foto de hoy de la AEMPS y cambios frente a la anterior
  hseo_vigencia.py elegir <web>       qué pieza toca hoy y por qué (no lanza nada)
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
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

CIMA = "https://cima.aemps.es/cima/rest/psuministro"
CADA_PRIORITARIA = 7   # días como mucho entre dos revisiones de una pieza dedicada al suministro
CADA_MENCION = 30      # … y de una que solo lo menciona
SUMINISTRO = re.compile(r"(?i)desabastec|problemas? de suministro|falta de (stock|existencias)|rotura de stock")
NO_TEXTO = {"_key", "_type", "id", "provider", "filename", "mimeType", "storageKey", "blurhash", "dominantColor", "style",
            "listItem", "markDefs", "level", "width", "height", "meta", "featured_image", "marks"}


def _cfg(slug: str) -> dict:
    v = C.leer(slug).get("vigencia")
    return v if isinstance(v, dict) else {}


def _dir(slug: str) -> Path:
    d = C.carpeta(slug) / "datos" / "vigencia"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _registro(slug: str) -> dict:
    r = B.leer(_dir(slug) / "registro.json")
    return r if isinstance(r, dict) else {}


# ── inventario (por el MCP de la web) ──────────────────────────────────────────────────────────────────────────────────
def texto_de(x) -> str:
    """Texto legible de un campo de EmDash (Portable Text, tablas, listas, referencias…)."""
    partes: list = []

    def ir(v, clave=""):
        if isinstance(v, str):
            if clave not in NO_TEXTO and v.strip():
                partes.append(v.strip())
        elif isinstance(v, dict):
            if v.get("_type") == "block":   # un párrafo: sus trozos van juntos
                t = "".join(str(c.get("text") or "") for c in v.get("children") or [] if isinstance(c, dict))
                if t.strip():
                    partes.append(t.strip())
                for m in v.get("markDefs") or []:   # los enlaces del párrafo
                    if isinstance(m, dict) and m.get("href"):
                        partes.append(f"(enlace: {m['href']})")
                return
            for k, w in v.items():
                if k not in NO_TEXTO:
                    ir(w, k)
        elif isinstance(v, list):
            for w in v:
                ir(w, clave)
    ir(x)
    return "\n".join(partes)


def inventario(slug: str) -> list:
    cfg = C.leer(slug)
    pub = (cfg.get("capacidades") or {}).get("publicacion") or {}
    cols = (pub.get("seo") or {}).get("colecciones") or {}
    if pub.get("adaptador") != "mcp" or not cols:
        raise Rechazo("La vigencia necesita leer las piezas por el MCP de la web "
                      "(capacidades.publicacion.seo.colecciones); esta web aún no lo tiene")
    M = _cargar("hseo_mcp")
    dom = str(cfg.get("dominio") or "").strip("/")
    reg = _registro(slug)
    out = []
    for prefijo, col in cols.items():
        d = M.llamar(slug, "content_list", {"collection": col, "limit": 100})
        for it in d.get("items") or []:
            if it.get("status") not in ("published", "draft"):
                continue
            url = f"https://{dom}{prefijo}{it.get('slug')}"
            datos = it.get("data") or {}
            out.append({"url": url, "slug": it.get("slug"), "coleccion": col, "estado": it.get("status"),
                        "titulo": datos.get("title") or it.get("slug"), "actualizado": it.get("updatedAt"),
                        "texto": texto_de(datos), "ultima": (reg.get(url) or {}).get("fecha")})
    return out


# ── suministro de medicamentos (AEMPS, CIMA) ────────────────────────────────────────────────────────────────────────────
def _cima(farmaco: str) -> list:
    filas, pagina = [], 1
    while True:
        q = urllib.parse.urlencode({"practiv1": farmaco, "pagina": pagina, "tamanioPagina": 200})
        req = urllib.request.Request(f"{CIMA}?{q}", headers={"User-Agent": "hermes-seo/0.1 (vigencia)"})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode("utf-8"))
        filas += d.get("resultados") or []
        if pagina * 200 >= int(d.get("totalFilas") or 0) or not d.get("resultados"):
            break
        pagina += 1
    vistas, out = set(), []
    for x in filas:
        dia = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat() if ms else None  # noqa: E731
        f = {"cn": str(x.get("cn")), "nombre": x.get("nombre"), "desde": dia(x.get("fini")), "hasta_prevista": dia(x.get("ffin")),
             "activo": bool(x.get("activo")), "observaciones": (x.get("observ") or "").strip()}
        k = (f["cn"], f["desde"])
        if k not in vistas:   # CIMA repite cada fila
            vistas.add(k)
            out.append(f)
    return sorted(out, key=lambda f: (not f["activo"], f["nombre"] or ""))


def suministro(slug: str, hoy: date | None = None) -> dict:
    """Foto de hoy de los problemas de suministro de los fármacos vigilados y cambios frente a la foto anterior."""
    hoy = hoy or date.today()
    farmacos = [str(f).strip().lower() for f in _cfg(slug).get("farmacos") or [] if str(f).strip()]
    if not farmacos:
        return {"fecha": hoy.isoformat(), "farmacos": {}, "cambios": {}}
    d = _dir(slug)
    previas = sorted(p for p in d.glob("suministro-*.json") if p.stem < f"suministro-{hoy.isoformat()}")
    foto = {"fecha": hoy.isoformat(), "fuente": "AEMPS · CIMA, problemas de suministro (" + CIMA + ")", "farmacos": {}}
    errores = {}
    for f in farmacos:
        try:
            foto["farmacos"][f] = _cima(f)
        except Exception as e:   # noqa: BLE001 — un fármaco que falla no tumba el resto; se dice
            errores[f] = str(e)[:200]
    if errores:
        foto["errores"] = errores
    antes = (B.leer(previas[-1]) or {}).get("farmacos", {}) if previas else {}
    cambios = {}
    for f, filas in foto["farmacos"].items():
        if f not in antes:
            continue
        a = {(x["cn"], x["desde"]): x for x in antes[f] if x["activo"]}
        h = {(x["cn"], x["desde"]): x for x in filas if x["activo"]}
        nuevos = [h[k]["nombre"] for k in h if k not in a]
        resueltos = [a[k]["nombre"] for k in a if k not in h]
        fechas = [f"{h[k]['nombre']}: prevista {a[k]['hasta_prevista'] or '—'} → {h[k]['hasta_prevista'] or '—'}"
                  for k in h if k in a and h[k]["hasta_prevista"] != a[k]["hasta_prevista"]]
        if nuevos or resueltos or fechas:
            cambios[f] = {"nuevos": nuevos, "resueltos": resueltos, "fechas": fechas}
    foto["cambios"] = cambios
    foto["frente_a"] = previas[-1].stem.replace("suministro-", "") if previas else None
    B.escribir(d / f"suministro-{hoy.isoformat()}.json", foto)
    return foto


def _ultima_foto(slug: str) -> dict:
    fs = sorted(_dir(slug).glob("suministro-*.json"))
    return (B.leer(fs[-1]) or {}) if fs else {}


def _menciona(texto: str, farmacos) -> list:
    t = texto.lower()
    return [f for f in farmacos if re.search(rf"\b{re.escape(f)}", t)]


# ── qué pieza toca ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _prioritaria(slug: str, p: dict) -> bool:
    """Dedicada al suministro (por su título o su dirección) o marcada a mano: cada semana y tras cada cambio."""
    return p["slug"] in (_cfg(slug).get("prioritarias") or []) or bool(
        SUMINISTRO.search(p["titulo"]) or SUMINISTRO.search(p["slug"].replace("-", " ")))


def _lo_menciona(p: dict) -> bool:
    """La menciona de pasada: cada mes como mucho (si fueran semanales, coparían todos los días)."""
    return bool(SUMINISTRO.search(p["texto"]))


def elegir(slug: str, piezas: list | None = None, hoy: date | None = None) -> dict | None:
    hoy = hoy or date.today()
    piezas = piezas if piezas is not None else inventario(slug)
    if not piezas:
        return None
    reg = _registro(slug)
    # cambios de suministro acumulados desde la última revisión de cada pieza
    fotos = sorted(_dir(slug).glob("suministro-*.json"))
    cambiado: dict = {}   # fármaco → fecha más reciente con cambios
    for f in fotos:
        for farm in (B.leer(f) or {}).get("cambios") or {}:
            cambiado[farm] = f.stem.replace("suministro-", "")

    def dias(p):
        return (hoy - date.fromisoformat(p["ultima"])).days if p.get("ultima") else None

    farmacos = list((_ultima_foto(slug).get("farmacos") or {}).keys()) or [str(f).lower() for f in _cfg(slug).get("farmacos") or []]
    prio = [p for p in piezas if _prioritaria(slug, p)]
    for p in sorted(prio, key=lambda p: p.get("ultima") or ""):
        mov = [f for f in _menciona(p["texto"], farmacos) if cambiado.get(f) and cambiado[f] > (p.get("ultima") or "")]
        if mov:
            return {**p, "motivo": f"ha cambiado el suministro de {', '.join(mov)} en la AEMPS desde su última revisión"}
    for p in sorted(prio, key=lambda p: p.get("ultima") or ""):
        if dias(p) is None or dias(p) >= CADA_PRIORITARIA:
            return {**p, "motivo": "trata de suministro: se revisa cada semana"}
    for p in sorted((p for p in piezas if p not in prio and _lo_menciona(p) and p.get("ultima")), key=lambda p: p["ultima"]):
        if dias(p) >= CADA_MENCION:
            return {**p, "motivo": f"menciona el suministro de medicamentos: se revisa cada mes (la última, {p['ultima']})"}
    nuevas = [p for p in piezas if not p.get("ultima")]
    if nuevas:
        nuevas.sort(key=lambda p: p.get("actualizado") or "", reverse=True)   # borradores: los tocados hace poco antes
        nuevas.sort(key=lambda p: p["estado"] != "published")                  # (orden estable) y antes, las publicadas
        return {**nuevas[0], "motivo": "aún no se había revisado nunca"}
    p = min(piezas, key=lambda p: p["ultima"])
    return {**p, "motivo": f"es la revisada hace más tiempo ({p['ultima']})"}


def _abierta(slug: str) -> dict | None:
    E = _cargar("hseo_encargos")
    return next((e for e in E.listar(slug, abiertos=True) if e.get("pipeline") == "vigencia"), None)


def dia(slug: str, hoy: date | None = None) -> str:
    """El cron: foto de suministro y la revisión de la pieza que toca. Calla si todo va bien (solo correo)."""
    if "vigencia" not in (C.leer(slug).get("crons") or {}):
        raise Rechazo(f"La vigencia no está activada en {slug} (crons.vigencia)")
    suministro(slug, hoy)
    if _abierta(slug):   # la de ayer sigue en marcha: no se apilan
        return ""
    p = elegir(slug, hoy=hoy)
    if not p:
        return ""
    E = _cargar("hseo_encargos")
    brief = (f"Pieza: {p['titulo']}\nEstado: {'publicada' if p['estado'] == 'published' else 'borrador'}\n"
             f"Por qué hoy: {p['motivo']}")
    E.lanzar(slug, "vigencia", {"url": p["url"]}, brief=brief, quien="cron (vigencia)")
    return ""


# ── lo que la etapa recibe y lo que sale de ella ────────────────────────────────────────────────────────────────────────
def preparar(slug: str, d: Path) -> dict:
    """datos-vigencia.json en el encargo: el texto de hoy de la pieza, el suministro de los fármacos que menciona y la
    revisión anterior (para no repetir lo ya recomendado)."""
    enc = B.leer(d / "encargo.json") or {}
    url = (enc.get("params") or {}).get("url", "")
    p = next((x for x in inventario(slug) if x["url"] == url), None)
    if not p:
        raise Rechazo(f"No encuentro {url} entre las piezas de la web")
    foto = _ultima_foto(slug)
    menc = _menciona(p["texto"], (foto.get("farmacos") or {}).keys())
    anterior = (_registro(slug).get(url) or {})
    previo = ""
    if anterior.get("encargo"):
        f = _cargar("hseo_encargos").carpeta(slug, anterior["encargo"]) / "vigencia.md"
        previo = f.read_text(errors="replace")[:6000] if f.exists() else ""
    datos = {"pieza": {k: p[k] for k in ("url", "titulo", "estado", "actualizado", "texto")},
             "suministro": {"fecha": foto.get("fecha"), "fuente": foto.get("fuente"),
                            "farmacos": {f: foto["farmacos"][f] for f in menc},
                            "cambios": {f: v for f, v in (foto.get("cambios") or {}).items() if f in menc}},
             "revision_anterior": {"fecha": anterior.get("fecha"), "texto": previo} if anterior else None}
    (d / "datos-vigencia.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1))
    return datos


def al_terminar(slug: str, eid: str) -> dict:
    """Anota la revisión y, si hay recomendaciones, manda el correo. Sin recomendaciones no se manda nada."""
    E = _cargar("hseo_encargos")
    d = E.carpeta(slug, eid)
    enc = E.leer(slug, eid)
    url = (enc.get("params") or {}).get("url", "")
    res = B.leer(d / "vigencia.json") or {}
    pieza = (B.leer(d / "datos-vigencia.json") or {}).get("pieza") or {}
    n = int(res.get("recomendaciones") or 0)
    reg = _registro(slug)
    reg[url] = {"fecha": date.today().isoformat(), "encargo": eid, "recomendaciones": n}
    B.escribir(_dir(slug) / "registro.json", reg)
    enviado = None
    md = d / "vigencia.md"
    if n > 0 and md.exists():
        cfg = C.leer(slug)
        titulo = str(pieza.get("titulo") or url)
        estado = "borrador" if pieza.get("estado") == "draft" else "publicado"
        asunto = f"Actualizar «{titulo[:90]}» ({estado}): {n} {'recomendaciones' if n > 1 else 'recomendación'}"
        v = _cfg(slug)
        buzon = str(v.get("buzon") or "").strip()
        para = str(v.get("correo") or "").strip()
        texto = md.read_text(errors="replace").strip() + ("\n\n—\nRevisión automática de vigencia de "
                 f"{cfg.get('nombre') or slug}. Son recomendaciones: el texto no se ha tocado; decides tú qué incorporar.")
        if buzon and para:
            # desde el buzón de la propia web (su MCP): sale de su dirección, la respuesta vuelve a ese buzón y el
            # enviado queda guardado allí, así que no hace falta copia aparte ni pedir que no responda
            try:
                M = _cargar("hseo_mcp")
                pre = M.llamar(slug, v.get("herramienta_previa") or "emdash-buzon__preview_email",
                               {"mailbox": buzon, "to": para, "subject": asunto[:500], "text": texto[:50000]}, escribir=True)
                M.llamar(slug, v.get("herramienta_envio") or "emdash-buzon__send",
                             {"sendToken": pre["sendToken"], "requestId": f"vigencia-{eid}"}, escribir=True)
                enviado = f"buzón {buzon} → {para}"
            except Exception as x:   # noqa: BLE001 — si el buzón falla, sale por el correo del sistema
                fallo = str(x)[:300]
                B.anotar(_dir(slug) / "historial.jsonl", {"ts": B.ahora(), "url": url, "encargo": eid, "buzon_error": fallo})
        if not enviado:
            CO = _cargar("hseo_correo")
            contacto = buzon or CO.contacto(slug)["correo"]
            cuerpo = texto + (f"\nNo respondas a este correo: si quieres comentar algo, escribe a {contacto}." if contacto else "")
            f = CO.encolar(slug, asunto, cuerpo, tipo="vigencia", para=para)
            enviado = str(f) if f else None
            copia = str(v.get("copia") or "").strip()
            if f and copia:   # el servicio de correo manda a un destinatario: la copia sale como otro correo igual
                CO.encolar(slug, f"Copia: {asunto}", cuerpo, tipo="vigencia", para=copia)
    B.anotar(_dir(slug) / "historial.jsonl", {"ts": B.ahora(), "url": url, "encargo": eid, "recomendaciones": n,
                                              "correo": bool(enviado)})
    return {"recomendaciones": n, "correo": enviado}


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(a) == 2 and a[0] == "dia":
            s = dia(a[1])
            if s:
                print(s)
            return 0
        if len(a) == 2 and a[0] == "inventario":
            for p in inventario(a[1]):
                print(f"{'publicada' if p['estado'] == 'published' else 'borrador '}  {p.get('ultima') or 'nunca     '}  {p['url']}")
            return 0
        if len(a) == 2 and a[0] == "suministro":
            f = suministro(a[1])
            print(json.dumps({"fecha": f["fecha"], "activos": {k: sum(x["activo"] for x in v) for k, v in f["farmacos"].items()},
                              "cambios": f["cambios"], "errores": f.get("errores")}, ensure_ascii=False, indent=1))
            return 0
        if len(a) == 2 and a[0] == "elegir":
            p = elegir(a[1])
            print(json.dumps({k: p[k] for k in ("url", "titulo", "estado", "motivo")} if p else None, ensure_ascii=False))
            return 0
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
