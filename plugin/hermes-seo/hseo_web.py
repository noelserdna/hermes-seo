"""La web tal como está publicada, mirada cada día sin modelo: foto de sus páginas, deriva y cifras que ya no valen.

  clientes/<web>/datos/web/<fecha>.json     la foto del día: por URL del sitemap, estado HTTP, si se puede indexar
                                            (noindex en meta o cabecera), canónica, título, meta, H1, hreflang y los
                                            valores viejos de hechos.json que enseña
  clientes/<web>/datos/web/referencia.json  cómo estaba cada página la última vez que se dio por buena
  clientes/<web>/datos/web/hallazgos.json   lo que hay que contar hoy, con gravedad (de aquí salen las señales)

  hseo_web.py foto <web> [--max N] [--sin-esperar] [--callado]   saca la foto, la compara y guarda los hallazgos
  hseo_web.py ver <web> [--json]         el informe de la última foto, por gravedad
  hseo_web.py deriva <web> [--json]      solo lo que ha cambiado sin que lo cambiáramos nosotros
  hseo_web.py cifras <web> [--json]      valores viejos de los hechos, contados por URL
  hseo_web.py aceptar <web> <url>… | --todo   da por bueno lo que hay ahora (deja de avisar de ese cambio)
  hseo_web.py senales <web> [--json]     las señales que leen el estado, el parte y la vigilancia

Deriva (se compara con la referencia, no con ayer: un noindex que sigue puesto se sigue contando hasta que se quita
o alguien lo acepta):
  · grave: aparece noindex, la canónica cambia a otra página o desaparece, se pierde el título o el H1, una página
    que respondía 200 pasa a 4xx/5xx; y, en las webs con varios idiomas, hreflang roto o perdido en una página clave.
  · aviso: cambia el título o el H1, o una URL sale del sitemap, sin un cambio nuestro que lo explique. A los
    DIAS_AVISO días se da por bueno solo.
  · silencios: lo que figura en cambios.jsonl de las últimas 48 h es «esperado» y no avisa; con el espejo activo
    (auditoria.espejo, o la política «antes de publicar» de la web) ese día no se compara; lo grave se vuelve a mirar
    a los 60 s y un fallo de red no es deriva.

Además, sobre la foto (funciones puras): sitemap() —URL del sitemap que no responden 200, redirigen o llevan noindex, `lastmod`
ausente, futuro o idéntico en casi todas, meta repetida o igual al título—, inventadas() —una dirección que no existe
tiene que dar 404 o 410— e idiomas() —hreflang roto—. Y cifras(): los valores viejos de hechos.json (hseo_hechos)
que siguen publicados, por URL.

De cliente.json lee, todo opcional: auditoria.max_paginas (150), auditoria.sitemap (o indexacion.sitemap; si no, los
de robots.txt y los nombres habituales), auditoria.paginas_clave (rutas o URL; la portada lo es siempre),
auditoria.espejo {"cabecera": "server", "contiene": "Netlify"} e idiomas.

«¿Está de verdad en la web?» lo decide hseo_publicacion.comprobar_publicado (la única comprobación del plugin); aquí
solo se guarda lo que ve. Para otros módulos: senales(slug) → [{gravedad, linea, orden, toca_a}] (no sale a la red).
"""
from __future__ import annotations

import concurrent.futures as cf
import copy
import html
import importlib.util
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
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
HE = _cargar("hseo_hechos")
PUB = _cargar("hseo_publicacion")
Rechazo = B.Rechazo

MAX_PAGINAS = 150      # páginas por foto (auditoria.max_paginas lo cambia)
MAX_SITEMAPS = 40      # ficheros de sitemap que se siguen
HILOS = 4
ESPERA_GRAVE = 60      # segundos antes de volver a mirar lo grave (un fallo que no se repite no es deriva)
HORAS_ESPERADO = 48    # un cambio nuestro publicado hace menos de esto explica lo que cambie en su página
DIAS_AVISO = 7         # un cambio que solo es aviso se da por bueno a los 7 días
DIAS_SIN_FOTO = 3      # sin hallazgos más recientes que esto, la web está «sin comprobar» (el espejo tapa fines de semana)
CONSERVAR = 60         # fotos que se guardan
GRAVEDADES = ("grave", "aviso", "info")
TITULOS = {"grave": "Grave", "aviso": "Avisos", "info": "Informativo"}


# ── direcciones ─────────────────────────────────────────────────────────────────────────────────────────────────────
def carpeta(slug: str) -> Path:
    return C.carpeta(slug) / "datos" / "web"


def _clave(u: str) -> tuple:
    """La misma regla que hseo_publicacion._misma_pagina: sin http/https, «www.», barra final ni parámetros."""
    p = urllib.parse.urlsplit(str(u).strip())
    return (p.hostname or "").lower().removeprefix("www."), (p.path or "/").rstrip("/") or "/"


def _ruta(u: str) -> str:
    return urllib.parse.urlsplit(str(u)).path or "/"


def _corto(s, n: int = 70) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _claves(cfg: dict, sitio: str) -> set:
    """Las páginas clave: la portada y auditoria.paginas_clave (rutas o URL)."""
    lista = (cfg.get("auditoria") or {}).get("paginas_clave") or []
    return {_clave(sitio + "/")} | {_clave(urllib.parse.urljoin(sitio + "/", str(x))) for x in lista if str(x).strip()}


# ── leer una página ─────────────────────────────────────────────────────────────────────────────────────────────────
_BLOQUE = {"p", "div", "li", "br", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header",
           "footer", "nav", "aside", "main", "ul", "ol", "table", "blockquote", "figcaption", "dt", "dd", "pre", "title"}
_OCULTO = {"script", "style", "noscript", "template", "svg"}


class _Pagina(HTMLParser):
    """Lo que la foto guarda de un HTML, y su texto visible (para buscar los hechos)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titulo, self.meta, self.canonica = "", "", ""
        self.robots, self.h1, self.hreflang, self.jsonld = [], [], {}, []
        self._en, self._oculto, self._ld, self.texto = "", 0, False, []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "title" and not self.titulo:
            self._en = "title"
        elif tag == "h1":
            self._en = "h1"
            self.h1.append("")
        elif tag == "meta":
            nombre = a.get("name", "").lower()
            if nombre == "description" and not self.meta:
                self.meta = " ".join(a.get("content", "").split())
            elif nombre in ("robots", "googlebot"):
                self.robots.append(a.get("content", "").lower())
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel and not self.canonica:
                self.canonica = a.get("href", "").strip()
            elif "alternate" in rel and a.get("hreflang") and a.get("href"):
                self.hreflang.setdefault(a["hreflang"].strip().lower(), a["href"].strip())
        elif tag == "script" and "ld+json" in a.get("type", "").lower():
            self._ld = True
            self.jsonld.append("")
        if tag in _OCULTO:
            self._oculto += 1
        if tag in _BLOQUE:
            self.texto.append("\n")

    def handle_endtag(self, tag):
        if tag in ("title", "h1") and self._en == tag:
            self._en = ""
        if tag == "script":
            self._ld = False
        if tag in _OCULTO and self._oculto:
            self._oculto -= 1
        if tag in _BLOQUE:
            self.texto.append("\n")

    def handle_data(self, data):
        if self._ld and self.jsonld:
            self.jsonld[-1] += data
        elif self._en == "title":
            self.titulo += data
        elif not self._oculto:
            if self._en == "h1" and self.h1:
                self.h1[-1] += data
            self.texto.append(data)


def _hreflang_cabecera(link: str) -> dict:
    """hreflang de una cabecera Link: <url>; rel="alternate"; hreflang="en"."""
    out = {}
    for url, params in re.findall(r"<([^>]*)>([^<]*)", link or ""):
        m = re.search(r'hreflang\s*=\s*"?([^";,\s]+)', params, re.I)
        if m and "alternate" in params.lower():
            out.setdefault(m.group(1).lower(), url.strip())
    return out


def _texto_visible(trozos: list) -> str:
    lineas = (" ".join(l.split()) for l in "".join(trozos).split("\n"))
    return "\n".join(l for l in lineas if l)


def ficha(url: str, r: dict, hechos: list | None = None, extra: dict | None = None) -> dict:
    """La ficha de una página en la foto, a partir de lo que devolvió el lector ({estado, url_final, cabeceras, html}).
    Si se puede indexar y si la canónica es suya lo dice hseo_publicacion.comprobar_publicado."""
    r = r or {}
    estado = int(r.get("estado") or 0)
    f = {"estado": estado}
    if not estado:
        f["error"] = str(r.get("error") or "")[:120]
        return f
    final = str(r.get("url_final") or url)
    if final != url:
        f["url_final"] = final
    cab = {str(k).lower(): str(v) for k, v in (r.get("cabeceras") or {}).items()}
    visto = PUB.comprobar_publicado([url], None, lambda _u: {**r, "cabeceras": cab})["paginas"]
    problemas = visto[0]["problemas"] if visto else []
    pg = _Pagina()
    if estado == 200:
        try:
            pg.feed(str(r.get("html") or ""))
        except Exception:   # noqa: BLE001  un HTML roto no tumba la foto
            pass
    noindex = next(("cabecera" if "X-Robots-Tag" in p else "meta" for p in problemas if "noindex" in p), "")
    if not noindex and estado == 200:   # «none» equivale a noindex, nofollow
        if re.search(r"\bnone\b", cab.get("x-robots-tag", "").lower()):
            noindex = "cabecera"
        elif any(re.search(r"\bnone\b", x) for x in pg.robots):
            noindex = "meta"
    hreflang = dict(pg.hreflang)
    for k, v in list(_hreflang_cabecera(cab.get("link", "")).items()) + list(((extra or {}).get("hreflang") or {}).items()):
        hreflang.setdefault(k, v)
    f.update({
        "indexable": estado == 200 and not noindex,
        "noindex": noindex,
        "canonica": urllib.parse.urljoin(final, pg.canonica) if pg.canonica else "",
        "canonica_propia": not any("canónica" in p for p in problemas),
        "titulo": " ".join(pg.titulo.split()),
        "meta": pg.meta,
        "h1": [t for t in (" ".join(x.split()) for x in pg.h1) if t],
        "hreflang": {k: urllib.parse.urljoin(final, v) for k, v in sorted(hreflang.items())},
        "lastmod": str((extra or {}).get("lastmod") or ""),
        "problemas": problemas,
    })
    if hechos and estado == 200:
        texto = "\n".join([f["titulo"], f["meta"], _texto_visible(pg.texto)] + pg.jsonld)
        f["hechos"] = _hechos_en(texto, hechos, url)
    return f


def _hechos_en(texto: str, hechos: list, url: str) -> list:
    return [{"hecho": x["hecho"], "codigo": x["codigo"], "encontrado": x["encontrado"], "detalle": x["detalle"]}
            for x in HE.buscar_viejos(texto, hechos, [url, _ruta(url)])]


# ── sitemap ─────────────────────────────────────────────────────────────────────────────────────────────────────────
_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", re.I)


def _leer(lector, url: str) -> dict:
    try:
        return lector(url) or {}
    except Exception as e:   # noqa: BLE001  mirar nunca frena
        return {"estado": 0, "error": str(e)[:120]}


def leer_sitemap(inicios, lector, limite: int = MAX_SITEMAPS) -> dict:
    """{"urls": {loc: {"lastmod", "hreflang"}}, "leidos": [sitemaps que respondieron con URL]} siguiendo los índices."""
    pend, vistos, urls, leidos = list(inicios), set(), {}, []
    while pend and len(vistos) < limite:
        u = pend.pop(0)
        if u in vistos:
            continue
        vistos.add(u)
        r = _leer(lector, u)
        xml = str(r.get("html") or "") if r.get("estado") == 200 else ""
        if "<loc" not in xml.lower():
            continue
        if "<sitemapindex" in xml.lower():
            pend += [html.unescape(x) for x in _LOC.findall(xml)]
            continue
        leidos.append(u)
        bloques = re.findall(r"<url\b[^>]*>(.*?)</url>", xml, re.S | re.I) or [f"<loc>{x}</loc>" for x in _LOC.findall(xml)]
        for b in bloques:
            m = _LOC.search(b)
            if not m:
                continue
            lm = re.search(r"<lastmod>\s*([^<\s]+)", b, re.I)
            alt = {}
            for e in re.findall(r"<xhtml:link\b[^>]*>", b, re.I):
                if PUB._atributo(e, "hreflang") and PUB._atributo(e, "href"):
                    alt.setdefault(PUB._atributo(e, "hreflang").lower(), PUB._atributo(e, "href"))
            urls.setdefault(html.unescape(m.group(1)), {"lastmod": lm.group(1) if lm else "", "hreflang": alt})
    return {"urls": urls, "leidos": leidos}


def _sitemaps_de(cfg: dict, sitio: str, lector) -> list:
    dado = (cfg.get("auditoria") or {}).get("sitemap") or (cfg.get("indexacion") or {}).get("sitemap")
    if dado:
        return [str(x) for x in (dado if isinstance(dado, list) else [dado])]
    r = _leer(lector, f"{sitio}/robots.txt")
    robots = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", str(r.get("html") or "")) if r.get("estado") == 200 else []
    return list(dict.fromkeys(robots + [f"{sitio}/sitemap-index.xml", f"{sitio}/sitemap.xml", f"{sitio}/sitemap_index.xml"]))


def urls_inventadas(sitio: str, idiomas=(), principal: str = "") -> list:
    """Direcciones que no existen: una en la raíz y una por prefijo de idioma. Deben dar 404 o 410."""
    azar = secrets.token_hex(6)
    sitio = sitio.rstrip("/")
    return [f"{sitio}/hseo-{azar}"] + [f"{sitio}/{i}/hseo-{azar}" for i in idiomas or [] if i and i != principal]


# ── comprobaciones sobre la foto (puras) ────────────────────────────────────────────────────────────────────────────
def _h(gravedad: str, clase: str, codigo: str, url: str, linea: str, **extra) -> dict:
    return {"gravedad": gravedad, "clase": clase, "codigo": codigo, "url": url, "linea": linea, **extra}


def avisos_lastmod(lastmods: dict, hoy: str = "") -> list:
    """Lo raro de los `lastmod` de un sitemap ({url: lastmod}): textos en claro, o []. Lo usa también auditoria-web."""
    hoy = hoy or date.today().isoformat()
    total = len(lastmods)
    if not total:
        return []
    out = []
    con = {u: str(v)[:10] for u, v in lastmods.items() if v}
    if len(con) < total:
        out.append("ninguna URL del sitemap lleva fecha de cambio (lastmod)" if not con
                   else f"{total - len(con)} de {total} URL del sitemap no llevan fecha de cambio (lastmod)")
    futuras = sorted(u for u, v in con.items() if v > (date.fromisoformat(hoy) + timedelta(days=1)).isoformat())
    if futuras:
        out.append(f"{len(futuras)} URL del sitemap llevan una fecha de cambio futura (p. ej. {_ruta(futuras[0])}: {con[futuras[0]]})")
    if len(con) >= 10:
        dia, n = Counter(con.values()).most_common(1)[0]
        if n / len(con) >= 0.9:
            out.append(f"{n} de {len(con)} URL del sitemap llevan la misma fecha de cambio ({dia}): Google deja de fiarse de ella")
    return out


def sitemap(foto: dict, hoy: str = "") -> list:
    """Lo que está mal en el sitemap y en la plantilla, visto en la foto."""
    out, pag = [], foto.get("paginas") or {}
    for u, p in sorted(pag.items()):
        e = p.get("estado")
        if e and e != 200:
            out.append(_h("aviso", "sitemap", "sitemap-no-200", u, f"{_ruta(u)} está en el sitemap y responde {e}"))
        elif e == 200 and p.get("url_final") and p["url_final"] != u:
            out.append(_h("aviso", "sitemap", "sitemap-redirige", u,
                          f"{_ruta(u)} está en el sitemap y redirige a {p['url_final']}: el sitemap debe llevar la dirección final"))
        if e == 200 and p.get("noindex"):
            out.append(_h("aviso", "sitemap", "sitemap-noindex", u,
                          f"{_ruta(u)} está en el sitemap y pide que no se indexe (noindex en la {p['noindex']}): sobra una de las dos cosas"))
    lm = {u: (p.get("lastmod") or "") for u, p in pag.items()}
    out += [_h("info", "sitemap", "lastmod", "", t[0].upper() + t[1:]) for t in avisos_lastmod(lm, hoy or foto.get("fecha") or "")]
    metas = Counter(p.get("meta") for p in pag.values() if p.get("estado") == 200 and p.get("meta"))
    for meta, n in sorted(metas.items(), key=lambda kv: -kv[1]):
        if n >= 3:
            ej = next(u for u, p in sorted(pag.items()) if p.get("meta") == meta)
            out.append(_h("info", "sitemap", "meta-repetida", ej, f"{n} páginas comparten la misma descripción («{_corto(meta, 50)}»)"))
    iguales = sorted(u for u, p in pag.items() if p.get("estado") == 200 and p.get("meta") and p["meta"] == p.get("titulo"))
    if iguales:
        out.append(_h("info", "sitemap", "meta-igual-titulo", iguales[0],
                      f"{len(iguales)} página(s) usan el título como descripción (p. ej. {_ruta(iguales[0])})"))
    return out


def inventadas(foto: dict) -> list:
    """Una dirección que no existe tiene que dar 404 o 410; si da 200 o redirige, Google ve «páginas» que no lo son."""
    out = []
    for x in foto.get("inventadas") or []:
        e = x.get("estado")
        if e and e not in (404, 410):
            adonde = f" (acaba en {x['url_final']})" if x.get("url_final") and x["url_final"] != x.get("url") else ""
            out.append(_h("aviso", "sitemap", "inventada", x.get("url", ""),
                          f"Una dirección que no existe ({_ruta(x.get('url', ''))}) responde {e} en vez de 404{adonde}"))
    return out


def idiomas(foto: dict, claves=()) -> list:
    """hreflang roto: apunta a una página que da error o que no se puede indexar, o la otra página no devuelve el
    enlace. Solo se juzga contra páginas que están en la foto. Grave en una página clave; si no, informativo."""
    pag = foto.get("paginas") or {}
    por_clave = {_clave(u): (u, p) for u, p in pag.items()}
    out = []
    for u, p in sorted(pag.items()):
        if p.get("estado") != 200 or not p.get("hreflang"):
            continue
        motivos = []
        for lang, dest in p["hreflang"].items():
            if lang == "x-default" or _clave(dest) == _clave(u) or _clave(dest) not in por_clave:
                continue
            _du, d = por_clave[_clave(dest)]
            if d.get("estado") and d["estado"] != 200:
                motivos.append(f"su versión «{lang}» ({_ruta(dest)}) responde {d['estado']}")
            elif d.get("noindex"):
                motivos.append(f"su versión «{lang}» ({_ruta(dest)}) no se puede indexar")
            elif d.get("estado") == 200 and not any(_clave(v) == _clave(u) for v in (d.get("hreflang") or {}).values()):
                motivos.append(f"su versión «{lang}» ({_ruta(dest)}) no la enlaza de vuelta")
        if motivos:
            out.append(_h("grave" if _clave(u) in claves else "info", "idiomas", "hreflang-roto", u,
                          f"{_ruta(u)} tiene mal el enlace entre idiomas (hreflang): " + "; ".join(motivos)))
    return out


def cifras(foto: dict) -> dict:
    """Valores viejos de los hechos en la web publicada, por URL:
    {url: {"viejos": n, "distintos": n, "encontrados": [textos], "hechos": [ids]}} (solo las URL con alguno).
    «viejos» son valores de `valores_viejos` (seguro); «distintos», aciertos del patrón con otro valor (a comprobar)."""
    out = {}
    paginas = dict(foto.get("paginas") or {})
    if (foto.get("llms") or {}).get("hechos"):
        paginas[f"{str(foto.get('sitio') or '').rstrip('/')}/llms.txt"] = foto["llms"]
    for u, p in sorted(paginas.items()):
        hs = p.get("hechos") or []
        if not hs:
            continue
        viejos = [x for x in hs if x.get("codigo") == "hecho-viejo"]
        out[u] = {"viejos": len(viejos), "distintos": len(hs) - len(viejos),
                  "encontrados": list(dict.fromkeys(x.get("encontrado", "") for x in viejos or hs)),
                  "hechos": list(dict.fromkeys(x.get("hecho", "") for x in hs))}
    return out


def _hallazgos_cifras(foto: dict, claves=()) -> list:
    out = []
    for u, c in cifras(foto).items():
        vistos = ", ".join(f"«{x}»" for x in c["encontrados"][:3])
        if c["viejos"]:
            out.append(_h("grave" if _clave(u) in claves else "aviso", "cifras", "hecho-viejo", u,
                          f"{_ruta(u)} sigue diciendo un dato que ya no vale: {vistos}", veces=c["viejos"], hechos=c["hechos"]))
        else:
            out.append(_h("info", "cifras", "hecho-distinto", u,
                          f"{_ruta(u)} da una cifra distinta de la vigente ({vistos}): comprobar que habla de otra cosa",
                          veces=c["distintos"], hechos=c["hechos"]))
    return out


# ── deriva ──────────────────────────────────────────────────────────────────────────────────────────────────────────
CAMPOS = ("estado", "noindex", "canonica", "titulo", "h1", "hreflang")


def _valor(p: dict, campo: str):
    if campo == "h1":
        return " · ".join(p.get("h1") or []) if isinstance(p.get("h1"), list) else str(p.get("h1") or "")
    if campo == "hreflang":
        return dict(p.get("hreflang") or {})
    if campo == "estado":
        return int(p.get("estado") or 0)
    return p.get(campo) or ""


def _de_referencia(p: dict) -> dict:
    return {c: _valor(p, c) for c in CAMPOS}


def _dif(u: str, antes: dict, p: dict, clave: bool, varios_idiomas: bool) -> list:
    """Lo que ha cambiado a peor (o sin explicación) en una página: [(campo, hallazgo)]."""
    r, hoy = _ruta(u), _de_referencia(p)
    if hoy["estado"] != 200:
        if antes.get("estado") == 200:
            return [("estado", _h("grave", "deriva", "estado", u, f"{r} respondía bien y ahora da error {hoy['estado']}"))]
        return []
    if antes.get("estado") != 200:
        return []   # no estaba bien y ahora responde: se toma lo de hoy
    out = []
    if hoy["noindex"] and not antes.get("noindex"):
        out.append(("noindex", _h("grave", "deriva", "noindex", u,
                                  f"{r} ha dejado de poder salir en Google: ahora pide que no se indexe (noindex en la {hoy['noindex']})")))
    a, b = antes.get("canonica") or "", hoy["canonica"]
    if a and not b:
        out.append(("canonica", _h("grave", "deriva", "canonica", u, f"{r} ha perdido su dirección canónica (era {a})")))
    elif a and _clave(a) != _clave(b):
        out.append(("canonica", _h("grave", "deriva", "canonica", u,
                                   f"{r} dice ahora que su dirección buena es otra: {b} (antes, {a})")))
    for campo, nombre in (("titulo", "título"), ("h1", "titular (H1)")):
        a, b = antes.get(campo) or "", hoy[campo]
        if a and not b:
            out.append((campo, _h("grave", "deriva", f"{campo}-perdido", u, f"{r} se ha quedado sin {nombre} (era «{_corto(a)}»)")))
        elif a and a != b:
            out.append((campo, _h("aviso", "deriva", campo, u,
                                  f"{r} ha cambiado de {nombre} sin un cambio nuestro que lo explique: «{_corto(a)}» → «{_corto(b)}»")))
    if varios_idiomas and antes.get("hreflang") and not hoy["hreflang"]:
        out.append(("hreflang", _h("grave" if clave else "info", "deriva", "hreflang-perdido", u,
                                   f"{r} ha perdido los enlaces a sus otros idiomas (hreflang)")))
    return out


def deriva(antes: dict, hoy: dict, esperadas=(), claves=(), varios_idiomas: bool = False) -> list:
    """Función pura: lo que ha cambiado entre dos juegos de páginas ({url: ficha}) sin que lo explique un cambio
    nuestro. `esperadas`: URL (o sus claves) de cambios.jsonl recientes. Una página que no se pudo leer (estado 0)
    no cuenta. No mira qué sale del sitemap (eso necesita la lista entera: lo hace comparar())."""
    esperadas = {x if isinstance(x, tuple) else _clave(x) for x in esperadas or ()}
    out = []
    for u, p in sorted((hoy or {}).items()):
        a = (antes or {}).get(u)
        if not a or not p.get("estado") or _clave(u) in esperadas:
            continue
        out += [h for _c, h in _dif(u, _de_referencia(a), p, _clave(u) in claves, varios_idiomas)]
    return out


def _ts(t) -> float:
    return _cargar("hseo_estado")._ts(t) if t else 0.0


def cambios_recientes(slug: str, desde: float) -> set:
    """Claves de las URL con un cambio nuestro publicado (cambios.jsonl) desde `desde` (segundos de época)."""
    ES = _cargar("hseo_estado")
    out = set()
    for r in ES._jsonl(C.carpeta(slug) / "cambios.jsonl"):
        if ES._ts(r.get("ts")) >= desde:
            for u in [r.get("url")] + list(r.get("urls") or []):
                if isinstance(u, str) and u.strip():
                    out.add(_clave(u))
    return out


def comparar(ref: dict, foto: dict, esperadas=(), claves=(), varios_idiomas: bool = False) -> tuple:
    """La foto contra la referencia → (referencia nueva, hallazgos de deriva). No escribe nada.

    La referencia guarda, por URL, lo último que se dio por bueno. Lo que mejora, lo esperado y lo que no cambia se
    asienta; lo que deriva se queda como estaba (así se sigue contando mientras dure) y se apunta desde cuándo. Un
    aviso (no grave) se asienta solo a los DIAS_AVISO días."""
    ref = copy.deepcopy(ref) if isinstance(ref, dict) else {}
    pags, pend = ref.setdefault("paginas", {}), ref.get("pendientes") or {}
    hoy = str(foto.get("fecha") or date.today().isoformat())
    esperadas = {x if isinstance(x, tuple) else _clave(x) for x in esperadas or ()}
    nuevos, out = {}, []

    def viejo(k: str) -> bool:
        try:
            return (date.fromisoformat(hoy) - date.fromisoformat(pend.get(k, hoy))).days >= DIAS_AVISO
        except ValueError:
            return False

    for u, p in (foto.get("paginas") or {}).items():
        if not p.get("estado"):
            for k in [k for k in pend if k.startswith(u + "|")]:   # no se pudo leer: lo pendiente sigue pendiente
                nuevos[k] = pend[k]
            continue
        actual = _de_referencia(p)
        if u not in pags or _clave(u) in esperadas:
            pags[u] = actual
            continue
        difs = _dif(u, pags[u], p, _clave(u) in claves, varios_idiomas)
        quedan = set()
        for campo, h in difs:
            k = f"{u}|{h['codigo']}"
            if h["gravedad"] != "grave" and viejo(k):
                continue   # lleva una semana avisado: se da por bueno
            nuevos[k] = pend.get(k, hoy)
            quedan.add(campo)
            out.append({**h, "desde": nuevos[k]})
        if actual["estado"] != 200:
            # con error solo cuenta el estado: lo demás (título, canónica…) no se toca hasta que vuelva a responder
            if "estado" not in quedan:
                pags[u]["estado"] = actual["estado"]
        elif pags[u].get("estado") != 200:
            pags[u] = actual   # no respondía y ahora sí: vale lo de hoy
        else:
            for campo in CAMPOS:
                if campo not in quedan:
                    pags[u][campo] = actual[campo]

    en_sitemap = set(foto.get("urls") or [])
    if en_sitemap:
        for u in sorted(set(pags) - en_sitemap):
            k = f"{u}|fuera-sitemap"
            if _clave(u) in esperadas or viejo(k):
                del pags[u]
                continue
            nuevos[k] = pend.get(k, hoy)
            out.append({**_h("aviso", "deriva", "fuera-sitemap", u, f"{_ruta(u)} ya no está en el sitemap"), "desde": nuevos[k]})
    ref["pendientes"] = nuevos
    ref["fecha"], ref["ts"] = hoy, foto.get("ts") or B.ahora()
    return ref, out


# ── sacar la foto ───────────────────────────────────────────────────────────────────────────────────────────────────
def _es_espejo(cfg: dict, portada: dict) -> str:
    regla = (cfg.get("auditoria") or {}).get("espejo") or {}
    if not (isinstance(regla, dict) and regla.get("cabecera") and regla.get("contiene")):
        return ""
    cab = {str(k).lower(): str(v) for k, v in (portada.get("cabeceras") or {}).items()}
    if str(regla["contiene"]).lower() in cab.get(str(regla["cabecera"]).lower(), "").lower():
        return f"la web sirve su copia ({regla['cabecera']}: {cab.get(str(regla['cabecera']).lower(), '')})"
    return ""


def foto(slug: str, lector=None, hoy: str = "", maximo: int | None = None, espera: float | None = None,
         dormir=time.sleep, ventana=None) -> dict:
    """Saca la foto de hoy, la compara con la referencia y deja foto, referencia y hallazgos en datos/web/.

    `lector(url) → {estado, url_final, cabeceras, html}` se puede inyectar (el de verdad es el de hseo_publicacion,
    que no sale a la red con HSEO_SIN_RED). `ventana(slug) → motivo` dice si la web sirve ahora una copia.
    → {"ok": bool, "motivo", "fecha", "espejo", "paginas", "sin_leer", "total_sitemap", "cortada", "hallazgos": [...]}"""
    cfg = C.leer(slug)
    hoy = hoy or datetime.now(timezone.utc).date().isoformat()
    if (cfg.get("politicas") or {}).get("pausado"):
        return {"ok": False, "motivo": "la web está en pausa", "fecha": hoy, "hallazgos": []}
    sitio = str(cfg.get("url") or "").rstrip("/")
    if not sitio:
        raise Rechazo(f"{slug} no tiene url en cliente.json")
    lector = lector or PUB._leer_web
    d = carpeta(slug)
    conf = cfg.get("auditoria") or {}
    tope = int(maximo or conf.get("max_paginas") or MAX_PAGINAS)
    if espera is None:
        espera = 0 if os.environ.get("HSEO_SIN_PAUSAS") == "1" else ESPERA_GRAVE

    portada = _leer(lector, sitio + "/")
    motivo = _es_espejo(cfg, portada)
    if not motivo and not conf.get("espejo"):
        try:
            motivo = (ventana or PUB._web_en_ventana)(slug) or ""
        except Exception:   # noqa: BLE001
            motivo = ""
    base = {"web": slug, "fecha": hoy, "ts": B.ahora(), "sitio": sitio}
    if motivo:   # ese día no se compara: lo que se viera sería la copia, no la web
        if not (d / f"{hoy}.json").exists():   # una foto buena de hoy no se pisa
            B.escribir(d / f"{hoy}.json", {**base, "espejo": True, "motivo": motivo, "paginas": {}})
        return {"ok": False, "espejo": True, "motivo": motivo, "fecha": hoy, "hallazgos": []}

    sm = leer_sitemap(_sitemaps_de(cfg, sitio, lector), lector)
    host = _clave(sitio)[0]
    todas = {u: x for u, x in sm["urls"].items() if u.lower().startswith(("http://", "https://")) and _clave(u)[0] == host}
    if not todas:
        B.anotar(C.carpeta(slug) / "datos" / "recogidas.jsonl", {"ts": B.ahora(), "aviso": "foto de la web: no se pudo leer el sitemap"})
        return {"ok": False, "motivo": "no se pudo leer el sitemap (sin red, o la web no responde)", "fecha": hoy, "hallazgos": []}

    ref = B.leer(d / "referencia.json") or {}
    claves = _claves(cfg, sitio)
    conocidas = ref.get("paginas") or {}
    # si no caben todas: primero las clave, después las que ya se venían mirando, después las nuevas
    orden = sorted(todas, key=lambda u: (_clave(u) not in claves, u not in conocidas, u))
    elegidas = orden[:tope]
    hechos = HE.leer(slug)
    lista_idiomas = [str(i) for i in cfg.get("idiomas") or []]
    varios = len(lista_idiomas) >= 2

    def mirar(u: str) -> tuple:
        r = portada if u == sitio + "/" and portada.get("estado") else _leer(lector, u)
        return u, ficha(u, r, hechos, todas.get(u))

    with cf.ThreadPoolExecutor(HILOS) as ex:
        paginas = dict(ex.map(mirar, elegidas))
    f = {**base, "espejo": False, "sitemaps": sm["leidos"], "total_sitemap": len(todas), "tope": tope,
         "cortada": len(todas) > tope, "urls": sorted(todas), "paginas": paginas, "inventadas": [], "llms": {}}
    for u in urls_inventadas(sitio, lista_idiomas, str(cfg.get("idioma") or "")):
        r = _leer(lector, u)
        f["inventadas"].append({"url": u, "estado": int(r.get("estado") or 0), "url_final": str(r.get("url_final") or u)})
    if hechos:   # llms.txt solo se mira por las cifras; que exista o no es cosa de otros agentes, no de Google
        r = _leer(lector, f"{sitio}/llms.txt")
        if r.get("estado") == 200:
            f["llms"] = {"estado": 200, "hechos": _hechos_en(str(r.get("html") or ""), hechos, f"{sitio}/llms.txt")}

    ahora = time.time()
    desde = min(ahora, _ts(ref.get("ts")) or ahora) - HORAS_ESPERADO * 3600
    esperadas = cambios_recientes(slug, desde)
    ref2, der = comparar(ref, f, esperadas, claves, varios)
    graves = sorted({h["url"] for h in der if h["gravedad"] == "grave"})
    if graves:   # antes de avisar: lo grave se mira otra vez; un fallo que no se repite no es deriva
        if espera:
            dormir(espera)
        for u in graves:
            f["paginas"][u] = ficha(u, _leer(lector, u), hechos, todas.get(u))
        ref2, der = comparar(ref, f, esperadas, claves, varios)

    ya = {(h["codigo"], h["url"]) for h in der}   # lo que ya cuenta la deriva no se repite como fallo del sitemap
    repetido = {"sitemap-no-200": "estado", "sitemap-noindex": "noindex"}
    resto = [h for h in sitemap(f, hoy) + inventadas(f) if (repetido.get(h["codigo"]), h["url"]) not in ya]
    hallazgos = der + (idiomas(f, claves) if varios else []) + resto + _hallazgos_cifras(f, claves)
    hallazgos.sort(key=lambda h: (GRAVEDADES.index(h["gravedad"]), h["clase"], h["url"]))
    sin_leer = sum(1 for p in f["paginas"].values() if not p.get("estado"))
    resumen = {"paginas": len(f["paginas"]), "sin_leer": sin_leer, "total_sitemap": len(todas), "cortada": f["cortada"]}
    B.escribir(d / f"{hoy}.json", f)
    B.escribir(d / "referencia.json", ref2)
    B.escribir(d / "hallazgos.json", {"web": slug, "fecha": hoy, "ts": f["ts"], "foto": f"{hoy}.json", "resumen": resumen,
                                     "hallazgos": hallazgos})
    for viejo in sorted(d.glob("????-??-??.json"))[:-CONSERVAR]:
        viejo.unlink()
    return {"ok": True, "espejo": False, "motivo": "", "fecha": hoy, **resumen, "hallazgos": hallazgos}


# ── leer lo guardado ────────────────────────────────────────────────────────────────────────────────────────────────
def ultima_foto(slug: str, con_espejo: bool = False) -> dict | None:
    """La última foto guardada (sin contar los días de espejo, que no llevan páginas)."""
    for f in sorted(carpeta(slug).glob("????-??-??.json"), reverse=True):
        datos = B.leer(f)
        if isinstance(datos, dict) and (con_espejo or not datos.get("espejo")):
            return datos
    return None


def hallazgos(slug: str) -> dict:
    """Lo último calculado: {"fecha", "ts", "resumen", "hallazgos": [...]}; {} si nunca hubo foto."""
    h = B.leer(carpeta(slug) / "hallazgos.json")
    return h if isinstance(h, dict) and isinstance(h.get("hallazgos"), list) else {}


def _dias_desde(fecha: str, hoy: date | None = None) -> int:
    try:
        return ((hoy or datetime.now(timezone.utc).date()) - date.fromisoformat(str(fecha)[:10])).days
    except ValueError:
        return 9999


def aceptar(slug: str, urls=(), todo: bool = False, quien: str = "") -> list:
    """Da por bueno lo que la última foto vio en esas URL (o en todas las que derivan): deja de avisar de ese cambio."""
    C.leer(slug)
    d = carpeta(slug)
    f, ref, h = ultima_foto(slug), B.leer(d / "referencia.json") or {}, hallazgos(slug)
    if not f or not h:
        raise Rechazo(f"{slug} aún no tiene foto de la web (hseo web foto {slug})")
    derivan = {x["url"] for x in h["hallazgos"] if x.get("clase") == "deriva"}
    pedidas = {_clave(urllib.parse.urljoin(str(f.get("sitio") or "") + "/", str(u))) for u in urls or ()}
    elegidas = sorted(u for u in derivan if todo or _clave(u) in pedidas)
    if not elegidas:
        raise Rechazo("Ninguna de esas páginas tiene un cambio pendiente" if derivan else f"{slug} no tiene cambios pendientes en la web")
    pags, pend = ref.setdefault("paginas", {}), ref.get("pendientes") or {}
    for u in elegidas:
        p = (f.get("paginas") or {}).get(u)
        if p and p.get("estado"):
            pags[u] = _de_referencia(p)
        else:
            pags.pop(u, None)   # ya no está en el sitemap (o no se pudo leer): se deja de seguir
    ref["pendientes"] = {k: v for k, v in pend.items() if k.rsplit("|", 1)[0] not in elegidas}
    h["hallazgos"] = [x for x in h["hallazgos"] if not (x.get("clase") == "deriva" and x["url"] in elegidas)]
    B.escribir(d / "referencia.json", ref)
    B.escribir(d / "hallazgos.json", h)
    B.anotar(d / "aceptados.jsonl", {"ts": B.ahora(), "quien": quien, "urls": elegidas})
    return elegidas


# ── señales (contrato común: las leen el estado, el parte y la vigilancia) ──────────────────────────────────────────
_GRUPOS = {
    "sitemap-no-200": ("{n} página(s) del sitemap no responden bien (p. ej. {ej})", None),
    "sitemap-redirige": ("{n} página(s) del sitemap redirigen a otra dirección (p. ej. {ej})", None),
    "sitemap-noindex": ("{n} página(s) del sitemap piden que no se indexen (p. ej. {ej})", None),
    "inventada": ("Las direcciones que no existen no dan error 404 (p. ej. {ej}): Google puede contarlas como páginas", None),
    "hecho-viejo": ("{n} página(s) publicadas siguen diciendo un dato que ya no vale (p. ej. {ej})", "persona"),
    "titulo": ("{n} página(s) han cambiado de título sin un cambio nuestro (p. ej. {ej})", None),
    "h1": ("{n} página(s) han cambiado de titular sin un cambio nuestro (p. ej. {ej})", None),
    "fuera-sitemap": ("{n} página(s) han salido del sitemap (p. ej. {ej})", None),
}
MAX_GRAVES = 4


def senales(slug: str) -> list:
    """[{gravedad: "grave"|"aviso"|"info", linea, orden, toca_a: "persona"|"sistema"|None}] con lo que hay que contar
    de la web publicada. [] si no hay nada (o si la web nunca ha tenido foto). Solo lee lo guardado: no sale a la red.
    Cada señal lleva además `clave`, que no cambia aunque cambie el recuento de la línea (para no avisar dos veces)."""
    try:
        return _senales(slug)
    except Exception:   # noqa: BLE001  una señal nunca rompe a quien la lee
        return []


def _senales(slug: str) -> list:
    h = hallazgos(slug)
    if not h:
        return []
    ver = f"hseo web ver {slug}"
    dias = _dias_desde(h.get("fecha", ""))
    if dias > DIAS_SIN_FOTO:
        return [{"gravedad": "aviso", "orden": f"hseo web foto {slug}", "toca_a": "sistema", "clave": "sin-foto",
                 "linea": f"La web lleva {dias} días sin mirarse (última foto, {h.get('fecha')}): su estado está sin comprobar"}]
    out = []
    lista = h["hallazgos"]
    graves = [x for x in lista if x.get("gravedad") == "grave"]
    for x in graves[:MAX_GRAVES]:
        out.append({"gravedad": "grave", "linea": x["linea"], "orden": ver, "toca_a": "persona",
                    "clave": f"{x['codigo']}-{_ruta(x['url'])}"})
    if len(graves) > MAX_GRAVES:
        out.append({"gravedad": "grave", "linea": f"Y {len(graves) - MAX_GRAVES} problema(s) grave(s) más en la web publicada",
                    "orden": ver, "toca_a": "persona", "clave": "mas-graves"})
    avisos = [x for x in lista if x.get("gravedad") == "aviso"]
    for codigo in dict.fromkeys(x["codigo"] for x in avisos):
        suyos = [x for x in avisos if x["codigo"] == codigo]
        texto, toca = _GRUPOS.get(codigo, ("", None))
        linea = suyos[0]["linea"] if len(suyos) == 1 or not texto else texto.format(n=len(suyos), ej=_ruta(suyos[0]["url"]))
        out.append({"gravedad": "aviso", "linea": linea, "orden": ver, "toca_a": toca, "clave": f"avisos-{codigo}"})
    n = sum(1 for x in lista if x.get("gravedad") == "info")
    if n:
        out.append({"gravedad": "info", "linea": f"Salud de la web: {n} cosa(s) menores que mirar cuando se pueda", "orden": ver, "toca_a": None,
                    "clave": "informativo"})
    if (h.get("resumen") or {}).get("sin_leer"):
        r = h["resumen"]
        if r["sin_leer"] * 2 >= max(1, r.get("paginas") or 0):
            out.append({"gravedad": "aviso", "orden": f"hseo web foto {slug}", "toca_a": "sistema", "clave": "sin-abrir",
                        "linea": f"En la última foto no se pudieron abrir {r['sin_leer']} de {r['paginas']} páginas: esas están sin comprobar"})
    return out


# ── textos ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def texto_informe(slug: str, solo_clase: str = "") -> str:
    h = hallazgos(slug)
    if not h:
        return f"{slug} aún no tiene foto de la web: su estado está sin comprobar (hseo web foto {slug})."
    r = h.get("resumen") or {}
    dias = _dias_desde(h.get("fecha", ""))
    l = [f"Web publicada de {slug} · foto del {h.get('fecha')}" + (f" (hace {dias} días: sin comprobar desde entonces)" if dias > DIAS_SIN_FOTO else ""),
         f"{r.get('paginas', 0)} páginas miradas de {r.get('total_sitemap', 0)} del sitemap"
         + (" (no caben todas: sube auditoria.max_paginas)" if r.get("cortada") else "")
         + (f" · {r['sin_leer']} no se pudieron abrir" if r.get("sin_leer") else "")]
    ultima = ultima_foto(slug, con_espejo=True)
    if ultima and ultima.get("espejo") and ultima.get("fecha", "") > h.get("fecha", ""):
        l.append(f"El {ultima['fecha']} no se comparó: {ultima.get('motivo') or 'la web servía su copia'}.")
    lista = [x for x in h["hallazgos"] if not solo_clase or x.get("clase") == solo_clase]
    if not lista:
        l.append("Sin cambios inesperados." if solo_clase == "deriva" else "Nada que contar.")
    for g in GRAVEDADES:
        suyos = [x for x in lista if x.get("gravedad") == g]
        if not suyos:
            continue
        l += ["", f"{TITULOS[g]} ({len(suyos)})"]
        for x in suyos[:40]:
            l.append(f"- {x['linea']}" + (f" (desde el {x['desde']})" if x.get("desde") and x["desde"] != h.get("fecha") else ""))
        if len(suyos) > 40:
            l.append(f"- … y {len(suyos) - 40} más (--json para verlo todo)")
    if any(x.get("clase") == "deriva" for x in lista):
        l += ["", f"Si un cambio es correcto: hseo web aceptar {slug} <url> (o --todo)."]
    return "\n".join(l)


def texto_cifras(slug: str) -> str:
    f = ultima_foto(slug)
    if not f:
        return f"{slug} aún no tiene foto de la web (hseo web foto {slug})."
    if not HE.leer(slug):
        return f"{slug} no tiene hechos canónicos: no hay cifras que contrastar (hseo hechos {slug} poner …)."
    c = cifras(f)
    if not c:
        return f"Foto del {f.get('fecha')}: ninguna página publicada dice un valor viejo de los hechos."
    l = [f"Foto del {f.get('fecha')}: {len(c)} página(s) con cifras que no cuadran con los hechos."]
    for u, x in sorted(c.items(), key=lambda kv: (-kv[1]["viejos"], kv[0])):
        partes = ([f"{x['viejos']} valor(es) viejo(s)"] if x["viejos"] else []) + ([f"{x['distintos']} a comprobar"] if x["distintos"] else [])
        l.append(f"- {u}: {', '.join(partes)} · {', '.join(f'«{e}»' for e in x['encontrados'][:4])} · hechos: {', '.join(x['hechos'])}")
    return "\n".join(l)


# ── CLI ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, quien: str = "") -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="hseo web", description="La web publicada: foto diaria, deriva y cifras que ya no valen")
    sub = ap.add_subparsers(dest="accion", required=True)
    x = sub.add_parser("foto", help="saca la foto de hoy y la compara")
    x.add_argument("web"); x.add_argument("--max", type=int, default=None, help="páginas como mucho (por defecto, auditoria.max_paginas o 150)")
    x.add_argument("--sin-esperar", action="store_true", help="no esperar 60 s antes de volver a mirar lo grave")
    x.add_argument("--callado", action="store_true", help="no imprime nada si todo fue bien (para el cron)")
    for nombre, ayuda in (("ver", "el informe de la última foto"), ("deriva", "solo los cambios inesperados"),
                          ("cifras", "valores viejos de los hechos, por URL"), ("senales", "las señales para el estado y el parte")):
        x = sub.add_parser(nombre, help=ayuda); x.add_argument("web"); x.add_argument("--json", action="store_true")
    x = sub.add_parser("aceptar", help="da por bueno lo que hay ahora")
    x.add_argument("web"); x.add_argument("urls", nargs="*"); x.add_argument("--todo", action="store_true")
    a = ap.parse_args(argv)
    vuelca = lambda d: print(json.dumps(d, ensure_ascii=False, indent=1))   # noqa: E731
    try:
        C.leer(a.web)
        if a.accion == "foto":
            r = foto(a.web, maximo=a.max, espera=0 if a.sin_esperar else None)
            if not r["ok"]:
                if r.get("espejo"):
                    if not a.callado:
                        print(f"🪞 {a.web}: hoy no se compara ({r['motivo']}).")
                    return 0
                print(f"⚠️ {a.web}: no hay foto de hoy ({r['motivo']}): la web queda sin comprobar.", file=sys.stderr)
                return 1
            if not a.callado:
                n = Counter(h["gravedad"] for h in r["hallazgos"])
                print(f"📸 {a.web}: {r['paginas']} páginas miradas de {r['total_sitemap']}"
                      + (f" ({r['sin_leer']} sin abrir)" if r["sin_leer"] else "")
                      + f" · {n['grave']} grave(s), {n['aviso']} aviso(s), {n['info']} informativo(s). Detalle: hseo web ver {a.web}")
        elif a.accion == "ver":
            vuelca(hallazgos(a.web)) if a.json else print(texto_informe(a.web))
        elif a.accion == "deriva":
            if a.json:
                vuelca([h for h in hallazgos(a.web).get("hallazgos", []) if h.get("clase") == "deriva"])
            else:
                print(texto_informe(a.web, "deriva"))
        elif a.accion == "cifras":
            vuelca(cifras(ultima_foto(a.web) or {})) if a.json else print(texto_cifras(a.web))
        elif a.accion == "senales":
            s = senales(a.web)
            if a.json:
                vuelca(s)
            else:
                print("\n".join(f"[{x['gravedad']}] {x['linea']} → {x['orden']}" + (f" (le toca a: {x['toca_a']})" if x["toca_a"] else "")
                                for x in s) or "Nada que contar.")
        else:
            if not a.urls and not a.todo:
                raise Rechazo("Di qué páginas das por buenas (sus URL o rutas) o usa --todo")
            hechas = aceptar(a.web, a.urls, a.todo, quien)
            print(f"👍 {a.web}: se da por bueno lo que hay ahora en {len(hechas)} página(s): " + ", ".join(_ruta(u) for u in hechas))
    except Rechazo as e:
        print(f"⛔ {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
