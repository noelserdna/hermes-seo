#!/usr/bin/env bash
# Calendario de actualizaciones de Google (panel de estado, sin red: copia en tests/dobles) y sus avisos en la
# comparación de un cambio, el veredicto de una tanda, el parte y la memoria de la web. Y el freno: cuándo no se lanzan
# tandas ni se proponen cambios de búsqueda (en curso, recién terminada o anunciada).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas"; mkdir -p "$HOME"; export HERMES_SEO_HOME="$T/home" HSEO_URL_GOOGLE_ESTADO="$ROOT/tests/dobles/google-incidentes.json"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
G="python3 $ROOT/plugin/hermes-seo/hseo_google.py"
H="$ROOT/hseo"
si "actualizar guarda el calendario" "$G actualizar | grep -q '^3 actualizaciones'"
si "solo el servicio Ranking (fuera el de rastreo)" "! $G ver | grep -q 'No es de ranking'"
V=$($G ver)
echo "$V" | jq -e 'map(select(.nombre=="November 2026 core update"))[0] | .inicio=="2026-11-10" and .fin=="2026-11-24" and .estado=="terminada"' >/dev/null \
  && ok "terminada con inicio y fin" || bad "terminada ($(echo "$V" | jq -c '.[1]'))"
echo "$V" | jq -e 'map(select(.nombre=="December 2026 core update"))[0].estado=="anunciada"' >/dev/null \
  && ok "preanunciada: no cuenta como en curso" || bad "anunciada"
S=$($G solapes 2026-11-01 2026-11-15)
echo "$S" | jq -e '[.solapes[].nombre]==["November 2026 core update"] and (.aviso|test("no atribuir"))' >/dev/null \
  && ok "solape con la de noviembre y aviso" || bad "solape ($S)"
si "sin solape fuera de las fechas" "$G solapes 2026-07-01 2026-07-20 | jq -e '.solapes==[] and .aviso==\"\"'"
si "la anunciada no se solapa" "$G solapes 2026-11-25 2026-11-30 | jq -e '.solapes==[]'"
touch -t 202001010000 "$HERMES_SEO_HOME/google/actualizaciones.json"
HSEO_URL_GOOGLE_ESTADO="$T/no-existe.json" $G actualizar >/dev/null 2>&1
si "si la red falla, se queda la copia anterior" "$G ver | jq -e 'length==3'"
# registro de cambios de la documentación de Google (para el repaso de novedades, sin modelo)
export HSEO_URL_GOOGLE_DOCS="$ROOT/tests/dobles/google-docs.html"
DOCS=$(python3 - "$ROOT/plugin/hermes-seo" <<'PY'
import importlib.util, json, sys
from datetime import date
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_google", P / "hseo_google.py"); G = importlib.util.module_from_spec(s); sys.modules["hseo_google"] = G; s.loader.exec_module(G)
print(json.dumps({"fallo": G.docs_actualizar(True), "cambios": G.docs_recientes(45, date(2026, 12, 3))}))
PY
)
echo "$DOCS" | jq -e '.fallo=="" and (.cambios|length)==3 and .cambios[0].fecha=="2026-12-02" and .cambios[2].fecha=="2026-11-24"' >/dev/null \
  && ok "documentación: entradas con su fecha, las más nuevas primero y solo las de la ventana" || bad "documentación ($DOCS)"
echo "$DOCS" | jq -e '.cambios[0] | .titulo=="Consolidated the AI features documentation" and (.que|startswith("Removed the AI features page")) and (.por_que|test("outdated & duplicated")) and .enlaces==["https://developers.google.com/search/docs/fundamentals/ai-optimization-guide"] and (.url|endswith("#consolidated-ai"))' >/dev/null \
  && ok "documentación: título, qué, por qué, enlaces absolutos y ancla" || bad "documentación campos ($(echo "$DOCS" | jq -c '.cambios[0]'))"
touch -t 202001010000 "$HERMES_SEO_HOME/google/documentacion.json"
HSEO_URL_GOOGLE_DOCS="$ROOT/tests/dobles/google-incidentes.json" $G docs > "$T/docs-fallo.json" 2>/dev/null
si "documentación: si la página no trae entradas, avisa y se queda la copia" "jq -e '.fallo|test(\"formato\")' $T/docs-fallo.json && jq -e '.cambios|length==4' $HERMES_SEO_HOME/google/documentacion.json"
python3 "$ROOT/plugin/hermes-seo/hseo_novedades.py" recoger >/dev/null 2>&1
si "novedades: recoger trae google_docs" "jq -e '.google_docs|type==\"array\"' $HERMES_SEO_HOME/novedades/*.json"
# comparar un cambio cuya ventana cruza la actualización de noviembre
$H alta web web.com >/dev/null
python3 - "$HERMES_SEO_HOME/clientes/web" <<'PY'
import json, sys
from datetime import date, timedelta
from pathlib import Path
d = Path(sys.argv[1]) / "datos" / "gsc"; d.mkdir(parents=True)
for i in range(70):
    f = date(2026, 9, 25) + timedelta(days=i)
    fila = {"query": "qué es x", "page": "https://web.com/x", "clics": 5, "impresiones": 100, "ctr": 0.05, "posicion": 6.0}
    (d / f"{f.isoformat()}.json").write_text(json.dumps({"totales": {"clics": 5, "impresiones": 100, "ctr": 0.05, "posicion": 6.0},
        "consulta_pagina": [fila], "pagina": [{**fila}], "pais": [], "dispositivo": []}))
(Path(sys.argv[1]) / "cambios.jsonl").write_text(json.dumps({"id": "c1", "ts": "2026-10-28T10:00:00Z", "url": "https://web.com/x"}) + "\n")
PY
python3 "$ROOT/plugin/hermes-seo/hseo_datos.py" actualizar web >/dev/null
R=$($H datos comparar web c1)
echo "$R" | jq -e '(.aviso_google|test("November 2026 core update")) and (.actualizaciones_google|length)==2' >/dev/null \
  && ok "comparar: avisa de las dos actualizaciones de la ventana (antes y después)" || bad "comparar ($(echo "$R" | jq -c '.aviso_google'))"
P=$(python3 -c "
import importlib.util,sys,json
s=importlib.util.spec_from_file_location('hseo_parte','$ROOT/plugin/hermes-seo/hseo_parte.py');m=importlib.util.module_from_spec(s);sys.modules['hseo_parte']=m;s.loader.exec_module(m)
p=m.generar('web');print(m.texto(p))")
echo "$P" | grep -q "no atribuir el cambio" && ok "parte: aviso de la actualización en los 28 días" || bad "parte (aviso)"
echo "$P" | grep -q "December 2026 core update" && ok "parte: la anunciada sale como aviso aparte" || bad "parte (anunciada)"
echo "$P" | grep -q "Sin propuestas de búsqueda: Google ha anunciado «December 2026 core update»" && ! echo "$P" | grep -q "Nada que proponer" \
  && ok "parte: con el freno puesto dice por qué no hay propuestas de búsqueda" || bad "parte (freno)"
# freno: en curso, terminada hace 3 y 10 días, anunciada (el calendario del doble y otros de juguete; sin red)
python3 - "$ROOT/plugin/hermes-seo" <<'PY' && ok "freno: en curso y terminada hace 3 días frenan; a los 10 días no; una anunciada, sí; sin calendario, no" || bad "freno"
import importlib.util, sys
from datetime import date
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_google", P / "hseo_google.py"); G = importlib.util.module_from_spec(s); sys.modules["hseo_google"] = G; s.loader.exec_module(G)
# el doble: la de noviembre terminó el 24-11 y ese día se anunció la de diciembre
f = G.freno(date(2026, 11, 27))
assert f["frena"] and f["clase"] == "reciente" and "November 2026 core update" in f["motivo"] and "hace 3 días" in f["motivo"], f
f = G.freno(date(2026, 12, 4))
assert f["frena"] and f["clase"] == "anunciada" and "December 2026 core update" in f["motivo"], f   # a los 10 días ya solo frena la anunciada
cal = lambda *a: (lambda: list(a))
nov = {"nombre": "November 2026 core update", "inicio": "2026-11-10", "fin": "2026-11-24", "estado": "terminada"}
G.calendario = cal(nov)
assert G.freno(date(2026, 11, 27))["clase"] == "reciente" and G.freno(date(2026, 11, 30))["frena"]
assert not G.freno(date(2026, 12, 1))["frena"] and not G.freno(date(2026, 12, 4))["frena"]          # 7 y 10 días después
assert not G.freno(date(2026, 11, 5))["frena"]                                                      # antes de que empezara
G.calendario = cal(nov, {"nombre": "Spam update", "inicio": "2026-12-01", "fin": None, "estado": "en curso"})
f = G.freno(date(2026, 12, 4))
assert f["frena"] and f["clase"] == "en-curso" and "desplegando «Spam update»" in f["motivo"] and f["actualizacion"]["inicio"] == "2026-12-01", f
G.calendario = cal()
assert G.freno() == {"frena": False, "clase": "", "actualizacion": None, "motivo": ""}
PY
si "freno por la línea de órdenes" "$G freno | jq -e '.frena == true and .clase == \"anunciada\"'"
exit $fail
