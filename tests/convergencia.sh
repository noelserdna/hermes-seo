#!/usr/bin/env bash
# Que una pieza no dé vueltas sin cerrar (plan de mejoras 12-2026, elementos 10-12): ficha de la pieza con tope de
# palabras, lectura antes de verificar, UNA reescritura con los dos informes enteros, tope único de 2 redacciones y
# puerta «no-converge» con salidas en vez de una puerta de publicar sin nada que publicar.
# Los dos casos reales van con nombre: el artículo de OAuth (03-12: lectura pedía 6 explicaciones, verificación 2
# retoques y el borrador estaba en 1.795 de 1.800) y el tutorial de MCP Events (12-12: 26 cambios de lectura sin
# aplicar y la preparación bloqueada: puerta sin PR).
# Sin IA: el ejecutor es un doble que escribe lo que le dicta un guion (carpeta GUION: <etapa>.<vez> o <etapa>).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$T/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HERMES_SEO_DESHACER_S=0
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"
C="python3 $P/hseo_clientes.py"; EN="python3 $P/hseo_encargos.py"; PU="python3 $P/hseo_puertas.py"; PL="python3 $P/hseo_pipelines.py"
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
no() { if eval "$2" >/dev/null 2>&1; then bad "$1"; else ok "$1"; fi; }
igual() { [ "$2" = "$3" ] && ok "$1" || bad "$1 (salió «$2», esperaba «$3»)"; }

mkdir -p "$T/dobles" "$HOME"
cat > "$T/dobles/hermes.sh" <<'SH'
#!/usr/bin/env bash
# Ejecutor doble con guion: la salida de la etapa es $GUION/<etapa>.<vez> (o $GUION/<etapa>); sin guion, aprueba.
# $GUION/<etapa>.<vez>.extra/* se copia a la carpeta del encargo (ficha.json, cambios-aplicados.md, publicacion.json).
DIR=$1; ETAPA=$2; PROMPT=$3
mkdir -p "$DIR/.estado"; printf '%s' "$PROMPT" > "$DIR/.estado/prompt-$ETAPA.txt"
n=$(( $(cat "$DIR/.estado/veces-$ETAPA" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$DIR/.estado/veces-$ETAPA"
echo "$ETAPA" >> "$DIR/.estado/ejecutadas"
SALIDA=$(printf '%s' "$PROMPT" | sed -nE 's/^Write your result to: (.*)$/\1/p')
G="${GUION:-/no-hay-guion}"
if [ -f "$G/$ETAPA.$n" ]; then cp "$G/$ETAPA.$n" "$DIR/$SALIDA"
elif [ -f "$G/$ETAPA" ]; then cp "$G/$ETAPA" "$DIR/$SALIDA"
else printf 'OBLIGATORIOS: 0\nResultado de %s\nVEREDICTO: APROBADO\n' "$ETAPA" > "$DIR/$SALIDA"; fi
[ -d "$G/$ETAPA.$n.extra" ] && cp "$G/$ETAPA.$n.extra"/* "$DIR/"
jq -nc '{outcome:"done", reason:"ok", resumen:"hecho", cost_usd:0, minutes:0}'
SH
etapa() { bash "$ROOT/etapa.sh" "$1" "$2" "$3" | tail -1; }                       # etapa <web> <encargo> <etapa>
corre() { local w=$1 e=$2; shift 2; for x in "$@"; do etapa "$w" "$e" "$x" >/dev/null; done; }
veces() { grep -cx "$2" "$1/.estado/ejecutadas" 2>/dev/null || true; }            # veces <carpeta> <etapa>
vueltas() { python3 "$P/hseo_cli.py" vueltas >/dev/null; }
# borrador <palabras> : bloque inicial y un bloque de código que NO cuentan, y el texto
borrador() { python3 -c "
import sys
n = int(sys.argv[1])
print('---\ntitulo: Un título de prueba suficientemente largo\nmeta_descripcion: Meta de prueba\n---\n')
print('# Título\n')
print('\`\`\`python\n' + 'esto = \"no cuenta\"\n' * 50 + '\`\`\`\n')
print(' '.join(['palabra'] * (n - 1)))" "$1"; }
informe() { python3 -c "
import sys
print('OBLIGATORIOS: ' + sys.argv[1]); print(sys.argv[3])
for i in range(int(sys.argv[4])): print(f'{i + 1}. Cambio pedido número {i + 1}: ' + 'detalle ' * 60)
print('FIN-DEL-INFORME'); print('VEREDICTO: ' + sys.argv[2])" "$1" "$2" "$3" "${4:-0}"; }

$C alta web web.com --estado repo >/dev/null
$C config web capacidades.publicacion '{"adaptador":"repo-pr","repo":"/tmp/r"}' >/dev/null
$C alta libre libre.com --estado repo >/dev/null
$C config libre capacidades.publicacion '{"adaptador":"repo-pr","repo":"/tmp/r"}' >/dev/null
echo "{\"ana\":{\"nombre\":\"Ana\",\"canales\":{\"telegram\":\"111\",\"local\":\"$(id -un)\"},\"clientes\":[\"*\"]}}" > "$HERMES_SEO_HOME/aprobadores.json"

# ── la clave nueva: capacidades.publicacion.limites ──
no "limites: sin «palabras» no vale" "$C config web capacidades.publicacion.limites '{\"margen\": 2000}'"
no "limites: un margen negativo no vale" "$C config web capacidades.publicacion.limites '{\"palabras\": 1800, \"margen\": -5}'"
si "limites: un margen menor que el tope son palabras de más (1.800 + 200 = 2.000 de máximo), la regla de hseo_texto" "$C config web capacidades.publicacion.limites '{\"palabras\": 1800, \"margen\": 200}' && python3 -c 'import sys;sys.path.insert(0,\"$P\");import hseo_etapa as X;assert X._limites_web(X.C.leer(\"web\")) == {\"palabras\": 1800, \"margen\": 2000}'"
no "limites: palabras tiene que ser un número" "$C config web capacidades.publicacion.limites '{\"palabras\": \"muchas\"}'"
si "limites: tope y margen" "$C config web capacidades.publicacion.limites '{\"palabras\": 1800, \"margen\": 2000}'"
si "una web sin limites sigue siendo válida" "$C validar libre"

# ── (b) orden nuevo: la lectura va antes de verificar ──
for pid in articulo actualizacion; do
  igual "$pid: redactar → revisar-lectura → verificar" "$($PL plan $pid --cliente web | awk '/^▶/{printf "%s ", $2}')" "investigar redactar revisar-lectura verificar preparar comprobar "
done
si "contar palabras: sin el bloque inicial ni los bloques de código" "[ \$(borrador 1795 | python3 -c 'import sys;sys.path.insert(0,\"$P\");import hseo_encargos as E;print(E.palabras(sys.stdin.read()))') = 1795 ]"

# ════ Caso OAuth: lectura pide 6 explicaciones, verificación 2 retoques, borrador en 1.795 de 1.800 ════
G="$T/oauth"; mkdir -p "$G/investigar.1.extra" "$G/redactar.2.extra"
echo '{"lector": {"quien": "quien ya programa", "sabe": ["HTTP"]}, "explica": ["PKCE"], "enlaza": ["qué es OAuth"], "formato": "tutorial", "palabras_max": 99999}' > "$G/investigar.1.extra/ficha.json"
borrador 1795 > "$G/redactar.1"
informe 6 CAMBIOS "Seis explicaciones que faltan (qué es OAuth, variables de entorno, firma con claves públicas…)" 40 > "$G/revisar-lectura.1"
informe 2 CAMBIOS "Dos retoques de frase" 2 > "$G/verificar.1"
borrador 2140 > "$G/redactar.2"                                   # lo aplica todo… y no cabe
printf 'PENDIENTES: 0\nTodo aplicado; el texto pasa del tope.\n' > "$G/redactar.2.extra/cambios-aplicados.md"
export GUION="$G"
EO=$($EN lanzar web articulo --param tema='Servidor MCP remoto con OAuth' --excepcion | jq -r .encargo); DO="$HERMES_SEO_HOME/clientes/web/encargos/$EO"
corre web "$EO" investigar
si "OAuth: la investigación deja la ficha y el tope lo pone el código desde la web (no el modelo)" "jq -e '.palabras_max == 1800 and .margen == 2000 and .explica == [\"PKCE\"] and .lector.quien == \"quien ya programa\"' $DO/ficha.json"
si "OAuth: a la investigación se le pide la ficha y se le dice el tope de la web" "grep -q 'ficha.json' $DO/.estado/prompt-investigar.txt && grep -q 'Word limit of this website: 1800 (hard limit 2000)' $DO/.estado/prompt-investigar.txt"
corre web "$EO" redactar revisar-lectura
si "OAuth: redactar y la revisión de lectura reciben la ficha; a la lectura se le dice cuánto queda (1.795 de 2.000)" "grep -q 'Piece card: $DO/ficha.json' $DO/.estado/prompt-redactar.txt && grep -q 'The draft has 1795 words now' $DO/.estado/prompt-revisar-lectura.txt && grep -q '205 left' $DO/.estado/prompt-revisar-lectura.txt"
si "OAuth: la lectura con obligatorios no devuelve nada ella sola (decide la verificación, con todo junto)" "jq -e '.estado == \"en-curso\" and (.vuelta_pendiente | not)' $DO/encargo.json"
R=$(etapa web "$EO" verificar)
si "OAuth: verificación y lectura piden cambios → UNA vuelta a redactar con los dos motivos" "echo '$R' | jq -e '.outcome == \"failed\" and .vuelta == \"redactar\" and .motivos == [\"verificacion\", \"lectura\"]' && jq -e '.estado == \"en-vuelta\" and .reescrituras == 1 and .lectura_entregada' $DO/encargo.json"
si "(c) el aviso de vuelta lleva las RUTAS de los dos informes, no su texto" "jq -e --arg d $DO '.vuelta_pendiente.texto | (test(\$d + \"/verificacion-1.md\") and test(\$d + \"/lectura.md\") and test(\$d + \"/ficha.json\") and (test(\"Cambio pedido número\") | not))' $DO/encargo.json"
si "(c) y los informes están enteros en esas rutas (el de lectura pasa de 12.000 caracteres y acaba en su veredicto)" "[ \$(wc -c < $DO/lectura.md) -gt 12000 ] && cmp -s $G/revisar-lectura.1 $DO/lectura.md && cmp -s $G/verificar.1 $DO/verificacion-1.md && tail -2 $DO/lectura.md | grep -q FIN-DEL-INFORME"
si "OAuth: el aviso dice el tope y cuántas palabras hay, contadas por código" "jq -e '.vuelta_pendiente.texto | test(\"Tope de palabras: 1800 \\\\(no se puede pasar de 2000\\\\)\") and test(\"tiene ahora 1795\")' $DO/encargo.json"
vueltas
si "OAuth: la vuelta crea tarjetas desde redactar y NO repite la revisión de lectura" "grep -q -- '--idempotency-key $EO-redactar-r1' $FALSO_LLAMADAS && grep -q -- '--idempotency-key $EO-verificar-r1' $FALSO_LLAMADAS && ! grep -q -- '--idempotency-key $EO-revisar-lectura-r1' $FALSO_LLAMADAS"
corre web "$EO" redactar
si "OAuth: el redactor recibe el aviso ENTERO (rutas incluidas) y cómo decir lo pendiente" "grep -q 'single rewrite' $DO/.estado/prompt-redactar.txt && grep -q '$DO/verificacion-1.md' $DO/.estado/prompt-redactar.txt && grep -q '$DO/lectura.md' $DO/.estado/prompt-redactar.txt && grep -q 'PENDIENTES: N' $DO/.estado/prompt-redactar.txt"
R=$(etapa web "$EO" verificar); GO=$(echo "$R" | jq -r '.puerta // empty')
si "OAuth: la segunda verificación recibe su informe anterior, el borrador de entonces y lo que cambió" "grep -q '$DO/verificacion-1.md' $DO/.estado/prompt-verificar.txt && grep -q '$DO/borrador-1.md' $DO/.estado/prompt-verificar.txt && grep -q 'cambios-aplicados.md' $DO/.estado/prompt-verificar.txt && grep -q 'NUEVO-GRAVE' $DO/.estado/prompt-verificar.txt"
si "OAuth: no cabe (2.140 de 2.000) → pasarse del tope es un cambio obligatorio contado por código, aunque la verificación apruebe" "echo '$R' | jq -e '.outcome == \"failed\" and .no_converge and .motivos == [\"palabras\"] and (.vuelta | not)'"
si "(a) OAuth: se abre la puerta no-converge, nunca una de publicar sin PR" "[ -n '$GO' ] && $PU ver $GO | jq -e '.tipo == \"no-converge\" and .estado == \"abierta\" and .al_aprobar == \"nada\" and .revision.graves == 0' && [ ! -f $DO/publicacion.json ] && [ \$($PU listar --todas | grep -c ' web ') = 1 ]"
si "OAuth: la puerta dice en claro qué pide cada uno y por qué chocan" "$PU ver $GO | jq -e '.texto | test(\"El borrador tiene 2140 palabras y el tope es 1800\") and test(\"pidió 6 cambio\\\\(s\\\\) obligatorio\\\\(s\\\\)\") and test(\"no cabe en el tope\") and test(\"Seis explicaciones\")'"
si "OAuth: y ofrece salidas cerradas (tope a N, enlazar, solo verificación, otra cosa, descartar)" "$PU ver $GO | jq -e '[.opciones[].verbo] == [\"tope\", \"enlazar\", \"sin-lectura\", \"cambios\", \"descarto\"] and (.opciones[0].tope == 2200) and (.opciones[0].etiqueta | test(\"2.200\"))'"
igual "(d) OAuth: 2 redacciones automáticas, ni una más" "$(veces $DO redactar)" 2
igual "OAuth: una sola revisión de lectura" "$(veces $DO revisar-lectura)" 1
si "OAuth: no se preparó ni se comprobó nada (no se gasta en lo que no se va a publicar)" "[ \$(veces $DO preparar) = 0 ] && [ \$(veces $DO comprobar) = 0 ]"
si "etapas.jsonl lo apunta como «no-converge»" "tail -1 $HERMES_SEO_HOME/clientes/web/etapas.jsonl | jq -e '.resultado == \"no-converge\" and .puerta == \"$GO\"'"
no "en no-converge no hay «publicar»: no es una opción" "$PU decidir-local $GO acepto"

# ── (e) decidir en no-converge da exactamente UNA vuelta nueva ──
si "decidir «subir el tope»: lo firma el notario y se rehace desde redactar" "$PU decidir-local $GO tope | grep -q 'se rehace desde redactar'"
si "la decisión queda en la ficha, con el tope nuevo" "jq -e '.palabras_max == 2200 and .margen == 2200 and (.decisiones | length == 1) and .decisiones[0].accion == \"decision\" and (.decisiones[0].texto | test(\"sube a 2200\"))' $DO/ficha.json"
si "los contadores se reinician solo ahí, y la lectura no se repite" "jq -e '.estado == \"en-curso\" and .reescrituras == 0 and (.no_converge | not) and .rondas == 2' $DO/encargo.json && grep -q -- '--idempotency-key $EO-redactar-r2' $FALSO_LLAMADAS && ! grep -q -- '--idempotency-key $EO-revisar-lectura-r2' $FALSO_LLAMADAS"
si "el aviso automático anterior ya no se inyecta; la decisión llega al redactor con las rutas" "[ ! -f $DO/.estado/feedback-verificacion-redactar.txt ] && grep -q 'sube a 2200' $DO/.estado/feedback-redactar.txt && grep -q '$DO/lectura.md' $DO/.estado/feedback-redactar.txt"
informe 1 CAMBIOS "Un retoque más" 1 > "$G/verificar.3"; informe 1 CAMBIOS "Sigue" 1 > "$G/verificar.4"; borrador 2150 > "$G/redactar"
corre web "$EO" redactar
R=$(etapa web "$EO" verificar)
si "tras la decisión, si la verificación pide cambios hay una vuelta automática (la nueva)" "echo '$R' | jq -e '.vuelta == \"redactar\" and .motivos == [\"verificacion\"]' && jq -e '.reescrituras == 1' $DO/encargo.json"
vueltas; corre web "$EO" redactar
R=$(etapa web "$EO" verificar); GO2=$(echo "$R" | jq -r '.puerta // empty')
si "(e) y solo una: a la siguiente vuelve a la persona (no-converge otra vez)" "echo '$R' | jq -e '.no_converge and (.vuelta | not)' && [ -n '$GO2' ] && [ '$GO2' != '$GO' ] && $PU ver $GO2 | jq -e '.tipo == \"no-converge\"'"
igual "(d) cuatro redacciones en total: dos por tramo, y entre medias decidió una persona" "$(veces $DO redactar)" 4
# con texto libre en la no-converge, y después todo aprueba: ahora sí, puerta de publicar
si "«otra cosa» en no-converge pide decir qué" "! $PU decidir-local $GO2 cambios"
si "«otra cosa» con su texto también da una vuelta" "$PU decidir-local $GO2 cambios 'Quita el apartado de Cloudflare' && grep -q 'Quita el apartado de Cloudflare' $DO/.estado/feedback-redactar.txt && jq -e '.reescrituras == 0 and (.decisiones // [] | length) == 0' $DO/encargo.json && jq -e '.decisiones | length == 2' $DO/ficha.json"
mkdir -p "$G/preparar.1.extra"; echo '{"tipo":"nuevo","titulo":"Un título de prueba suficientemente largo","meta_descripcion":"Meta","contenido":"borrador.md","hipotesis":"x"}' > "$G/preparar.1"
corre web "$EO" redactar verificar preparar
R=$(etapa web "$EO" comprobar); GP=$(echo "$R" | jq -r '.puerta // empty')
si "cuando cierra, la puerta es la de publicar, con algo que publicar" "[ -n '$GP' ] && $PU ver $GP | jq -e '.tipo == \"publicar\" and .al_aprobar == \"publicar\"' && [ -f $DO/publicacion.json ]"
# «cambios» en una puerta normal también es una decisión: una vuelta nueva (antes la pieza llegaba agotada)
jq '.reescrituras = 1' $DO/encargo.json > $DO/e.tmp && mv $DO/e.tmp $DO/encargo.json
si "(e) pedir «cambios» en la puerta de publicar reinicia los contadores y lo apunta en la ficha" "$PU decidir-local $GP cambios 'Más ejemplos' && jq -e '.reescrituras == 0 and .estado == \"en-curso\"' $DO/encargo.json && jq -e '.decisiones | length == 3 and .[2].accion == \"rehacer\" and .[2].texto == \"Más ejemplos\"' $DO/ficha.json"
si "y en esa ronda la lectura sí vuelve a pasar (el texto lo cambió una persona)" "grep -q -- '--idempotency-key $EO-revisar-lectura-r' $FALSO_LLAMADAS"
N=$(veces $DO redactar)
informe 1 CAMBIOS "Otra" 1 > "$G/verificar"
corre web "$EO" redactar revisar-lectura
R=$(etapa web "$EO" verificar)
si "(e) tras «cambios»: exactamente una vuelta automática nueva…" "echo '$R' | jq -e '.vuelta == \"redactar\"'"
vueltas; corre web "$EO" redactar
si "(e) …y a la segunda, no-converge" "etapa web $EO verificar | jq -e '.no_converge and (.vuelta | not)'"
igual "(d) en ese tramo, otra vez 2 redacciones" "$(( $(veces $DO redactar) - N ))" 2

# ── OAuth, variante: el redactor respeta el tope y deja lo que no cabe pendiente ──
G="$T/oauth-b"; mkdir -p "$G/redactar.2.extra"
borrador 1795 > "$G/redactar.1"; borrador 1990 > "$G/redactar.2"
informe 6 CAMBIOS "Seis explicaciones" 6 > "$G/revisar-lectura.1"; informe 2 CAMBIOS "Dos retoques" 2 > "$G/verificar.1"
printf '# Cambios\n\nPENDIENTES: 4\nCuatro explicaciones no caben en 2.000 palabras.\n' > "$G/redactar.2.extra/cambios-aplicados.md"
export GUION="$G"
EB=$($EN lanzar web articulo --param tema='OAuth, variante' --excepcion | jq -r .encargo); DB="$HERMES_SEO_HOME/clientes/web/encargos/$EB"
corre web "$EB" investigar
si "si la investigación no deja ficha y la web tiene tope, el código pone la mínima" "jq -e '.palabras_max == 1800 and .margen == 2000 and (.origen | test(\"sistema\"))' $DB/ficha.json"
corre web "$EB" redactar revisar-lectura verificar; vueltas; corre web "$EB" redactar
R=$(etapa web "$EB" verificar); GB=$(echo "$R" | jq -r '.puerta // empty')
si "(a) OAuth: cabe en el tope pero quedan 4 obligatorios sin aplicar → no-converge, no una puerta de publicar" "echo '$R' | jq -e '.no_converge and .motivos == [\"redactor\"]' && $PU ver $GB | jq -e '.tipo == \"no-converge\" and (.texto | test(\"dejó 4 cambios obligatorios sin aplicar\")) and (.texto | test(\"sin pasarse del tope\"))'"
si "salida «enlazar en vez de explicar»: queda en la ficha y el redactor recibe la orden" "$PU decidir-local $GB enlazar && jq -e '.lector_experto == true and .palabras_max == 1800' $DB/ficha.json && grep -q 'se resuelve con un enlace' $DB/.estado/feedback-redactar.txt"
si "el «pendientes» de la ronda anterior no cuenta en la nueva" "[ ! -f $DB/cambios-aplicados.md ] && [ -f $DB/cambios-aplicados-1.md ]"
corre web "$EB" redactar
si "tras esa salida, una verificación que aprueba deja seguir hacia la publicación" "etapa web $EB verificar | jq -e '.outcome == \"done\" and (.no_converge | not)'"

# ════ Caso MCP Events: 26 cambios de lectura sin aplicar y la preparación bloqueada (puerta sin PR) ════
# En una web SIN tope de palabras: (g) no hay tope aunque el texto sea enorme o el modelo escriba uno en la ficha.
G="$T/events"; mkdir -p "$G/investigar.1.extra" "$G/preparar.1.extra"
echo '{"lector": {"quien": "quien programa en Python"}, "explica": ["firma del webhook"], "enlaza": [], "formato": "tutorial", "palabras_max": 500, "margen": 600}' > "$G/investigar.1.extra/ficha.json"
borrador 5000 > "$G/redactar"
informe 26 CAMBIOS "Veintiséis cambios de lectura" 26 > "$G/revisar-lectura.1"
echo 'no vale' > "$G/preparar.1"; echo '{"error": "BLOQUEADO (sin PR): el código del tutorial no está alojado"}' > "$G/preparar.1.extra/publicacion.json"
export GUION="$G"
EE=$($EN lanzar libre articulo --param tema='Tutorial de MCP Events' --excepcion | jq -r .encargo); DE="$HERMES_SEO_HOME/clientes/libre/encargos/$EE"
corre libre "$EE" investigar
si "(g) web sin limites: la ficha no lleva tope (aunque el modelo lo escriba) y a la etapa se le dice que no lo hay" "jq -e '(has(\"palabras_max\") | not) and (has(\"margen\") | not) and .formato == \"tutorial\"' $DE/ficha.json && grep -q 'no word limit' $DE/.estado/prompt-investigar.txt"
corre libre "$EE" redactar revisar-lectura
R=$(etapa libre "$EE" verificar)
si "Events: la verificación aprueba pero la lectura trae 26 obligatorios → la misma vuelta única, antes de preparar" "echo '$R' | jq -e '.vuelta == \"redactar\" and .motivos == [\"lectura\"]' && [ \$(veces $DE preparar) = 0 ]"
si "(g) 5.000 palabras sin tope: no es motivo, ni se menciona un tope en el aviso" "jq -e '.vuelta_pendiente.texto | test(\"Tope de palabras\") | not' $DE/encargo.json"
vueltas; corre libre "$EE" redactar
si "Events: reescrito y verificado, sigue a preparar (la lectura ya entregada no pide otra vuelta)" "etapa libre $EE verificar | jq -e '.outcome == \"done\"'"
corre libre "$EE" preparar
R=$(etapa libre "$EE" comprobar); GE=$(echo "$R" | jq -r '.puerta // empty')
si "(a) Events: preparación bloqueada con la reescritura ya gastada → no-converge, nunca puerta de publicar sin PR" "echo '$R' | jq -e '.no_converge and .motivos == [\"bloqueo\"]' && $PU ver $GE | jq -e '.tipo == \"no-converge\" and (.texto | test(\"el código del tutorial no está alojado\"))' && [ \$($PU listar --todas | grep ' libre ' | grep -vc 'No converge') = 0 ]"
si "(g) sin tope no se ofrece subirlo" "$PU ver $GE | jq -e '[.opciones[].verbo] == [\"enlazar\", \"sin-lectura\", \"cambios\", \"descarto\"]'"
igual "(d) Events: 2 redacciones" "$(veces $DE redactar)" 2
N=$(grep -c 'kanban --board libre archive' "$FALSO_LLAMADAS")
si "descartar en no-converge cierra el encargo" "$PU decidir-local $GE descarto 'No merece la pena' && jq -e '.estado == \"descartado\"' $DE/encargo.json"
# otra pieza igual, para la salida «solo lo de la verificación»
EE2=$($EN lanzar libre articulo --param tema='Tutorial de MCP Events, bis' --excepcion | jq -r .encargo); DE2="$HERMES_SEO_HOME/clientes/libre/encargos/$EE2"
corre libre "$EE2" investigar redactar revisar-lectura verificar; vueltas; corre libre "$EE2" redactar verificar preparar
GE2=$(etapa libre "$EE2" comprobar | jq -r '.puerta // empty')
si "salida «solo lo de la verificación»: la lectura queda como sugerencia en la ficha" "$PU decidir-local $GE2 sin-lectura && jq -e '.lectura == \"sugerencias\" and (.decisiones | length == 1)' $DE2/ficha.json && grep -q 'queda como sugerencia' $DE2/.estado/feedback-redactar.txt"
si "puertas.jsonl registra la salida elegida" "grep -q '\"verbo\": \"sin-lectura\"' $HERMES_SEO_HOME/clientes/libre/puertas.jsonl && grep -q '\"tipo\": \"no-converge\"' $HERMES_SEO_HOME/clientes/libre/puertas.jsonl"

# ════ (f) encargo antiguo: sin ficha y con el orden de antes (verificar → revisar-lectura), en una web CON tope ════
X="$HERMES_SEO_HOME/clientes/web/extensiones/pipelines"; mkdir -p "$X"
python3 - "$ROOT/pipelines/articulo.json" > "$X/vieja.json" <<'PY'
import json, sys
p = json.load(open(sys.argv[1]))
e = {s["id"]: {k: v for k, v in s.items() if k != "ficha"} for s in p["etapas"]}
p.update(id="vieja", nombre="Artículo con el orden de antes", nueva_pieza=False,
         etapas=[e[i] for i in ("investigar", "redactar", "verificar", "revisar-lectura", "preparar", "comprobar")])
print(json.dumps(p, ensure_ascii=False))
PY
si "(h) una pipeline propia con el orden de antes sigue siendo válida…" "$PL validar-todas --cliente web"
igual "(h) …y validar-todas avisa de que la lectura va después de verificar" "$($PL validar-todas --cliente web | grep -c 'vieja: ⚠️.*revisar-lectura.*después de «verificar»')" 1
G="$T/vieja"; mkdir -p "$G"
borrador 3000 > "$G/redactar"; informe 1 CAMBIOS "Un cambio" 1 > "$G/verificar.1"
printf 'Cambios de lectura, sin la línea nueva\nVEREDICTO: CAMBIOS\n' > "$G/revisar-lectura"
echo '{"tipo":"nuevo","titulo":"Un título de prueba suficientemente largo","meta_descripcion":"Meta","contenido":"borrador.md","hipotesis":"x"}' > "$G/preparar"
export GUION="$G"
EVI=$($EN lanzar web vieja --param tema='De antes' | jq -r .encargo); DVI="$HERMES_SEO_HOME/clientes/web/encargos/$EVI"
corre web "$EVI" investigar redactar
si "(f) sin ficha no se crea ni se inyecta nada, aunque la web tenga tope" "[ ! -f $DVI/ficha.json ] && ! grep -q 'Piece card' $DVI/.estado/prompt-redactar.txt && ! grep -q 'Word limit' $DVI/.estado/prompt-redactar.txt"
R=$(etapa web "$EVI" verificar)
si "(f) la verificación pide cambios: una vuelta a redactar, como antes (3.000 palabras sin ficha no son motivo)" "echo '$R' | jq -e '.vuelta == \"redactar\" and .motivos == [\"verificacion\"]' && jq -e '.vuelta_pendiente.saltar == [] and (.vuelta_pendiente.texto | test(\"Tope de palabras\") | not)' $DVI/encargo.json"
vueltas
si "(f) con el orden de antes la lectura aún no había pasado: en la vuelta se hace" "grep -q -- '--idempotency-key $EVI-revisar-lectura-r1' $FALSO_LLAMADAS"
corre web "$EVI" redactar verificar revisar-lectura preparar
GVI=$(etapa web "$EVI" comprobar | jq -r '.puerta // empty')
si "(f) y acaba en su puerta de publicar, con la lectura como aviso no grave (igual que hoy)" "$PU ver $GVI | jq -e '.tipo == \"publicar\" and any(.revision.avisos[]; .codigo == \"lectura-aplicados\" and (.grave | not)) and (any(.revision.avisos[]; .codigo == \"verificacion-cambios\") | not)'"
si "(f) «cambios» en un encargo sin ficha no crea una ficha" "$PU decidir-local $GVI cambios 'Más corto' && [ ! -f $DVI/ficha.json ] && jq -e '.reescrituras == 0' $DVI/encargo.json"
rm -f "$X/vieja.json"

# ════ (h) una pipeline propia que HEREDA sigue validando; si el cambio de orden le afecta, se dice claro ════
X="$HERMES_SEO_HOME/clientes/libre/extensiones/pipelines"; mkdir -p "$X"
cat > "$X/articulo.json" <<'J'
{"id": "articulo", "hereda": "articulo", "cambia": {"redactar": {"skill": "mi-redactar", "ejecutor": "claude"}},
 "añade": [{"tras": "investigar", "id": "extra", "titulo": "Extra", "perfil": "seo-editor", "skill": "extra", "salida": "extra.md"}]}
J
si "(h) heredada que no toca las etapas movidas: válida y sin avisos" "$PL validar-todas --cliente libre && ! $PL validar-todas --cliente libre | grep -q '^articulo:'"
igual "(h) y recibe el orden nuevo y la ficha sin tocar nada" "$($PL ver articulo --cliente libre | jq -r '[.etapas[].id] | join(" ")') $($PL ver articulo --cliente libre | jq -r '.etapas[0].ficha')" "investigar extra redactar revisar-lectura verificar preparar comprobar true"
cat > "$X/articulo.json" <<'J'
{"id": "articulo", "hereda": "articulo",
 "añade": [{"tras": "verificar", "id": "extra", "titulo": "Extra", "perfil": "seo-editor", "skill": "extra", "salida": "extra.md"}],
 "quita": ["revisar-lectura"]}
J
si "(h) heredada que añade tras una etapa movida: sigue válida y se puede lanzar…" "$PL validar-todas --cliente libre && $PL plan articulo --cliente libre"
igual "(h) …con un aviso que nombra la etapa y el orden del plugin" "$($PL validar-todas --cliente libre | grep -c 'articulo: ⚠️ añade «extra» tras «verificar».*DESPUÉS de «revisar-lectura».*investigar → redactar → revisar-lectura → verificar')" 1
cat > "$X/articulo.json" <<'J'
{"id": "articulo", "hereda": "articulo",
 "añade": [{"tras": "revisar-lectura", "id": "extra", "titulo": "Extra", "perfil": "seo-editor", "skill": "extra", "salida": "extra.md", "si_cambios": "verificar"}]}
J
no "(h) heredada cuya etapa vuelve a una que ahora va después: no valida" "$PL validar-todas --cliente libre"
igual "(h) y el error dice qué etapa, a cuál vuelve y el orden real" "$($PL validar-todas --cliente libre | grep -c 'articulo: .*«extra» vuelve a «verificar», que no es una etapa ANTERIOR.*redactar → revisar-lectura → extra → verificar')" 1
no "ficha: en una etapa solo vale true o false" "python3 -c \"import sys;sys.path.insert(0,'$P');import hseo_pipelines as m;sys.exit(1 if m.validar({'id':'xx','nombre':'x','etapas':[{'id':'aa','perfil':'seo-redactor','skill':'redactar','ficha':'si'}]}) else 0)\""
rm -f "$X/articulo.json"

# ── lo que no es una pieza sigue como estaba: un cambio técnico que no cierra va a su puerta, con el aviso grave ──
G="$T/tecnico"; mkdir -p "$G"; informe 1 CAMBIOS "Mal" 1 > "$G/verificar"; export GUION="$G"
ET=$($EN lanzar web cambio-seo --param que='Título de la portada' --excepcion | jq -r .encargo); DT="$HERMES_SEO_HOME/clientes/web/encargos/$ET"
corre web "$ET" analizar-cambio aplicar-cambio
si "cambio técnico: la verificación pide cambios → una vuelta a aplicar-cambio" "etapa web $ET verificar | jq -e '.vuelta == \"aplicar-cambio\"'"
vueltas; corre web "$ET" aplicar-cambio
si "cambio técnico: la segunda vez sigue adelante (sin puerta no-converge)" "etapa web $ET verificar | jq -e '.outcome == \"done\" and (.no_converge | not)' && jq -e '.reescrituras == 1 and .estado == \"en-curso\"' $DT/encargo.json"

# ── chequeo sin modelo: una cifra de la web ya retirada (hechos.json) obliga a reescribir aunque los revisores aprueben ──
G="$T/hechos"; mkdir -p "$G"; export GUION="$G"
python3 "$P/hseo_hechos.py" poner libre oyentes "Oyentes por guía" "10 oyentes" --fuente "la web" --viejo "hasta 20 oyentes" >/dev/null
{ borrador 300; echo; echo "La app admite hasta 20 oyentes por guía."; } > "$G/redactar.1"; borrador 300 > "$G/redactar.2"
EH=$($EN lanzar libre articulo --param tema='Cifra vieja' --excepcion | jq -r .encargo); DH="$HERMES_SEO_HOME/clientes/libre/encargos/$EH"
corre libre "$EH" investigar redactar revisar-lectura
si "chequeo: los revisores aprueban pero el borrador lleva una cifra retirada → vuelta a redactar con su línea" "etapa libre $EH verificar | jq -e '.vuelta == \"redactar\"' && jq -e '.vuelta_pendiente.texto | test(\"hasta 20 oyentes\")' $DH/encargo.json && jq -e '[.hallazgos[] | select(.codigo == \"hecho-viejo\")] | length == 1' $DH/chequeo.json"
vueltas; corre libre "$EH" redactar
si "chequeo: corregida la cifra, la pieza sigue adelante" "etapa libre $EH verificar | jq -e '.outcome == \"done\" and (.vuelta | not) and (.no_converge | not)'"
exit $fail
