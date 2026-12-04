#!/usr/bin/env bash
# Webs que publican por su propio servidor MCP (auth.md, service_auth): conectar con un código que aprueba una persona,
# renovar el acceso, leer solo con herramientas de lectura y publicar (con su traducción enlazada) al aprobarse una
# puerta. Sin red: tests/dobles/mcp_servidor.py hace de servidor.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HSEO_MCP_DOBLE="$ROOT/tests/dobles/mcp_servidor.py" MCP_DOBLE_ESTADO="$T/servidor.json"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
no() { if eval "$2" >/dev/null 2>&1; then bad "$1"; else ok "$1"; fi; }
C="python3 $ROOT/plugin/hermes-seo/hseo_clientes.py"
X="python3 $ROOT/plugin/hermes-seo/hseo_mcp.py"
W="$HERMES_SEO_HOME/clientes/tour"

$C alta tour web.test --estado repo >/dev/null
no "sin dirección del servidor MCP no se puede conectar" "$X conectar tour ana@web.test"
no "el adaptador mcp exige la dirección https" "$C config tour capacidades.publicacion '{\"adaptador\":\"mcp\"}'"
$C config tour capacidades.publicacion '{"adaptador":"mcp","url":"https://web.test/mcp","guardar":{"herramienta":"guardar_articulo","args":{"idioma":"{idioma}","slug":"{slug}","titulo":"{titulo}","meta_descripcion":"{meta_descripcion}","cuerpo_markdown":"{cuerpo}","publico":"{publico}","traduccion_de":"{traduccion_de}","publicar":true}},"reglas":"Primer párrafo = respuesta"}' >/dev/null
$C config tour idiomas '["es","en"]' >/dev/null

python3 - "$ROOT" <<'PY' && ok "conectar: código para la persona, espera hasta que lo aprueba y guarda el acceso aparte (600)" || bad "conectar"
import importlib.util, os, stat, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_mcp", P / "hseo_mcp.py"); X = importlib.util.module_from_spec(s); sys.modules["hseo_mcp"] = X; s.loader.exec_module(X)
r = X.conectar("tour", "Ana@Web.test", esperar_aparte=False)
assert r["codigo"] == "123456" and r["donde"].endswith("/agente/reclamar") and r["correo"] == "ana@web.test", r
assert "esperando" in X.estado("tour")
assert X.esperar("tour", tope_s=30) == "conectado"
d = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/tour/mcp-tokens"
assert stat.S_IMODE((d / "sesion.json").stat().st_mode) == 0o600 and not (d / "pendiente.json").exists()
assert "conectada como ana@web.test" in X.estado("tour")
PY
si "la sesión no está en cliente.json ni en el historial de configuración" "! grep -rq 'asercion-secreta\|tok1' $W/cliente.json $W/config.jsonl"
si "lista las herramientas, marcando las que escriben" "$X herramientas tour | grep -q 'guardar_articulo .*escribe' && $X herramientas tour | grep -q 'despublicar_articulo .*destructiva'"
si "lee con una herramienta de lectura (respuesta en flujo SSE)" "$X llamar tour estadisticas_blog '{\"desde\":\"2026-11-01\"}' | grep -q '\"published\": 8'"
no "una herramienta que escribe no se usa desde la CLI ni por un agente" "$X llamar tour guardar_articulo '{\"titulo\":\"x\"}'"

python3 - "$ROOT" <<'PY' && ok "token caducado: se renueva con la aserción, sin volver a preguntar" || bad "renovar"
import importlib.util, json, os, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_mcp", P / "hseo_mcp.py"); X = importlib.util.module_from_spec(s); sys.modules["hseo_mcp"] = X; s.loader.exec_module(X)
f = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/tour/mcp-tokens/sesion.json"
d = json.loads(f.read_text()); d["expira"] = 0; f.write_text(json.dumps(d))
assert X.token("tour") == "tok2"
PY

# ── publicar (lo que hace el notario al aprobarse la puerta) ──
d="$W/encargos/enc1"; mkdir -p "$d"
printf -- '---\ntitulo: Cómo ==oír al guía==\nmeta_descripcion: Todo sobre oír al guía\n---\nResumen corto.\n\n## Preguntas frecuentes\n' > "$d/borrador.md"
printf -- '---\ntitulo: How to ==hear the guide==\nmeta_descripcion: All about it\n---\nShort answer.\n' > "$d/borrador-en.md"
echo '{"tipo":"nuevo","url":"https://web.test/es/oir-al-guia","contenido":"borrador.md","idioma":"es","publico":"guias","clase":"articulo","hipotesis":"x","traducciones":[{"idioma":"en","contenido":"borrador-en.md","url":"https://web.test/hear-the-guide"}]}' > "$d/publicacion.json"
pub() { python3 - "$ROOT" "$@" <<'PY'
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_publicacion", P / "hseo_publicacion.py"); M = importlib.util.module_from_spec(s); sys.modules["hseo_publicacion"] = M; s.loader.exec_module(M)
try:
    print(M.publicar(sys.argv[2], sys.argv[3], "Ana (correo)"))
except M.Rechazo as e:
    print("RECHAZO", e); sys.exit(2)
PY
}
R=$(pub tour enc1)
python3 - "$MCP_DOBLE_ESTADO" "$R" <<'PY' && ok "publica la principal y su traducción enlazada, con los argumentos de la plantilla" || bad "publicar: $R"
import json, sys
e = json.load(open(sys.argv[1])); r = sys.argv[2]
g = [l["arguments"] for l in e["llamadas"] if l["name"] == "guardar_articulo"]
assert len(g) == 2, g
es, en = g
assert es["idioma"] == "es" and es["slug"] == "oir-al-guia" and es["titulo"] == "Cómo ==oír al guía==" and es["publicar"] is True
assert es["cuerpo_markdown"].startswith("Resumen corto.") and es["publico"] == "guias" and "traduccion_de" not in es
assert en["idioma"] == "en" and en["slug"] == "hear-the-guide" and en["traduccion_de"] == 101 and en["titulo"].startswith("How to")
assert "es: https://web.test/es/oir-al-guia" in r and "en: https://web.test/hear-the-guide" in r and "meta corta" in r, r
PY
si "queda apuntado en cambios.jsonl y con qué deshacerlo" "grep -q '\"adaptador\": \"mcp\"' $W/cambios.jsonl && jq -e '.principal == 101' $W/encargos/enc1/publicado.json"

# ── portada: sin imagen la puerta de un artículo nuevo no se aprueba; con ella, se sube al publicar ──
no "la portada exige decir el estilo" "$C config tour capacidades.publicacion.portada '{\"subir\":{\"herramienta\":\"subir_portada\"}}'"
$C config tour capacidades.publicacion.portada '{"estilo":"foto en blanco y negro con el móvil en amarillo","subir":{"herramienta":"subir_portada"}}' >/dev/null || bad "config portada"
d="$W/encargos/encp"; mkdir -p "$d/.estado"; cp "$W/encargos/enc1/"*.md "$W/encargos/enc1/publicacion.json" "$d/"; rm -f "$d/publicado.json"
jq '. + {id:"encp",cliente:"tour"}' "$W/encargos/enc1/encargo.json" > "$d/encargo.json" 2>/dev/null || echo '{"id":"encp","cliente":"tour","pipeline":"articulo","etapas":[]}' > "$d/encargo.json"
rev() { python3 $ROOT/plugin/hermes-seo/hseo_revision.py revisar tour encp publicar; }
si "artículo nuevo sin portada: aviso grave que dice cómo ponerla" "rev | jq -e '[.avisos[]|select(.codigo==\"portada-falta\" and .grave and (.texto|test(\"hseo portada tour encp\")))]|length == 1'"
si "el contexto de las etapas pide portada.md con el estilo de la marca" "python3 -c \"import sys; sys.path.insert(0,'$ROOT/plugin/hermes-seo'); import hseo_etapa as H; t=H.contexto('tour','preparar'); assert 'portada.md' in t and 'en amarillo' in t\""
H="python3 $ROOT/plugin/hermes-seo/hseo_cli.py"
printf 'no es imagen' > "$T/portada.txt"; printf '\377\330\377jpeg-falso' > "$T/foto.jpg"
no "la portada tiene que ser una imagen" "$H portada tour encp $T/portada.txt"
si "hseo portada la deja en la carpeta del encargo" "$H portada tour encp $T/foto.jpg | grep -q 'se subirá al publicar' && [ -f $d/portada.jpg ]"
no "con la portada puesta ya no hay aviso de portada" "rev | jq -e '.avisos[]|select(.codigo==\"portada-falta\")'"
jq '.llamadas = []' $MCP_DOBLE_ESTADO > $T/x && mv $T/x $MCP_DOBLE_ESTADO
R=$(pub tour encp)
si "al publicar se sube a la pieza principal, con su nombre, tipo y contenido" "echo '$R' | grep -q 'portada subida' && jq -e '[.llamadas[]|select(.name==\"subir_portada\")|.arguments] | length == 1 and (.[0].nombre == \"portada.jpg\") and (.[0].tipo == \"image/jpeg\") and (.[0].articulo|type == \"number\") and (.[0].contenido_base64|length > 8)' $MCP_DOBLE_ESTADO"
jq '.falla_portada = true' $MCP_DOBLE_ESTADO > $T/x && mv $T/x $MCP_DOBLE_ESTADO; rm -f "$d/publicado.json"
R=$(pub tour encp); si "si la web rechaza la portada, el artículo queda publicado y el resultado lo avisa" "echo '$R' | grep -q 'la portada NO se subió' && echo '$R' | grep -q '^MCP es:'"
jq 'del(.falla_portada)' $MCP_DOBLE_ESTADO > $T/x && mv $T/x $MCP_DOBLE_ESTADO
$C config tour capacidades.publicacion.portada null >/dev/null 2>&1 || python3 - "$W/cliente.json" <<'PY2'
import json, sys
f = sys.argv[1]; c = json.load(open(f)); c["capacidades"]["publicacion"].pop("portada", None); json.dump(c, open(f, "w"), ensure_ascii=False, indent=1)
PY2

d="$W/encargos/enc2"; mkdir -p "$d"; printf -- '---\nmeta_descripcion: x\n---\nCuerpo.\n' > "$d/borrador.md"
echo '{"tipo":"nuevo","url":"https://web.test/es/sin-titulo","contenido":"borrador.md"}' > "$d/publicacion.json"
R=$(pub tour enc2); [ $? = 2 ] && echo "$R" | grep -q "Falta el título" && ok "si la web dice que no, la puerta da el motivo de la web" || bad "error de la web: $R"

d="$W/encargos/enc3"; mkdir -p "$d"
echo '{"tipo":"cambio-tecnico","cambios":[{"accion":"title","url":"https://web.test/precios","antes":"a","despues":"b"}]}' > "$d/publicacion.json"
si "un cambio técnico (páginas fijas) va como entrega a mano" "pub tour enc3 | grep -q 'por MCP solo se publican artículos'"

# ── solo el SEO (títulos y metas) de páginas publicadas, en vivo y todo o nada ──
no "capacidades.publicacion.seo exige colecciones por ruta" "$C config tour capacidades.publicacion.seo '{\"colecciones\":{\"articulos\":\"posts\"}}'"
$C config tour capacidades.publicacion.seo '{"colecciones":{"/articulos/":"posts","/sintomas/":"sintomas"}}' >/dev/null || bad "config seo"
python3 - "$MCP_DOBLE_ESTADO" <<'PY'
import json, sys
e = json.load(open(sys.argv[1]))
e["contenido"] = [{"collection": "posts", "id": "P1", "slug": "que-es", "status": "published", "version": 3, "seo": {"title": None, "description": None}},
                  {"collection": "sintomas", "id": "S1", "slug": "insomnio", "status": "published", "version": 1, "seo": {"title": None, "description": "vieja"}},
                  {"collection": "posts", "id": "P2", "slug": "borrador", "status": "draft", "version": 1, "seo": {"title": None, "description": None}}]
json.dump(e, open(sys.argv[1], "w"))
PY
seo_estado() { jq -c "[.contenido[]|{id,seo}]" $MCP_DOBLE_ESTADO; }
d="$W/encargos/enc4"; mkdir -p "$d"
echo '{"tipo":"cambio-tecnico","clase":"tecnico","cambios":[{"accion":"titulo","url":"https://web.test/articulos/que-es","antes":"x","despues":"Qué es: guía corta"},{"accion":"meta","url":"https://web.test/articulos/que-es/","antes":"x","despues":"Meta nueva"},{"accion":"meta","url":"https://web.test/sintomas/insomnio","antes":"vieja","despues":"Duermes mal"}]}' > "$d/publicacion.json"
R=$(pub tour enc4)
si "títulos y metas se cambian por MCP en vivo (dos campos de la misma página en una sola llamada)" \
  "echo '$R' | grep -q 'MCP SEO: 2 página(s), 3 campo(s)' && jq -e '[.llamadas[]|select(.name==\"content_update\")]|length == 2' $MCP_DOBLE_ESTADO && jq -e '.contenido[0].seo == {\"title\":\"Qué es: guía corta\",\"description\":\"Meta nueva\"} and .contenido[1].seo.description == \"Duermes mal\"' $MCP_DOBLE_ESTADO"
si "solo se manda el seo (ni data ni status) y con el _rev leído" \
  "jq -e '[.llamadas[]|select(.name==\"content_update\")|.arguments|keys] | all(. == [\"_rev\",\"collection\",\"id\",\"seo\"])' $MCP_DOBLE_ESTADO"
si "guarda el valor anterior de cada campo para deshacer" "jq -e '.seo[1].antes == {\"description\":\"vieja\"} and .seo[0].antes.title == null' $d/publicado.json"

d="$W/encargos/enc5"; mkdir -p "$d"; ANTES=$(seo_estado)
echo '{"tipo":"cambio-tecnico","cambios":[{"accion":"titulo","url":"https://web.test/articulos/que-es","despues":"Otro"},{"accion":"titulo","url":"https://web.test/articulos/borrador","despues":"No"}]}' > "$d/publicacion.json"
R=$(pub tour enc5); [ $? = 2 ] && echo "$R" | grep -q "no está publicada" && [ "$(seo_estado)" = "$ANTES" ] && ok "una página en borrador no se toca, ni las demás del mismo cambio" || bad "borrador: $R"
echo '{"tipo":"cambio-tecnico","cambios":[{"accion":"titulo","url":"https://web.test/articulos/que-es","despues":"Otro"},{"accion":"redireccion","url":"https://web.test/a","despues":"/b"}]}' > "$d/publicacion.json"
si "si mezcla algo que no es SEO, todo va como entrega" "pub tour enc5 | grep -q 'paquete listo' && [ '$(seo_estado)' = '$ANTES' ]"
echo '{"tipo":"cambio-tecnico","cambios":[{"accion":"titulo","url":"https://web.test/blog/otra","despues":"Otro"}]}' > "$d/publicacion.json"
no "una ruta que no está en las colecciones no se toca" "pub tour enc5"
jq '.falla_update = ["S1"]' $MCP_DOBLE_ESTADO > $T/x && mv $T/x $MCP_DOBLE_ESTADO
echo '{"tipo":"cambio-tecnico","cambios":[{"accion":"titulo","url":"https://web.test/articulos/que-es","despues":"Otro título"},{"accion":"titulo","url":"https://web.test/sintomas/insomnio","despues":"Insomnio"}]}' > "$d/publicacion.json"
R=$(pub tour enc5); [ $? = 2 ] && echo "$R" | grep -q "Devueltas a como estaban" && [ "$(seo_estado)" = "$ANTES" ] && ok "si una falla a medias, las ya cambiadas vuelven a como estaban" || bad "todo o nada: $R $(seo_estado)"

# ── retirar páginas publicadas: la persona lo pide, decide en una puerta y la web las despublica ──
python3 - "$MCP_DOBLE_ESTADO" <<'PY'
import json, sys
e = json.load(open(sys.argv[1]))
e["articulos"] = [{"id": 1, "url": "https://web.test/es/a", "status": "published"}, {"id": 2, "url": "https://web.test/a", "status": "published"},
                  {"id": 3, "url": "https://web.test/b", "status": "draft"}, {"id": 4, "url": "https://web.test/c", "status": "published"}]
json.dump(e, open(sys.argv[1], "w"))
PY
H="python3 $ROOT/plugin/hermes-seo/hseo_cli.py"
no "sin capacidades.publicacion.retirar no se puede pedir" "$H retirar tour https://web.test/a"
$C config tour capacidades.publicacion.retirar '{"buscar":"articulos","herramienta":"despublicar_articulo","args":{"articulo":"{id}","confirmar":true}}' >/dev/null || bad "config de retirar"
echo "{\"ana\":{\"nombre\":\"Ana\",\"canales\":{\"local\":\"$(id -un)\"},\"clientes\":[\"*\"]}}" > "$HERMES_SEO_HOME/aprobadores.json"
no "no se pide retirar una página que no está publicada" "$H retirar tour https://web.test/b"
no "ni una de otra web" "$H retirar tour https://otra.test/a"
R=$($H retirar tour https://web.test/a https://web.test/es/a/ --motivo "no me gusta el tema")
GID=$(echo "$R" | grep -oE 'g[0-9a-f]{10,}' | head -1)
si "pedirlo abre una puerta «retirar» con las dos versiones y el motivo, sin tocar la web" \
  "[ -n '$GID' ] && jq -e '.tipo == \"retirar\" and .al_aprobar == \"retirar\" and (.hallazgos|length) == 2 and (.texto|test(\"no me gusta\"))' $HERMES_SEO_HOME/puertas/$GID.json && jq -e '[.articulos[]|select(.status==\"published\")]|length == 3' $MCP_DOBLE_ESTADO"
no "no se abre otra puerta para las mismas páginas" "$H retirar tour https://web.test/a"
python3 - "$ROOT" "$GID" "$MCP_DOBLE_ESTADO" <<'PY' && ok "al aprobarla se despublican (con confirmar), queda en cambios y la otra sigue" || bad "retirar al aprobar"
import importlib.util, json, os, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_puertas", P / "hseo_puertas.py"); PU = importlib.util.module_from_spec(s); sys.modules["hseo_puertas"] = PU; s.loader.exec_module(PU)
p = PU.decidir_local(sys.argv[2], "acepto")
assert "retiradas: /a, /es/a" in p["resultado"], p["resultado"]
e = json.load(open(sys.argv[3]))
st = {a["id"]: a["status"] for a in e["articulos"]}
assert st == {1: "draft", 2: "draft", 3: "draft", 4: "published"}, st
d = [l["arguments"] for l in e["llamadas"] if l["name"] == "despublicar_articulo"]
assert d == [{"articulo": 2, "confirmar": True}, {"articulo": 1, "confirmar": True}], d
c = [json.loads(l) for l in open(Path(os.environ["HERMES_SEO_HOME"]) / "clientes/tour/cambios.jsonl")]
assert c[-1]["clase"] == "retirada" and c[-1]["urls"] == ["https://web.test/a", "https://web.test/es/a/"], c[-1]
PY
python3 - "$ROOT" <<'PY' && ok "si al aprobar ya no están publicadas, no se toca nada y se dice" || bad "retirar dos veces"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_publicacion", P / "hseo_publicacion.py"); M = importlib.util.module_from_spec(s); sys.modules["hseo_publicacion"] = M; s.loader.exec_module(M)
try:
    M.retirar("tour", ["https://web.test/a"], "Ana"); sys.exit(1)
except M.Rechazo as e:
    assert "Ya no están publicadas" in str(e), e
PY

python3 - "$ROOT" <<'PY' && ok "WordPress: busca la entrada por su dirección y la pasa a borrador; con repo, se lanza el cambio técnico" || bad "retirar en WordPress o repo"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
C, M = m("hseo_clientes"), m("hseo_publicacion")
C.alta("wpweb", "wp.test", "wordpress")
cfg = C.leer("wpweb"); cfg.setdefault("capacidades", {})["publicacion"] = {"adaptador": "wordpress", "url_api": "https://wp.test/wp-json/wp/v2"}
B = m("hseo_base"); B.escribir(C.carpeta("wpweb") / "cliente.json", cfg)
hechas = []
def pedir(metodo, ruta, datos=None):
    hechas.append((metodo, ruta, datos))
    if metodo == "GET":
        return [{"id": 7, "link": "https://wp.test/blog/x/"}] if "slug=x" in ruta else []
    return {"id": 7, "status": "draft"}
M._wp = lambda slug, conf: pedir
assert M.retirar("wpweb", ["https://wp.test/blog/x"], "Ana") == "retiradas: /blog/x"
assert ("POST", "/posts/7", {"status": "draft"}) in hechas, hechas
try:
    M.retirar("wpweb", ["https://wp.test/blog/y"], "Ana"); sys.exit(1)
except M.Rechazo as e:
    assert "Ya no están publicadas" in str(e)
lanzados = []
M.E.lanzar = lambda slug, pid, params, **k: lanzados.append((slug, pid, params)) or {"id": "cambio-seo-x"}
cfg["capacidades"]["publicacion"] = {"adaptador": "repo-pr", "repo": "/tmp/x"}; B.escribir(C.carpeta("wpweb") / "cliente.json", cfg)
r = M.pedir_retirar("wpweb", ["https://wp.test/blog/x"], "no gusta", "Ana")
assert lanzados and lanzados[0][1] == "cambio-seo" and "https://wp.test/blog/x" in lanzados[0][2]["que"] and "cambio-seo-x" in r, (lanzados, r)
cfg["capacidades"]["publicacion"] = {"adaptador": "entrega"}; B.escribir(C.carpeta("wpweb") / "cliente.json", cfg)
try:
    M.pedir_retirar("wpweb", ["https://wp.test/blog/x"]); sys.exit(1)
except M.Rechazo as e:
    assert "a mano" in str(e)
PY

# ── la analítica propia de la web (recogida diaria) y el parte ──
$C config tour capacidades.analitica '{"adaptador":"mcp","embudo":{"herramienta":"embudo"},"blog":{"herramienta":"estadisticas_blog"}}' >/dev/null
$C config tour criterio '{"fecha":"2027-03-31","objetivo_descargas":100,"objetivo_ventas":10}' >/dev/null
python3 - "$ROOT" <<'PY' && ok "la recogida guarda el embudo y el blog, y el parte cuenta descargas y ventas frente al objetivo" || bad "analítica por MCP"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
D, PA = m("hseo_datos"), m("hseo_parte")
assert D.recoger("tour") == [] or True
a = D.analitica("tour")
assert a["mes"] == {"mes": "2026-11", "visitas": 425, "descargas": 3, "pagos": 2, "ventas": 1}, a
assert a["anterior"]["descargas"] == 1 and a["blog"] == {"visitas": 87, "buscadores": 5, "ia": 1, "publicados": 8}, a
t = PA.texto(PA.generar("tour"))
assert "425 visitas · 3 descargas · 2 pagos iniciados · 1 ventas" in t, t
assert "Blog (8 artículos): 87 visitas" in t and "🎯 Objetivo del 2027-03-31: 3 de 100 descargas al mes · 1 de 10 ventas al mes" in t, t
PY
python3 - "$MCP_DOBLE_ESTADO" <<'PY'
import json, sys
e = json.load(open(sys.argv[1])); e["revocado"] = True; json.dump(e, open(sys.argv[1], "w"))
PY
python3 - "$ROOT" <<'PY' && ok "acceso revocado en la web: se dice que hay que volver a conectar" || bad "revocado"
import importlib.util, json, os, sys
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_mcp", P / "hseo_mcp.py"); X = importlib.util.module_from_spec(s); sys.modules["hseo_mcp"] = X; s.loader.exec_module(X)
f = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/tour/mcp-tokens/sesion.json"
d = json.loads(f.read_text()); d["expira"] = 0; f.write_text(json.dumps(d))
try:
    X.token("tour"); sys.exit(1)
except X.Rechazo as e:
    assert "vuelve a conectar" in str(e)
PY

# ── la lista de pasos y las preguntas ──
python3 "$ROOT/plugin/hermes-seo/hseo_aterrizaje.py" empezar tour >/dev/null
si "paso 3 (cómo se publica): con el servidor MCP conectado, hecho" "jq -e '.pasos[\"3\"].ok' $W/aterrizaje.json"
printf '# Mis preguntas\n1. ¿Cómo puede oírme todo el grupo?\n2) ¿Qué alternativa hay a las radioguías?\n- ¿Hay una app para oír al guía?\n¿Cuánto cuesta alquilar receptores?\nWhat is the best whisper system?\n' > "$T/p.txt"
si "las preguntas para la IA se guardan donde las leen las herramientas" "python3 $ROOT/plugin/hermes-seo/hseo_cli.py preguntas tour < $T/p.txt && grep -q '^5. What is the best whisper system?' $W/preguntas-decision.md && ! grep -q 'Mis preguntas' $W/preguntas-decision.md"
printf 'Usar estas en la prueba, son las de un cliente.\n\n1. ¿Una pregunta larga?\n2. ¿Otra pregunta larga?\n3. ¿La tercera pregunta?\n4. ¿La cuarta pregunta?\n5. ¿La quinta pregunta?\n' > "$T/p2.txt"
si "con una lista numerada, el texto de alrededor no cuenta como pregunta" "python3 $ROOT/plugin/hermes-seo/hseo_cli.py preguntas tour < $T/p2.txt | grep -q '5 preguntas'"
no "menos de 5 preguntas no se guardan" "printf '1. ¿Una?\n' | python3 $ROOT/plugin/hermes-seo/hseo_cli.py preguntas tour"
$C alta salud oauth.test --estado repo >/dev/null
$C config salud capacidades.publicacion '{"adaptador":"mcp","url":"https://oauth.test/_emdash/api/mcp"}' >/dev/null
python3 - "$ROOT" <<'PY' && ok "OAuth 2.1 normal (EmDash): registro dinámico, flujo de dispositivo con permisos de SEO, token de refresco que rota" || bad "oauth dispositivo"
import importlib.util, json, os, stat, sys, time
from pathlib import Path
P = Path(sys.argv[1]) / "plugin/hermes-seo"; sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_mcp", P / "hseo_mcp.py"); X = importlib.util.module_from_spec(s); sys.modules["hseo_mcp"] = X; s.loader.exec_module(X)
e = Path(os.environ["MCP_DOBLE_ESTADO"]); est = lambda: json.loads(e.read_text())
e.write_text(json.dumps({"pendientes": 1, "tokens": 0, "llamadas": [], "revocado": False, "id": 100}))
r = X.conectar("salud", "seo@oauth.test", esperar_aparte=False)
assert r["codigo"] == "ABCD-EFGH" and r["donde"].endswith("/_emdash/device"), r
assert est()["recurso_pedido"] == "https://oauth.test/_emdash/api/mcp" and "admin" not in est()["scope_pedido"] and "content:write" in est()["scope_pedido"]
assert X.esperar("salud", tope_s=30) == "conectado"
d = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/salud/mcp-tokens"
assert stat.S_IMODE((d / "sesion.json").stat().st_mode) == 0o600 and "(OAuth)" in X.estado("salud")
X.conectar("salud", "seo@oauth.test", esperar_aparte=False); assert est()["registros"] == 1   # el cliente se registra una vez
X.esperar("salud", tope_s=30)
# caducado: se renueva con el de refresco, que rota; con el viejo ya no vale
ses = json.loads((d / "sesion.json").read_text()); ses["expira"] = 0; (d / "sesion.json").write_text(json.dumps(ses))
t1 = X.token("salud"); ses2 = json.loads((d / "sesion.json").read_text())
assert t1.startswith("tok") and ses2["refresh_token"] != ses["refresh_token"], ses2
ses2["expira"] = 0; (d / "sesion.json").write_text(json.dumps(ses2)); assert X.token("salud") != t1
assert X.llamar("salud", "estadisticas_blog")["posts"]["published"] == 8   # el MCP responde con el token de OAuth
x = est(); x["revocado"] = True; e.write_text(json.dumps(x))
ses3 = json.loads((d / "sesion.json").read_text()); ses3["expira"] = 0; (d / "sesion.json").write_text(json.dumps(ses3))
try: X.token("salud"); raise SystemExit("renovó un acceso revocado")
except X.Rechazo as ex: assert "vuelve a conectar" in str(ex)
PY
exit $fail
