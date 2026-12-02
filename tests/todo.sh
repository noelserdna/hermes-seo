#!/usr/bin/env bash
# Todas las pruebas de hermes-seo, sin LLM ni red. Úsalo antes de dar por buena cualquier actualización de Hermes,
# de Claude Code o del propio plugin: cada incidente real acaba aquí como un caso.
# Cada prueba es un tests/*.sh que imprime «ok   …» por caso y «FAIL …» si algo falla (y sale con 1).
cd "$(dirname "$0")/.."
fail=0; n=0
# Guardia: ninguna prueba puede llegar al Hermes de verdad. Un «hermes» trampa va primero en el PATH; si alguna prueba
# lo llama (sin HERMES_BIN apuntando al doble), queda escrito y todo.sh falla. Pasó el 01-12-2026: datos, google,
# revision-fechas y plugin_telegram crearon el perfil seo-p-web y un tablero en el Hermes real del servidor y del Mac.
TRAMPA=$(mktemp -d); trap 'rm -rf "$TRAMPA"' EXIT
printf '#!/bin/sh\necho "$*" >> "%s/llamadas"\nexit 97\n' "$TRAMPA" > "$TRAMPA/hermes"; chmod +x "$TRAMPA/hermes"
export PATH="$TRAMPA:$PATH"
# Y los perfiles del Hermes de verdad no pueden cambiar (el doble con el HOME real también los creaba).
perfiles() { ls "$HOME/.hermes/profiles" 2>/dev/null | sort; }
ANTES=$(perfiles)
for t in tests/*.sh; do
  [ "$t" = tests/todo.sh ] && continue
  n=$((n + 1))
  printf '%-30s ' "$t"
  if out=$(bash "$t" 2>&1); then echo "ok ($(echo "$out" | grep -c '^ok') casos)"
  else echo FALLA; echo "$out" | grep -E 'FAIL|Error|Traceback' | head -5; fail=1; fi
done
[ "$n" -gt 0 ] || echo "(aún no hay pruebas)"
if [ "$(perfiles)" != "$ANTES" ]; then
  echo "FALLA: alguna prueba cambió los perfiles del Hermes de verdad:"; diff <(echo "$ANTES") <(perfiles) | head -5; fail=1
fi
if [ -s "$TRAMPA/llamadas" ]; then
  echo "FALLA: alguna prueba llamó al Hermes de verdad (usa HERMES_BIN=tests/dobles/hermes y un HOME temporal):"
  head -5 "$TRAMPA/llamadas"; fail=1
fi
exit $fail
