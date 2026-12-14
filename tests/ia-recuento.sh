#!/usr/bin/env bash
# Visibilidad en IA, el recuento sin modelo (hseo ia resumen, método 2) y los ids de las preguntas: mención en la
# prosa y cita por host contadas aparte, competidores con límites de palabra, cifras por preguntas, Brave aparte,
# rondas incompletas, «no comparable» por vía, país o idioma, ficheros antiguos y preguntas que no se renumeran.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas" HSEO_SIN_PAUSAS=1
mkdir -p "$HOME"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
no() { if eval "$2" >/dev/null 2>&1; then bad "$1"; else ok "$1"; fi; }
H="$ROOT/hseo"
C="python3 $ROOT/plugin/hermes-seo/hseo_clientes.py"
$C alta web web.com --nombre "Mini Web" >/dev/null 2>&1 || $C alta web web.com >/dev/null
W="$HERMES_SEO_HOME/clientes/web"
$C config web marca '["Mini Web", "miniweb"]' >/dev/null || bad "no se pudo poner marca"
$C config web ia '{"competidores": ["Atla", "otra.com", {"nombre": "Curso Rival", "dominio": "rival.dev", "alias": ["rival academy"]}], "no_confundir": ["Mini Web Hosting"]}' >/dev/null || bad "no se pudo poner ia"

# ---------- contar: mención, cita, competidores, por preguntas ----------
python3 - "$ROOT/plugin/hermes-seo" "$W" <<'PY' && ok "recuento: los casos de mención, cita y competidores" || bad "recuento"
import importlib.util, json, sys
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_ia", P / "hseo_ia.py"); IA = importlib.util.module_from_spec(s); sys.modules["hseo_ia"] = IA; s.loader.exec_module(IA)
d = W / "datos" / "ia"; d.mkdir(parents=True, exist_ok=True)
def f(i, rep, texto, citas=()):
    return {"n": i, "id": i, "pregunta": f"¿Pregunta {i}?", "repeticion": rep, "respuesta": texto, "citas": list(citas)}
filas = [
    # 1: la URL propia en el texto (y en SOURCES) es una cita, no una mención en prosa
    f(1, 1, "Hay un curso en https://web.com/curso que lo explica ([web.com](https://web.com/curso)).\nSOURCES:\nhttps://web.com/curso", ["https://web.com/curso"]),
    f(1, 2, "No conozco ninguno.", ["https://ajena.com/x"]),
    # 2: nombrada en prosa sin enlace (con tilde y mayúsculas distintas); ?ref=web.com en una URL ajena no es cita
    f(2, 1, "Te recomiendo MINI WÉB, que es muy completa.", ["https://ajena.com/a?ref=web.com", "https://otraweb.com/", "https://web.com.evil.net/"]),
    f(2, 2, "Te recomiendo Mini Web.", []),
    # 3: «Atlassian» no es «Atla»; «miniwebs» no es «miniweb»; lo de «no confundir» no cuenta
    f(3, 1, "Atlassian y miniwebs son otra cosa. Mini Web Hosting es un alojamiento.", ["https://atlassian.com/x"]),
    f(3, 2, "Atla es la mejor opción; también Rival Academy.", ["https://sub.otra.com/p", "https://rival.dev/"]),
    # 4: cita y nombre a la vez; y una fila fallida
    f(4, 1, "Miniweb (web.com) es buena opción.", ["https://www.web.com/"]),
    {"n": 4, "id": 4, "pregunta": "¿Pregunta 4?", "repeticion": 2, "error": "HTTP Error 429"},
]
(d / "chatgpt-2026-12-01.json").write_text(json.dumps({"modelo": "m1", "via": "api", "pais": "ES", "idioma": "es", "filas": filas}))
r = IA.guardar("web")
m = r["motores"]["chatgpt"]
assert r["metodo"] == 2 and m["filas"] == 8 and m["respuestas"] == 7 and m["fallidas"] == 1, m
assert m["cita"] == 2, ("cita por host exacto: ni ?ref=, ni otraweb.com, ni web.com.evil.net", m)
assert m["menciona"] == 3, ("mención solo en la prosa", m)
assert (m["cita_y_nombra"], m["solo_cita"], m["solo_nombra"], m["nada"]) == (1, 1, 2, 3), m
assert m["menciona_metodo1"] > m["menciona"], ("la cifra antigua se conserva con otro nombre", m)
p = m["preguntas"]
assert (p["total"], p["con_cita"], p["con_mencion"], p["con_cita_o_mencion"]) == (4, 2, 2, 3), p
assert p["acuerdo"]["con_repeticiones"] == 3 and p["acuerdo"]["coinciden_cita"] == 2 and p["acuerdo"]["coinciden_mencion"] == 3 and p["acuerdo"]["coinciden"] == 2, p
assert m["competidores"] == {"atla": 1, "otra.com": 1, "Curso Rival": 1}, ("Atlassian no cuenta como Atla", m["competidores"])
assert m["competidores_preguntas"]["atla"] == 1 and m["competidores_detalle"]["Curso Rival"] == {"cita": 1, "nombra": 1}, m
assert m["estado"] == "incompleta" and r["incompleta"] == ["chatgpt"], ("una fila fallida = ronda incompleta", m["estado"])
assert [x["cita"] for x in m["por_pregunta"]] == [1, 0, 0, 1] and "_preguntas" not in m
json.dumps(r)
PY

# ---------- Brave aparte: «entre los N primeros», no cita ----------
python3 - "$ROOT/plugin/hermes-seo" "$W" <<'PY' && ok "Brave va aparte: entre los 3, 10 y 20 primeros, y «sin resultados»" || bad "brave"
import importlib.util, json, sys
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_ia", P / "hseo_ia.py"); IA = importlib.util.module_from_spec(s); sys.modules["hseo_ia"] = IA; s.loader.exec_module(IA)
d = W / "datos" / "ia"
b = lambda i, puesto, top=("https://x.com/",): {"n": i, "id": i, "pregunta": f"¿Pregunta {i}?", "puesto": puesto, "top10": list(top)}
(d / "brave-2026-12-01.json").write_text(json.dumps({"pais": "ES", "idioma": "es", "indexadas": ["a", "b"], "preguntas": [
    b(1, 2), b(2, 7), b(3, 15), b(4, None), b(5, None, ()), {"n": 6, "id": 6, "pregunta": "¿Pregunta 6?", "error": "HTTP 500"}]}))
r = IA.resumen("web", "2026-12-01")
v = r["brave"]
assert "brave" not in r["motores"], "Brave no es un motor que cite"
assert (v["preguntas"], v["fallidas"], v["top3"], v["top10"], v["top20"], v["sin_resultados"], v["indexadas"]) == (5, 1, 1, 2, 3, 1, 2), v
assert v["estado"] == "incompleta" and "brave" in r["incompleta"] and "cita" not in v, v
PY

# ---------- comparar rondas: ficheros antiguos, incompletas, vía, país, idioma ----------
python3 - "$ROOT/plugin/hermes-seo" "$W" <<'PY' && ok "comparación por preguntas: antiguos, incompleta, vía, país e idioma" || bad "comparación"
import importlib.util, json, shutil, sys
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_ia", P / "hseo_ia.py"); IA = importlib.util.module_from_spec(s); sys.modules["hseo_ia"] = IA; s.loader.exec_module(IA)
d = W / "datos" / "ia"; shutil.rmtree(d); d.mkdir(parents=True)
def filas(cuales, con_id=True, n=15, salto=0, fallan=()):
    """15 preguntas × 2; `cuales` = preguntas que citan. salto: los ids de la 8 en adelante corridos (se insertó una)."""
    out = []
    for i in range(1, n + 1):
        for rep in (1, 2):
            r = {"n": i, "pregunta": f"¿Pregunta {i}?", "repeticion": rep}
            if con_id:
                r["id"] = i
            if i in fallan:
                r["error"] = "HTTP Error 429"
            else:
                r.update(respuesta="texto", citas=["https://web.com/a"] if i in cuales else ["https://ajena.com"])
            out.append(r)
    return out
esc = lambda nombre, **k: (d / nombre).write_text(json.dumps(k))
# ronda antigua: sin id, sin vía, país ni idioma (como las de noviembre). Sigue leyéndose y se compara por el texto
esc("decision-2026-10-01-chatgpt.json", modelo="m1", filas=filas(set(), con_id=False))
esc("chatgpt-2026-11-01.json", modelo="m1", via="api", pais="ES", idioma="es", filas=filas(set(range(1, 13))))
r = IA.resumen("web", "2026-11-01")
assert r["motores"]["chatgpt"]["estado"] == "completa" and r["incompleta"] == [], r["motores"]["chatgpt"]
assert r["cambios"]["chatgpt"] == "sube" and r["comparacion"]["chatgpt"] == {**r["comparacion"]["chatgpt"], "preguntas_comparadas": 15, "antes": 0, "ahora": 12}, r
antigua = IA.resumen("web", "2026-10-01")["motores"]["chatgpt"]
assert antigua["respuestas"] == 30 and antigua["preguntas"]["total"] == 15 and "via" not in antigua, antigua
# el fichero antiguo tenía la pregunta 8 en otra posición (n distinto): se empareja por el texto, no por el número
viejas = filas({8}, con_id=False)
for x in viejas:
    x["n"] = 16 - x["n"]          # numeración de entonces, al revés: «¿Pregunta 8?» sigue siendo la misma pregunta
esc("decision-2026-10-01-chatgpt.json", modelo="m1", filas=viejas)
esc("chatgpt-2026-11-01.json", modelo="m1", via="api", pais="ES", idioma="es", filas=filas({8}))
c = IA.resumen("web", "2026-11-01")["comparacion"]["chatgpt"]
assert (c["preguntas_comparadas"], c["antes"], c["ahora"]) == (15, 1, 1), ("emparejadas por el texto", c)
# cambio de vía, de país o de idioma: no comparable (y lo dice)
for campo, valor in (("via", "suscripcion"), ("pais", "MX"), ("idioma", "en")):
    cab = {"modelo": "m1", "via": "api", "pais": "ES", "idioma": "es", campo: valor}
    esc("chatgpt-2026-12-01.json", **cab, filas=filas(set(range(1, 16))))
    v = IA.resumen("web", "2026-12-01")["cambios"]["chatgpt"]
    assert v.startswith("no comparable") and valor in v, (campo, v)
# ronda con filas fallidas: incompleta; con pocas, se compara solo lo respondido y se avisa; con muchas, no se compara
esc("chatgpt-2026-12-01.json", modelo="m1", via="api", pais="ES", idioma="es", filas=filas(set(range(1, 16)), fallan={3}))
r = IA.resumen("web", "2026-12-01")
assert r["motores"]["chatgpt"]["estado"] == "incompleta" and r["incompleta"] == ["chatgpt"]
assert r["cambios"]["chatgpt"].startswith("sube (ronda incompleta: comparadas 14 de 15") and r["comparacion"]["chatgpt"]["aviso"], r["cambios"]
esc("chatgpt-2026-12-01.json", modelo="m1", via="api", pais="ES", idioma="es", filas=filas(set(range(1, 16)), fallan={1, 2, 3, 4}))
v = IA.resumen("web", "2026-12-01")["cambios"]["chatgpt"]
assert v.startswith("no comparable") and "incompleta (22 de 30)" in v, v
# se insertó una pregunta en medio del archivo: las filas llevan su id, así que las demás cifras no se mueven
con_nueva = []
for x in filas({8}):
    con_nueva.append({**x, "n": x["n"] + (1 if x["id"] >= 8 else 0)})      # la posición cambia; el id no
con_nueva += [{"n": 8, "id": 16, "pregunta": "¿Pregunta nueva?", "repeticion": rep, "respuesta": "t", "citas": ["https://web.com/"]} for rep in (1, 2)]
esc("chatgpt-2026-12-01.json", modelo="m1", via="api", pais="ES", idioma="es", filas=con_nueva)
r = IA.resumen("web", "2026-12-01")
c = r["comparacion"]["chatgpt"]
assert (c["preguntas_comparadas"], c["de"], c["antes"], c["ahora"]) == (15, 16, 1, 1), ("la nueva no entra en la comparación", c)
assert r["cambios"]["chatgpt"] == "sin cambio que se pueda afirmar" and r["motores"]["chatgpt"]["preguntas"]["con_cita"] == 2
PY

# ---------- preguntas: el número es el id y no se renumera ----------
P="$W/preguntas-decision.md"
printf '1. ¿La primera pregunta larga?\n2. ¿La segunda pregunta larga?\n3. ¿La tercera pregunta larga?\n4. ¿La cuarta pregunta larga?\n5. ¿La quinta pregunta larga?\n' | $H preguntas web >/dev/null
si "alta de preguntas: numeradas del 1 al 5" "grep -q '^5. ¿La quinta pregunta larga?' $P && grep -q '(5)' $P"
out=$(printf '¿Una pregunta añadida después?\n¿La segunda pregunta larga?\n' | $H preguntas web añadir)
echo "$out" | grep -q '6. ¿Una pregunta añadida después?' && [ "$(tail -1 $P)" = "6. ¿Una pregunta añadida después?" ] && [ "$(grep -c 'segunda' $P)" = 1 ] \
  && ok "añadir: al final, con id nuevo, y sin repetir la que ya estaba" || bad "añadir ($out)"
si "añadir pone al día la cuenta de la cabecera" "head -1 $P | grep -q '(6)'"
# se inserta una a mano en medio, sin número, y se quita la 4: los ids de las demás no cambian y el 4 no se reutiliza
python3 - "$P" <<'PY'
import sys
f = sys.argv[1]; l = open(f).read().splitlines()
i = next(k for k, x in enumerate(l) if x.startswith("3."))
l.insert(i, "- ¿Una pregunta metida en medio a mano?")
l = [x for x in l if not x.startswith("4.")] + ["- retirada 4. ¿La cuarta pregunta larga?"]
open(f, "w").write("\n".join(l) + "\n")
PY
python3 - "$ROOT" "$P" <<'PY' && ok "insertar una pregunta en medio no cambia los ids de las demás (y recibe el suyo una vez)" || bad "ids estables"
import importlib.util, sys
from pathlib import Path
R, P = Path(sys.argv[1]), Path(sys.argv[2])
s = importlib.util.spec_from_file_location("hseo_herramientas", R / "herramientas" / "_comun.py"); H = importlib.util.module_from_spec(s); sys.modules["hseo_herramientas"] = H; s.loader.exec_module(H)
antes = P.read_text()
assert [p["id"] for p in H.preguntas_con_id(P)] == [1, 2, 3, 5, 6] and P.read_text() == antes, "leer no escribe"
q = H.preguntas_con_id(P, numerar=True)
assert [(p["id"], p["texto"][:8]) for p in q] == [(1, "¿La prim"), (2, "¿La segu"), (7, "¿Una pre"), (3, "¿La terc"), (5, "¿La quin"), (6, "¿Una pre")], q
assert "7. ¿Una pregunta metida en medio a mano?" in P.read_text() and "- retirada 4." in P.read_text()
dos = P.read_text()
assert H.preguntas_con_id(P, numerar=True) == q and P.read_text() == dos, "la segunda vez no toca nada"
assert H.leer_preguntas(P)[2] == "¿Una pregunta metida en medio a mano?", "la lectura antigua (solo textos) sigue igual"
PY
si "listar enseña cada pregunta con su id" "$H preguntas web listar | grep -q '^7. ¿Una pregunta metida en medio a mano?'"
# reescribir la lista entera tampoco renumera: la que sigue conserva su id, la nueva recibe uno nuevo, la que sale queda retirada
printf '¿La quinta pregunta larga?\n¿La primera pregunta larga?\n¿Otra pregunta del todo nueva?\n¿La tercera pregunta larga?\n¿La segunda pregunta larga?\n' | $H preguntas web >/dev/null
si "reescribir la lista conserva los ids por el texto" "grep -q '^5. ¿La quinta' $P && grep -q '^1. ¿La primera' $P && grep -q '^3. ¿La tercera' $P"
si "la nueva recibe un id sin usar (ni el de la retirada)" "grep -q '^8. ¿Otra pregunta del todo nueva?' $P"
si "las que salen quedan como retiradas, con su número" "grep -q '^- retirada 4\\.' $P && grep -q '^- retirada 6\\.' $P && grep -q '^- retirada 7\\.' $P"
printf '3. ¿Repetida uno, bien larga?\n3. ¿Repetida dos, bien larga?\n' > "$T/rep.md"
out=$("$ROOT/herramientas/brave-busca" --cliente web --preguntas "$T/rep.md" 2>&1); rc=$?
[ $rc = 2 ] && echo "$out" | grep -q "el número 3 está en dos preguntas" && ok "un id repetido para la herramienta (código 2)" || bad "id repetido ($rc: $out)"
exit $fail
