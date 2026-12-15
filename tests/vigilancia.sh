#!/usr/bin/env bash
# Vigilancia sin IA: una incidencia → un intento de arreglo (sin aviso) → si sigue tras la espera, UN aviso con lo
# probado → al desaparecer, resuelta (sin mensaje, cuenta para el parte); las que no tienen arreglo avisan ya.
# Etapas: colgada según su max_runtime (no a las 12 h), y los cortes por un reinicio del gateway o una instalación se
# relanzan sin gastar el reintento de la etapa.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HERMES_BIN="$ROOT/tests/dobles/hermes" HSEO_EJECUTORES="$ROOT/tests/dobles" HOME="$T/casa"
export FALSO_LLAMADAS="$T/llamadas" FALSO_TABLEROS="$T/tableros" HSEO_PS="$T/ps"   # HSEO_PS: nunca los procesos reales
unset HERMES_HOME
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"
python3 "$P/hseo_clientes.py" alta web web.com --nombre "La Web" >/dev/null
python3 - "$P" <<'PY' && ok "parada: intento sin aviso → sigue → un aviso con lo probado → no se repite → resuelta sola no avisa" || bad "ciclo parada"
import importlib.util, sys, time
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, E, V = m("hseo_base"), m("hseo_encargos"), m("hseo_vigilancia")
e = E.lanzar("web", "radar"); e["estado"] = "parado"; E.guardar("web", e)
lanzados = []
t0 = time.time()
assert V.ciclo("web", t0, lanzar=lambda s, f: lanzados.append(f)) == [] and len(lanzados) == 1      # intenta, calla
assert V.ciclo("web", t0 + 60, lanzar=lambda s, f: lanzados.append(f)) == [] and len(lanzados) == 1  # espera
inc = B.leer(V._dir("web") / f"{lanzados[0]}.json"); inc["probado"] = "reintentada"; B.escribir(V._dir("web") / f"{lanzados[0]}.json", inc)
av = V.ciclo("web", t0 + 20 * 60, lanzar=lambda s, f: lanzados.append(f))
assert len(av) == 1 and "parado" in av[0] and "reintenté" in av[0] and "reintentada" in av[0], av
assert V.ciclo("web", t0 + 30 * 60, lanzar=lambda s, f: lanzados.append(f)) == []                   # no se repite
av = V.ciclo("web", t0 + 25 * 3600, lanzar=lambda s, f: lanzados.append(f))                          # sigue un día después: se recuerda
assert len(av) == 1 and "Sigue sin resolver" in av[0] and "n.º 2" in av[0] and len(lanzados) == 1, av
assert V.ciclo("web", t0 + 26 * 3600, lanzar=lambda s, f: lanzados.append(f)) == []                # una vez al día, no cada ciclo
assert len(V.ciclo("web", t0 + 50 * 3600, lanzar=lambda s, f: lanzados.append(f))) == 1
assert [i["clase"] for i in V.vivas("web")] == ["parada"]
e["estado"] = "en-curso"; E.guardar("web", e)
assert V.ciclo("web", t0 + 40 * 60) == []   # (con la hora real: «en curso» de hace 51 h sería otra incidencia)
inc = B.leer(V._dir("web") / f"{lanzados[0]}.json"); assert inc["estado"] == "resuelta" and inc["sola"] is False
PY
python3 - "$P" "$T" <<'PY' && ok "etapa cortada (tarjeta rendida sin resultado): se reintenta sola; un bloqueo a propósito, no" || bad "etapa cortada"
import importlib.util, json, sys, time
from pathlib import Path
P = Path(sys.argv[1]); T = Path(sys.argv[2]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, E, V = m("hseo_base"), m("hseo_encargos"), m("hseo_vigilancia")
e = E.lanzar("web", "radar")
etapa, tid = list(e["tarjetas"].items())[0]
de_este = lambda: [x for x in V.detectar("web") if x["recurso"] == e["id"]]
assert de_este() == [], de_este()                                             # tablero sin novedad
(T / "kanban-lista").write_text(json.dumps([{"id": tid, "status": "blocked"}]))
(T / "kanban-ver").write_text(json.dumps({"task": {"id": tid}, "events": [{"kind": "claimed"}]}))
assert de_este() == [], de_este()                                             # bloqueada a propósito: no se toca
(T / "kanban-ver").write_text(json.dumps({"task": {"id": tid}, "events": [{"kind": "crashed"}, {"kind": "gave_up"}]}))
x = de_este()
assert len(x) == 1 and x[0]["clase"] == "parada" and x[0]["arreglo"] == "reintentar" and x[0]["datos"] == {"encargo": e["id"], "etapa": etapa} and "se cortó" in x[0]["texto"], x
(T / "kanban-lista").write_text("no es json")
assert de_este() == []                                                        # el tablero no responde: no se inventa
(T / "kanban-lista").unlink(); (T / "kanban-ver").unlink()
e["estado"] = "descartado"; E.guardar("web", e)
PY
python3 - "$P" <<'PY' && ok "sin arreglo posible (puerta con error): avisa en el primer ciclo, una vez" || bad "sin arreglo"
import importlib.util, sys, time
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, PU, V = m("hseo_base"), m("hseo_puertas"), m("hseo_vigilancia")
g = PU.abrir("web", tipo="decision", titulo="📊 X", texto="x")["id"]
p = PU.leer(g); p.update(estado="error", error="no se pudo"); B.escribir(PU.indice(g), p)
av = V.ciclo("web"); assert len(av) == 1 and "no se pudo completar" in av[0], av
assert V.ciclo("web") == []
PY
python3 - "$P" <<'PY' && ok "arreglo resuelto antes de la espera: ningún mensaje y cuenta como resuelta sola" || bad "resuelta sola"
import importlib.util, sys, time
from pathlib import Path
P = Path(sys.argv[1]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, E, V = m("hseo_base"), m("hseo_encargos"), m("hseo_vigilancia")
e = E.lanzar("web", "metricas-semanales") if False else E.lanzar("web", "revision-mensual")
e["estado"] = "parado"; E.guardar("web", e)
f = []
assert V.ciclo("web", lanzar=lambda s, x: f.append(x)) == []
e["estado"] = "en-curso"; E.guardar("web", e)
assert V.ciclo("web") == []
inc = B.leer(V._dir("web") / f"{f[0]}.json"); assert inc["estado"] == "resuelta" and inc["sola"] is True
PY
PRE='import importlib.util, json, os, sys, time
from pathlib import Path
P = Path(sys.argv[1]); T = Path(sys.argv[2]); sys.path.insert(0, str(P))
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
B, C, E, V, Q = m("hseo_base"), m("hseo_clientes"), m("hseo_encargos"), m("hseo_vigilancia"), m("hseo_quieto")
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
def encargo(maximo="40m"):
    """Un encargo en curso recién lanzado (los demás se cierran), con el max_runtime que se diga en su primera etapa."""
    for v in E.listar("web", abiertos=True):
        v["estado"] = "descartado"; E.guardar("web", v)
    e = E.lanzar("web", "revision-mensual"); e["etapas"][0]["max_runtime"] = maximo; E.guardar("web", e)
    return e, e["etapas"][0]["id"], e["etapas"][1]["id"]
de = lambda e, ahora: [x for x in V.detectar("web", ahora) if x["recurso"] == e["id"]]
arranques = Path(os.environ["HOME"]) / ".hermes" / "gateway-starts.log"; arranques.parent.mkdir(parents=True, exist_ok=True)
def limpia():
    for f in (arranques, B.home() / "instalaciones.jsonl", B.home() / "instalacion.json", B.home() / "cuota.json", B.home() / "pausa", T / "kanban-lista", T / "kanban-ver"):
        f.unlink(missing_ok=True)
t0 = time.time()
'
python3 - "$P" "$T" <<PY && ok "etapa de 40 min colgada 2 h: se detecta y se reintenta (antes, a las 12 h y sin arreglo); a los 50 min aún no" || bad "colgada según max_runtime"
$PRE
e, etapa, _ = encargo("40m")
assert de(e, t0 + 50 * 60) == [], de(e, t0 + 50 * 60)                         # 40 min × 1,5 = 60: aún dentro del margen
x = de(e, t0 + 2 * 3600)
assert len(x) == 1 and x[0]["clase"] == "sin-avanzar" and x[0]["arreglo"] == "reintentar", x
assert x[0]["datos"] == {"encargo": e["id"], "etapa": etapa} and "su máximo son 40 min" in x[0]["texto"] and "en {} sin terminar".format(etapa) in x[0]["texto"], x
lanzados = []
assert V.ciclo("web", t0 + 2 * 3600, lanzar=lambda s, f: lanzados.append(f)) == [] and len(lanzados) == 1   # arreglo sin aviso
PY
python3 - "$P" "$T" <<PY && ok "etapa larga legítima: dentro de su max_runtime no; y si sigue escribiendo, tampoco aunque lo pase" || bad "larga legítima"
$PRE
e, etapa, _ = encargo("120m")
assert de(e, t0 + 2 * 3600) == [] and de(e, t0 + 2.9 * 3600) == []            # 2 h de máximo: hasta las 3 h no
assert len(de(e, t0 + 3.2 * 3600)) == 1
e, etapa, _ = encargo("40m")
f = E.carpeta("web", e["id"]) / "borrador.md"; f.write_text("sigo escribiendo")
os.utime(f, (t0 + 110 * 60, t0 + 110 * 60))                                    # escribió hace 10 min
assert de(e, t0 + 2 * 3600) == [], de(e, t0 + 2 * 3600)
PY
python3 - "$P" "$T" <<PY && ok "fuera de tiempo pero con el proceso vivo: avisa, no relanza encima; en pausa, esperando la cuota o esperando turno, tampoco" || bad "viva, pausa y cuota"
$PRE
e, etapa, _ = encargo("40m")
c = E.carpeta("web", e["id"]) / ".estado" / "lock"; c.mkdir(parents=True); (c / "pid").write_text(str(os.getpid()))
os.utime(c / "pid", (t0, t0))
x = de(e, t0 + 2 * 3600)
assert len(x) == 1 and x[0]["clase"] == "sin-avanzar" and x[0]["arreglo"] is None and "sigue vivo" in x[0]["texto"], x
(c / "pid").unlink(); c.rmdir()
(B.home() / "pausa").write_text("x"); assert de(e, t0 + 2 * 3600) == []          # todo en pausa: espera, no está colgada
(B.home() / "pausa").unlink()
B.escribir(B.home() / "cuota.json", {"reset_at": t0 + 3 * 3600}); assert de(e, t0 + 2 * 3600) == []   # esperando la cuota
B.escribir(B.home() / "cuota.json", {"reset_at": t0 + 100 * 60}); assert de(e, t0 + 2 * 3600) == []   # la cuota volvió hace 20 min
assert len(de(e, t0 + 3 * 3600)) == 1                                           # …y 80 min después sigue sin moverse
limpia()
(T / "kanban-lista").write_text(json.dumps([{"id": e["tarjetas"][etapa], "status": "ready"}]))
x = de(e, t0 + 2 * 3600)                                                         # espera turno en el tablero: relanzar no arregla nada
assert len(x) == 1 and x[0]["arreglo"] is None and "esperando a que arranque" in x[0]["texto"], x
limpia()
PY
python3 - "$P" "$T" <<PY && ok "fallo que coincide con un reinicio del gateway: corte de infraestructura, se relanza sin gastar el reintento (máx. 2)" || bad "corte por reinicio"
$PRE
e, etapa, _ = encargo("60m")
fallo = lambda t: B.anotar(C.carpeta("web") / "etapas.jsonl", {"ts": iso(t), "encargo": e["id"], "etapa": etapa, "resultado": "failed",
                                                             "motivo": "el ejecutor acabó sin resultado (código -15)", "minutos": 30})
def parar():
    x = E.leer("web", e["id"]); x["estado"] = "parado"; E.guardar("web", x)
# sin reinicio cerca: un fallo cualquiera, gasta el reintento de la etapa
fallo(t0); parar()
x = de(e, t0 + 300); assert len(x) == 1 and x[0]["arreglo"] == "reintentar" and "causa" not in x[0]["datos"], x
# el gateway arrancó 20 s después del fallo, con la etapa empezada media hora antes: corte de infraestructura
arranques.write_text(f"{t0 - 86400}\n{t0 + 20}\n")
x = de(e, t0 + 300)
assert len(x) == 1 and x[0]["clase"] == "parada" and x[0]["arreglo"] == "reintentar-corte", x
assert x[0]["datos"]["causa"] == "reinicio del gateway" and abs(x[0]["datos"]["causa_ts"] - (t0 + 20)) < 1 and "corte de infraestructura: reinicio del gateway" in x[0]["texto"], x
# una etapa que empezó DESPUÉS del reinicio y falla a los pocos minutos no es un corte
arranques.write_text(f"{t0 - 40 * 60}\n")
assert de(e, t0 + 300)[0]["arreglo"] == "reintentar"
arranques.write_text(f"{t0 + 20}\n")
# el ciclo lo relanza solo y sin avisar; queda apuntado con su causa y NO gasta el reintento
lanzados = []
assert V.ciclo("web", t0 + 300, lanzar=lambda s, f: lanzados.append(f)) == [] and len(lanzados) == 1
r = V.arreglar("web", lanzados[0]); assert r.startswith("relanzada sin gastar su reintento (corte n.º 1 de 2: reinicio del gateway)"), r
assert E.leer("web", e["id"])["estado"] == "en-curso"
h = [json.loads(l) for l in (E.carpeta("web", e["id"]) / ".estado" / "historial.jsonl").read_text().splitlines()]
assert [x["accion"] for x in h] == ["reintentar-corte"] and h[0]["desde"] == etapa and h[0]["quien"] == "vigilancia", h
c = [json.loads(l) for l in (C.carpeta("web") / "cortes.jsonl").read_text().splitlines()]
assert len(c) == 1 and c[0]["encargo"] == e["id"] and c[0]["etapa"] == etapa and c[0]["causa"] == "reinicio del gateway" and c[0]["relanzada"] is True, c
assert V.ciclo("web", time.time() + 600) == []                                  # ya va: resuelta sola, sin mensaje
inc = B.leer(V._dir("web") / f"{lanzados[0]}.json"); assert inc["estado"] == "resuelta" and inc["sola"] is True, inc
parar(); m("hseo_cli").reintentar("web", e["id"], etapa)                       # el reintento de la etapa sigue disponible
# segundo corte: se relanza otra vez; al tercero ya cuenta como un fallo cualquiera
t1 = time.time() + 3600; fallo(t1); arranques.write_text(f"{t1 + 5}\n"); parar()
x = de(e, t1 + 60); assert x[0]["arreglo"] == "reintentar-corte", x
B.escribir(V._dir("web") / f"{x[0]['firma']}.json", {**x[0], "estado": "intentando"})
assert V.arreglar("web", x[0]["firma"]).startswith("relanzada sin gastar su reintento (corte n.º 2 de 2")
t2 = t1 + 3600; fallo(t2); arranques.write_text(f"{t2 + 5}\n"); parar()
x = de(e, t2 + 60); assert x[0]["arreglo"] == "reintentar" and "causa" not in x[0]["datos"], x
limpia()
PY
python3 - "$P" "$T" <<PY && ok "corte por una instalación del plugin; y con una instalación a medias no se relanza nada (ni se da nada por resuelto)" || bad "corte por instalación"
$PRE
e, etapa, _ = encargo("60m")
B.anotar(C.carpeta("web") / "etapas.jsonl", {"ts": iso(t0), "encargo": e["id"], "etapa": etapa, "resultado": "failed", "motivo": "el ejecutor acabó sin resultado", "minutos": 12})
e["estado"] = "parado"; E.guardar("web", e)
B.anotar(B.home() / "instalaciones.jsonl", {"version": "0.1.0", "empezada": iso(t0 - 240), "instalada": iso(t0 + 360)})
x = de(e, t0 + 900)
assert len(x) == 1 and x[0]["arreglo"] == "reintentar-corte" and x[0]["datos"]["causa"] == "instalación del plugin", x
(B.home() / "instalaciones.jsonl").unlink()
B.escribir(B.home() / "instalacion.json", {"version": "0.1.0", "empezada": iso(t0 - 240)})      # empezó y aún no ha acabado
assert Q.instalando(t0 + 60) and de(e, t0 + 60) == []                           # mientras dura, no se toca
B.escribir(V._dir("web") / "parada-x.json", {"clase": "parada", "estado": "avisada", "texto": "x", "creada": iso(t0)})
V.ciclo("web", t0 + 60, lanzar=lambda s, f: None)
assert B.leer(V._dir("web") / "parada-x.json")["estado"] == "avisada"           # no verla no es que se arreglara
(V._dir("web") / "parada-x.json").unlink()
x = de(e, t0 + 40 * 60)                                                         # 30 min sin marca de fin: abandonada; el corte fue suyo
assert not Q.instalando(t0 + 40 * 60) and len(x) == 1 and x[0]["arreglo"] == "reintentar-corte", x
limpia()
PY
python3 - "$P" "$T" <<PY && ok "tarjeta bloqueada sin fallo apuntado (12-12): cortada tras 15 min; la anterior terminó pero su tarjeta se bloqueó (03-12): sigue por la siguiente" || bad "tarjetas bloqueadas"
$PRE
e, etapa, segunda = encargo("120m")
(T / "kanban-lista").write_text(json.dumps([{"id": e["tarjetas"][etapa], "status": "blocked"}]))
(T / "kanban-ver").write_text(json.dumps({"events": [{"kind": "claimed"}, {"kind": "blocked"}]}))
assert de(e, t0 + 10 * 60) == []                                                # un rato de gracia
x = de(e, t0 + 20 * 60)                                                         # sin esperar a las 3 h de su max_runtime × 1,5
assert len(x) == 1 and x[0]["clase"] == "parada" and x[0]["arreglo"] == "reintentar" and "se cortó" in x[0]["texto"], x
arranques.write_text(f"{t0 + 30}\n")                                            # …y si coincide con un reinicio, es un corte
x = de(e, t0 + 20 * 60); assert x[0]["arreglo"] == "reintentar-corte", x
c = E.carpeta("web", e["id"]) / ".estado" / "lock"; c.mkdir(parents=True); (c / "pid").write_text(str(os.getpid())); os.utime(c / "pid", (t0, t0))
assert de(e, t0 + 20 * 60) == []                                                # otra etapa viva en el encargo («busy»): no se toca
(c / "pid").write_text("999999"); os.utime(c / "pid", (t0, t0)); os.utime(c, (t0, t0)); os.utime(c.parent, (t0, t0))
(T / "kanban-lista").unlink()
x = de(e, t0 + 20 * 60); assert len(x) == 1 and "se cortó" in x[0]["texto"], x   # cerrojo huérfano: lo mataron sin dejarle limpiar
limpia()
e, etapa, segunda = encargo("60m")
B.anotar(C.carpeta("web") / "etapas.jsonl", {"ts": iso(t0 + 600), "encargo": e["id"], "etapa": etapa, "resultado": "done", "minutos": 9})
(T / "kanban-lista").write_text(json.dumps([{"id": e["tarjetas"][etapa], "status": "blocked"}, {"id": e["tarjetas"][segunda], "status": "todo"}]))
(T / "kanban-ver").write_text(json.dumps({"events": [{"kind": "blocked"}]}))
x = de(e, t0 + 900)
assert len(x) == 1 and x[0]["arreglo"] == "reintentar-corte" and x[0]["datos"]["etapa"] == segunda and "quedó bloqueada aunque la etapa terminó" in x[0]["texto"], x
B.escribir(V._dir("web") / f"{x[0]['firma']}.json", {**x[0], "estado": "intentando"})
assert V.arreglar("web", x[0]["firma"]).startswith("relanzada sin gastar su reintento")
h = [json.loads(l) for l in (E.carpeta("web", e["id"]) / ".estado" / "historial.jsonl").read_text().splitlines()]
assert h[-1]["accion"] == "reintentar-corte" and h[-1]["desde"] == segunda, h
limpia()
for v in E.listar("web", abiertos=True):
    v["estado"] = "descartado"; E.guardar("web", v)
PY
python3 "$P/hseo_crons.py" plan web | jq -e 'any(.[]; .nombre == "vigilancia" and .orden == ["vigilancia", "web", "--ciclo"])' >/dev/null && ok "el plan de crons incluye la vigilancia" || bad "cron vigilancia"
exit $fail
