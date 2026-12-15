#!/usr/bin/env bash
# Señales: un solo sitio donde mirar. Puerta con aviso grave (motivo en claro y «te toca»), encargo en marcha con cuánto
# lleva, incidencia viva, pausa, lo que el alta espera de la persona, señales de un módulo externo (y uno roto); el
# bloque «Necesita atención» en el estado y en el parte, y la vigilancia avisa una vez de lo grave que ve un módulo.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"
python3 "$P/hseo_clientes.py" alta web web.com --nombre "La Web" >/dev/null
python3 - "$P" <<'PY' && ok "señales propias, externas, orden por gravedad, bloque, estado, parte y vigilancia" || bad "señales"
import importlib.util, json, sys, time, types
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    if n in sys.modules: return sys.modules[n]
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, C, E, PU, SE = m("hseo_base"), m("hseo_clientes"), m("hseo_encargos"), m("hseo_puertas"), m("hseo_senales")
# dobles de los módulos externos: no dependen de que existan los de verdad
web = types.ModuleType("hseo_web"); idx = types.ModuleType("hseo_indexacion")
web.senales = lambda slug: []; idx.senales = lambda slug: []
sys.modules["hseo_web"], sys.modules["hseo_indexacion"] = web, idx
SE.AQUI = P; (P / "hseo_web.py").exists() or None
SE.FUENTES = ("hseo_web", "hseo_indexacion")
existe = Path.exists
Path.exists = lambda self: True if self.name in ("hseo_web.py", "hseo_indexacion.py") else existe(self)

assert SE.reunir("web") == [] and SE.bloque("web") == [] and SE.texto("web") == "Nada que necesite atención."

# puerta con aviso grave: motivo en claro, te toca, orden para verla
g = PU.abrir("web", tipo="decision", titulo="📝 Artículo de prueba", texto="x")["id"]
p = PU.leer(g); p["revision"] = {"graves": 2, "avisos": [{"grave": True, "codigo": "sin-pr", "texto": "No hay PR: la preparación se bloqueó"},
                                                         {"grave": True, "codigo": "portada", "texto": "Portada: falta"}, {"grave": False, "codigo": "x", "texto": "nota"}]}
B.escribir(PU.indice(g), p)
s = SE.reunir("web"); assert len(s) == 1 and s[0]["gravedad"] == "grave" and s[0]["toca_a"] == "persona", s
assert "no se puede aprobar: No hay PR" in s[0]["linea"] and "(y 1 más)" in s[0]["linea"] and s[0]["orden"] == f"hseo puerta {g}", s

# incidencia viva con mano; una de clase «senal» no se repite
d = C.carpeta("web") / "incidencias"; d.mkdir(exist_ok=True)
(d / "acceso-search-console.json").write_text(json.dumps({"clase": "acceso", "estado": "avisada", "creada": "2026-12-01T05:00:00Z",
    "texto": "el acceso a Search Console ha caducado", "mano": "reconectar Search Console"}))
(d / "senal-x.json").write_text(json.dumps({"clase": "senal", "estado": "avisada", "creada": "2026-12-01T05:00:00Z", "texto": "repetida"}))
s = SE.reunir("web"); assert len(s) == 2 and any("Search Console ha caducado" in x["linea"] and "Tu mano: reconectar" in x["linea"] for x in s), s
assert not any("repetida" in x["linea"] for x in s)

# módulo externo: una grave, una informativa, una mal formada; y otro que revienta
web.senales = lambda slug: [{"gravedad": "info", "linea": "Foto de hoy: 40 páginas", "orden": "hseo web ver web", "toca_a": None},
                            {"gravedad": "grave", "linea": "noindex nuevo en /planes", "orden": "hseo web ver web", "toca_a": "persona", "clave": "noindex-planes"},
                            {"sin": "linea"}, "basura"]
def roto(slug): raise RuntimeError("fichero corrupto")
idx.senales = roto
s = SE.reunir("web")
assert [x["gravedad"] for x in s] == ["grave", "grave", "grave", "aviso", "info"], [(x["gravedad"], x["linea"]) for x in s]
assert any(x["fuente"] == "web" and x["clave"].startswith("web-noindex-planes") for x in s)
assert any("No puedo leer las señales de indexacion" in x["linea"] for x in s)
idx.senales = lambda slug: [{"gravedad": "aviso", "linea": f"Indexación: página {i} sin indexar", "orden": "hseo indexacion ver web", "toca_a": "persona"} for i in range(4)]
b = SE.bloque("web"); assert len(b) == SE.MAX_BLOQUE + 1 and b[0].startswith("🔴") and "TE TOCA" in b[0] and "más: hseo atencion web" in b[-1], b

# solo informativas: el bloque no sale (no hay nada que atender)
PU_abiertas = PU.puertas
B.escribir(PU.indice(g), {**PU.leer(g), "revision": {"graves": 0, "avisos": []}})
for f in d.glob("*.json"): f.unlink()
web.senales = lambda slug: [{"gravedad": "info", "linea": "Foto de hoy: 40 páginas", "orden": "", "toca_a": None}]; idx.senales = lambda slug: []
assert SE.bloque("web") == [] and len(SE.reunir("web")) == 1

# el estado por turno y la cartera lo enseñan arriba; el parte también
web.senales = lambda slug: [{"gravedad": "grave", "linea": "noindex nuevo en /planes", "orden": "hseo web ver web", "toca_a": "persona", "clave": "noindex-planes"}]
ES = m("hseo_estado"); t = ES.turno("web").splitlines()
assert t[1] == "Necesita atención:" and "noindex nuevo en /planes" in t[2] and "TE TOCA" in t[2], t[:4]
c = ES.cartera(); assert "🔴 noindex nuevo en /planes — LE TOCA A LA PERSONA" in c, c
PA = m("hseo_parte"); parte = PA.generar("web"); tx = PA.texto(parte).splitlines()
assert parte["atencion"] and tx[1].startswith("🔴 noindex nuevo en /planes") and "Te toca a ti." in tx[1], tx[:3]

# la vigilancia avisa de lo grave que ve un módulo: una vez, y se cierra sola cuando deja de verse
V = m("hseo_vigilancia"); ahora = time.time()
a1 = V.ciclo("web", ahora, lanzar=lambda *a: None); assert len(a1) == 1 and "noindex nuevo en /planes" in a1[0], a1
assert V.ciclo("web", ahora + 300, lanzar=lambda *a: None) == []
assert len([x for x in SE.reunir("web") if "noindex" in x["linea"]]) == 1   # no sale dos veces (por el módulo y por la incidencia)
web.senales = lambda slug: []
assert V.ciclo("web", ahora + 600, lanzar=lambda *a: None) == [] and not V.vivas("web")

# pausa y alta
C.config("web", "politicas.pausado", "true")
assert any("En pausa" in x["linea"] for x in SE.reunir("web"))
C.config("web", "politicas.pausado", "false")
(C.carpeta("web") / "aterrizaje.json").write_text(json.dumps({"pasos": {"1": {"ok": True}, "3": {"ok": False, "detalle": "falta decir cómo se publica"}}, "lanzados": {}}))
s = SE.reunir("web"); assert any(x["fuente"] == "alta" and "paso 3" in x["linea"] and x["toca_a"] == "persona" for x in s), s
PY
H="$ROOT/hseo"
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
si "hseo atencion <web> responde" "$H atencion web | grep -q ."
si "una web que no existe se rechaza sin traza" "! $H atencion noexiste 2>&1 | grep -q Traceback"
exit $fail
