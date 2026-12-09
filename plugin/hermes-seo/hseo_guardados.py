"""Los guardados de la persona (X/Twitter y parecidos) como cantera de temas: lo que guarda mientras lee es, casi
siempre, lo que le parece interesante para sus webs. Aquí se quedan, repartidos por web y por tema, para que el radar
y quien escribe tengan de dónde tirar.

Es de la cartera, no de una web: un guardado puede servir a varias webs, a ninguna, o apuntar a una web que aún no
existe. Tres pasos, y ninguno entra en la cuenta de la persona:

  1. Recoger. Alguien con la sesión de la persona abierta (hoy, Claude Code en su navegador) saca la lista y la deja en
     un JSON: [{"url", "autor", "texto", "fecha", "enlaces": […]}]. Aquí no hay contraseñas ni cookies.
  2. Importar. Se añade lo que no estaba (por el id de la URL); lo ya conocido no se toca ni se repite.
  3. Clasificar. Quien tenga modelo (la coordinadora o Claude Code) pide los pendientes, que vienen con la lista de
     webs y a qué se dedica cada una, y devuelve para cada uno: webs, tema, uso y una nota de por qué sirve.

Cada vez que se clasifica se reescribe `clientes/<web>/briefs/guardados.md`, que el radar ya lee (paso de «apuntes»).

  hseo_guardados.py importar <fichero.json> [--origen x]   → {"nuevos", "repetidos", "total"}
  hseo_guardados.py pendientes [--n 40]                   → {"webs": […], "pendientes": […]} para clasificar
  hseo_guardados.py clasificar <fichero.json>             → aplica [{"id", "webs", "tema", "uso", "nota", "web_nueva"}]
  hseo_guardados.py ver [<web>|nuevas|nada]               → lo clasificado, por tema (sin web: el resumen de todo)
  hseo_guardados.py usado <id> <encargo>                  → apunta que ese guardado ya dio una pieza
  hseo_guardados.py reabrir <uso|web:nombre>              → lo clasificado con ese uso (o para esa web) vuelve a pendientes
  hseo_guardados.py sin-hilo [--n 200]                    → [{id, url, autor}] de lo útil que aún no tiene su hilo entero
  hseo_guardados.py hilos <fichero.json>                  → guarda [{id|url, texto, enlaces, tuits}]: el hilo completo
  hseo_guardados.py enlaces [--n 300]                     → resuelve los enlaces acortados (t.co) a su destino real

Lo que vale de un guardado es el texto y los enlaces, no las imágenes. En la lista de guardados X corta los textos
largos y solo enseña un tuit: el hilo entero y sus enlaces se leen después, uno a uno y despacio, solo de lo que se ha
clasificado como útil (`sin-hilo` → `herramientas/x-guardados.js` → `hilos`).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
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
Rechazo = B.Rechazo

USOS = ("articulo", "actualizacion", "referencia", "web-nueva", "nada")
QUE_ES = {"articulo": "da para una pieza nueva", "actualizacion": "sirve para poner al día una pieza que ya existe",
          "referencia": "dato o fuente para citar", "web-nueva": "no encaja en ninguna web de hoy, pero es de un área con interés: se archiva por área",
          "nada": "no sirve para contenido"}
MAX_TEXTO = 4000
MAX_HILO = 30000


def _carpeta() -> Path:
    p = B.home() / "guardados"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _jsonl(p: Path) -> list:
    if not p.is_file():
        return []
    out = []
    for linea in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(linea))
        except ValueError:
            continue
    return out


def _id(url: str) -> str:
    """El id de un guardado sale de su URL: el número del tuit si lo hay; si no, la URL sin adornos."""
    url = str(url or "").strip()
    m = re.search(r"/status(?:es)?/(\d{5,25})", url)
    if m:
        return "x" + m.group(1)
    limpia = re.sub(r"[?#].*$", "", url).rstrip("/").lower()
    limpia = re.sub(r"^https?://(www\.)?", "", limpia)
    if not limpia:
        raise Rechazo("Un guardado sin URL no se puede guardar: no habría forma de volver a él")
    return "u" + re.sub(r"[^a-z0-9]+", "-", limpia)[:80].strip("-")


def todos() -> list:
    return _jsonl(_carpeta() / "guardados.jsonl")


def clasificados() -> dict:
    """{id: última clasificación}; una clasificación posterior sustituye a la anterior."""
    out = {}
    for r in _jsonl(_carpeta() / "clasificados.jsonl"):
        if r.get("id"):
            out[r["id"]] = r
    return out


def usados() -> dict:
    out = {}
    for r in _jsonl(_carpeta() / "usados.jsonl"):
        out.setdefault(r.get("id"), []).append(r.get("encargo"))
    return out


def hilos() -> dict:
    """{id: hilo completo}: el texto de todos los tuits del autor en ese hilo y sus enlaces."""
    out = {}
    for r in _jsonl(_carpeta() / "hilos.jsonl"):
        if r.get("id"):
            out[r["id"]] = r
    return out


def _mapa_enlaces() -> dict:
    return B.leer(_carpeta() / "enlaces.json", {}) or {}


def _acortado(url: str) -> bool:
    return bool(re.match(r"https?://t\.co/\w+", str(url)))


def enlaces_de(g: dict, hs: dict | None = None, mapa: dict | None = None) -> list:
    """Enlaces del guardado y de su hilo, ya con su destino real cuando se ha podido resolver; sin repetir."""
    hs = hilos() if hs is None else hs
    mapa = _mapa_enlaces() if mapa is None else mapa
    out = []
    for e in list(g.get("enlaces") or []) + list((hs.get(g["id"]) or {}).get("enlaces") or []):
        e = mapa.get(e, e)
        if e and e not in out and not re.match(r"https?://(help\.)?(x|twitter)\.com/", e):
            out.append(e)
    return out


def texto_de(g: dict, hs: dict | None = None) -> str:
    hs = hilos() if hs is None else hs
    return (hs.get(g["id"]) or {}).get("texto") or g.get("texto") or ""


def sin_hilo(n: int = 200) -> list:
    """Lo clasificado como útil que aún no tiene su hilo entero: es lo único que merece abrirse tuit a tuit."""
    cl, hs = clasificados(), hilos()
    return [{"id": g["id"], "url": g["url"], "autor": g.get("autor") or ""} for g in todos()
            if g["id"] in cl and cl[g["id"]].get("uso") != "nada" and g["id"] not in hs][:n]


def guardar_hilos(ruta: str) -> dict:
    p = Path(ruta).expanduser()
    if not p.is_file():
        raise Rechazo(f"No encuentro el fichero {p}")
    try:
        filas = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise Rechazo(f"{p.name} no es JSON válido: {e}")
    if not isinstance(filas, list):
        raise Rechazo("Espero una lista: [{id o url, texto, enlaces, tuits}]")
    conocidos = {g["id"] for g in todos()}
    guardados_, ajenos, vacios = 0, 0, 0
    with B.cerrojo("guardados"):
        for f in filas:
            if not isinstance(f, dict):
                continue
            gid = str(f.get("id") or "") or (_id(f["url"]) if f.get("url") else "")
            if gid not in conocidos:
                ajenos += 1
                continue
            texto = str(f.get("texto") or "").strip()
            if not texto:
                vacios += 1   # no se pudo leer (borrado, protegido o límite): se volverá a pedir
                continue
            B.anotar(_carpeta() / "hilos.jsonl", {
                "id": gid, "texto": texto[:MAX_HILO], "tuits": int(f.get("tuits") or 1),
                "enlaces": [str(e) for e in (f.get("enlaces") or []) if str(e).startswith("http")][:30], "ts": B.ahora()})
            guardados_ += 1
    for w in C.listar():
        if (C.carpeta(w) / "briefs" / "guardados.md").is_file():
            escribir_brief(w)
    return {"guardados": guardados_, "vacios": vacios, "ajenos": ajenos, "quedan": len(sin_hilo(100000))}


def resolver_enlaces(n: int = 300) -> dict:
    """Los enlaces de X van acortados (t.co): se piden sin seguir la redirección para saber adónde llevan."""
    import urllib.error
    import urllib.request

    class _NoSeguir(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    abrir = urllib.request.build_opener(_NoSeguir)
    mapa = _mapa_enlaces()
    hs = hilos()
    pendientes_ = []
    for g in todos():
        for e in list(g.get("enlaces") or []) + list((hs.get(g["id"]) or {}).get("enlaces") or []):
            if _acortado(e) and e not in mapa and e not in pendientes_:
                pendientes_.append(e)
    hechos = fallos = 0
    base = os.environ.get("HSEO_URL_TCO", "")
    for e in pendientes_[:n]:
        destino = ""
        try:
            pet = urllib.request.Request(base + e.split("/")[-1] if base else e, method="HEAD",
                                         headers={"User-Agent": "curl/8"})
            abrir.open(pet, timeout=10)
        except urllib.error.HTTPError as err:
            destino = err.headers.get("Location") or ""
        except Exception:
            destino = ""
        if destino.startswith("http"):
            mapa[e] = destino[:500]
            hechos += 1
        else:
            fallos += 1
        if not os.environ.get("HSEO_SIN_PAUSAS"):
            time.sleep(0.3)
    B.escribir(_carpeta() / "enlaces.json", mapa)
    for w in C.listar():
        if (C.carpeta(w) / "briefs" / "guardados.md").is_file():
            escribir_brief(w)
    return {"resueltos": hechos, "sin_resolver": fallos, "quedan": max(0, len(pendientes_) - n)}


def importar(ruta: str, origen: str = "x") -> dict:
    p = Path(ruta).expanduser()
    if not p.is_file():
        raise Rechazo(f"No encuentro el fichero {p}")
    try:
        datos = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise Rechazo(f"{p.name} no es JSON válido: {e}")
    if isinstance(datos, dict):
        datos = datos.get("guardados") or datos.get("items") or []
    if not isinstance(datos, list):
        raise Rechazo("Espero una lista de guardados: [{\"url\", \"autor\", \"texto\", \"fecha\", \"enlaces\"}]")
    with B.cerrojo("guardados"):
        conocidos = {r.get("id") for r in todos()}
        nuevos = repetidos = sin_url = 0
        for d in datos:
            if not isinstance(d, dict) or not str(d.get("url") or "").strip():
                sin_url += 1
                continue
            gid = _id(d["url"])
            if gid in conocidos:
                repetidos += 1
                continue
            conocidos.add(gid)
            enlaces = [str(e) for e in (d.get("enlaces") or []) if str(e).startswith("http")][:10]
            B.anotar(_carpeta() / "guardados.jsonl", {
                "id": gid, "origen": origen, "url": str(d["url"]).strip(), "autor": str(d.get("autor") or "").strip()[:80],
                "texto": str(d.get("texto") or "").strip()[:MAX_TEXTO], "fecha": str(d.get("fecha") or "")[:25],
                "enlaces": enlaces, "recogido": B.ahora()})
            nuevos += 1
    return {"nuevos": nuevos, "repetidos": repetidos, "sin_url": sin_url, "total": len(conocidos)}


def _webs() -> list:
    """Las webs de la cartera con lo justo para decidir si un guardado les toca."""
    out = []
    for slug in C.listar():
        try:
            cfg = C.leer(slug)
        except Exception:
            continue
        neg = cfg.get("negocio") or {}
        out.append({"web": slug, "nombre": cfg.get("nombre") or slug, "dominio": cfg.get("dominio") or "",
                    # el objetivo (clics, ventas) no va: confunde «sirve para posicionar esta web» con «es su tema»
                    "publico": str(neg.get("publico") or "")[:400],
                    "producto": str(neg.get("producto") or "")[:200], "idioma": cfg.get("idioma") or ""})
    return out


def pendientes(n: int = 40) -> dict:
    hechos = clasificados()
    faltan = [g for g in todos() if g["id"] not in hechos]
    hs, mapa = hilos(), _mapa_enlaces()
    temas = {}
    for c in hechos.values():   # los temas que ya existen, para no abrir uno nuevo por cada forma de decir lo mismo
        for w in c.get("webs") or []:
            if c.get("tema") and c["tema"] not in temas.setdefault(w, []):
                temas[w].append(c["tema"])
    areas = sorted({c["web_nueva"] for c in hechos.values() if c.get("uso") == "web-nueva" and c.get("web_nueva")})
    return {"webs": _webs(), "usos": QUE_ES, "temas_ya_usados": temas, "areas_sin_web_ya_usadas": areas, "quedan": len(faltan),
            "pendientes": [{"id": g["id"], "url": g["url"], "autor": g.get("autor"), "fecha": g.get("fecha"),
                            "texto": texto_de(g, hs)[:6000], "enlaces": enlaces_de(g, hs, mapa)} for g in faltan[:n]],
            "como": "Devuelve una lista [{id, webs: [nombres cortos; vacío si a ninguna], tema: 2-5 palabras, uso, "
                    "nota: una frase de por qué sirve, web_nueva: área general a la que pertenece (solo con uso web-nueva)}] "
                    "y pásala a «clasificar». Un guardado puede ir a varias webs. Lo personal o lo que no da para "
                    "contenido va con uso «nada». No inventes lo que el texto no dice."}


def clasificar(ruta: str, quien: str = "") -> dict:
    p = Path(ruta).expanduser()
    if not p.is_file():
        raise Rechazo(f"No encuentro el fichero {p}")
    try:
        filas = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise Rechazo(f"{p.name} no es JSON válido: {e}")
    if not isinstance(filas, list):
        raise Rechazo("Espero una lista: [{id, webs, tema, uso, nota, web_nueva}]")
    conocidos = {g["id"] for g in todos()}
    webs = set(C.listar())
    errores, buenas = [], []
    for i, f in enumerate(filas, 1):
        if not isinstance(f, dict):
            errores.append(f"fila {i}: no es un objeto"); continue
        gid, uso = str(f.get("id") or ""), str(f.get("uso") or "")
        destino = [str(w) for w in (f.get("webs") or [])]
        if gid not in conocidos:
            errores.append(f"fila {i}: no hay ningún guardado «{gid}»"); continue
        if uso not in USOS:
            errores.append(f"{gid}: uso «{uso}» no vale ({', '.join(USOS)})"); continue
        ajenas = [w for w in destino if w not in webs]
        if ajenas:
            errores.append(f"{gid}: no existe la web {', '.join(ajenas)}"); continue
        if uso in ("articulo", "actualizacion", "referencia") and not destino:
            errores.append(f"{gid}: con uso «{uso}» hay que decir para qué web"); continue
        if uso == "web-nueva" and not str(f.get("web_nueva") or "").strip():
            errores.append(f"{gid}: con uso «web-nueva» hay que decir de qué iría esa web"); continue
        if uso != "nada" and not str(f.get("tema") or "").strip():
            errores.append(f"{gid}: falta el tema"); continue
        buenas.append({"id": gid, "webs": destino, "tema": str(f.get("tema") or "").strip()[:60], "uso": uso,
                       "nota": str(f.get("nota") or "").strip()[:300],
                       "web_nueva": str(f.get("web_nueva") or "").strip()[:80]})
    if errores:   # todo o nada: una clasificación a medias es peor que ninguna
        raise Rechazo("No se ha guardado nada. " + " · ".join(errores[:8]) + (f" (y {len(errores) - 8} más)" if len(errores) > 8 else ""))
    antes = clasificados()
    with B.cerrojo("guardados"):
        for b in buenas:
            B.anotar(_carpeta() / "clasificados.jsonl", {**b, "ts": B.ahora(), "quien": quien})
    tocadas = sorted({w for b in buenas for w in b["webs"]})
    # la web que pierde un guardado al reclasificar también se reescribe, o su brief seguiría enseñándolo
    perdidas = {w for b in buenas for w in (antes.get(b["id"]) or {}).get("webs") or [] if w in webs}
    for w in sorted(set(tocadas) | perdidas):
        escribir_brief(w)
    return {"clasificados": len(buenas), "webs": tocadas, "quedan": pendientes(0)["quedan"]}


def reabrir(uso: str) -> int:
    """Devuelve a «pendientes» todo lo clasificado con ese uso (para repetirlo con un criterio mejor)."""
    web = uso[4:] if uso.startswith("web:") else ""
    if web:
        C.leer(web)
    elif uso not in USOS:
        raise Rechazo(f"uso «{uso}» no vale ({', '.join(USOS)}, o web:<nombre corto>)")
    with B.cerrojo("guardados"):
        vigentes = clasificados()
        fuera = {i for i, c in vigentes.items() if (web in (c.get("webs") or []) if web else c.get("uso") == uso)}
        p = _carpeta() / "clasificados.jsonl"
        if fuera:
            p.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for i, c in vigentes.items() if i not in fuera),
                         encoding="utf-8")
    for w in C.listar():
        if (C.carpeta(w) / "briefs" / "guardados.md").is_file():
            escribir_brief(w)
    return len(fuera)


def de_web(slug: str) -> list:
    """Guardados clasificados para una web, con su clasificación y si ya dieron una pieza."""
    cl, us, hs, mapa = clasificados(), usados(), hilos(), _mapa_enlaces()
    out = []
    for g in todos():
        c = cl.get(g["id"])
        if c and slug in (c.get("webs") or []) and c.get("uso") != "nada":
            out.append({**g, **{k: c.get(k) for k in ("tema", "uso", "nota")}, "usado_en": us.get(g["id"], []),
                        "enlaces": enlaces_de(g, hs, mapa), "tuits": (hs.get(g["id"]) or {}).get("tuits", 0)})
    return out


def _por_tema(filas: list) -> dict:
    out = {}
    for f in filas:
        out.setdefault(f.get("tema") or "sin tema", []).append(f)
    return dict(sorted(out.items(), key=lambda kv: (-len(kv[1]), kv[0])))


def _linea(f: dict) -> str:
    texto = re.sub(r"\s+", " ", f.get("texto") or "")[:220]
    extra = f" · enlaces: {', '.join(f['enlaces'][:5])}" if f.get("enlaces") else ""
    if (f.get("tuits") or 0) > 1:
        extra += f" · hilo de {f['tuits']} tuits (texto entero: hseo guardados texto {f['id']})"
    usado = f" · ya usado en {', '.join(x for x in f['usado_en'] if x)}" if f.get("usado_en") else ""
    return (f"- [{f.get('uso')}] {f.get('nota') or texto} — {f.get('autor') or 'sin autor'}"
            f"{' (' + f['fecha'][:10] + ')' if f.get('fecha') else ''} · {f.get('url')}{extra}{usado}")


def escribir_brief(slug: str) -> Path:
    """`briefs/guardados.md` de la web: lo que el radar lee como pistas de la persona."""
    filas = de_web(slug)
    p = C.carpeta(slug) / "briefs" / "guardados.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    lineas = ["# Guardados de la persona para esta web", "",
              "Lo que la persona guardó mientras leía y se ha clasificado para esta web. Son pistas con ventaja: ya le "
              "parecieron interesantes. No son hechos verificados: antes de usar uno, abre la fuente original y "
              "comprueba la demanda como con cualquier otra idea. Lo marcado «ya usado» no se propone otra vez.", ""]
    for tema, grupo in _por_tema(filas).items():
        lineas.append(f"## {tema} ({len(grupo)})")
        lineas += [_linea(f) for f in grupo]
        lineas.append("")
    if not filas:
        lineas.append("Aún no hay ninguno.")
    p.write_text("\n".join(lineas).rstrip() + "\n", encoding="utf-8")
    return p


def texto(gid: str) -> str:
    """Un guardado entero: el hilo completo si se leyó, sus enlaces ya resueltos y cómo se clasificó."""
    g = next((x for x in todos() if x["id"] == gid), None)
    if not g:
        raise Rechazo(f"No hay ningún guardado «{gid}»")
    c = clasificados().get(gid) or {}
    h = hilos().get(gid) or {}
    cab = [f"{g.get('autor') or 'sin autor'} · {g.get('fecha', '')[:10]} · {g['url']}",
           f"Clasificado: {c.get('uso', 'sin clasificar')} · {', '.join(c.get('webs') or []) or c.get('web_nueva') or '—'} · {c.get('tema', '')}",
           f"Hilo de {h['tuits']} tuits" if h else "Solo el tuit guardado (el hilo no se ha leído)", ""]
    enl = enlaces_de(g)
    return "\n".join(cab) + texto_de(g) + ("\n\nEnlaces:\n" + "\n".join(f"- {e}" for e in enl) if enl else "")


def usado(gid: str, encargo: str) -> str:
    if gid not in {g["id"] for g in todos()}:
        raise Rechazo(f"No hay ningún guardado «{gid}»")
    B.anotar(_carpeta() / "usados.jsonl", {"id": gid, "encargo": encargo, "ts": B.ahora()})
    for w in (clasificados().get(gid) or {}).get("webs") or []:
        escribir_brief(w)
    return f"✅ {gid} apuntado como usado en {encargo}"


def ver(que: str = "") -> str:
    cl = clasificados()
    tod = todos()
    if not que:
        por_web, nuevas, nada = {}, 0, 0
        for g in tod:
            c = cl.get(g["id"])
            if not c:
                continue
            if c.get("uso") == "nada":
                nada += 1
            elif c.get("uso") == "web-nueva":
                nuevas += 1
            for w in c.get("webs") or []:
                por_web[w] = por_web.get(w, 0) + 1
        lineas = [f"🔖 Guardados: {len(tod)} · clasificados {len(cl)} · sin clasificar {len([g for g in tod if g['id'] not in cl])}"]
        lineas += [f"  {w}: {n}" for w, n in sorted(por_web.items(), key=lambda kv: -kv[1])]
        lineas += [f"  ideas para webs nuevas: {nuevas}", f"  sin uso para contenido: {nada}"]
        return "\n".join(lineas)
    if que in ("nuevas", "nada"):
        uso = "web-nueva" if que == "nuevas" else "nada"
        hs, mapa = hilos(), _mapa_enlaces()
        filas = [{**g, **cl[g["id"]], "usado_en": [], "enlaces": enlaces_de(g, hs, mapa),
                  "tuits": (hs.get(g["id"]) or {}).get("tuits", 0)} for g in tod if g["id"] in cl and cl[g["id"]].get("uso") == uso]
        if que == "nuevas":
            for f in filas:
                f["tema"] = f.get("web_nueva") or f.get("tema")
        titulo = "Ideas para webs nuevas" if que == "nuevas" else "Sin uso para contenido"
    else:
        C.leer(que)
        filas, titulo = de_web(que), f"Guardados para {que}"
    if not filas:
        return f"{titulo}: ninguno."
    out = [f"🔖 {titulo}: {len(filas)}"]
    for tema, grupo in _por_tema(filas).items():
        out.append(f"\n{tema} ({len(grupo)})")
        out += [_linea(f) for f in grupo]
    return "\n".join(out)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if a[:1] == ["importar"] and len(a) >= 2:
            origen = a[a.index("--origen") + 1] if "--origen" in a else "x"
            print(json.dumps(importar(a[1], origen), ensure_ascii=False))
        elif a[:1] == ["pendientes"]:
            n = int(a[a.index("--n") + 1]) if "--n" in a else 40
            print(json.dumps(pendientes(n), ensure_ascii=False, indent=1))
        elif a[:1] == ["clasificar"] and len(a) >= 2:
            print(json.dumps(clasificar(a[1]), ensure_ascii=False))
        elif a[:1] == ["sin-hilo"]:
            n = int(a[a.index("--n") + 1]) if "--n" in a else 200
            print(json.dumps(sin_hilo(n), ensure_ascii=False))
        elif a[:1] == ["hilos"] and len(a) >= 2:
            print(json.dumps(guardar_hilos(a[1]), ensure_ascii=False))
        elif a[:1] == ["enlaces"]:
            n = int(a[a.index("--n") + 1]) if "--n" in a else 300
            print(json.dumps(resolver_enlaces(n), ensure_ascii=False))
        elif a[:1] == ["texto"] and len(a) == 2:
            print(texto(a[1]))
        elif a[:1] == ["reabrir"] and len(a) == 2:
            print(f"↩️ {reabrir(a[1])} guardados vuelven a pendientes")
        elif a[:1] == ["usado"] and len(a) == 3:
            print(usado(a[1], a[2]))
        elif a[:1] == ["ver"]:
            print(ver(a[1] if len(a) > 1 else ""))
        else:
            print(__doc__)
            return 2
    except Rechazo as e:
        print(f"⛔ {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
