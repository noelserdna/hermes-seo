#!/usr/bin/env bash
# Aterrizaje de una web nueva: pasos que se comprueban solos, ningún cron con acceso sin comprobar, los mínimos lanzan
# la línea base UNA vez, omitir solo 6-8 y 11, las webs que ya existían (sin aterrizaje) no cambian, claves solo por terminal.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HSEO_SIN_RED=1
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
no() { if eval "$2" >/dev/null 2>&1; then bad "$1"; else ok "$1"; fi; }
P="$ROOT/plugin/hermes-seo"; H="python3 $P/hseo_cli.py"; CL="python3 $P/hseo_clientes.py"
$CL alta vieja vieja.com >/dev/null; $CL alta nueva nueva.com --estado repo >/dev/null
echo '{"yo":{"nombre":"Yo","canales":{"local":"x"},"clientes":["*"]}}' > "$HERMES_SEO_HOME/aprobadores.json"
si "una web sin aterrizaje (legado) conserva sus crons" "python3 $P/hseo_crons.py plan vieja | jq -e 'any(.[]; .nombre == \"datos\") and any(.[]; .nombre == \"parte\")'"
$H aterrizaje empezar nueva >/dev/null
si "web nueva: la lista dice «n de 11» y el siguiente paso" "$H aterrizaje ver nueva | grep -q '🛬 Aterrizaje de .* de 11' && $H aterrizaje ver nueva | grep -q 'Siguiente: Qué es la web'"
si "sin ninguna fuente de datos no hay cron de datos; sin negocio, no hay parte; la vigilancia sí" "python3 $P/hseo_crons.py plan nueva | jq -e '(any(.[]; .nombre == \"datos\") | not) and (any(.[]; .nombre == \"parte\") | not) and any(.[]; .nombre == \"vigilancia\")'"
no "un paso no se marca porque sí: omitir el 5 no vale" "$H aterrizaje omitir nueva 5"
si "omitir el 6 (Bing) sí" "$H aterrizaje omitir nueva 6 | grep -q '➖ 6.'"
mkdir -p "$T/repo/.git" "$HERMES_SEO_HOME/clientes/nueva/datos/gsc"; echo '{}' > "$HERMES_SEO_HOME/clientes/nueva/datos/gsc/2026-11-01.json"
$CL config nueva negocio '{"publico":"pymes","objetivo":"100 clics","conversion":"alta"}' >/dev/null
$CL config nueva capacidades.publicacion "{\"adaptador\":\"repo-pr\",\"repo\":\"$T/repo\"}" >/dev/null
$CL config nueva capacidades.busqueda '{"gsc":"sc-domain:nueva.com"}' >/dev/null
$H aterrizaje comprobar nueva >/dev/null
si "con la plantilla sin confirmar, el paso 2 (idiomas) no cuenta y no hay línea base" "jq -e '(.pasos[\"2\"].ok | not) and (.lanzados[\"linea-base\"] == null)' $HERMES_SEO_HOME/clientes/nueva/aterrizaje.json"
$CL config nueva mercados '[{"pais":"ES","bing":"es-ES"}]' >/dev/null
$H aterrizaje comprobar nueva >/dev/null
si "con los mínimos (1, 2, 3, 5) se lanza la línea base" "jq -e '.lanzados[\"linea-base\"] | startswith(\"linea-base-\")' $HERMES_SEO_HOME/clientes/nueva/aterrizaje.json"
$H aterrizaje comprobar nueva >/dev/null
si "y solo una vez" "[ \$(ls $HERMES_SEO_HOME/clientes/nueva/encargos | grep -c '^linea-base-') = 1 ]"
si "con Search Console comprobado ya hay cron de datos" "python3 $P/hseo_crons.py plan nueva | jq -e 'any(.[]; .nombre == \"datos\") and any(.[]; .nombre == \"parte\")'"
si "las claves no se guardan si no es desde una terminal" "! echo valor | $H secreto guardar nueva BING_API_KEY 2>&1 | grep -q guardada"
$CL alta recien recien.com >/dev/null; $H aterrizaje empezar recien >/dev/null
$CL config recien capacidades.busqueda '{"gsc":"sc-domain:recien.com"}' >/dev/null
si "web recién nacida: con Search Console configurado y sin datos aún, la recogida diaria SÍ arranca (es la que trae los datos)" "python3 $P/hseo_crons.py plan recien | jq -e 'any(.[]; .nombre == \"datos\")'"
mkdir -p "$HERMES_SEO_HOME/clientes/recien/datos"; echo '{"ts":"2026-11-16T06:00:00Z","fallos":[]}' > "$HERMES_SEO_HOME/clientes/recien/datos/recogidas.jsonl"
si "paso 5 sin datos de Google pero con el acceso funcionando: lo dice, y que no hay que hacer nada" "$H aterrizaje comprobar recien | grep -q '5. Search Console — el acceso funciona.*no tienes que hacer nada'"
echo '{}' > "$HERMES_SEO_HOME/clientes/recien/datos/gsc-hoy.tmp"; mkdir -p "$HERMES_SEO_HOME/clientes/recien/datos/gsc"; echo '{}' > "$HERMES_SEO_HOME/clientes/recien/datos/gsc/2026-11-20.json"
si "la recogida diaria vuelve a comprobar la lista y dice lo que avanza (el paso 5 se cierra solo con los primeros datos)" "python3 -c \"
import importlib.util, sys; sys.path.insert(0, '$P')
s = importlib.util.spec_from_file_location('hseo_datos', '$P/hseo_datos.py'); D = importlib.util.module_from_spec(s); sys.modules['hseo_datos'] = D; s.loader.exec_module(D)
t = D.avanzar_aterrizaje('recien'); assert 'Search Console' in t, t
assert D.avanzar_aterrizaje('recien') == ''   # sin novedades no se repite
\" && jq -e '.pasos[\"5\"].ok' $HERMES_SEO_HOME/clientes/recien/aterrizaje.json"
si "mientras dure el alta hay recordatorio diario; las webs sin alta no lo tienen" "python3 $P/hseo_crons.py plan recien | jq -e 'any(.[]; .nombre == \"aterrizaje\" and .horario == \"0 10 * * *\")' && python3 $P/hseo_crons.py plan vieja | jq -e 'any(.[]; .nombre == \"aterrizaje\") | not'"
python3 - "$P" <<'PY' && ok "el recordatorio pide solo lo que depende de la persona, una vez al día" || bad "recordatorio"
import importlib.util, sys, time
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_aterrizaje", P / "hseo_aterrizaje.py"); A = importlib.util.module_from_spec(s); sys.modules["hseo_aterrizaje"] = A; s.loader.exec_module(A)
t = A.recordar("recien", ahora=1_000_000)
assert "me falta esto de tu parte" in t and "3. Cómo se publica" in t and "Search Console" not in t, t
assert A.recordar("recien", ahora=1_000_000 + 3600) == ""            # no antes de un día
assert A.recordar("recien", ahora=1_000_000 + 21 * 3600) != ""      # al día siguiente, otra vez
n = [p[0] for p in A.pendientes_persona("recien")]
assert 5 not in n and 3 in n, n
PY
python3 - "$P" <<'PY' && ok "lo omitido queda aplazado: sale en el parte (con cómo hacerlo) y se cierra solo cuando se hace" || bad "aplazado"
import importlib.util, os, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
A, C, PA = m("hseo_aterrizaje"), m("hseo_clientes"), m("hseo_parte")
assert [x[0] for x in A.aplazados("nueva")] == [6], A.aplazados("nueva")
t = PA.texto(PA.generar("nueva"))
assert "⏸ Aplazado del alta" in t and "Bing" in t and "BING_WEBMASTER_API_KEY" in t, t
with open(C.carpeta("nueva") / "secretos.env", "a") as f:
    f.write("BING_WEBMASTER_API_KEY=x\n")
C.config("nueva", "capacidades.busqueda.bing", "https://nueva.com/")
A.comprobar("nueva")
assert A.aplazados("nueva") == [] and A.estado("nueva")["pasos"]["6"]["ok"]
PY
si "paso 11 (ficha en ChatGPT): sin ficha dice qué falta y dónde está la guía" "$H aterrizaje ver recien | grep -q '11. Ficha del negocio en ChatGPT.*falta crear la ficha.*chatgpt-business-hub.md'"
si "con el TXT del dominio, lo que falta es la verificación del negocio (la persona)" "HSEO_TXT_FALSO=openai-business-profile.recien.com $H aterrizaje comprobar recien | grep -q '11. .*dominio verificado; falta la verificación del negocio'"
$CL config recien presencia.chatgpt revision >/dev/null
python3 - "$P" <<'PY' && ok "en revisión por OpenAI no se le pide nada a la persona; publicada, el paso se cierra" || bad "paso 11"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
A, C = m("hseo_aterrizaje"), m("hseo_clientes")
A.comprobar("recien")
assert 11 not in [p[0] for p in A.pendientes_persona("recien")], A.pendientes_persona("recien")
C.config("recien", "presencia.chatgpt", "publicada")
assert A.comprobar("recien")["pasos"]["11"]["ok"]
# un alta que ya estaba terminada antes de existir el paso no se reabre: queda aplazado y sale en el parte
e = A.estado("recien"); e["completo"] = True; del e["pasos"]["11"]
C.config("recien", "presencia.chatgpt", "")
A.B.escribir(A._f("recien"), e)
e = A.comprobar("recien")
assert e["pasos"]["11"].get("omitido") and 11 in [x[0] for x in A.aplazados("recien")], e["pasos"]["11"]
assert "business-hub" in [x[3] for x in A.aplazados("recien") if x[0] == 11][0]
PY
$H aterrizaje omitir nueva 11 >/dev/null 2>&1; si "omitir el 11 sí se puede" "$H aterrizaje ver nueva | grep -q '➖ 11.'"
exit $fail
