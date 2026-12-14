#!/usr/bin/env bash
# Cuota de modelo compartida: el ejecutor de Hermes alimenta cuota.json igual que el de Claude (para que el freno global
# salte también con las etapas de Hermes, que son casi todas), la estación usa el modelo barato y las tareas mensuales
# con modelo se reparten por días entre las webs. Sin Hermes ni modelos de verdad: un «hermes» de mentira.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HSEO_EJECUTORES="$ROOT/tests/dobles"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
P="$ROOT/plugin/hermes-seo"; mkdir -p "$HOME" "$T/bin" "$T/enc"

# ── executors/hermes.sh ──
cat > "$T/bin/hermes" <<'SH'
#!/usr/bin/env bash
# hermes de mentira para el ejecutor: responde según FALSO_HERMES (ok | cuota | roto)
case "${FALSO_HERMES:-ok}" in
  ok) echo "hecho" ;;
  cuota) echo "Error: You have hit your usage limit. Try again later." >&2; exit 1 ;;
  roto) echo "Traceback: boom" >&2; exit 1 ;;
esac
SH
chmod +x "$T/bin/hermes"
ejecutor() { HERMES_BIN="$T/bin/hermes" FALSO_HERMES=$1 bash "$ROOT/executors/hermes.sh" "$T/enc" redactar "escribe" "" seo-redactor "" | tail -1; }

R=$(ejecutor ok)
echo "$R" | jq -e '.outcome == "done"' >/dev/null && [ ! -e "$HERMES_SEO_HOME/cuota.json" ] && ok "una etapa que va bien no toca cuota.json" || bad "ok ($R)"
R=$(ejecutor roto)
echo "$R" | jq -e '.outcome == "failed"' >/dev/null && [ ! -e "$HERMES_SEO_HOME/cuota.json" ] && ok "un fallo que no es de cuota, tampoco" || bad "roto ($R)"
AHORA=$(date +%s)
R=$(ejecutor cuota)
echo "$R" | jq -e '.outcome == "scheduled" and (.reason | test("cuota"))' >/dev/null && ok "cuota agotada: la etapa queda aplazada, no fallida" || bad "cuota ($R)"
jq -e --argjson a "$AHORA" '.reset_at >= $a + 3500 and .reset_at <= $a + 3700 and .motivo == "cuota" and .ejecutor == "hermes" and .perfil == "seo-redactor"' \
  "$HERMES_SEO_HOME/cuota.json" >/dev/null && ok "y escribe cuota.json (una hora, como claude.sh)" || bad "cuota.json ($(cat "$HERMES_SEO_HOME/cuota.json" 2>&1))"

# el freno global: con cuota.json vigente, ninguna etapa arranca (ni llama al ejecutor)
export HERMES_BIN="$ROOT/tests/dobles/hermes"
python3 "$P/hseo_clientes.py" alta web web.com --nombre "La Web" >/dev/null
python3 - "$P" "$T" <<'PY' && ok "con cuota.json vigente el freno salta para cualquier etapa; caducado, no" || bad "freno global"
import importlib.util, json, os, sys, time
from pathlib import Path
P = Path(sys.argv[1]); T = Path(sys.argv[2]); sys.path.insert(0, str(P))
import hseo_base as B, hseo_encargos as E, hseo_etapa as ET
os.environ["FALSO_EJECUCIONES"] = str(T / "ejecuciones")
e = E.lanzar("web", "radar")
etapa = e["etapas"][0]["id"]
r = ET.ejecutar("web", e["id"], etapa)
assert r["outcome"] == "scheduled" and "cuota" in r["reason"] and r["reset_at"] > time.time(), r
assert not (T / "ejecuciones").exists()                       # no se llegó a lanzar nada
B.escribir(B.home() / "cuota.json", {"reset_at": time.time() - 10, "motivo": "cuota"})
r = ET.ejecutar("web", e["id"], etapa)
assert r["outcome"] != "scheduled" and (T / "ejecuciones").exists(), r
PY

# ── la estación: el modelo más barato de su proveedor ──
M="python3 $P/hseo_modelos.py"
mkdir -p "$HOME/.hermes/profiles/seo-estacion"
printf 'model:\n  provider: anthropic\n  default: claude-opus-5-5\n' > "$HOME/.hermes/profiles/seo-estacion/config.yaml"
[ "$($M estacion)" = "claude-haiku-5-5" ] && ok "estación con Anthropic: Haiku" || bad "estación anthropic ($($M estacion))"
[ "$($M estacion --proveedor openrouter)" = "anthropic/claude-haiku-5.5" ] && ok "con OpenRouter, su id" || bad "estación openrouter"
[ -z "$($M estacion --proveedor openai-codex)" ] && ok "con otro proveedor no se fuerza nada" || bad "estación otro proveedor"
echo '{"modelo_estacion": "sonnet"}' > "$HERMES_SEO_HOME/seo.json"
[ "$($M estacion)" = "claude-sonnet-5-5" ] && ok "seo.json → modelo_estacion lo cambia" || bad "modelo_estacion"
echo '{"modelo_estacion": "-"}' > "$HERMES_SEO_HOME/seo.json"
[ -z "$($M estacion)" ] && ok "y «-» deja el que tenga el perfil" || bad "modelo_estacion -"
rm -f "$HERMES_SEO_HOME/seo.json"

# ── la ronda mensual, escalonada entre webs ──
for w in aaa-web ccc-web; do python3 "$P/hseo_clientes.py" alta $w $w.com --estado repo >/dev/null; done   # con «web»: aaa-web, ccc-web, web
python3 - "$P" <<'PY' && ok "revisión mensual y visibilidad en IA: cada web un día distinto; lo escrito a mano se respeta; «auto» lo escalona" || bad "crons escalonados"
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import hseo_base as B, hseo_clientes as C, hseo_crons as CR
webs = ["aaa-web", "ccc-web", "web"]
assert C.listar() == webs, C.listar()
assert [CR.escalonar("revision-mensual", "30 8 1 * *", w) for w in webs] == ["30 8 1 * *", "30 8 2 * *", "30 8 3 * *"]
assert CR.escalonar("visibilidad-ia", "0 9 1 * *", "web") == "0 9 3 * *"
assert CR.escalonar("radar", "30 7 * * 1", "web") == "30 7 * * 1"                      # las semanales no se tocan
assert CR.escalonar("revision-mensual", "30 8 1,15 * *", "web") == "30 8 1,15 * *"     # ni un día que no sea un número suelto
assert CR.escalonar("revision-mensual", "30 8 27 * *", "x", ["a", "b", "x"]) == "30 8 1 * *"   # nunca pasa del 28
horario = lambda w, n: next((x["horario"] for x in CR.plan(w) if x["nombre"] == n), None)
assert [horario(w, "revision-mensual") for w in webs] == ["30 8 1 * *", "30 8 2 * *", "30 8 3 * *"]
C.config("web", "crons", {"revision-mensual": "30 8 1 * *", "visibilidad-ia": "auto"})
assert horario("web", "revision-mensual") == "30 8 1 * *" and horario("web", "visibilidad-ia") == "0 9 3 * *"
C.config("web", "crons", {"vigencia": "auto"})
try:
    CR.plan("web"); raise SystemExit("«auto» sin horario de tabla debía rechazarse")
except B.Rechazo as e:
    assert "auto" in str(e)
PY
exit $fail
