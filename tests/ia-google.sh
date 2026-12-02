#!/usr/bin/env bash
# La IA de Google según Search Console: se importa la exportación del panel (la API no la da), el resumen compara con
# la búsqueda normal y el parte la enseña o recuerda que toca exportarla.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
P="$ROOT/plugin/hermes-seo"; H="python3 $P/hseo_cli.py"
python3 "$P/hseo_clientes.py" alta web web.com --estado repo --nombre "La Web" >/dev/null
python3 "$P/hseo_clientes.py" config web capacidades.busqueda '{"gsc":"sc-domain:web.com"}' >/dev/null 2>&1 || true
python3 "$P/hseo_clientes.py" alta otra otra.com --estado repo --nombre "Otra" >/dev/null

si "sin importar nada: el resumen dice que toca exportarlo" "$H ia google web | grep -q 'informe de IA de Google'"
si "una web sin Search Console no recibe el recordatorio" "! $H ia google otra | grep -q 'Search Console →'"
si "el parte recuerda la exportación" "$H parte web --no-guardar | grep -q 'Falta: el informe de IA de Google'"

# exportación en español (zip con varios CSV, miles con punto, CTR con coma), con fechas recientes
python3 - "$T" <<'PY'
import sys, zipfile
from datetime import date, timedelta
t = sys.argv[1]
hoy = date.today()
dias = [hoy - timedelta(days=30 - i) for i in range(28)]
def z(nombre, ficheros):
    with zipfile.ZipFile(f"{t}/{nombre}", "w") as zz:
        for n, txt in ficheros.items():
            zz.writestr(n, txt.encode("utf-8-sig"))
z("es.zip", {
  "Gráfico.csv": "Fecha,Clics,Impresiones,CTR\n" + "".join(f"{d.isoformat()},1,1.100,\"0,09 %\"\n" for d in dias[:1]) +
                 "".join(f"{d.isoformat()},1,100,\"1 %\"\n" for d in dias[1:]),
  "Páginas.csv": "Páginas principales,Clics,Impresiones,CTR\nhttps://web.com/a,20,1.900,\"1,05 %\"\nhttps://web.com/b,8,300,\"2,67 %\"\nhttps://web.com/c,0,500,\"0 %\"\n",
  "Países.csv": "País,Clics,Impresiones,CTR\nEspaña,20,2.000,\"1 %\"\n",
  "Filtros.csv": "Filtro,Valor\nTipo de búsqueda,Web\nFecha,Últimos 28 días\n"})
# inglés, CSV suelto de páginas sin días
open(f"{t}/Pages.csv", "w").write("Top pages,Clicks,Impressions,CTR\nhttps://web.com/a,1,1,100%\n")
open(f"{t}/vacio.csv", "w").write("Filter,Value\nSearch type,Web\n")
PY
OUT=$($H ia google web importar "$T/es.zip")
echo "$OUT" | jq -e '.totales.clics == 28 and .totales.impresiones == 3800 and .paginas == 3' >/dev/null && ok "importa el zip en español (miles con punto)" || bad "importar zip ($OUT)"
si "el periodo sale del CSV de días" "ls $HERMES_SEO_HOME/clientes/web/datos/ia-google/ | grep -q '_'"
OUT=$($H ia google web importar $T/Pages.csv 2>&1); echo "$OUT" | grep -q -- "--desde" && ok "sin CSV de días ni fechas: lo pide" || bad "sin días ($OUT)"
si "con fechas, el CSV en inglés suelto vale" "$H ia google web importar $T/Pages.csv --desde 2026-01-01 --hasta 2026-01-28 | jq -e '.totales.clics == 1'"
si "un CSV sin cifras se rechaza" "! $H ia google web importar $T/vacio.csv"
si "un fichero que no existe se rechaza" "! $H ia google web importar $T/no-hay.zip"
R=$($H ia google web)
echo "$R" | jq -e '.hay_datos and .totales.clics == 28 and .toca == ""' >/dev/null && ok "resumen del último periodo, sin recordatorio" || bad "resumen ($R)"
echo "$R" | jq -e '[.se_ve_sin_clic[].clave] == ["https://web.com/c"]' >/dev/null && ok "detecta la página que la IA enseña sin clics" || bad "sin clic ($R)"
si "el parte lleva la línea de la IA de Google" "$H parte web --no-guardar | grep -q '🤖 IA de Google (Search Console'"
si "y ya no pide la exportación" "! $H parte web --no-guardar | grep -q 'Falta: el informe de IA de Google'"
exit $fail
