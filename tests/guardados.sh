#!/usr/bin/env bash
# Guardados de la persona (X): se importan sin repetir, se clasifican por web y tema (todo o nada) y cada web recibe
# su briefs/guardados.md, que es lo que lee el radar.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
P="$ROOT/plugin/hermes-seo"; H="python3 $P/hseo_cli.py"
python3 "$P/hseo_clientes.py" alta web web.com --estado repo --nombre "La Web" >/dev/null
python3 "$P/hseo_clientes.py" alta otra otra.com --estado repo --nombre "Otra" >/dev/null

cat > "$T/g1.json" <<'J'
[{"url":"https://x.com/ana/status/1111111111?s=20","autor":"@ana","texto":"Hilo sobre servidores MCP","fecha":"2026-12-01T10:00:00Z","enlaces":["https://ejemplo.com/a","javascript:alert(1)"]},
 {"url":"https://x.com/luis/status/2222222222","autor":"@luis","texto":"Receta de cocina"},
 {"url":"https://ejemplo.com/Articulo/?utm=1","autor":"blog","texto":"Un artículo suelto"},
 {"autor":"sin url","texto":"nada"}]
J
OUT=$($H guardados importar "$T/g1.json")
echo "$OUT" | jq -e '.nuevos == 3 and .repetidos == 0 and .sin_url == 1 and .total == 3' >/dev/null && ok "importa y descarta el que no trae URL" || bad "importar ($OUT)"
cat > "$T/g2.json" <<'J'
[{"url":"https://twitter.com/ana/status/1111111111","autor":"@ana","texto":"el mismo, otra URL"},
 {"url":"https://x.com/eva/status/3333333333","autor":"@eva","texto":"Idea para una web de jardinería"}]
J
OUT=$($H guardados importar "$T/g2.json")
echo "$OUT" | jq -e '.nuevos == 1 and .repetidos == 1 and .total == 4' >/dev/null && ok "el mismo tuit con otra URL no se repite" || bad "repetidos ($OUT)"
si "los enlaces que no son http se quitan" "! grep -q javascript $HERMES_SEO_HOME/guardados/guardados.jsonl"
si "un fichero que no es una lista se rechaza" "echo '\"hola\"' > $T/mal.json; ! $H guardados importar $T/mal.json"
PEND=$($H guardados pendientes)
echo "$PEND" | jq -e '.quedan == 4 and ([.webs[].web] | index("web") != null) and (.pendientes | length) == 4' >/dev/null && ok "pendientes trae los guardados y las webs" || bad "pendientes ($PEND)"
si "pendientes respeta el tope" "$H guardados pendientes --n 2 | jq -e '(.pendientes | length) == 2 and .quedan == 4'"

echo '[{"id":"x1111111111","webs":["web"],"tema":"servidores MCP","uso":"articulo","nota":"Da para una guía"},{"id":"x2222222222","webs":["nohay"],"tema":"cocina","uso":"referencia","nota":"x"}]' > "$T/c-mal.json"
si "una web que no existe tumba toda la clasificación" "! $H guardados clasificar $T/c-mal.json"
si "y no se guarda nada a medias" "! test -s $HERMES_SEO_HOME/guardados/clasificados.jsonl"
echo '[{"id":"x1111111111","webs":[],"tema":"mcp","uso":"articulo","nota":"x"}]' > "$T/c-sinweb.json"
si "un artículo sin web se rechaza" "! $H guardados clasificar $T/c-sinweb.json"
echo '[{"id":"x3333333333","webs":[],"tema":"jardín","uso":"web-nueva","nota":"x"}]' > "$T/c-sinnueva.json"
si "una web nueva sin decir de qué va se rechaza" "! $H guardados clasificar $T/c-sinnueva.json"
echo '[{"id":"x9","webs":["web"],"tema":"mcp","uso":"articulo","nota":"x"}]' > "$T/c-noid.json"
si "un id desconocido se rechaza" "! $H guardados clasificar $T/c-noid.json"

cat > "$T/c.json" <<'J'
[{"id":"x1111111111","webs":["web","otra"],"tema":"servidores MCP","uso":"articulo","nota":"Da para una guía"},
 {"id":"x2222222222","webs":[],"tema":"","uso":"nada","nota":"personal"},
 {"id":"x3333333333","webs":[],"tema":"jardinería","uso":"web-nueva","nota":"hay hueco","web_nueva":"jardinería urbana"}]
J
OUT=$($H guardados clasificar "$T/c.json")
echo "$OUT" | jq -e '.clasificados == 3 and .quedan == 1 and (.webs | length) == 2' >/dev/null && ok "clasifica y dice lo que queda" || bad "clasificar ($OUT)"
B1="$HERMES_SEO_HOME/clientes/web/briefs/guardados.md"
si "la web recibe su briefs/guardados.md" "grep -q 'servidores MCP (1)' $B1 && grep -q 'Da para una guía' $B1 && grep -q 'status/1111111111' $B1"
si "un guardado puede ir a dos webs" "grep -q 'Da para una guía' $HERMES_SEO_HOME/clientes/otra/briefs/guardados.md"
si "lo personal no llega a ninguna web" "! grep -q cocina $B1"
si "ver <web> lo agrupa por tema" "$H guardados ver web | grep -q 'servidores MCP (1)'"
si "ver nuevas enseña la idea de web nueva" "$H guardados ver nuevas | grep -q 'jardinería urbana'"
si "ver sin nada da el resumen" "$H guardados ver | grep -q 'sin clasificar 1'"
si "ver de una web que no existe falla" "! $H guardados ver nohay"
si "apuntar un guardado como usado" "$H guardados usado x1111111111 articulo-prueba-1 | grep -q apuntado"
si "y el brief lo dice" "grep -q 'ya usado en articulo-prueba-1' $B1"
echo '[{"id":"x1111111111","webs":["otra"],"tema":"otra cosa","uso":"referencia","nota":"Reclasificado"}]' > "$T/c2.json"
$H guardados clasificar "$T/c2.json" >/dev/null
si "reclasificar sustituye a lo anterior" "$H guardados ver otra | grep -q Reclasificado && ! $H guardados ver web | grep -q 'Da para una guía'"
si "y el brief de la web que lo pierde se reescribe" "! grep -q 'Da para una guía' $B1"
exit $fail
