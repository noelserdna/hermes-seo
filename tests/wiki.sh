#!/usr/bin/env bash
# Memoria de la web sin modelo: páginas fijas en sus momentos (configuración, puerta firmada con su corrección,
# publicación, fin de la estrategia), idempotentes, en index y log, y cada etapa recibe lo que le toca.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HERMES_SEO_DESHACER_S=0
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"
python3 "$P/hseo_clientes.py" alta web web.com --nombre "La Web" >/dev/null
W=$HERMES_SEO_HOME/clientes/web/wiki; mkdir -p $W/concepts; printf '# Wiki\n\n## Concepts\n' > $W/index.md; : > $W/log.md
cp "$ROOT/encargado/wiki/SCHEMA.md" $W/SCHEMA.md 2>/dev/null; sed -i.bak '/## Fixed pages/,$d' $W/SCHEMA.md; (cd $W && git init -q && git add -A && git -c user.name=x -c user.email=x@x commit -qm init)
echo "{\"ana\":{\"nombre\":\"Ana\",\"canales\":{\"telegram\":\"111\",\"local\":\"$(id -un)\"},\"clientes\":[\"*\"]}}" > "$HERMES_SEO_HOME/aprobadores.json"
python3 - "$P" <<'PY' && ok "configuración → negocio.md; puerta rechazada con motivo → decisiones y correcciones; idempotente; index, log y git" || bad "momentos"
import importlib.util, subprocess, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, C, PU, WK = m("hseo_base"), m("hseo_clientes"), m("hseo_puertas"), m("hseo_wiki")
W = C.carpeta("web") / "wiki"
C.config("web", "negocio.publico", "Desarrolladores hispanohablantes")
assert "Desarrolladores hispanohablantes" in (W / "concepts/negocio.md").read_text()
g = PU.abrir("web", tipo="decision", titulo="📊 X", texto="x")["id"]
PU.decidir_local(g, "rechazo", "Menos tecnicismos en el título")
assert "Menos tecnicismos" in (W / "concepts/correcciones.md").read_text()
assert "rechazo" in (W / "concepts/decisiones.md").read_text()
idx = (W / "index.md").read_text(); assert "[[negocio]]" in idx and "[[correcciones]]" in idx and idx.count("[[decisiones]]") == 1
antes = (W / "log.md").read_text(); WK.regenerar_decisiones("web"); assert (W / "log.md").read_text() == antes   # sin cambios, nada
assert "hermes-seo" in subprocess.run(["git", "-C", str(W), "log", "--oneline"], capture_output=True, text=True).stdout
PY
python3 - "$P" <<'PY' && ok "fin de la estrategia → mapa-tematico.md (su sección); la etapa recibe su memoria en el contexto" || bad "estrategia y lectura"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
C, E, WK, ET = m("hseo_clientes"), m("hseo_encargos"), m("hseo_wiki"), m("hseo_etapa")
e = E.lanzar("web", "estrategia")
d = E.carpeta("web", e["id"]); (d / "plan-editorial.md").write_text("# Plan\n\n## Resumen\nx\n\n## Mapa temático: un tema, una página\n- qué es x → /x\n\n## Plan editorial\n- otra cosa\n")
WK.de_salida("web", e["id"], {"pagina": "mapa-tematico", "de": "plan-editorial.md", "seccion": "Mapa temático"})
mt = (C.carpeta("web") / "wiki/concepts/mapa-tematico.md").read_text()
assert "qué es x → /x" in mt and "otra cosa" not in mt, mt
ctx = ET.contexto("web", "redactar"); assert "Memoria que te toca" in ctx and "qué es x → /x" in ctx and "Menos tecnicismos" in ctx, ctx
assert "qué es x" not in ET.contexto("web", "verificar")      # verificar no recibe el mapa
PY
python3 - "$P" <<'PY' && ok "hechos: procedencia y fecha obligatorias, historia al sustituir, relectura e índice" || bad "apuntar"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, C, WK = m("hseo_base"), m("hseo_clientes"), m("hseo_wiki")
W = C.carpeta("web") / "wiki"
try: WK.apuntar("web", "publico", "Lectoras de 45-60 años", ""); raise SystemExit("sin fuente pasó")
except B.Rechazo: pass
try: WK.apuntar("web", "negocio", "x", "https://a"); raise SystemExit("escribió en una página fija")
except B.Rechazo: pass
WK.apuntar("web", "publico", "El 70 % entra desde el móvil", "datos/gsc/2026-11-20.json")
WK.apuntar("web", "publico", "El 80 % entra desde el móvil", "datos/gsc/2026-11-27.json", sustituye="El 70 %")
s = (W / "concepts/publico.md").read_text()
assert "~~El 70 % entra desde el móvil" in s and "era así hasta" in s and "El 80 % entra desde el móvil _(fuente: datos/gsc/2026-11-27.json ·" in s, s
assert "[[publico]]" in (W / "index.md").read_text() and "sustituido" in (W / "log.md").read_text()
PY
python3 - "$P" <<'PY' && ok "decisiones humanas: no las cambia una inferencia ni una búsqueda; sí otra persona o un CONFLICTO (sin borrar)" || bad "decisiones"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, C, WK = m("hseo_base"), m("hseo_clientes"), m("hseo_wiki")
W = C.carpeta("web") / "wiki"
WK.apuntar("web", "decision-lecciones", "Las lecciones nuevas se montan en el repo", "decisión de Ana por Telegram")
for f in ("inferencia del encargado", "búsqueda sin resultados en el repo"):
    try: WK.apuntar("web", "decision-lecciones", "Las lecciones nuevas las crea el sistema", f); raise SystemExit("pasó " + f)
    except B.Rechazo: pass
WK.apuntar("web", "estrategia", "Ritmo: 1 artículo nuevo por semana", "decisión de Ana por correo")
try: WK.apuntar("web", "estrategia", "Ritmo: 3 por semana", "inferencia del parte", sustituye="Ritmo: 1"); raise SystemExit("anuló una decisión")
except B.Rechazo: pass
WK.apuntar("web", "estrategia", "Ritmo: 3 por semana", "inferencia del parte", sustituye="Ritmo: 1", conflicto="decisión de Ana (correo) frente a inferencia del parte")
s = (W / "concepts/estrategia.md").read_text()
assert "- Ritmo: 1 artículo nuevo por semana _(fuente: decisión de Ana" in s and "~~" not in s and "- CONFLICTO: Ritmo: 3 por semana" in s, s
WK.apuntar("web", "decision-lecciones", "Las lecciones nuevas las monta el sistema", "decisión de Ana por Telegram", sustituye="se montan en el repo")
assert "~~Las lecciones nuevas se montan en el repo" in (W / "concepts/decision-lecciones.md").read_text()
PY
python3 - "$P" <<'PY' && ok "revisar: avisa (sin error) de hechos sin procedencia, páginas huérfanas y enlaces rotos" || bad "revisar"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
C, WK = m("hseo_clientes"), m("hseo_wiki")
W = C.carpeta("web") / "wiki"
(W / "concepts/vieja.md").write_text("---\ntitle: Vieja\n---\n\n# Vieja\n\n## Hechos\n- algo sin fuente\n")
idx = W / "index.md"; idx.write_text(idx.read_text() + "- [[no-existe]] — rota\n")
av = "\n".join(WK.revisar("web"))
assert "vieja: no está en index.md" in av and "vieja: sin «sources»" in av and "vieja: 1 hecho(s) sin procedencia" in av and "[[no-existe]]" in av, av
assert "publico:" not in av and "estrategia: 1 hecho" not in av, av   # lo escrito con apuntar está en regla
PY
python3 "$P/hseo_cli.py" wiki sembrar web | grep -q "Memoria sembrada" && grep -q "## Fixed pages" $W/SCHEMA.md && grep -q "## Facts: provenance" $W/SCHEMA.md && ok "sembrar: idempotente y el SCHEMA conoce las páginas fijas y las reglas de los hechos" || bad "sembrar"
{ python3 "$P/hseo_cli.py" wiki apuntar web publico "Sin fuente" 2>&1 || true; } | grep -q "procedencia" && python3 "$P/hseo_cli.py" wiki revisar web | grep -q "huérfana" && ok "hseo wiki apuntar|revisar por la línea de órdenes" || bad "cli wiki"
exit $fail
