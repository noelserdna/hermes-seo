#!/usr/bin/env bash
# Adaptadores de publicación (lo que ejecuta el notario al aprobar «Publicar»): entrega, repo-pr y WordPress, con la
# política «antes de publicar», la pausa y cambios.jsonl; y el despliegue comprobado (la página, no el silencio del
# registro). Sin red: repo git local, gh falso, un WordPress falso y un lector de páginas inyectado.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d)
export HERMES_SEO_HOME="$T/home" FALSO_GH="$T/gh" PATH="$ROOT/tests/dobles:$PATH"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
C="python3 $ROOT/plugin/hermes-seo/hseo_clientes.py"
encargo() {  # encargo <web> <id> <publicacion.json>
  local d="$HERMES_SEO_HOME/clientes/$1/encargos/$2"; mkdir -p "$d"
  printf '%s' "$3" > "$d/publicacion.json"
  printf -- '---\ntitulo: Qué es X\nmeta_descripcion: Todo sobre X\n---\n# Qué es X\n\nX es **una cosa** con [enlace](https://x.org).\n\n- uno\n- dos\n' > "$d/borrador.md"
}
py() { python3 - "$ROOT" "$@" <<'PY'
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("hseo_publicacion", Path(sys.argv[1]) / "plugin/hermes-seo/hseo_publicacion.py")
P = importlib.util.module_from_spec(spec); sys.modules["hseo_publicacion"] = P; spec.loader.exec_module(P)
try:
    print(P.publicar(sys.argv[2], sys.argv[3], "Ana (telegram)"))
except P.Rechazo as e:
    print("RECHAZO", e); sys.exit(2)
PY
}

# ── entrega ──
$C alta ajena ajena.com --estado sin-acceso >/dev/null
encargo ajena enc1 '{"tipo":"nuevo","url":"https://ajena.com/que-es-x","contenido":"borrador.md","clase":"articulo","hipotesis":"Entrar en el top 10 de «qué es x» en 8 semanas"}'
R=$(py ajena enc1); [ $? = 0 ] && ok "entrega: publica el paquete" || bad "entrega: $R"
D="$HERMES_SEO_HOME/clientes/ajena/entregas/enc1"
[ -f "$D/LEEME.md" ] && grep -q "Qué es X" "$D/LEEME.md" && grep -q "<strong>una cosa</strong>" "$D/contenido.html" && ok "entrega: LEEME, Markdown y HTML" || bad "entrega: ficheros"
grep -q '"clase": "articulo"' "$HERMES_SEO_HOME/clientes/ajena/cambios.jsonl" && grep -q "top 10" "$HERMES_SEO_HOME/clientes/ajena/cambios.jsonl" && ok "cambios.jsonl con clase e hipótesis" || bad "cambios.jsonl"
encargo ajena enc2 '{"tipo":"cambio-tecnico","cambios":[{"accion":"titulo","url":"https://ajena.com/","antes":"Inicio","despues":"Ajena: qué hacemos"}],"hipotesis":"CTR +1 punto","como_deshacer":"Volver al título anterior"}'
py ajena enc2 >/dev/null && grep -q "Ajena: qué hacemos" "$HERMES_SEO_HOME/clientes/ajena/entregas/enc2/LEEME.md" && ok "entrega: cambio técnico con antes y después" || bad "entrega: cambio técnico"
encargo ajena enc3 '{"tipo":"nuevo"}'
R=$(py ajena enc3); [ $? = 2 ] && ok "sin contenido no se publica" || bad "sin contenido: $R"

# ── repo-pr ──
git init -q --bare "$T/origen.git"; git clone -q "$T/origen.git" "$T/web" 2>/dev/null
git -C "$T/web" -c user.name=t -c user.email=t@t commit -q --allow-empty -m inicio && git -C "$T/web" push -q origin HEAD:main 2>/dev/null
$C alta conrepo conrepo.com --estado repo >/dev/null
$C config conrepo capacidades.publicacion "{\"adaptador\":\"repo-pr\",\"repo\":\"$T/web\",\"contenido_dir\":\"src/content/blog\",\"extension\":\".mdx\",\"frontmatter\":{\"title\":\"{titulo}\",\"description\":\"{meta_descripcion}\",\"pubDate\":\"{fecha}\",\"draft\":\"false\"},\"autor_git\":\"Equipo <equipo@conrepo.com>\"}" >/dev/null
encargo conrepo enc1 '{"tipo":"nuevo","url":"https://conrepo.com/blog/qué-es-x/","contenido":"borrador.md","clase":"articulo","hipotesis":"h"}'
R=$(py conrepo enc1); [ $? = 0 ] && echo "$R" | grep -q "pull/42" && ok "repo-pr: PR abierto" || bad "repo-pr: $R"
git -C "$T/origen.git" rev-parse -q --verify refs/heads/hseo/enc1 >/dev/null && ok "repo-pr: la rama hseo/enc1 está en el remoto" || bad "repo-pr: rama"
F=$(git -C "$T/origen.git" show hseo/enc1:src/content/blog/que-es-x.mdx 2>/dev/null)
echo "$F" | grep -q '^title: "Qué es X"' && echo "$F" | grep -q '^draft: "false"' && echo "$F" | grep -q '# Qué es X' && ok "repo-pr: fichero con su cabecera y el slug sin tildes" || bad "repo-pr: contenido ($F)"
git -C "$T/origen.git" log -1 --format='%an <%ae>' hseo/enc1 | grep -q 'Equipo <equipo@conrepo.com>' && ok "repo-pr: autor de la web" || bad "repo-pr: autor"
grep -q -- "--base main" "$FALSO_GH" && grep -q "Hipótesis: h" "$FALSO_GH" && ok "repo-pr: PR contra main con clase e hipótesis" || bad "repo-pr: gh"
git -C "$T/origen.git" rev-parse -q --verify refs/heads/main >/dev/null && [ "$(git -C "$T/origen.git" rev-parse main)" = "$(git -C "$T/web" rev-parse HEAD)" ] && ok "repo-pr: main no se toca" || bad "repo-pr: main cambió"
mkdir -p "$HERMES_SEO_HOME/clientes/conrepo/extensiones"
printf '#!/usr/bin/env bash\necho "desplegando $1" > %s/desplegado\n' "$T" > "$HERMES_SEO_HOME/clientes/conrepo/extensiones/desplegar.sh"
$C config conrepo capacidades.publicacion.desplegar "desplegar.sh {pr}" >/dev/null
encargo conrepo enc2 '{"tipo":"nuevo","titulo":"Otra","contenido":"borrador.md"}'
py conrepo enc2 | grep -q "despliegue lanzado" && sleep 1 && grep -q "desplegando 42" "$T/desplegado" && ok "repo-pr: lanza el despliegue de la web con el número del PR" || bad "repo-pr: despliegue"
$C config conrepo capacidades.publicacion.desplegar "../../../malo.sh" >/dev/null
encargo conrepo enc3 '{"tipo":"nuevo","titulo":"Tercera","contenido":"borrador.md"}'
R=$(py conrepo enc3); echo "$R" | grep -q "no encuentro el script" && ok "repo-pr: el despliegue solo desde las extensiones de la web" || bad "repo-pr: script fuera ($R)"

$C config conrepo capacidades.publicacion.desplegar "desplegar.sh {pr}" >/dev/null; rm -f "$T/desplegado"; : > "$FALSO_GH"
encargo conrepo enc5 '{"tipo":"nuevo","titulo":"Con PR propio","pr":"https://github.com/ejemplo/web/pull/77"}'
R=$(py conrepo enc5); sleep 1
echo "$R" | grep -q "pull/77 · despliegue lanzado" && grep -q "desplegando 77" "$T/desplegado" && [ ! -s "$FALSO_GH" ] && ok "repo-pr: si la etapa ya abrió el PR, solo se despliega" || bad "repo-pr con PR propio: $R"

# ── política antes de publicar y pausa ──
printf '#!/usr/bin/env bash\necho "la web sirve una copia: hay partido"; exit 1\n' > "$HERMES_SEO_HOME/clientes/conrepo/extensiones/ventana.sh"
$C config conrepo politicas.antes_de_publicar ventana.sh >/dev/null
encargo conrepo enc4 '{"tipo":"nuevo","titulo":"Cuarta","contenido":"borrador.md"}'
R=$(py conrepo enc4); [ $? = 2 ] && echo "$R" | grep -q "hay partido" && ok "antes de publicar: la política del cliente lo impide con su motivo" || bad "antes de publicar: $R"
$C config conrepo politicas.antes_de_publicar "" >/dev/null; $C config conrepo politicas.pausado true >/dev/null
R=$(py conrepo enc4); echo "$R" | grep -q "en pausa" && ok "en pausa no se publica" || bad "pausa: $R"

# ── WordPress (servidor falso) ──
PUERTO=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
python3 - "$PUERTO" "$T/wp" <<'PY' &
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
log = open(sys.argv[2], "a")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _r(self, cuerpo):
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(json.dumps(cuerpo).encode())
    def do_GET(self):
        log.write(f"GET {self.path}\n"); log.flush()
        self._r([{"id": 7}] if "slug=existente" in self.path else [])
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); d = json.loads(self.rfile.read(n) or b"{}")
        log.write(f"POST {self.path} {self.headers.get('Authorization')} {json.dumps(d, ensure_ascii=False)}\n"); log.flush()
        self._r({"id": 9, "link": "https://wp.test/?p=9"})
HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
PY
SRV=$!; disown $SRV 2>/dev/null; trap 'kill $SRV 2>/dev/null; rm -rf "$T"' EXIT; sleep 0.5
$C alta wpweb wp.test --estado wordpress >/dev/null
$C config wpweb capacidades.publicacion "{\"adaptador\":\"wordpress\",\"url_api\":\"https://wp.test/wp-json\"}" >/dev/null
python3 - "$HERMES_SEO_HOME/clientes/wpweb/cliente.json" "$PUERTO" <<'PY'
import json, sys
f = sys.argv[1]; c = json.load(open(f)); c["capacidades"]["publicacion"]["url_api"] = f"http://127.0.0.1:{sys.argv[2]}/wp-json"
json.dump(c, open(f, "w"))
PY
encargo wpweb enc1 '{"tipo":"nuevo","url":"https://wp.test/que-es-x/","contenido":"borrador.md"}'
R=$(py wpweb enc1); echo "$R" | grep -q "Faltan WP_USUARIO" && ok "wordpress: sin claves, error claro" || bad "wordpress sin claves: $R"
printf 'WP_USUARIO=editor\nWP_APP_PASSWORD=abcd efgh\n' > "$HERMES_SEO_HOME/clientes/wpweb/secretos.env"
R=$(py wpweb enc1); echo "$R" | grep -q "publicada: https://wp.test/?p=9" && ok "wordpress: publica la entrada" || bad "wordpress: $R"
grep -q 'POST /wp-json/wp/v2/posts Basic ZWRpdG9yOmFiY2QgZWZnaA==' "$T/wp" && grep -q '"slug": "que-es-x"' "$T/wp" && grep -q '<strong>una cosa</strong>' "$T/wp" && grep -q '"status": "publish"' "$T/wp" && ok "wordpress: contraseña de aplicación, slug y HTML" || bad "wordpress: petición ($(cat $T/wp))"
encargo wpweb enc2 '{"tipo":"actualizacion","url":"https://wp.test/existente/","contenido":"borrador.md"}'
py wpweb enc2 | grep -q "actualizada" && grep -q 'POST /wp-json/wp/v2/posts/7' "$T/wp" && ok "wordpress: actualiza la entrada que ya existe" || bad "wordpress: actualización"
encargo wpweb enc3 '{"tipo":"actualizacion","url":"https://wp.test/no-existe/","contenido":"borrador.md"}'
R=$(py wpweb enc3); echo "$R" | grep -q "No encuentro en WordPress" && ok "wordpress: no inventa una página que no existe" || bad "wordpress: $R"
# ── despliegue comprobado, no deducido ──
# Incidente del 14-12-2026: tres PR ya publicados salieron como «⚠️ Sin publicar» porque el registro del despliegue se
# quedó en DESPLIEGUE_EN_CURSO y a las 2 h de silencio se dio por fallido. Ahora se mira la página (lector inyectado:
# aquí no hay red) y, si no se puede saber, es «sin confirmar», no «falló».
export HSEO_SIN_RED=1
$C alta desp desp.com --estado repo >/dev/null
$C config desp capacidades.publicacion "{\"adaptador\":\"repo-pr\",\"repo\":\"$T/web\",\"desplegar\":\"desplegar.sh {pr}\"}" >/dev/null
mkdir -p "$HERMES_SEO_HOME/clientes/desp/extensiones"
printf '#!/usr/bin/env bash\necho ">> Pruebas"\n' > "$HERMES_SEO_HOME/clientes/desp/extensiones/desplegar.sh"
encargo desp desp1 '{"tipo":"nuevo","titulo":"Qué es X","url":"https://desp.com/blog/que-es-x","pr":"https://github.com/ejemplo/web/pull/9","clase":"articulo","hipotesis":"h"}'
R=$(py desp desp1); sleep 1
echo "$R" | grep -q "despliegue lanzado" && ! grep -qs '"encargo": "desp1"' "$HERMES_SEO_HOME/clientes/desp/cambios.jsonl" && ok "al lanzar el despliegue todavía no se apunta en cambios.jsonl" || bad "cambios.jsonl al lanzar ($R)"

python3 - "$ROOT/plugin/hermes-seo" <<'PY' && ok "comprobar_publicado: 200 e indexable, bien; noindex, canónica ajena, 404 o título distinto, mal; sin poder mirar, no se sabe" || bad "comprobar_publicado"
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import hseo_publicacion as PUB
U = "https://desp.com/blog/que-es-x"
BIEN = ('<html><head><title>Qué es X | Desp</title><meta name="description" content="x">'
        '<link rel="canonical" href="https://www.desp.com/blog/que-es-x/"></head><body><h1>Qué es X</h1></body></html>')
def pagina(html=BIEN, estado=200, cab=None, final=None):
    return lambda url: {"estado": estado, "url_final": final or url, "cabeceras": cab or {}, "html": html}
c = PUB.comprobar_publicado([U], "Qué es X", pagina())
assert c["ok"] is True and c["paginas"][0]["ok"] and not c["problemas"], c       # canónica propia (con www y barra)
c = PUB.comprobar_publicado(U, None, pagina(BIEN.replace("<head>", "<head><meta content='noindex, follow' name='robots'>")))
assert c["ok"] is False and "noindex (meta robots)" in c["texto"], c
c = PUB.comprobar_publicado([U], None, pagina(cab={"x-robots-tag": "noindex"}))
assert c["ok"] is False and "X-Robots-Tag" in c["texto"], c
c = PUB.comprobar_publicado([U], None, pagina(BIEN.replace("/blog/que-es-x/", "/blog/otra/")))
assert c["ok"] is False and "canónica apunta a otra página" in c["texto"], c
c = PUB.comprobar_publicado([U], None, pagina(BIEN.replace('<link rel="canonical" href="https://www.desp.com/blog/que-es-x/">', "")))
assert c["ok"] is True, c                                                          # sin canónica no es un problema
c = PUB.comprobar_publicado([U], None, pagina("", 404))
assert c["ok"] is False and "responde 404" in c["texto"], c
c = PUB.comprobar_publicado([U], "Otro título", pagina())
assert c["ok"] is False and "título esperado" in c["texto"], c
c = PUB.comprobar_publicado([U], None, lambda url: {"estado": 0, "error": "sin red"})
assert c["ok"] is None and not c["problemas"], c
assert PUB.comprobar_publicado([], None, pagina())["ok"] is None
assert PUB.comprobar_publicado([U])["ok"] is None                                  # el lector de verdad, con HSEO_SIN_RED: no sale a la red
def revienta(url):
    raise RuntimeError("boom")
assert PUB.comprobar_publicado([U], None, revienta)["ok"] is None                  # nunca lanza
vistas = []
PUB.comprobar_publicado([U + str(i) for i in range(9)], None, lambda u: vistas.append(u) or {"estado": 200, "html": ""})
assert len(vistas) == PUB.COMPROBAR_MAX
PY

python3 - "$ROOT/plugin/hermes-seo" <<'PY' && ok "despliegue: un registro que calla más de 2 h no es «falló»: publicado si la web lo confirma, «sin confirmar» si no se puede saber" || bad "estado_despliegue"
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import hseo_publicacion as PUB
W = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/desp"
log = W / "logs" / "desplegar-desp1.log"
def registro(texto, horas=0.0):
    log.parent.mkdir(parents=True, exist_ok=True); log.write_text(texto)
    t = time.time() - horas * 3600; os.utime(log, (t, t))
BIEN = '<html><head><title>Qué es X | Desp</title></head><body><h1>Qué es X</h1></body></html>'
pagina = lambda html=BIEN, estado=200: (lambda url: {"estado": estado, "url_final": url, "cabeceras": {}, "html": html})
caida = lambda url: {"estado": 0, "error": "sin red"}
nose, fusionado, abierto = (lambda s, p: None), (lambda s, p: True), (lambda s, p: False)
E = lambda **kw: PUB.estado_despliegue("desp", "desp1", **kw)
EN_CURSO = ">> Pruebas\n⚠️ aviso que no es un fallo\nOK publicado: «Qué es X» (PR #9)\nDESPLIEGUE_EN_CURSO job-1\n"

registro(EN_CURSO)                                             # reciente: sigue, aunque lleve un ⚠️ por medio
assert E(lector=caida, fusionado=nose) is None
registro(EN_CURSO, horas=3)                                    # el caso real: registro correcto y 3 h de silencio
r = E(lector=caida, fusionado=nose)                            # no se puede mirar: sin confirmar, nunca «falló»
assert r["estado"] == "sin-confirmar" and r["ok"] is False and not r["liga"] and "OK publicado" in r["texto"], r
assert "No lo doy por fallido" in r["texto"]
r = E(lector=pagina(), fusionado=nose)                         # la página responde bien: publicado
assert r["ok"] is True and r["estado"] == "publicado" and r["confirmado"] == "web" and "comprobado en la" in r["texto"], r
r = E(lector=pagina(BIEN.replace("<head>", '<head><meta name="robots" content="noindex">')), fusionado=fusionado)
assert r["estado"] == "sin-confirmar" and any("noindex" in a for a in r["avisos"]) and "el PR está fusionado" in r["texto"], r
r = E(lector=pagina("", 404), fusionado=abierto)
assert r["estado"] == "sin-confirmar" and "sin fusionar" in r["texto"] and "responde 404" in r["texto"], r

# una página que ya existía (actualización) y un registro sin «OK publicado»: que responda 200 no prueba nada
pub = W / "encargos/desp1/publicacion.json"; original = pub.read_text()
pub.write_text(json.dumps({**json.loads(original), "tipo": "actualizacion"}))
registro(">> Pruebas\n", horas=3)
assert E(lector=pagina(), fusionado=nose)["estado"] == "sin-confirmar"
assert E(lector=pagina(), fusionado=fusionado)["estado"] == "publicado"    # con el PR fusionado, sí
pub.write_text(original)

# con DESPLIEGUE_OK se mira además la página: un noindex es un aviso, no cambia el resultado
registro(">> Pruebas\nOK publicado: «Qué es X» (PR #9)\nDESPLIEGUE_OK 1\n")
r = E(lector=pagina())
assert r["ok"] is True and r["estado"] == "publicado" and r["avisos"] == [], r
r = E(lector=pagina(BIEN.replace("<head>", '<head><meta name="robots" content="noindex">')))
assert r["ok"] is True and len(r["avisos"]) == 1 and "noindex" in r["avisos"][0], r
assert E(lector=caida)["avisos"] == []                         # no se pudo mirar: sin aviso (no se inventa)
# si la política de la web dice que ahora sirve una copia, no se mira (daría un aviso falso)
(W / "extensiones/ventana.sh").write_text('#!/usr/bin/env bash\necho "hay partido"; exit 1\n')
cfg = json.loads((W / "cliente.json").read_text()); cfg.setdefault("politicas", {})["antes_de_publicar"] = "ventana.sh"
(W / "cliente.json").write_text(json.dumps(cfg))
def no_mirar(url):
    raise AssertionError("no debía mirar la web")
assert E(lector=no_mirar)["avisos"] == []
registro(EN_CURSO, horas=3)
r = E(lector=no_mirar, fusionado=fusionado)
assert r["estado"] == "sin-confirmar" and "hay partido" in r["texto"], r
cfg["politicas"].pop("antes_de_publicar"); (W / "cliente.json").write_text(json.dumps(cfg))

registro(">> Pruebas\nERROR los tests fallan\nDESPLIEGUE_FALLO\n")            # un fallo dicho por el registro sigue siendo un fallo
r = E(lector=pagina())
assert r["estado"] == "fallo" and r["ok"] is False and "tests fallan" in r["texto"], r
registro("DESPLIEGUE_MODO_LIGA\n")
assert E()["estado"] == "liga" and E()["liga"] is True
PY

python3 - "$ROOT/plugin/hermes-seo" <<'PY' && ok "cambios.jsonl se escribe al TERMINAR el despliegue, con su resultado y su hora, una sola vez; si falló, no" || bad "cambios.jsonl al terminar"
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import hseo_publicacion as PUB
W = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/desp"
log = W / "logs" / "desplegar-desp1.log"
cambios = lambda: [json.loads(l) for l in (W / "cambios.jsonl").read_text().splitlines()] if (W / "cambios.jsonl").exists() else []
log.write_text("ERROR x\nDESPLIEGUE_FALLO\n")
assert PUB.cerrar_despliegue("desp", "desp1", PUB.estado_despliegue("desp", "desp1"), "Ana (correo)") is False and cambios() == []
assert PUB.cerrar_despliegue("desp", "desp1", {"ok": False, "estado": "sin-confirmar", "texto": "?"}, "Ana") is False and cambios() == []
log.write_text(">> Pruebas\nOK publicado: «Qué es X» (PR #9)\nDESPLIEGUE_OK 1\n")
t = time.time() - 5400; os.utime(log, (t, t))                # el despliegue acabó hace hora y media
r = PUB.estado_despliegue("desp", "desp1", lector=lambda u: {"estado": 200, "url_final": u, "cabeceras": {}, "html": ""})
assert PUB.cerrar_despliegue("desp", "desp1", r, "Ana (correo)") is True
c, = cambios()
assert c["encargo"] == "desp1" and c["id"] == "c-desp1" and c["clase"] == "articulo" and c["hipotesis"] == "h", c
assert c["url"] == "https://desp.com/blog/que-es-x" and c["firma"] == "Ana (correo)" and c["adaptador"] == "repo-pr", c
assert c["despliegue"] == "publicado" and "OK publicado" in c["resultado"], c
assert c["ts"] == time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(t))), c    # la hora en que acabó, no la de ahora
assert PUB.cerrar_despliegue("desp", "desp1", r, "Ana (correo)") is False and len(cambios()) == 1    # no se repite
PY

python3 - "$ROOT/plugin/hermes-seo" <<'PY' && ok "el bucle: «sin confirmar» se dice una vez (no «falló»), se vuelve a mirar en silencio y, al confirmarse, avisa y apunta el cambio" || bad "bucle del despliegue"
import asyncio, json, os, sys, time, types
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P.parent))
g = types.ModuleType("gateway"); gs = types.ModuleType("gateway.session"); gw = types.ModuleType("gateway.wake")
gs.SessionSource = object; gw.deliver_wake = None
sys.modules.update({"gateway": g, "gateway.session": gs, "gateway.wake": gw})
import importlib.util
spec = importlib.util.spec_from_file_location("hermes_seo", P / "__init__.py", submodule_search_locations=[str(P)])
M = importlib.util.module_from_spec(spec); sys.modules["hermes_seo"] = M; spec.loader.exec_module(M)
PU, PUB, B = M._cargar("hseo_puertas"), M._cargar("hseo_publicacion"), M._cargar("hseo_base")
W = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/desp"
(W / "cambios.jsonl").unlink()
log = W / "logs" / "desplegar-desp1.log"
log.write_text(">> Pruebas\nDESPLIEGUE_EN_CURSO job-1\n"); t = time.time() - 3 * 3600; os.utime(log, (t, t))
enviados = []
class Bot:
    async def send_message(self, **kw): enviados.append(kw)
gid = PU.abrir("desp", tipo="publicar", titulo="🚀 Qué es X", texto="x")["id"]
p = PU.leer(gid); p.update(estado="firmada", encargo="desp1", firma="Ana (correo)", resultado="PR https://x/pull/9 · despliegue lanzado",
                           telegram=[{"chat": 111, "msg": 4242}]); B.escribir(PU.indice(gid), p)
corre = lambda: asyncio.run(M._resultado_despliegue(Bot(), PU.leer(gid)))
PUB._pr_fusionado = lambda s, pub: None
PUB._leer_web = lambda url, espera=8: {"estado": 0, "error": "sin red"}
corre()
d = PU.leer(gid)["despliegue"]
assert d["estado"] == "sin-confirmar" and len(enviados) == 1 and enviados[0]["text"].startswith("❓"), (d, enviados)
assert "falló" not in enviados[0]["text"] and enviados[0]["reply_to_message_id"] == 4242
assert not (W / "cambios.jsonl").exists()                                   # sin confirmar no es un cambio publicado
corre(); assert len(enviados) == 1                                          # aún no toca volver a mirar
p = PU.leer(gid); p["despliegue"]["visto"] = 0; B.escribir(PU.indice(gid), p)
corre(); assert len(enviados) == 1 and PU.leer(gid)["despliegue"]["visto"] > 0   # miró, sigue sin saberse: calla
p = PU.leer(gid); p["despliegue"]["visto"] = 0; B.escribir(PU.indice(gid), p)
PUB._leer_web = lambda url, espera=8: {"estado": 200, "url_final": url, "cabeceras": {}, "html": "<title>Qué es X</title>"}
corre()
d = PU.leer(gid)["despliegue"]
assert d["estado"] == "publicado" and d["ok"] is True and len(enviados) == 2 and enviados[1]["text"].startswith("✅"), (d, enviados)
c, = [json.loads(l) for l in (W / "cambios.jsonl").read_text().splitlines()]
assert c["encargo"] == "desp1" and c["firma"] == "Ana (correo)" and c["despliegue"] == "publicado", c
corre(); assert len(enviados) == 2                                          # y ya no se toca más
avisos = [json.loads(l) for l in (Path(os.environ["HERMES_SEO_HOME"]) / "contadores.jsonl").read_text().splitlines()]
assert [a["tipo"] for a in avisos if a["clase"] == "aviso" and a.get("canal") == "telegram"] == ["resultado", "resultado"], avisos
PY

# ── un cambio técnico cuya ficha apunta a un borrador que no existe (pasó el 15-12-2026): no es motivo de fallo ──
python3 - "$ROOT" <<'PY' && ok "cambio técnico con «contenido» inexistente: se ignora; en un artículo sigue siendo un fallo; nunca sale de la carpeta" || bad "contenido inexistente"
import importlib.util, json, os, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("hseo_publicacion", Path(sys.argv[1]) / "plugin/hermes-seo/hseo_publicacion.py")
P = importlib.util.module_from_spec(spec); sys.modules["hseo_publicacion"] = P; spec.loader.exec_module(P)
d = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/ajena/encargos/tec1"; d.mkdir(parents=True)
(d / "publicacion.json").write_text(json.dumps({"tipo": "cambio-tecnico", "contenido": "borrador.md", "pr": "https://x/pull/1"}))
pub, meta, cuerpo = P._leer_publicacion("ajena", "tec1")
assert "contenido" not in pub and cuerpo == "", pub
for mal in ({"tipo": "nuevo", "contenido": "borrador.md"}, {"tipo": "cambio-tecnico", "contenido": "../../cliente.json"}):
    (d / "publicacion.json").write_text(json.dumps(mal))
    try:
        P._leer_publicacion("ajena", "tec1"); raise SystemExit(1)
    except P.Rechazo:
        pass
PY
exit $fail
