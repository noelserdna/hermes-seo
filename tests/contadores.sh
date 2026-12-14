#!/usr/bin/env bash
# Contadores base, sin modelo: las intervenciones del operador (decidir a mano, --forzar, reintentar con la orden) y los
# avisos que recibe la persona, con su recuento por semana. Es la línea de partida del plan: deben bajar.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HERMES_HOME_BASE="$T/hh" HSEO_SIN_RED=1
unset HERMES_PROFILE HSEO_QUIEN
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
P="$ROOT/plugin/hermes-seo"; H="python3 $P/hseo_cli.py"; PU="python3 $P/hseo_puertas.py"
K="$HERMES_SEO_HOME/contadores.jsonl"
mkdir -p "$HOME"
python3 "$P/hseo_clientes.py" alta web web.com --nombre "La Web" >/dev/null
python3 "$P/hseo_clientes.py" alta otra otra.com >/dev/null
echo "{\"ana\":{\"nombre\":\"Ana\",\"canales\":{\"local\":\"$(id -un)\"},\"clientes\":[\"*\"]}}" > "$HERMES_SEO_HOME/aprobadores.json"
puerta() {  # puerta <título> [graves] → id de una puerta suelta abierta
  python3 - "$P" "$1" "${2:-0}" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import hseo_puertas as PU
p = PU.abrir("web", tipo="decision", titulo=sys.argv[2], texto="x")
if int(sys.argv[3]):
    p["revision"] = {"avisos": [], "graves": int(sys.argv[3])}; PU.B.escribir(PU.indice(p["id"]), p)
print(p["id"])
PY
}

si "sin nada apuntado, el recuento sale a cero (un cero también es un dato)" "$H cuaderno contadores | grep -q ': 0 intervención(es)'"

G1=$(puerta "📊 Normal")
si "decidir a mano una puerta cuenta como intervención" "$PU decidir-local $G1 acepto && jq -se 'length == 1 and .[0].clase == \"intervencion\" and .[0].tipo == \"decidir-local\" and .[0].cliente == \"web\" and .[0].operador == true' $K"
G2=$(puerta "📊 Con aviso grave" 1)
$PU decidir-local "$G2" acepto >/dev/null 2>&1
si "una decisión rechazada no cuenta" "jq -se 'length == 1' $K"
si "con --forzar cuenta como «forzar», con su motivo" "$PU decidir-local $G2 acepto --forzar 'lo reviso yo' && jq -se '.[1].tipo == \"forzar\" and (.[1].detalle | test(\"lo reviso yo\"))' $K"

# reintentar con la orden: cuenta; el reintento automático de la vigilancia (llama a la función) no
EID=$(python3 - "$P" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import hseo_encargos as E
a = E.lanzar("web", "radar"); a["estado"] = "parado"; E.guardar("web", a)
b = E.lanzar("otra", "radar"); b["estado"] = "parado"; E.guardar("otra", b)
print(a["id"], a["etapas"][0]["id"], b["id"], b["etapas"][0]["id"])
PY
)
set -- $EID
si "reintentar con la orden cuenta; si la da un agente, no es del operador" "HERMES_PROFILE=seo-p-web $H reintentar web $1 $2 && jq -se '.[2].tipo == \"reintentar\" and .[2].operador == false and .[2].quien == \"seo-p-web\"' $K"
python3 - "$P" "$3" "$4" <<'PY' && ok "el reintento automático de la vigilancia no cuenta como intervención" || bad "reintento automático"
import json, os, sys
sys.path.insert(0, sys.argv[1])
import hseo_cli as CLI
antes = len(open(os.environ["HERMES_SEO_HOME"] + "/contadores.jsonl").read().splitlines())
CLI.reintentar("otra", sys.argv[2], sys.argv[3])
assert len(open(os.environ["HERMES_SEO_HOME"] + "/contadores.jsonl").read().splitlines()) == antes
PY

# avisos: cada correo encolado para la persona
python3 - "$P" <<'PY' && ok "cada correo a la persona cuenta como aviso, con su tipo y su canal" || bad "avisos por correo"
import json, os, sys
sys.path.insert(0, sys.argv[1])
import hseo_correo as HC, hseo_contadores as K
HC.poner_contacto("web", "ana@gmail.com", "correo")
antes = [json.loads(l) for l in open(K._f())]
assert HC.encolar("web", "⚠️ Algo necesita atención", "texto privado de la web", tipo="incidencia")
nuevos = [json.loads(l) for l in open(K._f())][len(antes):]
assert [(a["clase"], a["tipo"], a["canal"], a["cliente"]) for a in nuevos] == [("aviso", "incidencia", "correo", "web")], nuevos
assert "texto privado" not in open(K._f()).read()            # se cuenta, no se copia
PY

# recuento por semana (con dos apuntes de una semana anterior)
python3 - "$P" <<'PY' && ok "recuento por semana: intervenciones (del operador, forzadas) y avisos por tipo y canal" || bad "recuento"
import json, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, sys.argv[1])
import hseo_contadores as K
hoy = datetime.now(timezone.utc)
vieja = (hoy - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
with open(K._f(), "a") as f:
    f.write(json.dumps({"ts": vieja, "clase": "intervencion", "tipo": "forzar", "cliente": "web", "operador": True}) + "\n")
    f.write(json.dumps({"ts": vieja, "clase": "aviso", "tipo": "puerta", "cliente": "web", "canal": "telegram"}) + "\n")
    f.write("esto no es json\n")
r = K.recuento(4)
assert len(r) == 4 and r[-1]["semana"] == K._semana(hoy.strftime("%Y-%m-%d")), r
esta, hace2 = r[-1], r[-3]
assert esta["intervenciones"] == 3 and esta["del_operador"] == 2 and esta["forzadas"] == 1, esta
assert esta["por_tipo"]["intervencion"] == {"decidir-local": 1, "forzar": 1, "reintentar": 1}, esta
assert esta["avisos"] >= 1 and esta["por_tipo"]["aviso"]["incidencia"] == 1 and esta["avisos_por_canal"]["correo"] >= 1, esta
assert hace2["intervenciones"] == 1 and hace2["forzadas"] == 1 and hace2["avisos"] == 1 and hace2["avisos_por_canal"] == {"telegram": 1}, hace2
assert r[-2]["intervenciones"] == 0 and r[-2]["avisos"] == 0                 # la semana sin nada sale a cero
d = K.desde((hoy - timedelta(days=7)).timestamp())
assert d["intervenciones"] == 3 and d["forzadas"] == 1 and d["del_operador"] == 2, d
PY
OUT=$($H cuaderno contadores)
echo "$OUT" | grep -q "3 intervención(es) (decidir-local 1, forzar 1, reintentar 1; 2 del operador)" && [ "$(echo "$OUT" | grep -c 'W[0-9][0-9]:')" = 8 ] \
  && ok "la orden «hseo cuaderno contadores» da las 8 últimas semanas" || bad "orden ($OUT)"
si "y el cuaderno semanal lo recoge en cifras, sin textos" "$H cuaderno apuntar && grep -q 'Intervenciones del operador: 3 (1 con --forzar; 2 de una persona)' $HERMES_SEO_HOME/wiki/queries/semana-*.md && ! grep -q 'lo reviso yo' $HERMES_SEO_HOME/wiki/queries/semana-*"
exit $fail
