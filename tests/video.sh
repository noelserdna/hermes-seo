#!/usr/bin/env bash
# Vídeo práctico de una pieza (1/2): solo para webs con capacidades.video; guion y verificación con ejecutor falso;
# la puerta de decisión enseña el guion y, con cambios, vuelve a la etapa del guion.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" FALSO_EJECUCIONES="$T/ejecuciones" HERMES_SEO_DESHACER_S=0
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"
C="python3 $P/hseo_clientes.py"; EN="python3 $P/hseo_encargos.py"; PU="python3 $P/hseo_puertas.py"
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
no() { if eval "$2" >/dev/null 2>&1; then bad "$1"; else ok "$1"; fi; }

$C alta web web.com --estado repo >/dev/null
$C config web capacidades.publicacion '{"adaptador":"repo-pr","repo":"/tmp/r"}' >/dev/null
echo "{\"ana\":{\"nombre\":\"Ana\",\"canales\":{\"telegram\":\"111\",\"local\":\"$(id -un)\"},\"clientes\":[\"*\"]}}" > "$HERMES_SEO_HOME/aprobadores.json"

no "sin capacidades.video no se lanza un vídeo" "$EN lanzar web video --param pieza=/curso/leccion-1"
no "capacidades.video exige decir el estilo" "$C config web capacidades.video '{\"duracion\":\"10 min\"}'"
si "capacidades.video con su estilo" "$C config web capacidades.video '{\"estilo\":\"pantalla grabada con voz en off, prosa hablada\",\"duracion\":\"de 10 a 20 minutos\",\"marca\":\"rótulo de título y cierre con el logo\"}'"
no "un vídeo sin pieza no se lanza" "$EN lanzar web video"
R=$($EN lanzar web video --param pieza=/curso/leccion-1 --quien ana); EID=$(echo "$R" | jq -r .encargo)
D="$HERMES_SEO_HOME/clientes/web/encargos/$EID"
si "lanza dos etapas: guion y su verificación" "[ \$(grep -c 'kanban --board web create' $FALSO_LLAMADAS) = 2 ]"
si "un vídeo no cuenta como pieza nueva (no lo frena el tope de artículos)" "grep '$EID' $HERMES_SEO_HOME/clientes/web/encargos.jsonl | jq -e '.nueva_pieza != true'"
bash "$ROOT/etapa.sh" web "$EID" guion >/dev/null
si "el contexto de la etapa lleva las reglas de vídeo de la web" "grep -q 'Vídeo (para los guiones' $D/contexto-cliente.md && grep -q 'prosa hablada' $D/contexto-cliente.md && grep -q 'cierre con el logo' $D/contexto-cliente.md"
si "el guion lo escribe el redactor con la skill guion-video" "grep -q '^guion||seo-redactor|guion-video' $FALSO_EJECUCIONES && [ -f $D/guion.txt ]"
GID=$(bash "$ROOT/etapa.sh" web "$EID" verificar-guion | tail -1 | jq -r '.puerta // empty')
si "al acabar la verificación se abre la puerta de decisión del guion" "[ -n '$GID' ] && $PU ver $GID | jq -e '.tipo == \"decision\" and .estado == \"abierta\" and .al_aprobar == \"pipeline:video-producir\"'"
cp "$D/verificacion-guion.md" "$T/verif.bak"; printf 'Falta enseñar el plazo.\nVEREDICTO: CAMBIOS\n' > "$D/verificacion-guion.md"
si "si la verificación del guion sigue pidiendo cambios, es un aviso grave" "python3 $P/hseo_revision.py revisar web $EID decision | jq -e '.graves == 1'"
cp "$T/verif.bak" "$D/verificacion-guion.md"
si "con la verificación aprobada no hay aviso grave" "python3 $P/hseo_revision.py revisar web $EID decision | jq -e '.graves == 0'"
printf '=== TOMA 1 · Presentación · completa ===\n>> Rótulo de título\nHola, y bienvenidos.\nVamos a diseñar BIEN un servidor MCP.\n\n>> teclear: npm run prueba\nEmpecemos.\n(( reiniciar antes ))\n\n=== TOMA 2 · Cierre · completa ===\nNos vemos allí.\n\n(( pronunciación:\n- pixi: así se lee PKCE\n- ouaz: OAuth\n))\n' > "$D/guion.txt"
python3 - "$GID" <<PY && ok "aprobar el guion lanza el paquete para grabar, que hereda el guion" || bad "aprobar el guion"
import importlib.util, sys, os, json
from pathlib import Path
spec = importlib.util.spec_from_file_location("hseo_puertas", Path("$P") / "hseo_puertas.py")
PU = importlib.util.module_from_spec(spec); sys.modules["hseo_puertas"] = PU; spec.loader.exec_module(PU)
PU.decidir(sys.argv[1], "acepto", "", "ana", "telegram", "111")
p = PU.firmar(sys.argv[1])
assert p["estado"] == "firmada" and "lanzado" in p["resultado"], p
PY
E2=$(ls "$HERMES_SEO_HOME/clientes/web/encargos" | grep -v "^$EID$" | head -1); D2="$HERMES_SEO_HOME/clientes/web/encargos/$E2"
si "el encargo nuevo es video-producir y trae el guion aprobado" "jq -e '.pipeline == \"video-producir\"' $D2/encargo.json && grep -q 'TOMA 2' $D2/guion.txt"
r=$(bash "$ROOT/etapa.sh" web "$E2" paquete | tail -1)
si "antes de la etapa, el texto de la voz sale por tomas sin acciones ni notas" "[ -f $D2/voz/toma-01.txt ] && [ -f $D2/voz/toma-02.txt ] && ! grep -q 'teclear\|reiniciar\|Rótulo' $D2/voz/toma-01.txt"
si "el énfasis en mayúsculas pasa a minúsculas, las siglas no, y la línea en blanco separa párrafos" "grep -q 'diseñar bien un servidor MCP' $D2/voz/toma-01.txt && [ \$(grep -c . $D2/voz/toma-01.txt) = 2 ]"
si "el índice guarda frases, acciones ancladas a su frase y medidas" "jq -e '.tomas == 2 and .detalle[0].acciones[1].tras_frase == \"Vamos a diseñar BIEN un servidor MCP.\" and .detalle[0].acciones[0].tras_frase == null and .detalle[0].notas == [\"reiniciar antes\"] and .detalle[1].audio == \"voz/toma-02.mp3\"' $D2/voz/indice.json"
si "una nota de varias líneas (pronunciación) no llega a la voz" "! grep -qi 'pixi\|ouaz' $D2/voz/toma-02.txt && jq -e '.detalle[1].notas | join(\" \") | test(\"pixi\")' $D2/voz/indice.json"
si "el guion queda como lo lee quien monta: plano conocido y una nota por línea; el aprobado se guarda" "grep -q '^=== TOMA 1 · Presentación · demo ===' $D2/guion.txt && grep -q '^(( - pixi: así se lee PKCE ))' $D2/guion.txt && ! grep -qx '))' $D2/guion.txt && grep -q '· completa ===' $D2/guion-aprobado.txt"
si "el paquete acaba sin puerta: queda hecho" "echo '$r' | jq -e '.outcome == \"done\" and (has(\"puerta\")|not)' && jq -e '.estado == \"hecho\"' $D2/encargo.json"
si "hseo video textos se puede repetir a mano" "python3 $P/hseo_cli.py video textos web $E2 | grep -q '2 tomas'"
no "sin voz configurada, hseo video voz lo dice" "python3 $P/hseo_cli.py video voz web $E2"
no "la voz exige perfil, servidor y dirección https" "$C config web capacidades.video.voz '{\"perfil\":\"seo-voz\"}'"
$C config web capacidades.video.voz '{"perfil":"seo-voz","servidor":"voces","url":"https://voz.example/mcp","args":{"voiceId":1}}' >/dev/null
si "con voz: un audio por toma" "HSEO_VOZ_FALSA=1 python3 $P/hseo_cli.py video voz web $E2 | grep -q '2 toma(s) generadas' && [ -s $D2/voz/toma-01.mp3 ] && [ -s $D2/voz/toma-02.mp3 ]"
si "repetir no vuelve a generar lo que ya está con el mismo texto" "HSEO_VOZ_FALSA=1 python3 $P/hseo_cli.py video voz web $E2 | grep -q '0 toma(s) generadas.*2 ya estaban'"
echo 'Otro cierre.' > "$D2/voz/toma-02.txt"
si "si cambia el texto de una toma, solo se regenera esa" "HSEO_VOZ_FALSA=1 python3 $P/hseo_cli.py video voz web $E2 | grep -q '1 toma(s) generadas.*1 ya estaban'"
printf 'texto suelto\n' > "$D2/guion.txt"
no "un guion sin tomas se rechaza" "python3 $P/hseo_cli.py video textos web $E2"
exit $fail
