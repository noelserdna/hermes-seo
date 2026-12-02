#!/usr/bin/env bash
# Revisión de la puerta: cambiar la fecha de una página sin cambiar su texto (Google, 24-11-2026: «Avoid changing a
# page's date unless the content has substantially changed»). Aviso no grave, mirado en el diff del worktree.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas"; mkdir -p "$HOME"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
"$ROOT/hseo" alta web web.com >/dev/null
REPO="$T/repo"; mkdir -p "$REPO/src"; git -C "$REPO" init -q -b main
python3 - "$REPO/src/a.md" <<'PY'
import sys
open(sys.argv[1], "w").write("---\ntitle: A\nupdatedDate: 2026-10-01\n---\n" + "\n".join(f"Frase número {i} del artículo." for i in range(40)) + "\n")
PY
git -C "$REPO" add -A && git -C "$REPO" -c user.name=t -c user.email=t@t commit -qm base
python3 - "$HERMES_SEO_HOME/clientes/web/cliente.json" "$REPO" <<'PY'
import json, sys
p, repo = sys.argv[1], sys.argv[2]
c = json.load(open(p)); c.setdefault("capacidades", {})["publicacion"] = {"adaptador": "repo-pr", "repo": repo, "rama": "main"}
json.dump(c, open(p, "w"), ensure_ascii=False, indent=1)
PY
wt() { git -C "$REPO" worktree add -q -b "$1" "$HERMES_SEO_HOME/clientes/web/wt/$1" main; echo "$HERMES_SEO_HOME/clientes/web/wt/$1"; }
cm() { git -C "$1" -c user.name=t -c user.email=t@t commit -qam cambio; }
avisos() { python3 - "$ROOT/plugin/hermes-seo" "$1" <<'PY'
import importlib.util, json, sys
from pathlib import Path
s = importlib.util.spec_from_file_location("hseo_revision", Path(sys.argv[1]) / "hseo_revision.py")
R = importlib.util.module_from_spec(s); sys.modules["hseo_revision"] = R; s.loader.exec_module(R)
a = []; R._fechas("web", sys.argv[2], a); print(json.dumps(a, ensure_ascii=False))
PY
}
# 1. solo la fecha
W=$(wt solo-fecha); sed -i.bak 's/2026-10-01/2026-11-30/' "$W/src/a.md" && rm "$W/src/a.md.bak"; cm "$W"
A=$(avisos solo-fecha)
echo "$A" | jq -e 'length == 1 and .[0].codigo == "fecha-sin-cambio" and .[0].grave == false and (.[0].texto | test("sin cambiar el texto"))' >/dev/null \
  && ok "solo cambia la fecha: aviso no grave" || bad "solo fecha ($A)"
# 2. fecha y una frase (2,5 % del texto)
W=$(wt poco); sed -i.bak -e 's/2026-10-01/2026-11-30/' -e 's/Frase número 3 del/Frase cambiada del/' "$W/src/a.md" && rm "$W/src/a.md.bak"; cm "$W"
A=$(avisos poco)
echo "$A" | jq -e 'length == 1 and (.[0].texto | test("[23] % del texto"))' >/dev/null && ok "fecha y un cambio pequeño: aviso con el porcentaje" || bad "poco ($A)"
# 3. fecha y un cambio sustancial (10 de 40 frases)
W=$(wt mucho); python3 - "$W/src/a.md" <<'PY'
import re, sys
p = sys.argv[1]; t = open(p).read().replace("2026-10-01", "2026-11-30")
t = re.sub(r"Frase número ([0-9]) del", r"Frase reescrita \1 del", t)
open(p, "w").write(t)
PY
cm "$W"
A=$(avisos mucho); [ "$A" = "[]" ] && ok "fecha con un cambio sustancial: sin aviso" || bad "mucho ($A)"
# 4. texto sin tocar la fecha
W=$(wt sin-fecha); sed -i.bak 's/Frase número 5 del/Otra frase del/' "$W/src/a.md" && rm "$W/src/a.md.bak"; cm "$W"
A=$(avisos sin-fecha); [ "$A" = "[]" ] && ok "sin tocar la fecha: sin aviso" || bad "sin fecha ($A)"
# 5. sin worktree (webs por MCP): no mira nada ni falla
A=$(avisos no-existe); [ "$A" = "[]" ] && ok "sin worktree: nada" || bad "sin worktree ($A)"
# 6. la puerta enseña los metadatos (JSON-LD y alt) que trae publicacion.json
D="$T/enc"; mkdir -p "$D"
echo '{"tipo":"nuevo","titulo":"T","metadatos":{"jsonld":"Article, autor Ana, 2026-11-30","alts":["Gráfico de clics por mes"]}}' > "$D/publicacion.json"
R=$(python3 - "$ROOT/plugin/hermes-seo" "$D" <<'PY'
import importlib.util, sys
from pathlib import Path
s = importlib.util.spec_from_file_location("hseo_puertas", Path(sys.argv[1]) / "hseo_puertas.py")
P = importlib.util.module_from_spec(s); sys.modules["hseo_puertas"] = P; s.loader.exec_module(P)
print(P._resumen_publicacion(Path(sys.argv[2])))
PY
)
echo "$R" | grep -q "Datos estructurados: Article, autor Ana" && echo "$R" | grep -q "Alt: «Gráfico de clics por mes»" \
  && ok "la puerta enseña datos estructurados y alt" || bad "puerta ($R)"
exit $fail
