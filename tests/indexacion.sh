#!/usr/bin/env bash
# Indexación URL a URL (hseo_indexacion.py): el lote del día con tope, el orden de la cola, qué es un problema y qué
# no (plazo, desindexada, canónica), las señales para el estado y el acceso caído. Sin red: el inspector es falso y,
# para el acceso real, un servidor MCP local en el propio proceso.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas"
export HSEO_SIN_PAUSAS=1 HSEO_GSC_ESPERA=0
mkdir -p "$HOME" "$T/bin"
printf '#!/bin/sh\nexit 0\n' > "$T/bin/hermes"; chmod +x "$T/bin/hermes"   # el «hermes» que renovaría el token: no hace nada
export PATH="$T/bin:$PATH"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
H="$ROOT/hseo"
I="python3 $ROOT/plugin/hermes-seo/hseo_indexacion.py"
$H alta web web.com >/dev/null
$H alta singsc singsc.com >/dev/null
$H alta caida caida.com >/dev/null
# Preparación común de los casos en Python: carga el módulo, pone Search Console en la web y da un inspector falso.
cat > "$T/comun.py" <<'PY'
import importlib.util, json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
P = Path(sys.argv[1]); CL = Path(sys.argv[2])
s = importlib.util.spec_from_file_location("hseo_indexacion", P / "hseo_indexacion.py")
I = importlib.util.module_from_spec(s); sys.modules["hseo_indexacion"] = I; s.loader.exec_module(I)
D0 = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
dia = lambda n: D0 + timedelta(days=n)


def web(slug, **indexacion):
    """Deja la web con Search Console configurado y sin estado de indexación."""
    f = CL / slug / "cliente.json"
    cfg = json.loads(f.read_text())
    cfg["capacidades"]["busqueda"].update(gsc=f"sc-domain:{slug}.com", gsc_mcp="http://127.0.0.1:9/mcp", gsc_perfil="perfil-prueba")
    cfg["indexacion"] = indexacion
    f.write_text(json.dumps(cfg))
    for x in ("estado.json", "historial.jsonl"):
        (CL / slug / "datos" / "indexacion" / x).unlink() if (CL / slug / "datos" / "indexacion" / x).exists() else None
    for x in ("cambios.jsonl", "datos/paginas/nuevas.jsonl"):
        (CL / slug / x).unlink() if (CL / slug / x).exists() else None


def res(url, veredicto="PASS", cobertura="Enviada e indexada", google=None, declarada=None):
    g, d = google or url, declarada or url
    return {"url": url, "siteUrl": "sc-domain:web.com", "veredicto": veredicto, "cobertura": cobertura,
            "indexacion": "INDEXING_ALLOWED", "robotsTxt": "ALLOWED", "obtencion": "SUCCESSFUL",
            "ultimoRastreo": "2026-11-30T06:18:11Z", "canonica": {"google": g, "declarada": d, "coinciden": g == d},
            "enlaceInforme": "https://search.google.com/search-console/inspect?x"}


class Falso:
    """Inspector falso: responde lo que diga `tabla` (url → respuesta, o una excepción) y apunta las llamadas."""
    def __init__(self, tabla=None):
        self.tabla, self.llamadas = tabla or {}, []

    def __call__(self, url):
        self.llamadas.append(url)
        r = self.tabla.get(url, res(url))
        if isinstance(r, Exception):
            raise r
        return r


U = lambda *nombres: [f"https://web.com/{n}" for n in nombres]
SIN = lambda u, c="Rastreada: actualmente sin indexar": res(u, "NEUTRAL", c, google="")
estado = lambda slug="web": json.loads((CL / slug / "datos" / "indexacion" / "estado.json").read_text())
PY
caso() { # caso "<nombre>"  (el cuerpo en Python llega por la entrada estándar, detrás de la preparación común)
  local salida
  if salida=$(cat "$T/comun.py" - | python3 - "$ROOT/plugin/hermes-seo" "$HERMES_SEO_HOME/clientes" 2>&1); then ok "$1"; else bad "$1 ($(echo "$salida" | tail -3 | tr '\n' ' '))"; fi
}

# ---------- webs sin Search Console ----------
out=$($I revisar singsc 2>&1); rc=$?
[ $rc -eq 2 ] && echo "$out" | grep -q 'no tiene Search Console configurado' && ! echo "$out" | grep -q Traceback \
  && ok "revisar sin Search Console: mensaje claro y código 2, sin traza" || bad "revisar sin Search Console ($rc: $out)"
out=$($I ver singsc 2>&1); rc=$?
[ $rc -eq 0 ] && echo "$out" | grep -q 'no tiene Search Console configurado' && ok "ver sin Search Console: lo dice y sale con 0" || bad "ver sin Search Console ($rc: $out)"
out=$($I revisar no-existe 2>&1); rc=$?
[ $rc -eq 2 ] && echo "$out" | grep -q 'No conozco el cliente' && ok "una web que no existe: código 2 y sin traza" || bad "web inventada ($rc: $out)"
caso "señales de una web sin estado guardado o inventada: lista vacía" <<'PY'
assert I.senales("singsc") == [] and I.senales("no-existe") == [] and I.linea("singsc") == ""
assert not (CL / "singsc" / "datos" / "indexacion").exists(), "revisar sin Search Console no crea nada"
PY

# ---------- primera foto, plazo y señales ----------
caso "primera foto: lo que ya estaba y no está en Google es un problema; lo recién salido (nuevas.jsonl), no" <<'PY'
web("web")
(CL / "web" / "datos" / "paginas").mkdir(parents=True, exist_ok=True)
(CL / "web" / "datos" / "paginas" / "nuevas.jsonl").write_text(json.dumps({"ts": "2026-11-29T06:00:00Z", "urls": U("c")}) + "\n")
a, b, c = U("a", "b", "c")
f = Falso({b: SIN(b), c: SIN(c, "Descubierta: actualmente sin indexar")})
r = I.revisar("web", inspector=f, urls=[a, b, c], ahora=D0)
assert r["ok"] and r["miradas"] == 3 and sorted(f.llamadas) == [a, b, c] and r["nuevas"] == 0, r
assert [p["url"] for p in r["problemas"]] == [b] and r["problemas"][0]["clase"] == "sin-indexar", r["problemas"]
e = estado()["urls"]
assert e[a]["estado"] == "indexada" and e[a]["veredicto"] == "PASS" and e[a]["cobertura"] == "Enviada e indexada"
assert e[a]["ultimo_rastreo"] == "2026-11-30T06:18:11Z" and e[a]["canonica_google"] == a and e[a]["canonica_coincide"] is True
assert e[a]["mirada"] == "2026-12-01T06:00:00Z" and e[a]["enlace"].startswith("https://search.google.com/")
assert e[b]["previa"] and e[b]["primera_vez"] is None and e[c]["primera_vez"] == "2026-11-29"
assert e[c]["cobertura"] == "Descubierta: actualmente sin indexar", "la cobertura se guarda tal cual"
s = I.senales("web", hoy=D0.date())
assert len(s) == 1 and s[0]["gravedad"] == "aviso" and s[0]["toca_a"] == "persona" and s[0]["orden"] == "hseo indexacion web", s
assert "1 página sin indexar que ya estaba en la web cuando se empezó a mirar" in s[0]["linea"] and "Search Console" in s[0]["linea"] and s[0]["linea"].endswith(": /b"), s
assert set(s[0]) >= {"gravedad", "linea", "orden", "toca_a"}
assert I.linea("web", D0.date()) == "Indexadas: 1 de 3 comprobadas", I.linea("web", D0.date())
# el mismo día no se vuelve a mirar ninguna
f2 = Falso()
r = I.revisar("web", inspector=f2, urls=[a, b, c], ahora=D0 + timedelta(hours=5))
assert r["ok"] and f2.llamadas == [] and r["miradas"] == 0 and r["gastadas"] == 3, (r, f2.llamadas)
# c pasa el plazo (7 días desde el 29-11) sin que nadie la toque: ya es un problema
s = I.senales("web", hoy=dia(4).date())
assert "1 página" in s[0]["linea"], "el 05-12 c lleva 6 días: aún no"
s = I.senales("web", hoy=dia(5).date())
assert "2 páginas sin indexar desde hace más de 7 días" in s[0]["linea"] and "/b y /c" in s[0]["linea"], s
PY

caso "página nueva tras empezar: no es problema hasta pasar el plazo, y la espera entre miradas crece" <<'PY'
web("web", plazo_dias=14)
a, d = U("a", "d")
I.revisar("web", inspector=Falso(), urls=[a], ahora=D0)
f = Falso({d: SIN(d, "Google no reconoce esta URL")})
miradas = []
for n in range(1, 31):
    antes = len(f.llamadas)
    r = I.revisar("web", inspector=f, urls=[a, d], ahora=dia(n))
    assert r["ok"]
    if d in f.llamadas[antes:]:
        miradas.append(n)
    assert f.llamadas[antes:].count(d) <= 1
    hay = [p["url"] for p in r["problemas"]]
    assert (hay == [d]) == (n >= 15), (n, hay)      # salió el día 1: problema desde el día 15
assert estado()["urls"][d]["primera_vez"] == "2026-12-02" and not estado()["urls"][d].get("previa")
assert miradas == [1, 2, 4, 8, 15, 29], miradas     # +1, +2, +4, +7, +14 días
assert I.senales("web", hoy=dia(14).date()) == [] and "más de 14 días" in I.senales("web", hoy=dia(15).date())[0]["linea"]
# al indexarse deja de ser problema y queda apuntado cuánto tardó
f.tabla = {}
I.revisar("web", inspector=f, urls=[a, d], ahora=dia(43))
assert I.senales("web", hoy=dia(43).date()) == [] and estado()["urls"][d]["indexada_el"] == "2027-01-13"
assert "de publicada a indexada, 42 días de mediana (1 páginas)" in I.linea("web", dia(43).date()), I.linea("web", dia(43).date())
PY

caso "desindexada: estaba en Google y deja de estarlo → grave desde el primer día; se remira al día siguiente" <<'PY'
web("web")
a, b = U("a", "b")
I.revisar("web", inspector=Falso(), urls=[a, b], ahora=D0)
assert I.senales("web", hoy=D0.date()) == []
f = Falso({a: SIN(a, "Duplicada: el usuario no ha indicado ninguna versión canónica")})
r = I.revisar("web", inspector=f, urls=[a, b], ahora=dia(7))     # repaso a los 7 días
assert sorted(f.llamadas) == [a, b] and r["problemas"][0]["clase"] == "desindexada" and r["problemas"][0]["gravedad"] == "grave", r
s = I.senales("web", hoy=dia(7).date())
assert len(s) == 1 and s[0]["gravedad"] == "grave" and s[0]["toca_a"] == "persona" and "ha dejado de estarlo" in s[0]["linea"] and s[0]["linea"].endswith("/a"), s
f = Falso()
I.revisar("web", inspector=f, urls=[a, b], ahora=dia(8))
assert f.llamadas == [a], f.llamadas                              # solo la desindexada; b está indexada y mirada ayer
assert I.senales("web", hoy=dia(8).date()) == [] and "desindexada" not in estado()["urls"][a]
h = [json.loads(l) for l in (CL / "web" / "datos" / "indexacion" / "historial.jsonl").read_text().splitlines()]
assert [x["estado"] for x in h if x["url"] == a] == ["indexada", "sin-indexar", "indexada"], h
PY

caso "canónica: si Google toma otra dirección, aviso; recién cambiada o declarada a otra página, no" <<'PY'
web("web")
a, b, c, d = U("a", "b", "c", "d")
f = Falso({a: res(a, google="https://web.com/otra"),                                   # Google elige otra
           b: res(b, "NEUTRAL", "Página alternativa con etiqueta canónica adecuada", google=a, declarada=a),   # lo dice la página
           c: res(c, google="https://web.com/vieja"),                                  # recién cambiada: aún no
           d: {"veredicto": "PASS", "canonica": {"google": d + "/", "declarada": d}}})  # sin «coinciden»: se deduce (barra final)
(CL / "web" / "cambios.jsonl").write_text(json.dumps({"id": "c1", "ts": "2026-11-25T10:00:00Z", "url": c + "/"}) + "\n")
r = I.revisar("web", inspector=f, urls=[a, b, c, d], ahora=D0)
assert [(p["url"], p["clase"]) for p in r["problemas"]] == [(a, "canonica")], r["problemas"]
s = I.senales("web", hoy=D0.date())
assert len(s) == 1 and s[0]["gravedad"] == "aviso" and s[0]["toca_a"] == "sistema" and "otra dirección" in s[0]["linea"] and s[0]["linea"].endswith("/a"), s
clases = {x["url"]: x["clase"] for x in I.situaciones("web", D0.date())}
assert clases == {a: "canonica", b: "canonica-a-otra", c: "canonica-reciente", d: "indexada"}, clases
assert [p["url"] for p in I.problemas("web", dia(14).date())] == [a, c], "a los 14 días del cambio, c también avisa"
PY

# ---------- tope, orden y rotación ----------
caso "tope diario: nunca más inspecciones que el tope (20 por defecto), ni contando «mirar»" <<'PY'
web("web")
urls = U(*[f"p{n:02d}" for n in range(30)])
f = Falso()
r = I.revisar("web", inspector=f, urls=urls, ahora=D0)
assert len(f.llamadas) == 20 and len(set(f.llamadas)) == 20 and r["gastadas"] == 20 and r["tope"] == 20 and r["pendientes"] == 10, r
r = I.revisar("web", inspector=f, urls=urls, ahora=D0)
assert len(f.llamadas) == 20 and r["miradas"] == 0, "el mismo día, ni una más"
try:
    I.mirar("web", urls[25], inspector=f, ahora=D0); raise SystemExit("mirar pasó del tope")
except I.Rechazo as e:
    assert "tope diario" in str(e)
assert I.mirar("web", urls[0], inspector=f, ahora=D0)["repetida"] and len(f.llamadas) == 20, "una ya mirada hoy no se repite"
r = I.revisar("web", inspector=f, urls=urls, ahora=dia(1))
assert len(f.llamadas) == 30 and len(set(f.llamadas)) == 30 and r["pendientes"] == 0, r
assert I.linea("web", dia(1).date()) == "Indexadas: 30 de 30 comprobadas"
web("web", tope_diario=3)
f = Falso(); I.revisar("web", inspector=f, urls=urls, ahora=D0)
assert len(f.llamadas) == 3 and "27 sin comprobar" in I.linea("web", D0.date()), "el tope se configura por web"
r = I.revisar("web", inspector=f, urls=urls, ahora=D0, tope=5)
assert len(f.llamadas) == 5, "y --tope lo cambia para un lote (cuenta lo ya gastado hoy)"
PY

caso "orden del lote: nuevas, después sin indexar a las que les toca, y por último las indexadas más antiguas" <<'PY'
web("web", tope_diario=10)
v1, v2, v3, s1, s2 = U("v1", "v2", "v3", "s1", "s2")
I.revisar("web", inspector=Falso(), urls=[v1], ahora=dia(-20))
I.revisar("web", inspector=Falso(), urls=[v1, v2], ahora=dia(-15))
I.revisar("web", inspector=Falso({s1: SIN(s1), s2: SIN(s2)}), urls=[v1, v2, v3, s1, s2], ahora=dia(-10))
# v2 no se ha vuelto a mirar desde el día -15; v1 se repasó el -10 (a los 7 días le tocaba) y v3 se miró ese día
e = estado()["urls"]
assert e[v1]["mirada"][:10] == "2026-11-21" and e[v2]["mirada"][:10] == "2026-11-16" and e[v3]["mirada"][:10] == "2026-11-21", e
n1, n2 = U("n1", "n2")
todas = [v1, v2, v3, s1, s2, n1, n2]
f = Falso({s1: SIN(s1), s2: SIN(s2), n1: SIN(n1)})
I.revisar("web", inspector=f, urls=todas, ahora=D0)
assert set(f.llamadas[:2]) == {n1, n2} and set(f.llamadas[2:4]) == {s1, s2} and f.llamadas[4:] == [v2, v1, v3], f.llamadas
# rotación con tope pequeño: cada día las que llevan más tiempo sin mirarse, sin repetir hasta dar la vuelta
web("web", tope_diario=2, repaso_dias=1)
urls = U("r1", "r2", "r3", "r4", "r5")
f = Falso()
for n in range(6):
    I.revisar("web", inspector=f, urls=urls, ahora=dia(n))
assert len(f.llamadas) == 12 and sorted(f.llamadas[:5]) == sorted(urls), f.llamadas
veces = [f.llamadas.count(u) for u in urls]
assert max(veces) - min(veces) <= 1, ("nadie se queda atrás ni se mira de más", f.llamadas)
assert all(f.llamadas[i] != f.llamadas[i + 1] for i in range(0, 12, 2)), "ni dos veces la misma en un día"
PY

caso "una URL que sale del sitemap no se mira ni avisa; con el sitemap caído no se da ninguna por retirada" <<'PY'
web("web")
a, b = U("a", "b")
I.revisar("web", inspector=Falso({b: SIN(b)}), urls=[a, b], ahora=D0)
assert len(I.problemas("web", D0.date())) == 1
f = Falso()
r = I.revisar("web", inspector=f, urls=[], ahora=dia(1))          # sitemap ilegible
assert r["ok"] and "sitemap" in r["motivo"] and f.llamadas == [b] and estado()["urls"][a]["en_sitemap"], (r, f.llamadas)
r = I.revisar("web", inspector=f, urls=[a], ahora=dia(3))
assert estado()["urls"][b]["en_sitemap"] is False and r["problemas"] == [] and I.senales("web", hoy=dia(3).date()) == []
PY

caso "pedida: deja de tocarle a la persona durante el plazo; si después sigue igual, hay que buscar la causa" <<'PY'
web("web")
urls = U("a", "b", "c", "d", "e", "f")
f = Falso({u: SIN(u) for u in urls[1:]})
I.revisar("web", inspector=f, urls=urls, ahora=D0)
s = I.senales("web", hoy=D0.date())
assert "5 páginas sin indexar" in s[0]["linea"] and s[0]["linea"].endswith("/b, /c, /d y 2 más"), s
clave = s[0]["clave"]
assert I.senales("web", hoy=dia(1).date())[0]["clave"] == clave, "la misma lista, la misma clave (no se avisa dos veces)"
assert I.pedida("web", [urls[1], urls[2] + "/"], ahora=dia(1)) == urls[1:3]
s = I.senales("web", hoy=dia(1).date())
assert len(s) == 1 and "3 páginas" in s[0]["linea"] and s[0]["linea"].endswith("/d, /e y /f") and s[0]["clave"] != clave, s
assert len(I.senales("web", hoy=dia(7).date())) == 1, "a los 6 días de pedirlo aún se espera a Google"
s = I.senales("web", hoy=dia(8).date())
assert [x["toca_a"] for x in s] == ["persona", "sistema"] and "siguen sin indexar" in s[1]["linea"] and s[1]["linea"].endswith("/b y /c"), s
assert I.main(["pedida", "web", "https://web.com/no-existe"]) == 2
PY

# ---------- fallos del servidor y acceso caído ----------
caso "un fallo suelto queda apuntado y el lote sigue; tres seguidos lo cortan" <<'PY'
web("web")
urls = U("a", "b", "c", "d", "e", "f")
f = Falso({urls[1]: RuntimeError("inspección no disponible")})
r = I.revisar("web", inspector=f, urls=urls, ahora=D0)
assert r["ok"] and r["miradas"] == 5 and r["errores"] == 1 and estado()["urls"][urls[1]]["error"].startswith("RuntimeError"), r
assert I.problemas("web", D0.date()) == [], "un error no es un problema de indexación"
web("web")
f = Falso({u: RuntimeError("500") for u in urls})
r = I.revisar("web", inspector=f, urls=urls, ahora=D0)
assert not r["ok"] and len(f.llamadas) == 3 and "3 veces seguidas" in r["motivo"], (r, f.llamadas)
PY

caso "acceso caído a mitad de lote: se corta, queda apuntado y la señal dice «sin comprobar», nunca «bien»" <<'PY'
web("web")
urls = U("a", "b", "c")
I.revisar("web", inspector=Falso(), urls=urls, ahora=D0)
caida = I.SinAcceso("el acceso a Search Console ha caducado: hay que reconectar (hermes -p perfil-prueba mcp login seo)")
f = Falso({u: caida for u in urls})
r = I.revisar("web", inspector=f, urls=urls, ahora=dia(7))
assert not r["ok"] and "ha caducado" in r["motivo"] and len(f.llamadas) == 1 and r["gastadas"] == 0, (r, f.llamadas)
e = estado()
assert e["ultimo_intento"]["ok"] is False and e["ultimo_lote"][:10] == "2026-12-01" and e["urls"][urls[0]]["estado"] == "indexada"
s = I.senales("web", hoy=dia(7).date())
assert len(s) == 1 and s[0]["gravedad"] == "info" and s[0]["toca_a"] is None and "sin comprobar desde el 01-12" in s[0]["linea"] and "ha caducado" in s[0]["linea"], s
assert "no pudo comprobar" in I.tabla("web", hoy=dia(7).date())
# un 401 del servidor y un corte por cuota también paran el lote sin gastar
import urllib.error
for exc, texto in ((urllib.error.HTTPError("u", 401, "Unauthorized", {}, None), "acceso a Search Console está caído"),
                   (RuntimeError("Quota exceeded for inspections"), "corta las inspecciones")):
    f = Falso({u: exc for u in urls})
    r = I.revisar("web", inspector=f, urls=urls, ahora=dia(8))
    assert not r["ok"] and texto in r["motivo"] and len(f.llamadas) == 1, r
PY

# el camino real, sin inspector falso: sin token y con el token caducado (el mismo código que guardar-gsc)
caso "preparar la web «caida» con Search Console y su sitemap ya visto" <<'PY'
web("caida")
I._urls_web = lambda slug, cfg: ["https://caida.com/a"]
I._inspector_real = lambda slug, cfg: Falso()
assert I.revisar("caida", ahora=D0)["ok"]
PY
python3 - "$HERMES_SEO_HOME/clientes/caida/cliente.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["indexacion"]["sitemap"] = "http://127.0.0.1:9/sitemap.xml"; json.dump(c, open(sys.argv[1], "w"))
PY
out=$($I revisar caida 2>&1); rc=$?
[ $rc -eq 3 ] && echo "$out" | grep -q 'sin comprobar: no hay token de Search Console' && ! echo "$out" | grep -q Traceback \
  && ok "revisar sin token: código 3 y el mensaje dice cómo conectar, sin traza" || bad "revisar sin token ($rc: $out)"
TOK="$HOME/.hermes/profiles/perfil-prueba/mcp-tokens"; mkdir -p "$TOK"
echo '{"access_token":"token-gsc-secreto","expires_at":0}' > "$TOK/seo.json"
out=$($I revisar caida 2>&1); rc=$?
[ $rc -eq 3 ] && echo "$out" | grep -q 'ha caducado: hay que reconectar' && ok "revisar con el token caducado: código 3 y pide reconectar" || bad "revisar caducado ($rc: $out)"
out=$($I revisar caida --callado 2>&1); rc=$?
[ $rc -eq 3 ] && [ -z "$out" ] && ok "revisar --callado: no imprime nada (para el cron), pero el código sigue siendo 3" || bad "revisar --callado ($rc: $out)"
out=$($I ver caida 2>&1); rc=$?
[ $rc -eq 0 ] && echo "$out" | grep -q 'no pudo comprobar' && echo "$out" | grep -q 'ha caducado' && ok "ver con el acceso caído: enseña lo guardado y lo avisa, con código 0" || bad "ver caído ($rc: $out)"
echo "$out" | grep -q 'token-gsc-secreto' && bad "imprime el token" || ok "no imprime el token"

# el camino real completo contra un servidor MCP local: token bueno, initialize y tools/call inspeccionar_url
caso "inspector real: habla con el servidor MCP (Bearer, propiedad, idioma) y lee su respuesta" <<'PY'
import os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
vistas = []


class S(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        c = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        vistas.append((self.headers.get("Authorization"), c))
        if c["method"] == "tools/call":
            u = c["params"]["arguments"]["url"]
            if u.endswith("/mal"):
                r = {"isError": True, "content": [{"type": "text", "text": "URL fuera de la propiedad"}]}
            elif u.endswith("/texto"):   # sin contenido estructurado: el JSON va en el texto
                r = {"content": [{"type": "text", "text": json.dumps(SIN(u, "Descubierta: actualmente sin indexar"))}]}
            else:
                r = {"content": [{"type": "text", "text": "…"}], "structuredContent": res(u)}
        else:
            r = {}
        cuerpo = json.dumps({"jsonrpc": "2.0", "id": c.get("id"), "result": r}).encode() if "id" in c else b""
        self.send_response(200 if cuerpo else 202); self.send_header("Content-Type", "application/json")
        self.send_header("Mcp-Session-Id", "s1"); self.send_header("Content-Length", str(len(cuerpo))); self.end_headers()
        self.wfile.write(cuerpo)


srv = ThreadingHTTPServer(("127.0.0.1", 0), S)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["HSEO_GSC_MCP"] = f"http://127.0.0.1:{srv.server_address[1]}/mcp"
tok = Path(os.environ["HOME"]) / ".hermes" / "profiles" / "perfil-prueba" / "mcp-tokens" / "seo.json"
tok.write_text(json.dumps({"access_token": "token-gsc-secreto", "expires_at": 99999999999}))
web("web")
urls = U("a", "texto", "mal")
r = I.revisar("web", urls=urls, ahora=D0)
assert r["ok"] and r["miradas"] == 2 and r["errores"] == 1, r
e = estado()["urls"]
assert e[urls[0]]["estado"] == "indexada" and e[urls[1]]["estado"] == "sin-indexar" and "fuera de la propiedad" in e[urls[2]]["error"], e
llamadas = [c for _, c in vistas if c["method"] == "tools/call"]
assert all(a == "Bearer token-gsc-secreto" for a, _ in vistas) and vistas[0][1]["method"] == "initialize"
assert llamadas[0]["params"] == {"name": "inspeccionar_url", "arguments": {"siteUrl": "sc-domain:web.com", "url": urls[0], "idioma": "es"}}, llamadas[0]
assert "token-gsc-secreto" not in json.dumps(estado())
srv.shutdown()
PY

# ---------- la tabla y las órdenes ----------
caso "preparar una web con de todo para la tabla" <<'PY'
web("web")
a, b, c = U("blog/a", "blog/b", "blog/c")
I.revisar("web", inspector=Falso({b: SIN(b, "Descubierta: actualmente sin indexar"), c: res(c, google="https://web.com/otra")}), urls=[a, b, c], ahora=datetime.now(timezone.utc))
PY
out=$($I ver web 2>&1); rc=$?
[ $rc -eq 0 ] && [ "$(echo "$out" | grep -n 'Sin indexar pasado el plazo' | cut -d: -f1)" -lt "$(echo "$out" | grep -n 'En Google' | cut -d: -f1)" ] \
  && echo "$out" | grep -q '/blog/b — Descubierta: actualmente sin indexar' && echo "$out" | grep -q 'En Google: 1' \
  && ok "ver: tabla legible con los problemas primero y las indexadas resumidas" || bad "ver ($rc: $out)"
$I ver web --todas | grep -q '^  /blog/a' && ok "ver --todas lista también las indexadas" || bad "ver --todas"
$I ver web --json | jq -e '.resumen.total == 3 and .resumen.problemas == 2 and (.senales | length) == 2 and (.paginas | length) == 3' >/dev/null \
  && ok "ver --json: resumen, páginas y señales" || bad "ver --json"
out=$($I mirar web https://web.com/blog/b 2>&1); rc=$?
[ $rc -eq 0 ] && echo "$out" | grep -q 'ya mirada hoy' && ok "mirar una ya mirada hoy: enseña lo guardado sin gastar otra inspección" || bad "mirar ($rc: $out)"
out=$($I pedida web https://web.com/blog/b 2>&1); rc=$?
[ $rc -eq 0 ] && $I ver web | grep -q 'Indexación pedida, a la espera de Google' && ok "pedida: queda apuntada y la tabla la pasa a «a la espera»" || bad "pedida ($rc: $out)"

# ---------- lo compartido con guardar-gsc ----------
python3 - "$ROOT/herramientas/guardar-gsc" <<'PY' && ok "guardar-gsc usa el cliente y el token comunes (sin copia propia)" || bad "guardar-gsc y lo común"
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("guardar_gsc", sys.argv[1])
s = importlib.util.spec_from_loader("guardar_gsc", l); m = importlib.util.module_from_spec(s); l.exec_module(m)
assert issubclass(m.Cliente, m.H.ClienteMCP) and "rpc" not in vars(m.Cliente) and callable(m.H.token_mcp) and callable(m.leer_token)
PY
exit $fail
