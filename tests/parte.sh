#!/usr/bin/env bash
# Parte semanal sin IA: cifras, faltas, lo hecho, puertas, hasta 3 propuestas validadas (una de título como mucho),
# «haz la N» lanza una vez; el cron del lunes existe. Freno de Google y páginas que suben: sin propuestas de búsqueda
# y dice por qué. «Lo que no sabemos»: qué parte de las impresiones cubren las consultas visibles. Las propuestas
# tienen una referencia estable: el número es del último parte guardado; las de la vista previa van por referencia.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HSEO_SIN_RED=1   # sin red: lanzar una tanda mira el calendario de Google
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
P="$ROOT/plugin/hermes-seo"; H="python3 $P/hseo_cli.py"
python3 "$P/hseo_clientes.py" alta web web.com --estado repo --nombre "La Web" >/dev/null
python3 "$P/hseo_clientes.py" config web capacidades.publicacion '{"adaptador":"repo-pr","repo":"/tmp/r"}' >/dev/null
python3 "$P/hseo_clientes.py" config web capacidades.busqueda '{"gsc":"sc-domain:web.com"}' >/dev/null 2>&1 || true
si "sin datos el parte sale igual y dice qué falta" "$H parte web --no-guardar | grep -q 'Falta: Search Console'"
python3 - "$HERMES_SEO_HOME/clientes/web" <<'PY'
import json, sys
from datetime import date, timedelta
from pathlib import Path
d = Path(sys.argv[1]) / "datos" / "gsc"; d.mkdir(parents=True)
hoy = date.today()
for i in range(56):
    f = hoy - timedelta(days=58 - i)
    datos = {"totales": {"clics": 3, "impresiones": 300, "ctr": 0.01, "posicion": 9.0},
             "consulta_pagina": [{"query": "que es x", "page": "https://web.com/x", "clics": 0, "impresiones": 30, "ctr": 0, "posicion": 12.0}],
             "pagina": [{"page": "https://web.com/a", "clics": 0, "impresiones": 60, "ctr": 0, "posicion": 5.0},
                        {"page": "https://web.com/b", "clics": 0, "impresiones": 40, "ctr": 0, "posicion": 6.0}]}
    (d / f"{f.isoformat()}.json").write_text(json.dumps(datos))
PY
python3 "$P/hseo_datos.py" actualizar web >/dev/null
si "sin opción no genera nada: dice que aún no hay parte y no crea ficheros" "$H parte web | grep -q 'aún no tiene ningún parte' && [ ! -e $HERMES_SEO_HOME/clientes/web/informes/partes/ultimo.json ]"
OUT=$($H parte web --enviar)
echo "$OUT" | grep -q "📊 Parte de la semana · La Web" && echo "$OUT" | grep -q "84 clics" && ok "cifras de 28 días" || bad "cifras ($OUT)"
N=$(echo "$OUT" | grep -c '^[0-9]\. ')
[ "$N" -ge 1 ] && [ "$N" -le 3 ] && ok "entre 1 y 3 propuestas" || bad "propuestas ($N)"
[ "$(echo "$OUT" | grep -c 'Mejorar el título')" -le 1 ] && ok "como mucho una de título" || bad "una de título"
si "se guarda ultimo.json" "[ -f $HERMES_SEO_HOME/clientes/web/informes/partes/ultimo.json ]"
COD=$(jq -r '.propuestas[0].codigo' $HERMES_SEO_HOME/clientes/web/informes/partes/ultimo.json)
si "consultar el parte no lo regenera: mismos códigos, mismo texto" "$H parte web | grep -q 'Parte de la semana' && [ \"\$(jq -r '.propuestas[0].codigo' $HERMES_SEO_HOME/clientes/web/informes/partes/ultimo.json)\" = '$COD' ]"
si "el cron dos veces el mismo día: la segunda no rehace ni cambia los códigos" "$H parte web --enviar 2>&1 | grep -q 'ya se envió' && [ \"\$(jq -r '.propuestas[0].codigo' $HERMES_SEO_HOME/clientes/web/informes/partes/ultimo.json)\" = '$COD' ]"
si "haz la 1: lanza" "$H propuesta web 1 | grep -q '✅ Propuesta 1'"
si "haz la 1 otra vez: ya se lanzó" "$H propuesta web 1 | grep -q 'ya se lanzó'"
si "el siguiente parte ya no la propone (está en marcha)" "! $H parte web --no-guardar | grep -q \"\$(jq -r '.propuestas[0].texto' $HERMES_SEO_HOME/clientes/web/informes/partes/ultimo.json | cut -c1-40)\""
si "antes de descartar, propone llevar «que es x» a la primera página" "$H parte web --no-guardar | grep -q 'que es x'"
mkdir -p "$HERMES_SEO_HOME/clientes/web/encargos/actualizacion-x-1"
echo "{\"id\":\"actualizacion-x-1\",\"pipeline\":\"actualizacion\",\"estado\":\"descartado\",\"creado\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"params\":{\"url\":\"https://web.com/x\"},\"etapas\":[]}" > "$HERMES_SEO_HOME/clientes/web/encargos/actualizacion-x-1/encargo.json"
si "descartada por la persona: el parte no la vuelve a proponer" "! $H parte web --no-guardar | grep -q 'que es x'"
si "una propuesta que no existe se rechaza" "! $H propuesta web 9"
si "el plan de crons incluye el parte del lunes a las 10:30" "python3 $P/hseo_crons.py plan web | jq -e 'any(.[]; .nombre == \"parte\" and .horario == \"30 10 * * 1\" and .orden == [\"parte\", \"web\", \"--enviar\"])'"
python3 - "$HERMES_SEO_HOME/clientes/web" <<'PY'
import json, sys, time
from pathlib import Path
open(Path(sys.argv[1]) / "cambios.jsonl", "a").write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ"), "url": "https://web.com/b/"}) + "\n")
PY
si "una página cambiada hace menos de 28 días no se propone" "! $H parte web --no-guardar | grep -q 'web.com/b\|/b (' "
si "decimales con coma" "$H parte web --no-guardar | grep -q 'posición 9,0'"
python3 - "$P" <<'PY' && ok "umbrales: 1 impresión no se propone; una propuesta por página; la consulta objetivo lejos del top 20 sí; web en arranque o con el acceso caído: ninguna de búsquedas" || bad "umbrales del parte"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
PA = m("hseo_parte")
def r(dias=28, **k):
    return {"hay_datos": True, "actual": {"dias": dias}, "marca": {"terminos": ["web"]}, "bajo_ctr": [], "pagina_dos": [], "lejos": [], **k}
q = lambda c, u, i, pos: {"consulta": c, "pagina": f"https://web.com/{u}", "impresiones": i, "clics": 0, "posicion": pos}
ids = lambda rr, **k: [(x["id"], x["orden"].get("params", {}).get("url", "")) for x in PA.propuestas("web", rr, **k) if x["id"] not in ("sin-mapa", "parada")]
assert ids(r(pagina_dos=[q("hire a guide", "g", 1, 9.0)])) == []                                    # una impresión es ruido
assert ids(r(pagina_dos=[q("la web opiniones", "g", 400, 9.0)])) == []                             # consulta de marca
dos = r(pagina_dos=[q("mcp", "blog/que-es-mcp", 1000, 9.7), q("mcp protocolo", "blog/que-es-mcp", 300, 12.0)],
        lejos=[q("que es mcp", "blog/que-es-mcp", 27, 46.2), q("otra cosa", "blog/que-es-mcp", 90, 30.0)])
pr = PA.propuestas("web", dos); mias = [x for x in pr if x["id"] == "pagina-dos"]
assert len(mias) == 1 and "«que es mcp»" in mias[0]["orden"]["params"]["motivo"] and "objetivo" in mias[0]["texto"], pr   # una por página, con su objetivo
assert ids(r(lejos=[q("que es un mcp", "blog/que-es-mcp", 25, 54.6)])) == [("objetivo-lejos", "https://web.com/blog/que-es-mcp")]
assert ids(r(lejos=[q("que es un mcp", "blog/que-es-mcp", 5, 54.6)])) == []                        # pocas impresiones
assert PA._objetivo("mcp que es", "https://web.com/blog/que-es-mcp") and not PA._objetivo("mcp server", "https://web.com/blog/que-es-mcp")
assert ids(r(dias=6, pagina_dos=[q("mcp", "blog/que-es-mcp", 1000, 9.7)])) == []                   # web en arranque
assert ids(r(pagina_dos=[q("mcp", "blog/que-es-mcp", 1000, 9.7)]), sin_gsc=True) == []             # acceso caído: cifras viejas
bajo = lambda pos, imp, esp, cl: {"pagina": "https://web.com/t", "impresiones": imp, "clics": cl, "posicion": pos, "clics_esperados": esp}
assert ids(r(bajo_ctr=[bajo(18.0, 400, 4.0, 0)])) == [] and ids(r(bajo_ctr=[bajo(6.0, 120, 2.0, 0)])) == []   # fuera de la 1.ª página / poca ganancia
assert [i for i, _ in ids(r(bajo_ctr=[bajo(6.6, 995, 30.0, 5)]))] == ["bajo-ctr"]
PY
python3 - "$P" "$HERMES_SEO_HOME/clientes/web" <<'PY' && ok "el parte abre con lo que sigue roto, no propone sobre datos parados y no compara 28 días con menos" || bad "incidencias en el parte"
import importlib.util, json, sys
from pathlib import Path
P, D = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
PA = m("hseo_parte")
(D / "incidencias").mkdir(exist_ok=True)
(D / "incidencias" / "acceso-search-console.json").write_text(json.dumps({"clase": "acceso", "recurso": "search-console", "estado": "avisada",
    "creada": "2026-11-21T05:05:39Z", "texto": "el acceso a Search Console ha caducado", "mano": "reconectar Search Console"}))
parte = PA.generar("web"); t = PA.texto(parte).splitlines()
assert t[1].startswith("🔴 Sin resolver desde el 2026-11-21: el acceso a Search Console ha caducado") and "tu mano" in t[1], t[:3]
assert parte["sin_gsc"] and not [x for x in parte["propuestas"] if x["id"] in ("pagina-dos", "bajo-ctr", "tanda", "objetivo-lejos")]
assert "no propongo sobre cifras viejas" in PA.texto(parte) or parte["propuestas"]
(D / "incidencias" / "acceso-search-console.json").unlink()
parte = PA.generar("web"); parte["cifras"]["anterior"]["dias"] = 21
assert "sin comparación: del periodo anterior solo hay 21 días" in PA.texto(parte) and "%)" not in PA.texto(parte).splitlines()[1]
# solo observación: el parte trae las cifras y ninguna propuesta, y no se puede lanzar nada
PL = m("hseo_pipelines"); C = PL._cargar("hseo_clientes")
antes = PA.generar("web"); assert antes["propuestas"], "la web de prueba debería tener propuestas"
C.config("web", "politicas.solo_observar", "true")
parte = PA.generar("web"); tx = PA.texto(parte)
assert parte["solo_observar"] and parte["propuestas"] == [] and parte["cifras"] and "Web en observación" in tx and "haz la 1" not in tx, tx
assert "solo observación" in C.resumen(C.leer("web"))
try:
    PL.politicas("actualizacion", "web"); raise SystemExit("solo observación debería rechazar el lanzamiento")
except PL.Rechazo as e:
    assert "solo observación" in str(e)
PL.politicas("actualizacion", "web", excepcion=True)
C.config("web", "politicas.solo_observar", "false")
assert PA.generar("web")["propuestas"]
PY
# ---------- cobertura de consultas, referencias estables de las propuestas, freno de Google y páginas que suben ----------
python3 "$P/hseo_clientes.py" alta web3 web3.com --estado repo --nombre "Web Tres" >/dev/null
python3 "$P/hseo_clientes.py" config web3 capacidades.publicacion '{"adaptador":"repo-pr","repo":"/tmp/r"}' >/dev/null
python3 - "$HERMES_SEO_HOME/clientes/web3" <<'PY'
import json, sys
from datetime import date, timedelta
from pathlib import Path
d = Path(sys.argv[1]) / "datos" / "gsc"; d.mkdir(parents=True)
hoy = date.today()
for i in range(56):
    f = hoy - timedelta(days=58 - i)
    datos = {"totales": {"clics": 3, "impresiones": 300, "ctr": 0.01, "posicion": 9.0},
             "consulta_pagina": [{"query": "que es y", "page": "https://web3.com/y", "clics": 0, "impresiones": 30, "ctr": 0, "posicion": 12.0}],
             "pagina": [{"page": "https://web3.com/y", "clics": 0, "impresiones": 30, "ctr": 0, "posicion": 12.0}]}
    (d / f"{f.isoformat()}.json").write_text(json.dumps(datos))   # ficheros antiguos: sin la marca de corte
PY
python3 "$P/hseo_datos.py" actualizar web3 >/dev/null
U3=$HERMES_SEO_HOME/clientes/web3/informes/partes/ultimo.json
OUT=$($H parte web3 --enviar)
echo "$OUT" | grep -q "Lo que no sabemos: las consultas visibles son el 10 % de las impresiones (el resto son consultas que Google no enseña)" \
  && ok "«Lo que no sabemos»: qué parte de las impresiones cubren las consultas visibles" || bad "cobertura en el parte ($OUT)"
si "el parte enviado no lleva el pie de la vista previa" "! echo \"\$OUT\" | grep -q 'Vista previa'"
PREV=$($H parte web3 --no-guardar)
FECHA=$(jq -r '.fecha' $U3)
echo "$PREV" | grep -q "Vista previa con datos de hoy, sin guardar" && echo "$PREV" | grep -q "lanza las del parte guardado del $FECHA, no estas" && echo "$PREV" | grep -q "1 → hseo propuesta web3 p-" \
  && ok "la vista previa dice que sus números no son los de «hseo propuesta» y da la referencia de cada una" || bad "vista previa ($PREV)"
REFS=$(jq -r '.propuestas[].ref' $U3)
falta=0; for r in $REFS; do echo "$PREV" | grep -q "$r" || falta=1; done
[ -n "$REFS" ] && [ $falta -eq 0 ] && ok "la misma propuesta tiene la misma referencia en el parte guardado y en la vista previa" || bad "referencias estables ($REFS)"
OUT=$($H propuesta web3 9 2>&1); rc=$?
[ $rc -ne 0 ] && echo "$OUT" | grep -q "El parte del $FECHA tiene" && echo "$OUT" | grep -q "por su referencia" && ok "un número que no existe: dice de qué parte es y cómo lanzar las de la vista previa" || bad "número inexistente ($OUT)"
OUT=$($H propuesta web3 p-000000 2>&1); rc=$?
[ $rc -ne 0 ] && echo "$OUT" | grep -q "No encuentro la propuesta p-000000" && echo "$OUT" | grep -q "hseo parte web3 --no-guardar" && ok "una referencia que no existe se rechaza con un mensaje útil" || bad "referencia inexistente ($OUT)"
# una propuesta que solo está en la vista previa (se quita del parte guardado): por número no existe; por referencia, sí
RY=$(jq -r '.propuestas[] | select(.id == "pagina-dos") | .ref' $U3)
RM=$(jq -r '.propuestas[] | select(.id == "sin-mapa") | .ref' $U3)
jq '.propuestas |= map(select(.id != "pagina-dos"))' $U3 > "$T/u3.json" && cp "$T/u3.json" $U3
OUT=$($H propuesta web3 "$RY" 2>&1)
echo "$OUT" | grep -q "✅ Propuesta $RY de la vista previa de hoy (sin guardar)" && echo "$OUT" | grep -q "que es y" && cmp -s "$T/u3.json" $U3 \
  && ok "por referencia se lanza la de la vista previa, y el parte guardado no se toca" || bad "referencia de la vista previa ($OUT)"
si "y no se lanza dos veces (ya está en marcha: deja de proponerse)" "! $H propuesta web3 $RY"
OUT=$($H propuesta web3 "$RM" 2>&1)
echo "$OUT" | grep -q "✅ Propuesta .* ($RM) del parte del $FECHA" && ok "por referencia también vale la del parte guardado, y dice de cuál es" || bad "referencia del guardado ($OUT)"
si "por número dice de qué parte es" "$H propuesta web3 \$(jq '[.propuestas[].ref] | index(\"$RM\") + 1' $U3) | grep -q 'del parte del $FECHA ya se lanzó'"
python3 - "$P" "$HERMES_SEO_HOME/clientes/web3" <<'PY' && ok "freno de Google: sin propuestas de búsqueda, el parte dice por qué, y una propuesta de búsqueda de un parte anterior no se lanza" || bad "freno en el parte"
import importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
PA = m("hseo_parte"); G = PA._cargar("hseo_google")
busq = lambda parte: [x["id"] for x in parte["propuestas"] if x["id"] in PA.DE_BUSQUEDA]
(W / "cambios.jsonl").unlink(missing_ok=True)
q = lambda c, u, i, pos: {"consulta": c, "pagina": f"https://web3.com/{u}", "impresiones": i, "clics": 0, "posicion": pos}
r = {"hay_datos": True, "actual": {"dias": 28}, "marca": {"terminos": ["web3"]}, "bajo_ctr": [], "lejos": [], "pagina_dos": [q("otra cosa", "z", 900, 9.0)]}
assert [x["id"] for x in PA.propuestas("web3", r) if x["id"] in PA.DE_BUSQUEDA] == ["pagina-dos"]            # sin freno, se propone
for estado, clase, frase in (("en curso", "en-curso", "Google está desplegando «Prueba core update»"),
                             ("terminada", "reciente", "terminó el"), ("anunciada", "anunciada", "Google ha anunciado «Prueba core update»")):
    hoy = date.today()
    G.B.escribir(G.fichero(), {"actualizaciones": [{"nombre": "Prueba core update", "inicio": (hoy - timedelta(days=9)).isoformat(),
                 "fin": (hoy - timedelta(days=2)).isoformat() if estado == "terminada" else None, "estado": estado}]})
    assert [x["id"] for x in PA.propuestas("web3", r) if x["id"] in PA.DE_BUSQUEDA] == [], estado
    parte = PA.generar("web3"); t = PA.texto(parte)
    assert parte["freno_google"]["clase"] == clase and busq(parte) == [], (estado, parte["freno_google"], parte["propuestas"])
    assert f"⏸ Sin propuestas de búsqueda: {parte['freno_google']['motivo']} (hipótesis: lo que se mueva" in t and frase in t, t
    assert "Nada que proponer" not in t, t
# «haz la 1» de un parte que salió antes de la actualización: no se lanza, y dice por qué y cómo hacerlo a mano
U = W / "informes" / "partes" / "ultimo.json"
viejo = U.read_text()
U.write_text(json.dumps({"fecha": "2026-12-07", "propuestas": [
    {"id": "bajo-ctr", "texto": "Mejorar el título de /z", "orden": {"tipo": "lanzar", "pipeline": "cambio-seo", "params": {"que": "título de /z"}}},
    {"id": "tanda", "texto": "Mejorar en tanda 2 páginas", "orden": {"tipo": "tanda"}}]}))
for n, salida in ((1, "hseo lanzar web3 cambio-seo"), (2, '--forzar "<motivo>"')):
    try:
        PA.ejecutar_propuesta("web3", n); raise SystemExit(f"la propuesta {n} se lanzó con el freno puesto")
    except PA.Rechazo as e:
        assert "Google ha anunciado «Prueba core update»" in str(e) and f"propuesta {n} del parte del 2026-12-07" in str(e) and salida in str(e), str(e)
assert not (W / "tandas").exists() and "hecha" not in U.read_text()
U.write_text(viejo)
G.fichero().unlink()
parte = PA.generar("web3")
assert parte["freno_google"] is None and "Sin propuestas de búsqueda" not in PA.texto(parte)
PY
python3 - "$P" <<'PY' && ok "una página que sube sola (≥ +50 % y ≥ +5 clics) no se propone, y el parte dice cuál y con qué cifras" || bad "página que sube en el parte"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
PA = m("hseo_parte")
q = lambda c, u, i, pos: {"consulta": c, "pagina": f"https://web3.com/{u}", "impresiones": i, "clics": 0, "posicion": pos}
bajo = {"pagina": "https://web3.com/t/", "impresiones": 995, "clics": 12, "posicion": 6.6, "clics_esperados": 30.0}
def r(**k):
    return {"hay_datos": True, "actual": {"dias": 28}, "marca": {"terminos": ["web3"]}, "lejos": [],
            "bajo_ctr": [bajo], "pagina_dos": [q("otra cosa", "s", 900, 9.0), q("mas cosas", "n", 800, 9.0)], **k}
ids = lambda rr, om: sorted((x["id"], x["orden"].get("params", {}).get("url", "")) for x in PA.propuestas("web3", rr, omitidas=om) if x["id"] in PA.DE_BUSQUEDA)
om = []
assert ids(r(), om) == [("bajo-ctr", ""), ("pagina-dos", "https://web3.com/n"), ("pagina-dos", "https://web3.com/s")] and om == [], om
om = []
suben = [{"pagina": "https://web3.com/t", "clics": 12, "clics_antes": 5}, {"pagina": "https://web3.com/s", "clics": 9, "clics_antes": 0},
         {"pagina": "https://web3.com/ajena", "clics": 40, "clics_antes": 2}]
assert ids(r(suben=suben), om) == [("pagina-dos", "https://web3.com/n")], ids(r(suben=suben), [])
assert sorted(o["url"] for o in om) == ["https://web3.com/s", "https://web3.com/t/"], om     # solo las que se habrían propuesto
t = PA.texto({"nombre": "Web Tres", "puertas": [], "propuestas": [], "no_tocar": om})
assert "📈 No propongo tocar /t/: sube sola (12 clics frente a 5 en los 28 días anteriores)." in t and "/ajena" not in t, t
PY
exit $fail
