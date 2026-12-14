#!/usr/bin/env bash
# Tandas: candidatas por código (impresiones, días, estabilidad, posición, pocos clics), control parecido, límites,
# lanzar en un solo encargo (una vez), las páginas de una tanda no se tocan por otro lado, y el veredicto sin modelo.
# Freno de Google al lanzar (en curso, recién terminada, anunciada; --forzar con motivo) y veredicto con poco tráfico:
# método guardado en la tanda, Poisson exacta, CTR o clics según la jugada, control «resto de la web», una ampliación,
# y las tandas antiguas (sin método) con los dos resultados etiquetados.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HSEO_SIN_RED=1
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"
for w in web web2; do
python3 "$P/hseo_clientes.py" alta $w $w.com --estado repo >/dev/null
python3 "$P/hseo_clientes.py" config $w capacidades.publicacion '{"adaptador":"repo-pr","repo":"/tmp/r"}' >/dev/null
python3 - "$HERMES_SEO_HOME/clientes/$w" $w <<'PY'
import json, sys
from datetime import date, timedelta
from pathlib import Path
d = Path(sys.argv[1]) / "datos" / "gsc"; d.mkdir(parents=True)
hoy = date.today()
pags = {"a": (60, 6.0, 0), "b": (40, 7.0, 0), "c": (30, 9.0, 0), "d": (20, 5.5, 1), "e": (20, 6.5, 1), "f": (20, 7.5, 1),
        "home": (200, 3.0, 0), "poca": (2, 6.0, 0)}
for i in range(40):
    f = hoy - timedelta(days=42 - i)
    filas = [{"page": f"https://{sys.argv[2]}.com/" + ("" if k == "home" else k), "clics": c, "impresiones": imp, "ctr": 0, "posicion": pos}
             for k, (imp, pos, c) in pags.items()]
    (d / f"{f.isoformat()}.json").write_text(json.dumps({"totales": {"clics": 5, "impresiones": 400, "ctr": 0.01, "posicion": 7},
                                                         "consulta_pagina": [], "pagina": filas}))
PY
python3 "$P/hseo_datos.py" actualizar $w >/dev/null
done
H="python3 $P/hseo_cli.py"
R=$($H tanda proponer web)
echo "$R" | jq -e '[.tratadas[].url] == ["https://web.com/a","https://web.com/b","https://web.com/c"]' >/dev/null && ok "candidatas: las de más clics perdidos, sin la portada ni las de pocas impresiones" || bad "candidatas ($(echo "$R" | jq -c '[.tratadas[].url]'))"
echo "$R" | jq -e '(.control | length) >= 2 and ([.control[].url] | index("https://web.com/a") | not)' >/dev/null && ok "control: parecidas y distintas de las tratadas" || bad "control"
$H tanda crear web >/dev/null && ok "crear T1" || bad "crear"
TJ=$HERMES_SEO_HOME/clientes/web/tandas/T1.json
jq -e '.estado == "abierta" and .ventana_dias == 28 and (.paginas | length) == 3 and .paginas[0].linea_base.impresiones > 0' $TJ >/dev/null && ok "la tanda guarda línea base, ventana y estado" || bad "T1.json"
jq -e '.metodo == 2' $TJ >/dev/null && ok "la tanda guarda al crearse el método con el que se la juzgará" || bad "método en la tanda"
$H tanda lanzar web T1 | grep -q "encargo" && jq -e '.encargo | startswith("cambio-seo-")' $TJ >/dev/null && ok "lanzar: un solo encargo cambio-seo, apuntado en la tanda" || bad "lanzar"
$H tanda lanzar web T1 | grep -q "ya estaba" && ok "lanzar otra vez no duplica" || bad "lanzar dos veces"
python3 "$P/hseo_encargos.py" lanzar web actualizacion --param url=https://web.com/d --param motivo=x >/dev/null 2>&1 && bad "una página de control se tocó por otro lado" || ok "una página de la tanda (control) no se toca por otro lado"
python3 - "$P" <<'PY' && ok "límites: una página no va en dos tandas; más de 4 no" || bad "límites"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_tandas", P / "hseo_tandas.py"); T = importlib.util.module_from_spec(s); sys.modules["hseo_tandas"] = T; s.loader.exec_module(T)
def rechaza(f):
    try: f(); return False
    except T.Rechazo: return True
assert rechaza(lambda: T.limites("web", ["https://web.com/a"]))
assert rechaza(lambda: T.limites("web", [f"https://web.com/x{i}" for i in range(5)]))
PY
# ---------- freno de Google al lanzar (calendario en un fichero: nunca se sale a la red) ----------
G="python3 $P/hseo_google.py"
incidentes() {   # incidentes <fichero> <curso|anunciada|terminada> <días desde que terminó>
  python3 - "$@" <<'PY'
import json, sys
from datetime import date, timedelta
f, estado, dias = sys.argv[1], sys.argv[2], int(sys.argv[3])
hoy = date.today()
i = {"id": "x1", "service_name": "Ranking", "external_desc": "Prueba core update", "uri": "/incidents/x1",
     "begin": (hoy - timedelta(days=dias + 14)).isoformat() + "T10:00:00+00:00",
     "most_recent_update": {"text": "Released the Prueba core update."}}
if estado == "terminada":
    i["end"] = (hoy - timedelta(days=dias)).isoformat() + "T10:00:00+00:00"
if estado == "anunciada":
    i["most_recent_update"]["text"] = "Preannounced the Prueba core update. This update is scheduled to be released soon."
json.dump([i], open(f, "w"))
PY
  HSEO_URL_GOOGLE_ESTADO="$1" $G actualizar --forzar >/dev/null
}
$H tanda crear web2 >/dev/null
TJ2=$HERMES_SEO_HOME/clientes/web2/tandas/T1.json
incidentes "$T/g.json" curso 0
OUT=$($H tanda lanzar web2 T1 2>&1); rc=$?
[ $rc -ne 0 ] && echo "$OUT" | grep -q "Google está desplegando «Prueba core update»" && echo "$OUT" | grep -q -- '--forzar "<motivo>"' && jq -e '.encargo == null and .forzada == null' $TJ2 >/dev/null \
  && ok "freno: con una actualización en curso no se lanza, y dice por qué y cómo forzarlo" || bad "freno en curso ($rc: $OUT)"
incidentes "$T/g.json" terminada 3
OUT=$($H tanda lanzar web2 T1 2>&1); rc=$?
[ $rc -ne 0 ] && echo "$OUT" | grep -q "hace 3 días" && ok "freno: terminada hace 3 días, tampoco" || bad "freno reciente ($rc: $OUT)"
incidentes "$T/g.json" anunciada 0
OUT=$($H tanda lanzar web2 T1 2>&1); rc=$?
[ $rc -ne 0 ] && echo "$OUT" | grep -q "ha anunciado «Prueba core update»" && jq -e '.encargo == null' $TJ2 >/dev/null && ok "freno: con una anunciada se rechaza" || bad "freno anunciada ($rc: $OUT)"
OUT=$($H tanda lanzar web2 T1 --forzar "  " 2>&1); rc=$?
[ $rc -ne 0 ] && echo "$OUT" | grep -q "con su motivo" && jq -e '.encargo == null' $TJ2 >/dev/null && ok "--forzar sin motivo no vale" || bad "--forzar vacío ($rc: $OUT)"
OUT=$($H tanda lanzar web2 T1 --forzar "lo pide Andrés: tanda pequeña" 2>&1); rc=$?
[ $rc -eq 0 ] && echo "$OUT" | grep -q "forzada" && jq -e '(.encargo | startswith("cambio-seo-")) and .forzada.motivo == "lo pide Andrés: tanda pequeña" and (.forzada.freno | test("anunciado")) and .google_al_lanzar.clase == "anunciada"' $TJ2 >/dev/null \
  && ok "--forzar con motivo: lanza y el motivo queda guardado en la tanda" || bad "--forzar ($rc: $OUT · $(jq -c '{encargo,forzada,google_al_lanzar}' $TJ2))"
$H tanda lista web2 | grep -q "forzada" && ok "la lista dice que se forzó" || bad "lista forzada"
incidentes "$T/g.json" terminada 10
python3 - "$P" <<'PY' && ok "freno: terminada hace 10 días ya no frena" || bad "freno a los 10 días"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_google", P / "hseo_google.py"); G = importlib.util.module_from_spec(s); sys.modules["hseo_google"] = G; s.loader.exec_module(G)
assert len(G.calendario()) == 1 and G.freno() == {"frena": False, "clase": "", "actualizacion": None, "motivo": ""}, G.freno()
PY
rm -f "$HERMES_SEO_HOME/google/actualizaciones.json"
# ---------- veredicto con poco tráfico (bases de juguete con fechas fijas) ----------
for w in ver1 ver2 ver3 ver4 ver5 ver6 ver7 ver8 sube; do python3 "$P/hseo_clientes.py" alta $w $w.com --estado repo >/dev/null; done
python3 - "$P" "$HERMES_SEO_HOME" <<'PY' && ok "veredicto nuevo: Poisson (11 frente a 5 sí, 4 frente a 5 no), por clics en contenido, control «resto de la web», pocos clics con su motivo, una sola ampliación" || bad "veredicto nuevo"
import importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
P, HOME = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_tandas", P / "hseo_tandas.py"); T = importlib.util.module_from_spec(s); sys.modules["hseo_tandas"] = T; s.loader.exec_module(T)
D, G = T.D, T._cargar("hseo_google")
PUB = date(2026, 6, 1)   # día de la publicación; el «después» empieza 3 días más tarde


def reparto(total, dias):
    return [total // dias + (1 if i < total % dias else 0) for i in range(dias)]


def monta(slug, v, paginas, dias_despues=None, **tanda):
    """paginas: {ruta: (impresiones/día antes, clics antes, posición antes, impresiones/día después, clics después,
    posición después)}. La primera es la tratada; las que empiezan por «k», el grupo de control; las demás, el resto."""
    W = HOME / "clientes" / slug
    d = W / "datos" / "gsc"; d.mkdir(parents=True, exist_ok=True)
    dd = dias_despues or v
    for n in range(-v, dd + 3):
        filas = []
        for ruta, (ia, ca, pa, id_, cd, pd) in paginas.items():
            if n < 0:
                imp, c, pos = ia, reparto(ca, v)[n + v], pa
            elif n < 3:   # los tres días tras publicar no cuentan ni como antes ni como después
                imp, c, pos = ia, 0, pa
            else:
                imp, c, pos = id_, reparto(cd, dd)[n - 3], pd
            filas.append({"page": f"https://{slug}.com/{ruta}", "clics": c, "impresiones": imp, "ctr": 0, "posicion": pos})
        tot = {"clics": sum(x["clics"] for x in filas), "impresiones": sum(x["impresiones"] for x in filas), "ctr": 0, "posicion": 8}
        (d / f"{(PUB + timedelta(days=n)).isoformat()}.json").write_text(json.dumps({"totales": tot, "consulta_pagina": [], "pagina": filas}))
    D.actualizar(slug)
    rutas = list(paginas)
    t = {"id": "T1", "estado": "abierta", "creada": "2026-05-20", "jugada": "titulo-meta", "ventana_dias": v, "encargo": "enc-1",
         "paginas": [{"url": f"https://{slug}.com/{rutas[0]}", "linea_base": {}}],
         "control": [f"https://{slug}.com/{r}" for r in rutas if r.startswith("k")], **tanda}
    f = W / "tandas" / "T1.json"
    if not f.exists():   # al añadir días a una tanda en marcha no se pisa su estado
        f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(t))
        (W / "cambios.jsonl").write_text(json.dumps({"id": "c1", "ts": PUB.isoformat() + "T10:00:00Z", "encargo": "enc-1"}) + "\n")
    return W


assert abs(T._cola_poisson(10, 5, True) - 0.0318) < 0.001 and T._cola_poisson(9, 5, True) > 0.05   # con 5 esperados hacen falta 10
assert abs(T._cola_poisson(1, 5, False) - 0.0404) < 0.001

# 1) título/meta, el CTR sube: 11 clics frente a 5 esperados → funcionó
monta("ver1", 28, {"t": (20, 5, 6.0, 20, 11, 6.0), "k1": (100, 28, 6.0, 100, 28, 6.0)}, metodo=2)
r = T.veredicto("ver1", "T1")
assert r["listo"] and r["salida"] == "funciono" and r["metodo"] == 2 and r["metodo_al_crear"] == 2, r
assert r["esperados"] == 5.0 and "11 clics frente a 5.0 esperados" in r["explicacion"] and "Poisson" in r["explicacion"], r
assert list(r["veredictos"]) == ["nueva (método 2)"] and r["control"]["usado"] == "grupo de control" and r["confianza"] == "normal", r
assert "[método 2]" in r["explicacion"] and "método 1" not in r["explicacion"], r["explicacion"]

# 2) 4 frente a 5: no funcionó (llega a los mínimos: no es «no se puede saber»)
monta("ver2", 28, {"t": (20, 5, 6.0, 20, 4, 6.0), "k1": (100, 28, 6.0, 100, 28, 6.0)}, metodo=2)
r = T.veredicto("ver2", "T1")
assert r["salida"] == "no-funciono" and "4 clics frente a 5.0 esperados" in r["explicacion"], r

# 4) contenido (56 días): se mide por clics, no por CTR a igual posición. Las impresiones se doblan y la posición sube:
#    esperados = 6 clics antes × (30/30 del control) = 6, no los 12 que daría la fórmula de título
monta("ver4", 56, {"t": (10, 6, 12.0, 20, 14, 8.0), "k1": (100, 30, 9.0, 100, 30, 9.0)}, metodo=2, jugada="contenido")
r = T.veredicto("ver4", "T1")
assert r["salida"] == "funciono" and r["esperados"] == 6.0 and r["veredictos"]["nueva (método 2)"]["formula"].startswith("clics antes"), r
assert "impresiones 560 → 1120" in r["explicacion"] and "posición 12.0 → 8.0" in r["explicacion"] and r["tratadas"]["posicion"] == [12.0, 8.0], r

# 5) control pobre (3 clics antes): el control pasa a ser el resto de la web no tratada, y el veredicto lo dice.
#    El resto baja a la mitad: los esperados bajan con él
monta("ver5", 56, {"t": (10, 10, 12.0, 10, 11, 12.0), "k1": (100, 3, 9.0, 100, 3, 9.0), "resto": (200, 40, 9.0, 200, 20, 9.0)},
      metodo=2, jugada="enlaces")
r = T.veredicto("ver5", "T1")
assert r["control"]["usado"] == "resto de la web no tratada" and r["control"]["antes"][0] == 43 and r["control"]["despues"][0] == 23, r
assert "el grupo de control solo tiene 3 clics antes" in r["explicacion"] and r["esperados"] == round(10 * 23 / 43, 1), r

# 6) pocos clics: «no se puede saber», con los clics, los esperados y el motivo exacto; ampliar no serviría y no se amplía
monta("ver6", 28, {"t": (20, 2, 6.0, 20, 6, 6.0), "k1": (100, 28, 6.0, 100, 28, 6.0)}, metodo=2)
r = T.veredicto("ver6", "T1")
assert r["listo"] and r["salida"] == "no-se-puede-saber" and not r["ventana_ampliada"], r
assert "6 clics frente a 2.0 esperados" in r["explicacion"] and "menos de 5 clics esperados" in r["explicacion"], r
assert T.leer("ver6", "T1")["estado"] == "cerrada"

# 7) pocas impresiones antes: tampoco, y lo dice con las cifras
monta("ver7", 28, {"t": (5, 6, 6.0, 20, 12, 6.0), "k1": (100, 28, 6.0, 100, 28, 6.0)}, metodo=2)
r = T.veredicto("ver7", "T1")
assert r["salida"] == "no-se-puede-saber" and "140 impresiones antes y 560 después (mínimo 200 por lado)" in r["explicacion"], r

# 8) la ampliación única: a los 28 días hay 3 esperados (con el doble llegaría a 6) → se amplía a 56 y sigue abierta;
#    a los 56 cierra con lo que haya. El «antes» sigue siendo el de los 28 días originales
W = monta("ver8", 28, {"t": (20, 3, 6.0, 20, 7, 6.0), "k1": (100, 28, 6.0, 100, 28, 6.0)}, metodo=2)
r = T.veredicto("ver8", "T1")
assert not r["listo"] and r["ventana_ampliada"] and "se amplía una sola vez" in r["motivo"] and "7 clics frente a 3.0 esperados" in r["motivo"], r
t = T.leer("ver8", "T1")
assert t["estado"] == "abierta" and t["ventana_ampliada"] and t["ventana_dias"] == 28 and not (W / "tandas/T1-veredicto.json").exists(), t
r = T.veredicto("ver8", "T1")
assert not r["listo"] and "faltan datos" in r["motivo"] and "ampliada" in r["motivo"], r
monta("ver8", 28, {"t": (20, 3, 6.0, 20, 4, 6.0), "k1": (100, 28, 6.0, 100, 28, 6.0)}, dias_despues=56)   # el CTR del control baja a la mitad
r = T.veredicto("ver8", "T1")
assert r["listo"] and r["ventana_ampliada"] and r["ventana_dias"] == 56 and r["salida"] == "no-se-puede-saber", r   # sigue sin llegar: cierra, no amplía otra vez
assert r["tratadas"]["antes"] == [3, 560] and r["tratadas"]["despues"] == [4, 1120] and "de 28 a 56 días" in r["explicacion"], r
assert T.leer("ver8", "T1")["estado"] == "cerrada"
PY
python3 - "$P" "$HERMES_SEO_HOME" <<'PY' && ok "tanda antigua (sin método, como T1-T3): los dos veredictos etiquetados, juzga el nuevo y lo dice; cita la actualización de Google y el motivo de forzar" || bad "tanda antigua"
import importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
P, HOME = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_tandas", P / "hseo_tandas.py"); T = importlib.util.module_from_spec(s); sys.modules["hseo_tandas"] = T; s.loader.exec_module(T)
G = T._cargar("hseo_google")
W = HOME / "clientes" / "ver3"
d = W / "datos" / "gsc"; d.mkdir(parents=True)
PUB = date(2026, 6, 1)
for n in range(-28, 31):   # tratada: 5 clics antes y 11 después con las mismas impresiones; control: 1 clic al día
    c = (1 if n < -23 else 0) if n < 0 else (1 if 3 <= n < 14 else 0)
    filas = [{"page": "https://ver3.com/t", "clics": c, "impresiones": 20, "ctr": 0, "posicion": 6.0},
             {"page": "https://ver3.com/k1", "clics": 1, "impresiones": 100, "ctr": 0, "posicion": 6.0}]
    (d / f"{(PUB + timedelta(days=n)).isoformat()}.json").write_text(json.dumps(
        {"totales": {"clics": c + 1, "impresiones": 120, "ctr": 0, "posicion": 6}, "consulta_pagina": [], "pagina": filas}))
T.D.actualizar("ver3")
(W / "tandas").mkdir()
(W / "tandas" / "T1.json").write_text(json.dumps({   # como las de antes del 14-12: sin `metodo`
    "id": "T1", "estado": "abierta", "creada": "2026-05-20", "jugada": "titulo-meta", "ventana_dias": 28, "encargo": "enc-1",
    "paginas": [{"url": "https://ver3.com/t", "linea_base": {}}], "control": ["https://ver3.com/k1"],
    "forzada": {"motivo": "lo pidió Andrés", "freno": "Google ha anunciado «X»"}}))
(W / "cambios.jsonl").write_text(json.dumps({"id": "c1", "ts": "2026-06-01T10:00:00Z", "encargo": "enc-1"}) + "\n")
G.B.escribir(G.fichero(), {"actualizaciones": [{"nombre": "June core update", "inicio": "2026-06-10", "fin": "2026-06-20", "estado": "terminada"}]})
r = T.veredicto("ver3", "T1")
G.fichero().unlink()
nueva, antigua = r["veredictos"]["nueva (método 2)"], r["veredictos"]["antigua (método 1)"]
assert r["metodo"] == 2 and r["metodo_al_crear"] == 1 and len(r["veredictos"]) == 2, r
assert r["salida"] == nueva["salida"] == "funciono" and antigua["salida"] == "no-se-puede-saber" and r["coinciden"] is False, r
assert antigua["metodo"] == 1 and "muy pocos datos (560 y 560 impresiones; 5.0 clics esperados)" == antigua["explicacion"], antigua   # la regla antigua, tal cual
assert "[método 2, declarado el 2026-12-14 con la tanda abierta] 11 clics frente a 5.0 esperados" in r["explicacion"], r["explicacion"]
assert "[método 1, la regla con la que se creó, a título informativo] no-se-puede-saber" in r["explicacion"], r["explicacion"]
assert r["confianza"] == "baja" and "June core update" in r["aviso_google"] and "lo pidió Andrés" in r["explicacion"], r
assert json.loads((W / "tandas/T1-veredicto.json").read_text())["veredictos"]["antigua (método 1)"]["z"] == r["z"]
PY
python3 - "$P" "$HERMES_SEO_HOME" <<'PY' && ok "una página que sube sola (≥ +50 % y ≥ +5 clics) no entra en una tanda; pasar de 1 clic a 2 no es subir" || bad "página que sube"
import importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
P, HOME = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_tandas", P / "hseo_tandas.py"); T = importlib.util.module_from_spec(s); sys.modules["hseo_tandas"] = T; s.loader.exec_module(T)
d = HOME / "clientes" / "sube" / "datos" / "gsc"; d.mkdir(parents=True)
fin = date(2026, 8, 30)
for i in range(56):
    filas = [{"page": "https://sube.com/s", "clics": 1 if 28 <= i < 34 else 0, "impresiones": 60, "ctr": 0, "posicion": 6.0},    # 0 → 6 clics
             {"page": "https://sube.com/n", "clics": 0, "impresiones": 50, "ctr": 0, "posicion": 6.0},
             {"page": "https://sube.com/p", "clics": 1 if i in (0, 28, 29) else 0, "impresiones": 40, "ctr": 0, "posicion": 6.0}]  # 1 → 2 clics
    (d / f"{(fin - timedelta(days=55 - i)).isoformat()}.json").write_text(json.dumps(
        {"totales": {"clics": 1, "impresiones": 150, "ctr": 0, "posicion": 6}, "consulta_pagina": [], "pagina": filas}))
T.D.actualizar("sube")
assert [(p["pagina"], p["clics"], p["clics_antes"]) for p in T.D.suben("sube")] == [("https://sube.com/s", 6, 0)], T.D.suben("sube")
pr = T.proponer("sube")
assert [p["url"] for p in pr["tratadas"]] == ["https://sube.com/n", "https://sube.com/p"], pr["tratadas"]
assert pr["no_tocar_suben"] == [{"url": "https://sube.com/s", "clics": 6, "clics_antes": 0}], pr
PY
python3 - "$P" "$HERMES_SEO_HOME/clientes/web" <<'PY' && ok "veredicto: sin publicar, espera; con pocos datos, «no se puede saber»; cierra la tanda" || bad "veredicto"
import importlib.util, json, sys
from datetime import date, timedelta
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_tandas", P / "hseo_tandas.py"); T = importlib.util.module_from_spec(s); sys.modules["hseo_tandas"] = T; s.loader.exec_module(T)
assert not T.veredicto("web", "T1")["listo"]
t = T.leer("web", "T1")
ts = (date.today() - timedelta(days=36)).isoformat() + "T10:00:00Z"
(W / "cambios.jsonl").write_text(json.dumps({"id": "c-x", "ts": ts, "encargo": t["encargo"]}) + "\n")
r = T.veredicto("web", "T1")
assert r["listo"] and r["salida"] == "no-se-puede-saber", r
assert T.leer("web", "T1")["estado"] == "cerrada" and (W / "tandas/T1-veredicto.json").exists()
PY

# Una tanda cuyo encargo se descarta se cierra sola (sin veredicto) y deja de reservar sus páginas.
python3 - <<PY && ok "tanda de un encargo descartado: se cierra y libera sus páginas" || bad "cerrar por encargo descartado"
import sys, json, os
sys.path.insert(0, "$P")
import hseo_tandas as T
from pathlib import Path
d = Path(os.environ["HERMES_SEO_HOME"]) / "clientes/web/tandas"
(d / "T9.json").write_text(json.dumps({"id": "T9", "estado": "abierta", "encargo": "cambio-seo-zz", "paginas": [{"url": "https://web.com/zz", "grupo": "tratada"}]}))
assert T.cerrar_por_encargo("web", "otro") == []
assert T.cerrar_por_encargo("web", "cambio-seo-zz") == ["T9"]
t = T.leer("web", "T9")
assert t["estado"] == "cerrada" and t["cierre"]["motivo"] and not (d / "T9-veredicto.json").exists(), t
assert all(x["id"] != "T9" for x in T.abiertas("web"))
PY
exit $fail
