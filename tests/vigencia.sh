#!/usr/bin/env bash
# Vigencia: una pieza al día (publicada o borrador) contra fuentes de hoy; las que tratan de desabastecimiento, cada
# semana o en cuanto cambia el suministro en la AEMPS; correo a la autora solo si hay recomendaciones; nunca puerta.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros"
P="$ROOT/plugin/hermes-seo"
python3 "$P/hseo_clientes.py" alta web web.es --estado repo --nombre "La Web" >/dev/null
python3 "$P/hseo_clientes.py" config web capacidades.publicacion '{"adaptador":"mcp","url":"https://web.es/mcp","seo":{"colecciones":{"/articulos/":"posts","/sintomas/":"sintomas"}}}' >/dev/null
python3 "$P/hseo_clientes.py" config web vigencia '{"farmacos":["estradiol","tibolona"],"correo":"autora@web.es","copia":"seo@web.es"}' >/dev/null
python3 "$P/hseo_clientes.py" config web contacto '{"correo":"seo@web.es","canal":"ambos"}' >/dev/null
python3 -I - "$P" "$T" <<'PY'
import importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
P, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, P)
fallos = 0
def ok(n, c, extra=""):
    global fallos
    print(("ok   " if c else "FAIL ") + n + ("" if c else f" ({extra})"))
    fallos += not c
def cargar(n):
    s = importlib.util.spec_from_file_location(n, f"{P}/{n}.py"); m = importlib.util.module_from_spec(s); sys.modules[n] = m
    s.loader.exec_module(m); return m
V = cargar("hseo_vigencia"); M = sys.modules["hseo_mcp"] if "hseo_mcp" in sys.modules else cargar("hseo_mcp")
E = cargar("hseo_encargos"); CR = cargar("hseo_crons"); C = sys.modules["hseo_clientes"]

def bloque(t, href=None):
    b = {"_type": "block", "_key": "k", "style": "normal", "children": [{"_type": "span", "_key": "s", "text": t}], "markDefs": []}
    if href:
        b["markDefs"] = [{"_type": "link", "_key": "l", "href": href}]
    return b
PIEZAS = {"posts": [
    {"slug": "terapia", "status": "published", "updatedAt": "2026-11-20T00:00:00Z",
     "data": {"title": "Terapia hormonal", "content": [bloque("El estradiol en parche es la vía más usada.")],
              "references": [{"text": "Guía AEEM 2024", "url": "https://aeem.es/guia"}]}},
    {"slug": "desabastecimiento-parches", "status": "draft", "updatedAt": "2026-11-17T00:00:00Z",
     "data": {"title": "Desabastecimiento de parches", "content": [bloque("Hay desabastecimiento de parches de estradiol.", "https://aemps.gob.es/x")]}},
    {"slug": "borrador-viejo", "status": "draft", "updatedAt": "2026-10-01T00:00:00Z", "data": {"title": "Viejo", "content": [bloque("Texto, con desabastecimiento de pasada.")]}},
    {"slug": "borrador-nuevo", "status": "draft", "updatedAt": "2026-11-30T00:00:00Z", "data": {"title": "Nuevo", "content": [bloque("Texto.")]}},
    {"slug": "en-papelera", "status": "trashed", "updatedAt": "2026-11-30T00:00:00Z", "data": {"title": "X"}}],
  "sintomas": [{"slug": "sofocos", "status": "published", "updatedAt": "2026-11-24T00:00:00Z",
                "data": {"title": "Sofocos", "summary": "Calor súbito.", "key_facts": ["La tibolona es una opción."]}}]}
M.llamar = lambda slug, h, args=None, escribir=False: {"items": PIEZAS[args["collection"]], "total": 1}
CIMA = {"estradiol": [{"cn": "1", "nombre": "ESTRADOT 50", "fini": 1790000000000, "ffin": None, "activo": True, "observ": "x"}], "tibolona": []}
V._cima = lambda f: [{"cn": x["cn"], "nombre": x["nombre"], "desde": "2026-10-20", "hasta_prevista": x.get("hp"),
                      "activo": x["activo"], "observaciones": ""} for x in CIMA[f]]

t = V.texto_de(PIEZAS["posts"][1]["data"])
ok("texto de Portable Text con sus enlaces" , "Hay desabastecimiento" in t and "(enlace: https://aemps.gob.es/x)" in t, t)
inv = V.inventario("web")
ok("inventario: publicadas y borradores de todas las colecciones, sin la papelera", len(inv) == 5 and
   {p["url"] for p in inv} >= {"https://web.es/articulos/terapia", "https://web.es/sintomas/sofocos"}, [p["url"] for p in inv])
hoy = date(2026, 12, 2)
f = V.suministro("web", hoy)
ok("primera foto de suministro: sin cambios", f["cambios"] == {} and len(f["farmacos"]["estradiol"]) == 1, f)
p = V.elegir("web", hoy=hoy)
ok("primero la que trata de desabastecimiento", p["url"].endswith("desabastecimiento-parches") and "semana" in p["motivo"], p)
def revisada(url, dia):
    reg = V._registro("web"); reg[url] = {"fecha": dia.isoformat(), "encargo": "", "recomendaciones": 0}
    V.B.escribir(V._dir("web") / "registro.json", reg)
revisada("https://web.es/articulos/desabastecimiento-parches", hoy)
p = V.elegir("web", hoy=hoy)
ok("después, una publicada nunca revisada", p["estado"] == "published" and "nunca" in p["motivo"], p)
for u in ("https://web.es/articulos/terapia", "https://web.es/sintomas/sofocos"):
    revisada(u, hoy)
p = V.elegir("web", hoy=hoy)
ok("después, el borrador tocado más recientemente", p["slug"] == "borrador-nuevo", p)
revisada("https://web.es/articulos/borrador-nuevo", hoy); revisada("https://web.es/articulos/borrador-viejo", hoy - timedelta(days=1))
ok("con todo revisado, la revisada hace más tiempo", V.elegir("web", hoy=hoy)["slug"] == "borrador-viejo")
ok("la prioritaria vuelve a los 7 días", V.elegir("web", hoy=hoy + timedelta(days=7))["slug"] == "desabastecimiento-parches")
revisada("https://web.es/articulos/desabastecimiento-parches", hoy + timedelta(days=29))
p = V.elegir("web", hoy=hoy + timedelta(days=30))
ok("la que solo lo menciona vuelve a los 30 días", p["slug"] == "borrador-viejo" and "cada mes" in p["motivo"], p)
revisada("https://web.es/articulos/desabastecimiento-parches", hoy)
CIMA["estradiol"].append({"cn": "2", "nombre": "EVOPAD 25", "fini": 0, "activo": True})
f = V.suministro("web", hoy + timedelta(days=1))
ok("un problema de suministro nuevo se detecta", f["cambios"].get("estradiol", {}).get("nuevos") == ["EVOPAD 25"], f["cambios"])
p = V.elegir("web", hoy=hoy + timedelta(days=1))
ok("y la pieza de desabastecimiento se revisa al día siguiente", p["slug"] == "desabastecimiento-parches" and "AEMPS" in p["motivo"], p)

try:
    V.dia("otra")
    ok("sin activar, dia se niega", False)
except Exception:
    ok("sin activar, dia se niega", True)
C.config("web", "crons", {"vigencia": "0 7 * * *"})
plan = [x for x in CR.plan("web") if x["nombre"] == "vigencia"]
ok("el cron llama a «vigencia dia», no a lanzar", plan and plan[0]["orden"] == ["vigencia", "dia", "web"], plan)
V.dia("web", hoy + timedelta(days=1))
abiertos = [e for e in E.listar("web", abiertos=True) if e["pipeline"] == "vigencia"]
ok("dia lanza una revisión de la pieza que toca", len(abiertos) == 1 and abiertos[0]["params"]["url"].endswith("desabastecimiento-parches"), abiertos)
V.dia("web", hoy + timedelta(days=1))
ok("con una en marcha no apila otra", len([e for e in E.listar("web", abiertos=True) if e["pipeline"] == "vigencia"]) == 1)
eid = abiertos[0]["id"]; d = E.carpeta("web", eid)
datos = V.preparar("web", d)
ok("la etapa recibe el texto de hoy y el suministro de lo que menciona (no de lo que no)",
   "Hay desabastecimiento" in datos["pieza"]["texto"] and list(datos["suministro"]["farmacos"]) == ["estradiol"]
   and (d / "datos-vigencia.json").exists(), datos["suministro"])
(d / "vigencia.json").write_text('{"recomendaciones": 0}'); (d / "vigencia.md").write_text("Sin cambios: …")
r = V.al_terminar("web", eid)
salida = sorted((Path(V.B.home()) / "correo" / "salida").glob("*.json")) if (Path(V.B.home()) / "correo" / "salida").is_dir() else []
ok("sin recomendaciones no hay correo, pero queda anotada", r["correo"] is None and not salida and
   V._registro("web")["https://web.es/articulos/desabastecimiento-parches"]["encargo"] == eid, r)
(d / "vigencia.json").write_text('{"recomendaciones": 2, "urgentes": 1}'); (d / "vigencia.md").write_text("Pieza: …\n1. [Urgente] Evopad")
r = V.al_terminar("web", eid)
m = json.loads(Path(r["correo"]).read_text()) if r["correo"] else {}
ok("con recomendaciones, correo a la autora (no al contacto) con el título y el estado",
   m.get("to") == "autora@web.es" and "Desabastecimiento de parches" in m.get("subject", "") and "borrador" in m["subject"]
   and "2 recomendaciones" in m["subject"] and "decides tú" in m.get("text", "") and "escribe a seo@web.es" in m["text"], m)
copias = [json.loads(x.read_text()) for x in (Path(V.B.home()) / "correo" / "salida").glob("*.json")]
ok("y la copia a seo@, como otro correo igual", sorted(c["to"] for c in copias) == ["autora@web.es", "seo@web.es"]
   and any(c["subject"].startswith("Copia: ") for c in copias), [c["to"] for c in copias])
# desde el buzón de la web por su MCP
C.config("web", "vigencia.buzon", "seo@web.es")
for x in (Path(V.B.home()) / "correo" / "salida").glob("*.json"):
    x.unlink()
llamadas = []
def mcp_buzon(slug, h, args=None, escribir=False):
    llamadas.append((h, args, escribir))
    return {"sendToken": "tok"} if h.endswith("preview_email") else {"ok": True}
M.llamar = mcp_buzon
r = V.al_terminar("web", eid)
ok("con buzón, sale desde el buzón de la web (vista previa + envío idempotente) y no por el sistema",
   [c[0] for c in llamadas] == ["emdash-buzon__preview_email", "emdash-buzon__send"]
   and llamadas[0][1]["mailbox"] == "seo@web.es" and llamadas[0][1]["to"] == "autora@web.es"
   and "No respondas" not in llamadas[0][1]["text"] and llamadas[1][1]["requestId"] == f"vigencia-{eid}"
   and not list((Path(V.B.home()) / "correo" / "salida").glob("*.json")) and "buzón" in r["correo"], (llamadas, r))
def mcp_roto(slug, h, args=None, escribir=False):
    raise V.B.Rechazo("sin permiso")
M.llamar = mcp_roto
r = V.al_terminar("web", eid)
ok("si el buzón falla, sale por el sistema (con la copia)",
   sorted(json.loads(x.read_text())["to"] for x in (Path(V.B.home()) / "correo" / "salida").glob("*.json")) == ["autora@web.es", "seo@web.es"], r)
sys.exit(1 if fallos else 0)
PY
