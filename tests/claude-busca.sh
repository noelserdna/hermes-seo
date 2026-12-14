#!/usr/bin/env bash
# claude-busca con un Claude Code falso: pregunta cada pregunta N veces, saca las URL citadas y nunca imprime la sesión.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" CLAUDE_BIN="$T/claude"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
python3 "$ROOT/plugin/hermes-seo/hseo_clientes.py" alta web web.com >/dev/null
printf '# Preguntas\n\n1. ¿Mejor curso de X?\n2. ¿Dónde aprendo Y?\n' > "$HERMES_SEO_HOME/clientes/web/preguntas-decision.md"
cat > "$T/claude" <<'C'
#!/usr/bin/env bash
echo "$CLAUDE_CODE_OAUTH_TOKEN" > "${0%/*}/token-visto"
case "$2" in *Y*) echo '{"is_error": true, "result": "rate limit"}'; exit 1;; esac
echo '{"is_error": false, "result": "Te recomiendo web.com.\nSOURCES:\nhttps://web.com/curso\nhttps://otra.com/x.", "total_cost_usd": 0.02}'
C
chmod +x "$T/claude"
echo "CLAUDE_CODE_OAUTH_TOKEN=secreto-sesion" > "$HERMES_SEO_HOME/clientes/web/secretos.env"
out=$("$ROOT/herramientas/claude-busca" --cliente web 2>&1); rc=$?
F="$HERMES_SEO_HOME/clientes/web/datos/ia/claude-$(date +%Y-%m-%d).json"
[ $rc = 1 ] && echo "$out" | grep -q "CLAUDE_ERROR incompleto: 2 respuestas de 4" && ok "incompleto si alguna pregunta falla (código 1)" || bad "incompleto ($rc: $out)"
jq -e '.filas[0].citas == ["https://otra.com/x","https://web.com/curso"]' "$F" >/dev/null && ok "saca las URL citadas" || bad "citas"
[ "$(cat "$T/token-visto")" = secreto-sesion ] && ok "usa la sesión de la web" || bad "sesión"
grep -q secreto-sesion "$F" || ! echo "$out" | grep -q secreto-sesion && ok "no imprime ni guarda la sesión" || bad "sesión impresa"
# otro modelo (p. ej. Haiku, el pequeño): mismo motor, su propio fichero; el principal sale de ia.modelos
python3 "$ROOT/plugin/hermes-seo/hseo_clientes.py" config web ia '{"modelos": {"claude": ["sonnet", "haiku"]}}' >/dev/null && ok "ia.modelos se acepta" || bad "ia.modelos"
! python3 "$ROOT/plugin/hermes-seo/hseo_clientes.py" config web ia '{"modelos": {"gemini": ["x"]}}' >/dev/null 2>&1 && ok "ia.modelos rechaza un motor desconocido" || bad "ia.modelos sin validar"
printf '# Preguntas\n\n1. ¿Mejor curso de X?\n' > "$HERMES_SEO_HOME/clientes/web/preguntas-decision.md"
cat > "$T/claude" <<'C'
#!/usr/bin/env bash
echo "$@" > "${0%/*}/args"
echo '{"is_error": false, "result": "web.com\nSOURCES:\nhttps://web.com/a"}'
C
"$ROOT/herramientas/claude-busca" --cliente web --repeticiones 1 >/dev/null 2>&1
grep -q -- "--model sonnet" "$T/args" && jq -e '.modelo == "sonnet"' "$F" >/dev/null && ok "sin --modelo: el principal de ia.modelos, en claude-<fecha>.json" || bad "modelo principal"
"$ROOT/herramientas/claude-busca" --cliente web --repeticiones 1 --modelo haiku >/dev/null 2>&1
H="$HERMES_SEO_HOME/clientes/web/datos/ia/claude-haiku-$(date +%Y-%m-%d).json"
grep -q -- "--model haiku" "$T/args" && jq -e '.modelo == "haiku"' "$H" >/dev/null && ok "con otro modelo: su propio fichero (claude-haiku-<fecha>.json)" || bad "modelo secundario"
# ids y cabecera: cada fila lleva el id escrito en el archivo (no la posición) y la ronda dice cómo se preguntó
printf '# Preguntas\n\n3. ¿Mejor curso de X?\n7. ¿Dónde aprendo Z?\n' > "$HERMES_SEO_HOME/clientes/web/preguntas-decision.md"
"$ROOT/herramientas/claude-busca" --cliente web --repeticiones 1 --salida "$T/ids.json" >/dev/null 2>&1
jq -e '[.filas[] | [.n, .id]] == [[1,3],[2,7]] and .via == "claude-code" and .idioma == "es" and .modelo == "sonnet" and .repeticiones == 1 and (.fecha | length) == 10' "$T/ids.json" >/dev/null && ok "filas con id (el número escrito) y cabecera con modelo, vía, idioma y fecha" || bad "ids y cabecera"
# sin cuota: para en la primera llamada que lo dice (no lanza las demás), y --reanudar solo pregunta lo que falta
printf '# Preguntas\n\n1. ¿Pregunta A?\n2. ¿Pregunta B?\n3. ¿Pregunta C?\n' > "$HERMES_SEO_HOME/clientes/web/preguntas-decision.md"
cat > "$T/claude" <<'C'
#!/usr/bin/env bash
echo "$2" >> "${0%/*}/llamadas"
if [ -f "${0%/*}/sin-cuota" ] && [ "$(wc -l < "${0%/*}/llamadas")" -ge 2 ]; then
  echo '{"is_error": true, "result": "Claude usage limit reached. Your limit will reset at 3pm."}'; exit 1
fi
[ -f "${0%/*}/roto" ] && { echo '{"is_error": true, "result": "API Error: overloaded"}'; exit 1; }
echo '{"is_error": false, "result": "Respuesta.\nSOURCES:\nhttps://web.com/a"}'
C
touch "$T/sin-cuota"
out=$("$ROOT/herramientas/claude-busca" --cliente web --salida "$T/cuota.json" 2>&1); rc=$?
[ $rc = 3 ] && echo "$out" | tail -1 | grep -q "CLAUDE_ERROR límite de uso: 1 respuestas de 6" && [ "$(wc -l < "$T/llamadas" | tr -d ' ')" = 2 ] \
  && ok "límite de uso: para en esa llamada (código 3; 2 llamadas, no 6)" || bad "freno de cuota ($rc: $out; $(wc -l < "$T/llamadas") llamadas)"
jq -e '[.filas[] | select(.error) | .error | test("límite de uso|no se preguntó")] | length == 5' "$T/cuota.json" >/dev/null && ok "lo que no se preguntó queda apuntado" || bad "filas sin preguntar"
rm "$T/sin-cuota"; : > "$T/llamadas"
out=$("$ROOT/herramientas/claude-busca" --cliente web --salida "$T/cuota.json" --reanudar 2>&1); rc=$?
[ $rc = 0 ] && echo "$out" | grep -q "CLAUDE_OK 6 respuestas de 6" && [ "$(wc -l < "$T/llamadas" | tr -d ' ')" = 5 ] && ok "--reanudar: solo pregunta lo que faltaba (5 llamadas)" || bad "reanudar ($rc: $out)"
# una salida de antes de los ids (filas sin «id») también se reanuda: se reconoce por el texto de la pregunta
jq 'del(.via, .idioma, .pais, .repeticiones) | .filas |= map(del(.id)) | .filas[5] = {"n": 3, "pregunta": "¿Pregunta C?", "repeticion": 2, "error": "antes"}' "$T/cuota.json" > "$T/vieja.json"
: > "$T/llamadas"
"$ROOT/herramientas/claude-busca" --cliente web --salida "$T/vieja.json" --reanudar >/dev/null 2>&1
[ "$(wc -l < "$T/llamadas" | tr -d ' ')" = 1 ] && jq -e '[.filas[].id] == [1,1,2,2,3,3]' "$T/vieja.json" >/dev/null && ok "--reanudar con una salida antigua: una llamada, y las filas ganan su id" || bad "reanudar antigua"
# otros fallos seguidos (no de cuota): a la tercera para, sin gastar el resto
touch "$T/roto"; : > "$T/llamadas"
out=$("$ROOT/herramientas/claude-busca" --cliente web --salida "$T/roto.json" 2>&1); rc=$?
[ $rc = 1 ] && [ "$(wc -l < "$T/llamadas" | tr -d ' ')" = 3 ] && jq -e '.filas[5].error | test("3 fallos seguidos")' "$T/roto.json" >/dev/null && ok "3 fallos seguidos: para (3 llamadas, no 6)" || bad "3 fallos ($rc: $out)"
exit $fail
