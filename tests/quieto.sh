#!/usr/bin/env bash
# hseo quieto: ¿se puede instalar o reiniciar ahora? Sale con 0 si todo está parado y con 1, nombrando lo que hay, si
# hay tarjetas en marcha, cerrojos vivos, despliegues, rondas de visibilidad, crons con modelo u otra instalación.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HSEO_PS="$T/ps"   # HSEO_PS: nunca los procesos reales
unset HERMES_HOME
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"; Q="python3 $P/hseo_quieto.py"; S="$HERMES_SEO_HOME"
mkdir -p "$HOME/.hermes"
python3 "$P/hseo_clientes.py" alta web web.com --nombre "La Web" >/dev/null
# un encargo de verdad (dos tarjetas en el tablero falso): su id y la tarjeta de su primera etapa
read -r EID ETAPA TID < <(python3 "$P/hseo_encargos.py" lanzar web revision-mensual | jq -r '"\(.encargo) \(.etapas[0]) \(.tarjetas[.etapas[0]])"')
D="$S/clientes/web/encargos/$EID"
# sale(código esperado, texto que debe salir, orden…)
sale() { local rc=$1 patron=$2; shift 2; local out; out=$("$@" 2>&1); local r=$?; [ "$r" = "$rc" ] && grep -q -- "$patron" <<< "$out"; }

sale 0 "Todo parado" $Q && ok "todo parado: código 0" || bad "todo parado"
$Q | grep -q "hseo pausar todo" && ok "y recuerda cómo evitar que arranque algo mientras tanto" || bad "nota de pausa"

AHORA=$(date +%s)
echo "[{\"id\":\"$TID\",\"status\":\"running\",\"started_at\":$((AHORA - 600)),\"title\":\"x\"}]" > "$T/kanban-lista"
sale 1 "etapa «${ETAPA}» de «.*» \[$EID\] en marcha desde hace 10 min" $Q && ok "una tarjeta en marcha: código 1 y la nombra (web, etapa y encargo)" || bad "tarjeta en marcha"
MAX=$(jq -r '.etapas[0].max_runtime' "$D/encargo.json" | tr -d m)
sale 1 "le quedan como mucho \($((MAX - 10))\|$((MAX - 11))\) min" $Q && ok "y dice cuánto le queda como mucho (su max_runtime menos lo que lleva)" || bad "cuánto le queda"
{ $Q --json || true; } | jq -e '.quieto == false and .en_marcha[0].clase == "tarjeta" and .en_marcha[0].web == "web"' >/dev/null && ok "--json para quien lo lea por programa" || bad "json"
sale 1 "en marcha" python3 "$P/hseo_cli.py" quieto && ok "la orden: hseo quieto (mismo código de salida)" || bad "hseo quieto"

echo "[{\"id\":\"t_ajena\",\"status\":\"running\",\"title\":\"Tarjeta suelta\"}]" > "$T/kanban-lista"
sale 1 "tarjeta «Tarjeta suelta»" $Q && ok "una tarjeta en marcha que no es de ningún encargo también cuenta" || bad "tarjeta ajena"

echo "[{\"id\":\"$TID\",\"status\":\"ready\"}]" > "$T/kanban-lista"
sale 1 "a punto de arrancar" $Q && ok "una tarjeta lista para arrancar: aún no es momento" || bad "tarjeta lista"
touch "$S/pausa"
sale 0 "Todo parado" $Q && ok "con todo en pausa, una tarjeta lista no arranca trabajo: quieto" || bad "lista en pausa"
rm "$S/pausa"
echo "[{\"id\":\"$TID\",\"status\":\"blocked\"},{\"id\":\"t_x\",\"status\":\"done\"}]" > "$T/kanban-lista"
sale 0 "Todo parado" $Q && ok "tarjetas bloqueadas o hechas no cuentan" || bad "bloqueadas"
rm "$T/kanban-lista"

mkdir -p "$D/.estado/lock"; echo $$ > "$D/.estado/lock/pid"
sale 1 "viva en \[$EID\] (pid $$)" $Q && ok "cerrojo vivo de una etapa: código 1" || bad "cerrojo vivo"
echo 999999 > "$D/.estado/lock/pid"
sale 0 "Todo parado" $Q && ok "un cerrojo con el pid de un proceso muerto no cuenta" || bad "cerrojo muerto"
rm -rf "$D/.estado/lock"

echo "4242 python3 $P/hseo_etapa.py web $EID $ETAPA" > "$T/ps"
sale 1 "proceso de la etapa «${ETAPA}» de \[$EID\] vivo (pid 4242)" $Q && ok "proceso de etapa vivo sin cerrojo (preparando datos): cuenta" || bad "proceso de etapa"
echo "4242 python3 $P/hseo_etapa.py otra-web enc-de-otro-sitio etapa" > "$T/ps"
sale 0 "Todo parado" $Q && ok "un proceso de etapa de otra instalación (otra carpeta de estado) no es nuestro" || bad "proceso ajeno"
echo "77 python3 /x/herramientas/chatgpt-busca --cliente web --pausa 10" > "$T/ps"
sale 1 "web · ronda de visibilidad en IA en marcha (chatgpt-busca, pid 77)" $Q && ok "ronda de visibilidad corriendo: cuenta" || bad "ronda"
: > "$T/ps"

mkdir -p "$S/clientes/web/logs"; L="$S/clientes/web/logs/desplegar-$EID.log"
printf '>> tests\nOK tests\nDESPLIEGUE_EN_CURSO\n' > "$L"
sale 1 "despliegue de \[$EID\] en curso" $Q && ok "despliegue sin su línea final: en curso" || bad "despliegue en curso"
printf '>> tests\nDESPLIEGUE_OK 20261212-pr1\n' > "$L"
sale 0 "Todo parado" $Q && ok "despliegue terminado (DESPLIEGUE_OK): no cuenta" || bad "despliegue terminado"
printf 'DESPLIEGUE_EN_CURSO\n' > "$L"; touch -t 202001010000 "$L"
sale 0 "Todo parado" $Q && ok "un registro de despliegue abandonado hace mucho no frena para siempre" || bad "despliegue viejo"
rm "$L"

# crons con modelo: el registro de ejecuciones de Hermes (cron/executions.db), del perfil principal y de los demás
mkdir -p "$HOME/.hermes/cron" "$HOME/.hermes/profiles/seo-p-web/cron"
cron() {  # cron <carpeta de hermes> <job> <estado> <pid> <no_agent>
  python3 - "$@" <<'PY'
import json, sqlite3, sys, time
base, job, estado, pid, no_agent = sys.argv[1:]
c = sqlite3.connect(base + "/cron/executions.db")
c.execute("CREATE TABLE IF NOT EXISTS executions (id TEXT, job_id TEXT, pid INTEGER, status TEXT, claimed_at TEXT, started_at TEXT)")
c.execute("DELETE FROM executions")
ts = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - 300))
c.execute("INSERT INTO executions VALUES ('e1', ?, ?, ?, ?, ?)", (job, int(pid), estado, ts, ts))
c.commit()
json.dump({"jobs": [{"id": job, "name": "hseo-" + job, "no_agent": no_agent == "si"}]}, open(base + "/cron/jobs.json", "w"))
PY
}
cron "$HOME/.hermes" novedades running $$ no
sale 1 "tarea programada con modelo «hseo-novedades» (perfil principal) corriendo desde hace 5 min" $Q && ok "cron con modelo corriendo: cuenta" || bad "cron con modelo"
cron "$HOME/.hermes" novedades completed $$ no
sale 0 "Todo parado" $Q && ok "cron ya terminado: no cuenta" || bad "cron terminado"
cron "$HOME/.hermes" vigilancia running $$ si
sale 0 "Todo parado" $Q && ok "cron sin modelo (--no-agent, segundos): no cuenta" || bad "cron sin modelo"
cron "$HOME/.hermes" novedades running 999999 no
sale 0 "Todo parado" $Q && ok "ejecución de cron de un proceso que ya no existe: es un resto" || bad "cron resto"
cron "$HOME/.hermes" x completed 1 no
cron "$HOME/.hermes/profiles/seo-p-web" vigencia running $$ no
sale 1 "«hseo-vigencia» (perfil seo-p-web)" $Q && ok "también los crons con modelo de los perfiles de los encargados" || bad "cron de perfil"
rm -rf "$HOME/.hermes/profiles/seo-p-web/cron"

jq -n --arg e "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '{version: "0.1.0", empezada: $e}' > "$S/instalacion.json"
sale 1 "otra instalación del plugin a medias" $Q && ok "otra instalación a medias: cuenta" || bad "instalación a medias"
jq '.instalada = .empezada' "$S/instalacion.json" > "$S/i.tmp" && mv "$S/i.tmp" "$S/instalacion.json"
sale 0 "Todo parado" $Q && ok "instalación terminada: no cuenta" || bad "instalación terminada"

# el tablero no responde: no se sabe, así que no se da por quieto
printf '#!/bin/sh\necho "kanban roto" >&2\nexit 1\n' > "$T/hermes-roto"; chmod +x "$T/hermes-roto"
HERMES_BIN="$T/hermes-roto" sale 1 "no pude mirar su tablero" $Q && ok "si el tablero de una web no responde, no se da por quieto" || bad "tablero roto"

# --esperar: vuelve a mirar hasta que quede quieto o se agote el tiempo
echo "[{\"id\":\"$TID\",\"status\":\"running\"}]" > "$T/kanban-lista"
( sleep 1; rm -f "$T/kanban-lista" ) &
HSEO_QUIETO_PAUSA=0.3 sale 0 "Todo parado" $Q --esperar 1 && ok "--esperar: sale con 0 en cuanto queda quieto" || bad "esperar hasta quieto"
wait
echo "[{\"id\":\"$TID\",\"status\":\"running\"}]" > "$T/kanban-lista"
INI=$(date +%s)
HSEO_QUIETO_PAUSA=0.3 sale 1 "sigue habiendo cosas en marcha" $Q --esperar 0.03 && [ $(( $(date +%s) - INI )) -lt 20 ] && ok "--esperar: se agota el tiempo → código 1 con la lista" || bad "esperar agotado"
rm -f "$T/kanban-lista"
$Q --esperar nada >/dev/null 2>&1; [ $? = 2 ] && ok "argumentos mal puestos: código 2 y la ayuda" || bad "uso"
exit $fail
