#!/usr/bin/env bash
# La web publicada, sin modelo (hseo_web): foto diaria, deriva frente a la referencia (y sus silencios: cambio nuestro,
# espejo, fallo que no se repite, red caída), hreflang roto, sitemap, dirección inventada, cifras viejas de hechos.json
# y el contrato de señales. Sin red: el «lector» de páginas es una web fabricada en memoria.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas" HSEO_SIN_ENCARGADO=1
export HSEO_SIN_RED=1 HSEO_SIN_PAUSAS=1
mkdir -p "$HOME"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"; C="python3 $P/hseo_clientes.py"; W="python3 $P/hseo_web.py"

$C alta tienda tienda.com >/dev/null && $C alta guias guias.com >/dev/null \
  && $C config guias idioma en >/dev/null && $C config guias idiomas '["en","es"]' >/dev/null \
  && $C config guias auditoria.paginas_clave '["/pricing"]' >/dev/null \
  && $C config guias auditoria.espejo '{"cabecera":"server","contiene":"Netlify"}' >/dev/null \
  && ok "altas de prueba" || bad "altas de prueba"

# La web fabricada y las herramientas comunes de los casos
cat > "$T/comun.py" <<'PY'
import importlib.util, json, os, sys
from datetime import date, timedelta
from pathlib import Path
P = Path(sys.argv[1])
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
W = m("hseo_web"); B = sys.modules["hseo_base"]
CASA = Path(os.environ["HERMES_SEO_HOME"]) / "clientes"
HOY = date.today()
def dia(n): return (HOY + timedelta(days=n)).isoformat()

def html(titulo, h1=None, canonica=None, cabeza="", cuerpo="", meta=None):
    can = f'<link rel="canonical" href="{canonica}">' if canonica else ""
    return (f"<html><head><title>{titulo}</title><meta name='description' content='{meta or 'Descripción de ' + titulo}'>"
            f"{can}{cabeza}<script>var x = 'hasta 20 oyentes en un script no cuenta';</script></head>"
            f"<body><nav><a href='/'>Inicio</a></nav><h1>{titulo if h1 is None else h1}</h1><p>{cuerpo}</p></body></html>")

class Web:
    """Una web en memoria: rutas → (estado, html, cabeceras). Lo que no existe da 404 (salvo `blanda`)."""
    def __init__(self, sitio, paginas, lastmod=None):
        self.sitio, self.p, self.cab, self.estado, self.final = sitio, {}, {}, {}, {}
        self.lastmod, self.blanda, self.caida, self.servidor, self.pedidas = lastmod or {}, False, False, "cloudflare", []
        self.fuera = set()
        for ruta, h in paginas.items():
            self.p[ruta] = h
    def sitemap(self):
        urls = "".join(f"<url><loc>{self.sitio}{r}</loc>" + (f"<lastmod>{self.lastmod[r]}</lastmod>" if self.lastmod.get(r) else "") + "</url>"
                       for r in self.p if r not in self.fuera)
        return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    def __call__(self, url):
        self.pedidas.append(url)
        if self.caida:
            return {"estado": 0, "error": "sin red"}
        ruta = url[len(self.sitio):] or "/"
        cab = {"server": self.servidor, **self.cab.get(ruta, {})}
        if ruta == "/robots.txt":
            return {"estado": 200, "url_final": url, "cabeceras": cab, "html": f"User-agent: *\nAllow: /\nSitemap: {self.sitio}/sitemap-index.xml\n"}
        if ruta == "/sitemap-index.xml":
            return {"estado": 200, "url_final": url, "cabeceras": cab,
                    "html": f"<sitemapindex><sitemap><loc>{self.sitio}/sitemap-0.xml</loc></sitemap></sitemapindex>"}
        if ruta == "/sitemap-0.xml":
            return {"estado": 200, "url_final": url, "cabeceras": cab, "html": self.sitemap()}
        if ruta in self.p:
            e = self.estado.get(ruta, 200)
            e = e.pop(0) if isinstance(e, list) and len(e) > 1 else (e[0] if isinstance(e, list) else e)
            return {"estado": e, "url_final": self.final.get(ruta, url), "cabeceras": cab, "html": self.p[ruta] if e == 200 else ""}
        if self.blanda and "/hseo-" in ruta:
            return {"estado": 200, "url_final": self.sitio + "/", "cabeceras": cab, "html": self.p["/"]}
        return {"estado": 404, "url_final": url, "cabeceras": cab, "html": ""}

def codigos(r, gravedad=None, clase=None):
    return sorted((h["codigo"], h["url"].split(".com", 1)[-1]) for h in r["hallazgos"]
                  if gravedad in (None, h["gravedad"]) and clase in (None, h["clase"]))
def no_duerme(_s): raise AssertionError("no debía esperar")
def cambio(slug, url, horas=1):
    import time
    from datetime import datetime, timezone
    ts = datetime.fromtimestamp(time.time() - horas * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    B.anotar(CASA / slug / "cambios.jsonl", {"id": "c-x", "ts": ts, "encargo": "x", "clase": "cambio-seo", "url": url, "urls": [url]})
def tienda():
    S = "https://tienda.com"
    pag = {r: html(t, canonica=S + r) for r, t in (("/", "Tienda"), ("/a", "Página A"), ("/b", "Página B"), ("/c", "Página C"), ("/d", "Página D"))}
    return Web(S, pag, {r: f"2026-11-0{i + 1}" for i, r in enumerate(pag)})
PY
py() { python3 - "$P" <<PY
exec(open("$T/comun.py").read())
$1
PY
}

py '
w = tienda(); S = w.sitio
w.cab["/b"] = {"X-Robots-Tag": "noindex"}                                  # /b ya nace sin poder indexarse
r = W.foto("tienda", lector=w, hoy=dia(-9), dormir=no_duerme)
assert r["ok"] and r["paginas"] == 5 and r["total_sitemap"] == 5 and not r["cortada"] and r["sin_leer"] == 0, r
assert codigos(r, clase="deriva") == [], r                                 # la primera foto no deriva de nada
assert codigos(r, "aviso") == [("sitemap-noindex", "/b")], codigos(r)       # pero un noindex dentro del sitemap se cuenta
f = json.loads((CASA / "tienda/datos/web" / (dia(-9) + ".json")).read_text())
a, b = f["paginas"][S + "/a"], f["paginas"][S + "/b"]
assert a == {**a, "estado": 200, "indexable": True, "noindex": "", "canonica": S + "/a", "canonica_propia": True,
             "titulo": "Página A", "h1": ["Página A"], "hreflang": {}, "lastmod": "2026-11-02"}, a
assert b["indexable"] is False and b["noindex"] == "cabecera" and "noindex" in " ".join(b["problemas"]), b
assert f["urls"] == sorted(S + x for x in w.p) and f["sitemaps"] == [S + "/sitemap-0.xml"] and len(f["inventadas"]) == 1, f
assert (CASA / "tienda/datos/web/referencia.json").exists() and (CASA / "tienda/datos/web/hallazgos.json").exists()
' && ok "foto: una ficha por URL del sitemap (estado, indexable, canónica, título, H1, hreflang) y la primera no deriva" || bad "primera foto"

py '
w = tienda(); S = w.sitio
w.cab["/b"] = {"X-Robots-Tag": "noindex"}
w.p["/a"] = html("Página A", canonica=S + "/a", cabeza="<meta name=\"robots\" content=\"noindex, follow\">")     # aparece noindex
w.p["/c"] = html("Página C", canonica=S + "/otra")                                                              # canónica a otra
w.p["/d"] = html("Página D renovada", h1="", canonica=S + "/d/")                                                # sin H1 y otro título
dormidas = []
r = W.foto("tienda", lector=w, hoy=dia(-8), espera=60, dormir=dormidas.append)
assert dormidas == [60], dormidas                                          # lo grave se mira otra vez antes de avisar
assert codigos(r, "grave") == [("canonica", "/c"), ("h1-perdido", "/d"), ("noindex", "/a")], codigos(r)
assert codigos(r, "aviso", "deriva") == [("titulo", "/d")], codigos(r)     # cambiar de título es aviso; perder el H1, grave
assert not [h for h in r["hallazgos"] if h["url"].endswith("/b") and h["clase"] == "deriva"], r   # /b ya estaba así: no es deriva
assert ("sitemap-noindex", "/b") in codigos(r) and ("sitemap-noindex", "/a") not in codigos(r), codigos(r)   # /a ya lo cuenta la deriva
lineas = " | ".join(h["linea"] for h in r["hallazgos"])
assert "/a ha dejado de poder salir en Google" in lineas and "noindex en la meta" in lineas and "«Página D» → «Página D renovada»" in lineas, lineas
r = W.foto("tienda", lector=w, hoy=dia(-7), dormir=lambda s: None)         # al día siguiente sigue igual: se sigue contando
assert codigos(r, "grave") == [("canonica", "/c"), ("h1-perdido", "/d"), ("noindex", "/a")], codigos(r)
assert all(h["desde"] == dia(-8) for h in r["hallazgos"] if h["clase"] == "deriva"), r
w.p["/a"] = html("Página A", canonica=S + "/a")                            # se arregla /a: deja de contarse sola
r = W.foto("tienda", lector=w, hoy=dia(-6), dormir=lambda s: None)
assert ("noindex", "/a") not in codigos(r) and ("canonica", "/c") in codigos(r), codigos(r)
r = W.foto("tienda", lector=w, hoy=dia(-1), dormir=lambda s: None)         # a la semana, el aviso del título se da por bueno
assert ("titulo", "/d") not in codigos(r) and ("h1-perdido", "/d") in codigos(r) and ("canonica", "/c") in codigos(r), codigos(r)
ref = json.loads((CASA / "tienda/datos/web/referencia.json").read_text())
assert ref["paginas"][S + "/d"]["titulo"] == "Página D renovada" and ref["paginas"][S + "/c"]["canonica"] == S + "/c", ref
' && ok "deriva grave: noindex nuevo, canónica a otra página y H1 perdido; sigue contando mientras dura; el aviso de título caduca a la semana" || bad "deriva grave"

py '
S = "https://tienda.com"
hechas = W.aceptar("tienda", ["/c"], quien="prueba")
assert hechas == [S + "/c"], hechas
h = W.hallazgos("tienda")
assert not [x for x in h["hallazgos"] if x["url"] == S + "/c"] and [x for x in h["hallazgos"] if x["codigo"] == "h1-perdido"], h
try:
    W.aceptar("tienda", ["/no-existe"]); raise SystemExit("debía rechazar")
except W.Rechazo:
    pass
W.aceptar("tienda", todo=True)
assert not [x for x in W.hallazgos("tienda")["hallazgos"] if x["clase"] == "deriva"]
w = tienda(); w.cab["/b"] = {"X-Robots-Tag": "noindex"}
w.p["/c"] = html("Página C", canonica=S + "/otra"); w.p["/d"] = html("Página D renovada", h1="", canonica=S + "/d/")
r = W.foto("tienda", lector=w, hoy=dia(0), dormir=no_duerme)
assert codigos(r, clase="deriva") == [], codigos(r)                         # lo aceptado es la referencia nueva
' && ok "aceptar: lo que se da por bueno deja de avisar (una URL o todas) y pasa a ser la referencia" || bad "aceptar"

rm -rf "$HERMES_SEO_HOME/clientes/tienda/datos/web"
py '
w = tienda(); S = w.sitio
assert W.foto("tienda", lector=w, hoy=dia(-3), dormir=no_duerme)["ok"]
# 1) un cambio nuestro publicado hace poco explica lo que cambie en su página
w.p["/a"] = html("Título nuevo de A", canonica=S + "/a-nueva")
w.p["/b"] = html("Título nuevo de B", canonica=S + "/b")
cambio("tienda", "https://www.tienda.com/a/", horas=20)                    # misma página, con www y barra
r = W.foto("tienda", lector=w, hoy=dia(-2), dormir=lambda s: None)
assert codigos(r, clase="deriva") == [("h1", "/b"), ("titulo", "/b")], codigos(r)   # /b cambió sin que lo cambiáramos: aviso
assert codigos(r, "grave") == [], codigos(r)                               # ni la canónica nueva de /a es deriva
ref = json.loads((CASA / "tienda/datos/web/referencia.json").read_text())
assert ref["paginas"][S + "/a"]["titulo"] == "Título nuevo de A", ref      # lo esperado se asienta
# 2) un fallo que no se repite no es deriva (500 a la primera, 200 a la segunda)
w.estado["/c"] = [500, 200]
dormidas = []
r = W.foto("tienda", lector=w, hoy=dia(-2), espera=60, dormir=dormidas.append)
assert dormidas == [60] and ("estado", "/c") not in codigos(r), (dormidas, codigos(r))
# 3) y si se repite, sí: de 200 a 5xx es grave (y no se cuenta dos veces como «sitemap que no responde»)
w.estado["/c"] = 503
r = W.foto("tienda", lector=w, hoy=dia(-2), espera=0, dormir=no_duerme)
assert ("estado", "/c") in codigos(r, "grave") and ("sitemap-no-200", "/c") not in codigos(r), codigos(r)
assert "respondía bien y ahora da error 503" in " ".join(h["linea"] for h in r["hallazgos"])
ref = json.loads((CASA / "tienda/datos/web/referencia.json").read_text())
assert ref["paginas"][S + "/c"]["titulo"] == "Página C" and ref["paginas"][S + "/c"]["estado"] == 200, ref   # con error no se pierde lo que había
# 4) la red caída no es deriva, ni borra la foto anterior
w.caida = True
r = W.foto("tienda", lector=w, hoy=dia(-1), dormir=no_duerme)
assert r["ok"] is False and "sitemap" in r["motivo"] and not (CASA / "tienda/datos/web" / (dia(-1) + ".json")).exists(), r
assert ("estado", "/c") in [(h["codigo"], h["url"][len(S):]) for h in W.hallazgos("tienda")["hallazgos"]]
w.caida = False; w.estado.pop("/c")
r = W.foto("tienda", lector=w, hoy=dia(0), dormir=no_duerme)               # vuelve a responder: se cierra solo
assert codigos(r, "grave") == [], codigos(r)
assert W.foto("tienda")["ok"] is False                                     # el lector de verdad, con HSEO_SIN_RED, no sale a la red
' && ok "silencios: cambio nuestro en cambios.jsonl, fallo que no se repite y red caída; 200 → 5xx que se repite es grave" || bad "silencios"

py '
S = "https://guias.com"
def par(en, es, titulo):
    alt = lambda: f"<link rel=\"alternate\" hreflang=\"en\" href=\"{S}{en}\"><link rel=\"alternate\" hreflang=\"es\" href=\"{S}{es}\"><link rel=\"alternate\" hreflang=\"x-default\" href=\"{S}{en}\">"
    return {en: html(titulo, canonica=S + en, cabeza=alt()), es: html(titulo + " (es)", canonica=S + es, cabeza=alt())}
w = Web(S, {**par("/", "/es/", "Guides"), **par("/pricing", "/es/precios", "Pricing"), **par("/blog/x", "/es/blog/x", "Post")})
r = W.foto("guias", lector=w, hoy=dia(-2), dormir=no_duerme)
assert r["ok"] and codigos(r, clase="idiomas") == [] and codigos(r, "grave") == [], codigos(r)   # hreflang con vuelta: nada
assert len(json.loads((CASA / "guias/datos/web" / (dia(-2) + ".json")).read_text())["inventadas"]) == 2   # raíz y /es/
# la versión en español de una página clave deja de enlazar de vuelta; la de un artículo da 404
w.p["/es/precios"] = html("Pricing (es)", canonica=S + "/es/precios")
w.estado["/es/blog/x"] = 404
r = W.foto("guias", lector=w, hoy=dia(-1), espera=0)
assert ("hreflang-roto", "/pricing") in codigos(r, "grave", "idiomas"), codigos(r)       # página clave: grave
assert ("hreflang-roto", "/blog/x") in codigos(r, "info", "idiomas"), codigos(r)         # las demás, informativo
assert ("hreflang-perdido", "/es/precios") in codigos(r, "info", "deriva") and ("estado", "/es/blog/x") in codigos(r, "grave"), codigos(r)
assert "no la enlaza de vuelta" in " ".join(h["linea"] for h in r["hallazgos"])
# espejo: ese día no se compara, no se piden las páginas y los hallazgos de ayer siguen valiendo
antes = (CASA / "guias/datos/web/hallazgos.json").read_text()
w.servidor = "Netlify"; w.pedidas.clear(); w.p["/pricing"] = html("Otra cosa", canonica=S + "/otra")
r = W.foto("guias", lector=w, hoy=dia(0), dormir=no_duerme)
assert r["ok"] is False and r["espejo"] and "Netlify" in r["motivo"] and w.pedidas == [S + "/"], (r, w.pedidas)
assert (CASA / "guias/datos/web/hallazgos.json").read_text() == antes
assert json.loads((CASA / "guias/datos/web" / (dia(0) + ".json")).read_text())["espejo"] is True
assert W.ultima_foto("guias")["fecha"] == dia(-1) and W.ultima_foto("guias", con_espejo=True)["fecha"] == dia(0)
assert "no se comparó" in W.texto_informe("guias")
# sin regla de espejo propia, vale la política «antes de publicar» de la web (aquí, inyectada)
r = W.foto("tienda", lector=tienda(), hoy=dia(0), ventana=lambda slug: "Ahora no se puede publicar: hay partido")
assert r["espejo"] and "partido" in r["motivo"], r
' && ok "idiomas: hreflang roto grave solo en página clave; espejo: ese día no se compara ni se toca lo de ayer" || bad "idiomas y espejo"

py '
S = "https://tienda.com"
# sitemap(): no responde 200, redirige, lastmod (ausente, futuro, idéntico) y metas
pag = {S + f"/p{i}": {"estado": 200, "titulo": f"T{i}", "meta": "La misma descripción para todas", "lastmod": "2026-12-01"} for i in range(10)}
pag[S + "/roto"] = {"estado": 404}
pag[S + "/viejo"] = {"estado": 200, "url_final": S + "/nuevo", "titulo": "Igual", "meta": "Igual", "lastmod": "2031-01-01"}
pag[S + "/sin-leer"] = {"estado": 0}
h = W.sitemap({"fecha": "2026-12-15", "paginas": pag})
cod = sorted(x["codigo"] for x in h)
assert cod == ["lastmod", "lastmod", "lastmod", "meta-igual-titulo", "meta-repetida", "sitemap-no-200", "sitemap-redirige"], cod
assert [x["codigo"] for x in W.sitemap({"paginas": {S + "/n": {"estado": 200, "noindex": "meta", "lastmod": "2026-12-01"}}})] == ["sitemap-noindex"]
assert {x["codigo"]: x["gravedad"] for x in h} == {"lastmod": "info", "meta-igual-titulo": "info", "meta-repetida": "info",
                                                   "sitemap-no-200": "aviso", "sitemap-redirige": "aviso"}, h
t = " | ".join(x["linea"] for x in h)
assert "/roto está en el sitemap y responde 404" in t and "redirige a https://tienda.com/nuevo" in t, t
assert "fecha de cambio futura" in t and "10 de 11 URL del sitemap llevan la misma fecha de cambio (2026-12-01)" in t and "2 de 13" in t, t
assert W.avisos_lastmod({}) == [] and W.avisos_lastmod({f"u{i}": f"2026-11-{i + 10}" for i in range(12)}, "2026-12-15") == []
assert "ninguna URL" in W.avisos_lastmod({"a": "", "b": ""})[0]
# dirección inventada: 404 y 410 bien; 200 (o redirección a la portada) mal; sin poder mirar, no se sabe
inv = W.inventadas({"inventadas": [{"url": S + "/hseo-1", "estado": 404}, {"url": S + "/hseo-2", "estado": 410}, {"url": S + "/hseo-3", "estado": 0},
                                   {"url": S + "/es/hseo-4", "estado": 200, "url_final": S + "/"}]})
assert len(inv) == 1 and inv[0]["codigo"] == "inventada" and inv[0]["gravedad"] == "aviso" and "responde 200 en vez de 404 (acaba en" in inv[0]["linea"], inv
us = W.urls_inventadas(S + "/", ["en", "es", "fr"], "en")
assert len(us) == 3 and us[0].startswith(S + "/hseo-") and us[1].startswith(S + "/es/hseo-") and us[2].startswith(S + "/fr/hseo-"), us
assert us != W.urls_inventadas(S, ["en", "es", "fr"], "en")               # cada vez, otra
# en la foto entera: la web contesta 200 a lo que no existe
(CASA / "tienda/datos/web").mkdir(parents=True, exist_ok=True)
for f in (CASA / "tienda/datos/web").glob("*"): f.unlink()
w = tienda(); w.blanda = True; w.final["/d"] = S + "/d/"; w.fuera = set()
r = W.foto("tienda", lector=w, hoy=dia(-1), dormir=no_duerme)
assert ("inventada", r["hallazgos"][0]["url"][len(S):]) in codigos(r, "aviso") or [x for x in codigos(r, "aviso") if x[0] == "inventada"], codigos(r)
assert ("sitemap-redirige", "/d") in codigos(r, "aviso"), codigos(r)
# una URL que sale del sitemap: aviso (salvo que la hayamos retirado nosotros)
w.fuera = {"/c", "/b"}; cambio("tienda", S + "/b")
r = W.foto("tienda", lector=w, hoy=dia(0), dormir=no_duerme)
assert codigos(r, clase="deriva") == [("fuera-sitemap", "/c")], codigos(r)
# el tope: primero las páginas clave y las que ya se miraban; se dice que está cortada
r = W.foto("tienda", lector=w, hoy=dia(0), maximo=2, dormir=no_duerme)
assert r["paginas"] == 2 and r["cortada"] and r["total_sitemap"] == 3, r
assert "no caben todas" in W.texto_informe("tienda")
' && ok "sitemap: no-200, redirecciones, lastmod y metas; dirección inventada que no da 404; URL que sale del sitemap; tope de páginas" || bad "sitemap e inventadas"

rm -rf "$HERMES_SEO_HOME/clientes/guias/datos/web"
python3 "$P/hseo_hechos.py" poner guias oyentes "Oyentes por guía" "10 oyentes" --fuente https://guias.com/pricing \
  --patron '(\d+) (?:oyentes|listeners)' --viejo "hasta 20" --salvo /blog/historia >/dev/null || bad "hecho de prueba"
py '
S = "https://guias.com"
w = Web(S, {
    "/": html("Guides", canonica=S + "/", cuerpo="Each guide speaks to 10 listeners."),
    "/pricing": html("Pricing", canonica=S + "/pricing", cuerpo="Grupos de hasta 20 personas. Y hasta   20 otra vez."),
    "/blog/a": html("Hasta 20 a la vez", canonica=S + "/blog/a", cuerpo="Nada más."),
    "/blog/b": html("Post B", canonica=S + "/blog/b", cuerpo="El plan pequeño llega a 5 oyentes.", meta="Con hasta 20 en la meta"),
    "/blog/historia": html("Historia", canonica=S + "/blog/historia", cuerpo="Al principio eran hasta 20."),
    "/blog/c": html("Post C", canonica=S + "/blog/c", cuerpo="Sin cifras."),
})
w.p["/llms.txt"] = "# Guides\nUp to 10 listeners; antes, hasta 20.\n"; w.fuera = {"/llms.txt"}
r = W.foto("guias", lector=w, hoy=dia(0), dormir=no_duerme)
f = W.ultima_foto("guias")
c = W.cifras(f)
assert set(c) == {S + "/pricing", S + "/blog/a", S + "/blog/b", S + "/llms.txt"}, c       # ni la historia (salvo) ni el script
assert c[S + "/pricing"]["viejos"] == 2 and c[S + "/blog/a"]["viejos"] >= 1 and c[S + "/blog/b"] == {**c[S + "/blog/b"], "viejos": 1, "distintos": 1}, c
assert c[S + "/pricing"]["hechos"] == ["oyentes"] and c[S + "/pricing"]["encontrados"] == ["hasta 20"], c
assert ("hecho-viejo", "/pricing") in codigos(r, "grave", "cifras"), codigos(r)           # página clave: grave
assert ("hecho-viejo", "/blog/a") in codigos(r, "aviso", "cifras") and ("hecho-viejo", "/llms.txt") in codigos(r, "aviso", "cifras"), codigos(r)
t = W.texto_cifras("guias")
assert "4 página(s)" in t and "/pricing: 2 valor(es) viejo(s)" in t and "«hasta 20»" in t, t
assert "no tiene hechos" in W.texto_cifras("tienda")
# solo patrón con otro valor: informativo («comprobar»)
w.p["/pricing"] = html("Pricing", canonica=S + "/pricing", cuerpo="Hasta 12 oyentes.")
w.p["/blog/a"] = html("A", canonica=S + "/blog/a"); w.p["/blog/b"] = html("B", canonica=S + "/blog/b"); w.p["/llms.txt"] = "# Guides\n"
cambio("guias", S + "/blog/a"); cambio("guias", S + "/blog/b")
r = W.foto("guias", lector=w, hoy=dia(0), dormir=no_duerme)
assert codigos(r, clase="cifras") == [("hecho-distinto", "/pricing")] and codigos(r, "info", "cifras"), codigos(r)
' && ok "cifras: valores viejos de hechos.json por URL (texto, título, meta y llms.txt; ni scripts ni «salvo»); grave en página clave" || bad "cifras"

py '
import builtins, urllib.request
def sin_red(*a, **k): raise AssertionError("senales() no puede salir a la red")
urllib.request.urlopen = sin_red
S = "https://guias.com"
assert W.senales("no-existe") == [] and W.senales("tienda") is not None
(CASA / "guias/datos/web/hallazgos.json").unlink()
assert W.senales("guias") == []                                            # sin foto nunca: nada que contar
H = lambda g, cod, url, clase="deriva": {"gravedad": g, "clase": clase, "codigo": cod, "url": S + url, "linea": f"línea {cod} {url}"}
def pon(lista, fecha=None, **resumen):
    B.escribir(CASA / "guias/datos/web/hallazgos.json", {"web": "guias", "fecha": fecha or dia(0), "ts": B.ahora(),
               "resumen": {"paginas": 10, "sin_leer": 0, "total_sitemap": 10, "cortada": False, **resumen}, "hallazgos": lista})
pon([])
assert W.senales("guias") == []                                            # foto de hoy sin hallazgos: []
pon([H("grave", "noindex", "/a"), H("aviso", "hecho-viejo", "/b", "cifras"), H("aviso", "hecho-viejo", "/c", "cifras"),
     H("aviso", "titulo", "/d"), H("info", "lastmod", "", "sitemap"), H("info", "hecho-distinto", "/e", "cifras")])
s = W.senales("guias")
assert all(set(x) == {"gravedad", "linea", "orden", "toca_a", "clave"} for x in s), s
assert len({x["clave"] for x in s}) == len(s) and s[1]["clave"] == "avisos-hecho-viejo", s   # la clave no depende del recuento
s = [{k: v for k, v in x.items() if k != "clave"} for x in s]
assert all(x["gravedad"] in ("grave", "aviso", "info") and x["toca_a"] in ("persona", "sistema", None) and x["orden"].startswith("hseo web ") for x in s), s
assert [x["gravedad"] for x in s] == ["grave", "aviso", "aviso", "info"], s
assert s[0] == {"gravedad": "grave", "linea": "línea noindex /a", "orden": "hseo web ver guias", "toca_a": "persona"}, s
assert s[1]["toca_a"] == "persona" and s[1]["linea"].startswith("2 página(s) publicadas siguen diciendo un dato que ya no vale (p. ej. /b)"), s
assert s[2] == {"gravedad": "aviso", "linea": "línea titulo /d", "orden": "hseo web ver guias", "toca_a": None}, s
assert "2 cosa(s) menores" in s[3]["linea"] and s[3]["toca_a"] is None, s
pon([H("grave", "estado", f"/p{i}") for i in range(7)])
s = W.senales("guias")
assert len(s) == 5 and "Y 3 problema(s) grave(s) más" in s[4]["linea"], s  # tope de líneas graves
pon([H("grave", "noindex", "/a")], fecha=dia(-10))                         # sin foto reciente: «sin comprobar», nunca «bien»
s = W.senales("guias")
assert len(s) == 1 and s[0]["gravedad"] == "aviso" and s[0]["toca_a"] == "sistema" and "sin comprobar" in s[0]["linea"] and s[0]["orden"] == "hseo web foto guias", s
pon([], sin_leer=6)
s = W.senales("guias")
assert len(s) == 1 and "no se pudieron abrir 6 de 10" in s[0]["linea"], s
(CASA / "guias/datos/web/hallazgos.json").write_text("{roto")
assert W.senales("guias") == []                                            # nunca lanza
' && ok "senales(): contrato {gravedad, linea, orden, toca_a}, [] sin nada, agrupa avisos, «sin comprobar» si la foto es vieja, sin red" || bad "senales"

py '
S = "https://tienda.com"
# deriva() pura, sobre dos juegos de fichas
antes = {S + "/a": {"estado": 200, "noindex": "", "canonica": S + "/a", "titulo": "A", "h1": ["A"], "hreflang": {"en": S + "/en/a"}},
         S + "/b": {"estado": 200, "noindex": "", "canonica": "", "titulo": "B", "h1": ["B"], "hreflang": {}},
         S + "/c": {"estado": 404}}
hoy = {S + "/a": {"estado": 200, "noindex": "", "canonica": "https://www.tienda.com/a/", "titulo": "", "h1": ["A"], "hreflang": {}},
       S + "/b": {"estado": 0, "error": "tiempo agotado"},
       S + "/c": {"estado": 200, "noindex": "meta", "titulo": "C", "h1": ["C"]},
       S + "/nueva": {"estado": 200, "noindex": "meta"}}
d = W.deriva(antes, hoy)
assert [(x["codigo"], x["gravedad"]) for x in d] == [("titulo-perdido", "grave")], d       # misma canónica con www y barra; /b sin leer; /c no estaba bien; /nueva es nueva
d = W.deriva(antes, hoy, varios_idiomas=True, claves={W._clave(S + "/a")})
assert ("hreflang-perdido", "grave") in [(x["codigo"], x["gravedad"]) for x in d], d
assert W.deriva(antes, hoy, esperadas=[S + "/a/"]) == [] and W.deriva({}, hoy) == [] and W.deriva(antes, {}) == []
d = W.deriva({S + "/a": antes[S + "/a"]}, {S + "/a": {**antes[S + "/a"], "canonica": ""}})
assert [x["codigo"] for x in d] == ["canonica"] and "ha perdido su dirección canónica" in d[0]["linea"], d
# ficha(): «none» también es noindex; hreflang de la cabecera Link y del sitemap; un HTML vacío no rompe
f = W.ficha(S + "/x", {"estado": 200, "url_final": S + "/x", "cabeceras": {"X-Robots-Tag": "none", "Link": "<https://tienda.com/en/x>; rel=\"alternate\"; hreflang=\"en\""}, "html": ""},
            extra={"lastmod": "2026-12-01", "hreflang": {"es": "/x"}})
assert f["noindex"] == "cabecera" and f["indexable"] is False and f["hreflang"] == {"en": S + "/en/x", "es": S + "/x"} and f["titulo"] == "" and f["h1"] == [], f
assert W.ficha(S + "/x", {"estado": 0, "error": "sin red"}) == {"estado": 0, "error": "sin red"} and W.ficha(S + "/x", None)["estado"] == 0
sm = W.leer_sitemap([S + "/s.xml"], lambda u: {"estado": 200, "html": "<urlset><url><loc><![CDATA[https://tienda.com/a?x=1&amp;y=2]]></loc><lastmod>2026-12-01T00:00:00Z</lastmod>"
                    "<xhtml:link rel=\"alternate\" hreflang=\"en\" href=\"https://tienda.com/en/a\"/></url><url><loc> https://tienda.com/b </loc></url></urlset>"})
assert sm["urls"] == {"https://tienda.com/a?x=1&y=2": {"lastmod": "2026-12-01T00:00:00Z", "hreflang": {"en": "https://tienda.com/en/a"}},
                      "https://tienda.com/b": {"lastmod": "", "hreflang": {}}} and sm["leidos"] == [S + "/s.xml"], sm
def revienta(u): raise RuntimeError("boom")
assert W.leer_sitemap([S + "/s.xml"], revienta) == {"urls": {}, "leidos": []}
' && ok "funciones puras: deriva(), ficha() (none, hreflang de cabecera y sitemap, sin HTML) y leer_sitemap()" || bad "funciones puras"

# ---------- la orden ----------
rm -rf "$HERMES_SEO_HOME/clientes/tienda/datos/web"
out=$($W ver tienda 2>&1); echo "$out" | grep -q "aún no tiene foto de la web: su estado está sin comprobar" && ok "ver: sin foto, «sin comprobar» (nunca «bien»)" || bad "ver sin foto ($out)"
out=$($W foto tienda 2>&1); rc=$?
[ $rc -eq 1 ] && echo "$out" | grep -q "no hay foto de hoy" && echo "$out" | grep -q "sin comprobar" && ok "foto: sin red sale con 1 y lo dice" || bad "foto sin red ($rc: $out)"
py '
w = tienda(); S = w.sitio
W.foto("tienda", lector=w, hoy=dia(-1), dormir=no_duerme)
w.p["/d"] = html("Página D", canonica=S + "/d", cabeza="<meta name=\"robots\" content=\"noindex\">")
W.foto("tienda", lector=w, hoy=dia(0), espera=0)
' || bad "fotos para la orden"
out=$($W ver tienda 2>&1); echo "$out" | grep -q "^Grave (1)" && echo "$out" | grep -q "/d ha dejado de poder salir en Google" && echo "$out" | grep -q "hseo web aceptar tienda" && ok "ver: informe por gravedad" || bad "ver ($out)"
out=$($W deriva tienda --json 2>&1); echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert len(d)==1 and d[0]["codigo"]=="noindex"' && ok "deriva --json" || bad "deriva --json ($out)"
out=$($W senales tienda 2>&1); echo "$out" | grep -q "^\[grave\] /d ha dejado de poder salir en Google.*→ hseo web ver tienda (le toca a: persona)" && ok "senales en texto" || bad "senales ($out)"
out=$($W senales tienda --json 2>&1); echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d[0]["gravedad"]=="grave" and d[0]["toca_a"]=="persona"' && ok "senales --json" || bad "senales --json ($out)"
out=$($W aceptar tienda 2>&1); [ $? -eq 2 ] && echo "$out" | grep -q "usa --todo" && ok "aceptar pide qué páginas" || bad "aceptar sin páginas ($out)"
out=$($W aceptar tienda https://tienda.com/d 2>&1); [ $? -eq 0 ] && echo "$out" | grep -q "1 página(s): /d" && $W deriva tienda | grep -q "Sin cambios inesperados" && ok "aceptar por la orden" || bad "aceptar ($out)"
out=$($W cifras guias 2>&1); echo "$out" | grep -q "/pricing" && ok "cifras por la orden" || bad "cifras ($out)"
out=$($W ver no-existe 2>&1); [ $? -eq 2 ] && echo "$out" | grep -q "No conozco el cliente" && ok "una web que no existe se rechaza" || bad "web inexistente ($out)"
[ -s "$FALSO_LLAMADAS" ] && bad "ninguna llamada a hermes" || ok "ninguna llamada a hermes"

exit $fail
