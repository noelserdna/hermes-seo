#!/usr/bin/env bash
# Telemetría: cargar las fotos de Search Console en metricas.db, resumen 28 frente a 28, «página 2», comparar un cambio.
# Cuánto no se ve (cobertura de las consultas visibles, días cortados a 100 filas) y páginas que suben solas.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas"; mkdir -p "$HOME"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
H="$ROOT/hseo"
si() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
$H alta web web.com >/dev/null
python3 - "$HERMES_SEO_HOME/clientes/web" <<'PY'
import json, sys
from datetime import date, timedelta
from pathlib import Path
d = Path(sys.argv[1]) / "datos" / "gsc"; d.mkdir(parents=True)
inicio = date(2026, 8, 1)
for i in range(100):
    f = inicio + timedelta(days=i)
    despues = f >= date(2026, 9, 15)
    clics = 20 if despues else 10
    datos = {"totales": {"clics": clics + 5, "impresiones": 1000, "ctr": 0.02, "posicion": 12.0},
             "consulta_pagina": [{"query": "qué es x", "page": "https://web.com/x", "clics": clics, "impresiones": 400, "ctr": 0.03, "posicion": 11.0},
                                 {"query": "x precio", "page": "https://web.com/precio", "clics": 5, "impresiones": 100, "ctr": 0.05, "posicion": 4.0}],
             "pagina": [{"page": "https://web.com/x", "clics": clics, "impresiones": 400, "ctr": 0.03, "posicion": 11.0},
                        {"page": "https://web.com/sin-clics", "clics": 0, "impresiones": 100, "ctr": 0, "posicion": 3.0},
                        {"page": "https://web.com/poco", "clics": 0, "impresiones": 2, "ctr": 0, "posicion": 1.0}],
             "pais": [{"country": "esp", "clics": 15, "impresiones": 600, "ctr": 0.025, "posicion": 10.0},
                      {"country": "mex", "clics": 5, "impresiones": 400, "ctr": 0.0125, "posicion": 20.0}],
             "dispositivo": [{"device": "DESKTOP", "clics": 18, "impresiones": 800, "ctr": 0.02, "posicion": 12.0}]}
    (d / f"{f.isoformat()}.json").write_text(json.dumps(datos))
(Path(sys.argv[1]) / "cambios.jsonl").write_text(json.dumps({"id": "c-art-x", "ts": "2026-09-14T10:00:00Z",
    "encargo": "art-x", "url": "https://web.com/x/", "hipotesis": "más clics"}) + "\n")
PY
si "actualizar carga 100 días" "python3 $ROOT/plugin/hermes-seo/hseo_datos.py actualizar web | grep -q '^100 días'"
si "es idempotente" "python3 $ROOT/plugin/hermes-seo/hseo_datos.py actualizar web | grep -q '^100 días' && [ \$(python3 -c \"import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute('select count(*) from gsc_dia').fetchone()[0])\" $HERMES_SEO_HOME/clientes/web/datos/metricas.db) = 100 ]"
R=$($H datos resumen web)
echo "$R" | jq -e '.actual.clics == 700 and .anterior.clics == 690 and .actual.dias == 28' >/dev/null && ok "resumen: 28 días frente a los 28 anteriores" || bad "resumen ($(echo "$R" | jq -c '.actual,.anterior'))"
echo "$R" | jq -e '[.pagina_dos[].consulta] == ["qué es x"]' >/dev/null && ok "resumen: consultas en posiciones 8-20 (no la de la posición 4)" || bad "página 2"
echo "$R" | jq -e '[.preguntas[].consulta] == ["qué es x"] and .preguntas[0].pagina == "https://web.com/x"' >/dev/null && ok "resumen: consultas que son preguntas (y no «x precio»)" || bad "preguntas ($(echo "$R" | jq -c '.preguntas'))"
si "preguntas por la línea de órdenes" "python3 $ROOT/plugin/hermes-seo/hseo_datos.py preguntas web | jq -e '.[0].consulta == \"qué es x\"'"
si "es_pregunta: conjunción en medio no cuenta" "python3 -c \"import importlib.util,sys;s=importlib.util.spec_from_file_location('d','$ROOT/plugin/hermes-seo/hseo_datos.py');m=importlib.util.module_from_spec(s);sys.modules['d']=m;s.loader.exec_module(m);sys.exit(0 if (m.es_pregunta('como crear un servidor') and m.es_pregunta('mcp vs api') and not m.es_pregunta('servidor como herramienta') and not m.es_pregunta('x precio')) else 1)\""
echo "$R" | jq -e '(.serie | length) == 90' >/dev/null && ok "resumen: serie de 90 días para el panel" || bad "serie"
echo "$R" | jq -e '.paises[0].pais == "esp" and .paises[0].impresiones == 16800 and .paises[1].posicion == 20' >/dev/null && ok "resumen: países (antes no se cargaban)" || bad "países ($(echo "$R" | jq -c '.paises'))"
echo "$R" | jq -e '.dispositivos[0].dispositivo == "DESKTOP"' >/dev/null && ok "resumen: dispositivos" || bad "dispositivos"
echo "$R" | jq -e '[.bajo_ctr[].pagina] == ["https://web.com/sin-clics"]' >/dev/null && ok "bajo_ctr: muchas impresiones y pocos clics para su posición (no las de pocas impresiones)" || bad "bajo_ctr ($(echo "$R" | jq -c '.bajo_ctr'))"
echo "$R" | jq -e '.marca.terminos == ["web"] and (.curva_ctr | startswith("referencia"))' >/dev/null && ok "marca por el dominio; la curva de CTR es la de referencia aunque pase de 500 clics (la propia no se calcula)" || bad "marca/curva"
python3 - "$HERMES_SEO_HOME/clientes/web/datos/metricas.db" <<'PY' && ok "posición ponderada por impresiones (no la media de días)" || bad "posición ponderada"
import sqlite3, sys, importlib.util
con = sqlite3.connect(sys.argv[1])
p = con.execute("SELECT SUM(posicion*impresiones)/SUM(impresiones) FROM gsc_pais").fetchone()[0]
assert abs(p - 14.0) < 0.01, p
PY
R=$($H datos comparar web c-art-x)
echo "$R" | jq -e '.listo and .urls["https://web.com/x/"].antes.clics == 280 and .urls["https://web.com/x/"].despues.clics == 560' >/dev/null && ok "comparar: la URL del cambio antes y después (sin depender de la barra final)" || bad "comparar ($(echo "$R" | jq -c '.urls'))"
echo "$R" | jq -e '.web.antes.clics < .web.despues.clics' >/dev/null && ok "comparar: y la web entera para descontar la tendencia" || bad "comparar web"
python3 - "$HERMES_SEO_HOME/clientes/web" <<'PY'
import json, sys
from pathlib import Path
with open(Path(sys.argv[1]) / "cambios.jsonl", "a") as f:
    f.write(json.dumps({"id": "c-reciente", "ts": "2026-10-30T10:00:00Z", "url": "https://web.com/x"}) + "\n")
PY
$H datos comparar web c-reciente | jq -e '.listo == false and (.motivo | test("28 días"))' >/dev/null && ok "comparar: sin 28 días después, lo dice" || bad "comparar reciente"
$H datos comparar web no-existe >/dev/null 2>&1 && bad "comparar un cambio inventado" || ok "comparar: un cambio que no existe da error"
si "recoger sin capacidades: no falla ni avisa" "[ -z \"\$(HSEO_URL_GOOGLE_ESTADO=$ROOT/tests/dobles/google-incidentes.json $H datos recoger web)\" ]"
si "recoger: deja el calendario de Google y su página en la memoria" "[ -s $HERMES_SEO_HOME/google/actualizaciones.json ]"
# páginas nuevas en el sitemap propio (webs donde publica otra persona): primera foto sin aviso, luego solo lo nuevo
python3 - "$ROOT/plugin/hermes-seo" "$HERMES_SEO_HOME/clientes/web" <<'PY' && ok "páginas nuevas: primera foto callada, aviso una sola vez, un sitemap viejo no repite" || bad "páginas nuevas"
import importlib.util, json, sys
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2])
s = importlib.util.spec_from_file_location("hseo_datos", P / "hseo_datos.py"); D = importlib.util.module_from_spec(s); sys.modules["hseo_datos"] = D; s.loader.exec_module(D)
uno = "<urlset><url><loc>https://web.com/a</loc></url></urlset>"
dos = "<urlset><url><loc>https://web.com/a</loc></url><url><loc>https://web.com/b</loc></url></urlset>"
web = {"https://web.com/sitemap.xml": "<sitemapindex><sitemap><loc>https://web.com/s1.xml</loc></sitemap></sitemapindex>",
       "https://web.com/s1.xml": uno}
D._leer_url = lambda u: web.get(u, "")
assert D.paginas_nuevas("web") == "" and not (W / "datos" / "paginas").exists(), "sin activar no hace nada"
original = (W / "cliente.json").read_text()
cfg = json.loads(original); cfg["indexacion"] = {"avisar_nuevas": True}
(W / "cliente.json").write_text(json.dumps(cfg))
assert D.paginas_nuevas("web") == "", "la primera foto no avisa"
web["https://web.com/s1.xml"] = dos
r = D.paginas_nuevas("web")
assert "1 página nueva" in r and "- https://web.com/b" in r and "- https://web.com/a" not in r, r
assert D.paginas_nuevas("web") == "", "no repite"
web["https://web.com/s1.xml"] = uno
assert D.paginas_nuevas("web") == ""
web["https://web.com/s1.xml"] = dos
assert D.paginas_nuevas("web") == "", "tras un día con el sitemap viejo, no vuelve a avisar de b"
web.clear()
assert D.paginas_nuevas("web") == "" and "https://web.com/b" in (W / "datos" / "paginas" / "sitemap.txt").read_text(), "sitemap caído: ni aviso ni foto vacía"
(W / "cliente.json").write_text(original)
PY
python3 - "$ROOT/plugin/hermes-seo" "$HERMES_SEO_HOME/clientes/web" <<'PY' && ok "prepara: el código deja datos-resumen.json antes de la etapa" || bad "prepara"
import importlib.util, json, sys
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("hseo_etapa", P / "hseo_etapa.py")
m = importlib.util.module_from_spec(spec); sys.modules["hseo_etapa"] = m; spec.loader.exec_module(m)
d = W / "encargos" / "prueba-prepara"; d.mkdir(parents=True, exist_ok=True)
m.preparar("web", d, "resumen")
r = json.loads((d / "datos-resumen.json").read_text())
assert r["hay_datos"] and r["paises"] and "bajo_ctr" in r
PL = sys.modules["hseo_pipelines"]
assert not PL.validar(PL.cargar("metricas-semanales")) and PL.validar({"id": "x", "nombre": "x", "etapas": [{"id": "a", "perfil": "seo-analista", "skill": "metricas", "prepara": ["inventado"]}]})
PY
python3 - "$ROOT/plugin/hermes-seo" "$HERMES_SEO_HOME/clientes/web" <<'PY' && ok "ia: cita y mención por motor con intervalo; «sube» solo si los intervalos no se solapan" || bad "ia"
import importlib.util, json, sys
from pathlib import Path
P, W = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(P))
s = importlib.util.spec_from_file_location("hseo_ia", P / "hseo_ia.py"); IA = importlib.util.module_from_spec(s); sys.modules["hseo_ia"] = IA; s.loader.exec_module(IA)
d = W / "datos" / "ia"; d.mkdir(parents=True, exist_ok=True)
fila = lambda c: {"respuesta": "texto", "citas": ["https://web.com/a"] if c else ["https://otro.com"]}
(d / "chatgpt-2026-10-01.json").write_text(json.dumps({"filas": [fila(False)] * 30}))
(d / "chatgpt-2026-11-01.json").write_text(json.dumps({"filas": [fila(True)] * 20 + [fila(False)] * 10 + [{"error": "x"}]}))
r = IA.guardar("web")
m = r["motores"]["chatgpt"]
assert r["fecha"] == "2026-11-01" and m["respuestas"] == 30 and m["cita"] == 20 and m["intervalo_cita"][0] > 0.4, r
# la ronda trae una fila fallida: se compara lo respondido en las dos, y el veredicto lo dice
assert r["cambios"]["chatgpt"].startswith("sube (ronda incompleta") and m["estado"] == "incompleta" and (d / "resumen-2026-11-01.json").exists(), r["cambios"]
(d / "chatgpt-2026-11-15.json").write_text(json.dumps({"filas": [{"error": "HTTP Error 429"}] * 30}))
r = IA.resumen("web", "2026-11-15")
assert r["motores"]["chatgpt"]["sin_datos"] and "chatgpt" not in r["cambios"], r   # una ronda fallida no es una bajada
# el mismo motor con el modelo de la versión gratuita, en la misma ronda: se cuenta aparte y se compara con el principal
(d / "chatgpt-2026-12-01.json").write_text(json.dumps({"modelo": "gpt-5.5", "filas": [fila(True)] * 20 + [fila(False)] * 10}))
(d / "chatgpt-gpt-5.6-luna-2026-12-01.json").write_text(json.dumps({"modelo": "gpt-5.6-luna", "filas": [fila(True)] * 2 + [fila(False)] * 28}))
r = IA.resumen("web", "2026-12-01")
g = r["motores"]["chatgpt · gpt-5.6-luna"]
assert g["modelo"] == "gpt-5.6-luna" and g["cita"] == 2 and r["motores"]["chatgpt"]["cita"] == 20, r
(d / "chatgpt-2027-01-01.json").write_text(json.dumps({"modelo": "gpt-5.6-luna", "filas": [fila(True)] * 30}))
assert IA.resumen("web", "2027-01-01")["cambios"]["chatgpt"].startswith("no comparable"), "otro modelo principal: no se compara"
assert r["modelos"]["chatgpt · gpt-5.6-luna"]["diferencia"] == "menos citas" and r["modelos"]["chatgpt · gpt-5.6-luna"]["frente_a"] == "gpt-5.5", r
PY
# cuánto no se ve: cobertura de las consultas visibles, días cortados (con la marca nueva o deducidos en los ficheros
# antiguos) y páginas que suben solas
RW=$($H datos resumen web)
echo "$RW" | jq -e '.cobertura_consultas | .porcentaje == 50 and .impresiones_filas == 14000 and .impresiones_totales == 28000 and .dias == 28 and .dias_cortados == 0' >/dev/null \
  && ok "cobertura: las consultas visibles son la mitad de las impresiones (sin días cortados)" || bad "cobertura ($(echo "$RW" | jq -c '.cobertura_consultas'))"
echo "$RW" | jq -e '.suben == []' >/dev/null && ok "suben: nada sube en una web estable" || bad "suben ($(echo "$RW" | jq -c '.suben'))"
$H alta corte corte.com >/dev/null
python3 - "$HERMES_SEO_HOME/clientes/corte" <<'PY'
import json, sys
from datetime import date, timedelta
from pathlib import Path
d = Path(sys.argv[1]) / "datos" / "gsc"; d.mkdir(parents=True)
cien = [{"query": f"consulta {n}", "page": "https://corte.com/a", "clics": 0, "impresiones": 3, "ctr": 0, "posicion": 9.0} for n in range(100)]
pocas = cien[:10]
for i in range(56):
    f = date(2026, 9, 1) + timedelta(days=i)
    ahora = i >= 28
    datos = {"totales": {"clics": 2, "impresiones": 500, "ctr": 0.004, "posicion": 9.0},
             "pagina": [{"page": "https://corte.com/a", "clics": 1 if ahora and i % 2 else 0, "impresiones": 300, "ctr": 0, "posicion": 9.0},        # 0 → 14 clics
                        {"page": "https://corte.com/b/", "clics": 1 if (ahora and i < 44) or (not ahora and i < 10) else 0, "impresiones": 100, "ctr": 0, "posicion": 5.0},  # 10 → 16
                        {"page": "https://corte.com/c", "clics": 4 if not ahora else (5 if i < 36 else 4), "impresiones": 100, "ctr": 0, "posicion": 2.0},  # 112 → 120
                        {"page": "https://corte.com/d", "clics": 1 if i in (0, 30, 31) else 0, "impresiones": 20, "ctr": 0, "posicion": 2.0}]}             # 1 → 2
    if i < 50:                       # fichero antiguo: sin la marca; con 100 filas se deduce que llegó cortado
        datos["consulta_pagina"] = cien if i >= 40 else pocas
    elif i < 53:                     # fichero nuevo, cortado según el servidor
        datos.update(consulta_pagina=cien, cortado=True, totales_origen="sin-dimensiones", pagina_cortada=False)
    else:                            # fichero nuevo con 100 filas justas y sin más: no está cortado
        datos.update(consulta_pagina=cien, cortado=False, totales_origen="sin-dimensiones", pagina_cortada=False)
    (d / f"{f.isoformat()}.json").write_text(json.dumps(datos))
PY
si "los ficheros diarios antiguos (sin la marca de corte) se siguen cargando" "python3 $ROOT/plugin/hermes-seo/hseo_datos.py actualizar corte | grep -q '^56 días'"
RC=$($H datos resumen corte)
echo "$RC" | jq -e '.actual.dias == 28 and .actual.impresiones == 14000' >/dev/null && ok "y sus totales y páginas, como siempre" || bad "día antiguo ($(echo "$RC" | jq -c '.actual'))"
# 28 días: 12 con 10 filas (30 impresiones) y 16 con 100 (300) → 5.160 de 14.000 = 37 %; cortados: 10 deducidos + 3 marcados
echo "$RC" | jq -e '.cobertura_consultas | .porcentaje == 37 and .dias_cortados == 13 and .dias_corte_deducido == 10 and .tope_filas == 100' >/dev/null \
  && ok "cobertura: días cortados por la marca del servidor o, en los antiguos, por haber llegado a 100 filas" || bad "días cortados ($(echo "$RC" | jq -c '.cobertura_consultas'))"
echo "$RC" | jq -e '[.suben[] | [.pagina, .clics, .clics_antes]] == [["https://corte.com/a", 14, 0], ["https://corte.com/b/", 16, 10]]' >/dev/null \
  && ok "suben: ≥ +50 % y ≥ +5 clics (ni +7 % con muchos clics, ni de 1 a 2)" || bad "suben ($(echo "$RC" | jq -c '.suben'))"
echo "$RC" | jq -e '.curva_ctr | startswith("referencia")' >/dev/null && ok "curva_ctr dice la verdad: siempre la de referencia" || bad "curva_ctr"
python3 - "$ROOT/herramientas/guardar-gsc" <<'PY' && ok "guardar-gsc: marca el corte con lo que dice el servidor o, si no lo dice, al llegar al tope" || bad "guardar-gsc cortado"
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("guardar_gsc", sys.argv[1])
s = importlib.util.spec_from_loader("guardar_gsc", l); m = importlib.util.module_from_spec(s); l.exec_module(m)
f = lambda n: {"filas": [{"claves": {"query": "q"}, "actual": {"clics": 0}}] * n}
assert m.cortado(f(100)) and not m.cortado(f(99)) and m.cortado(f(50), 50) is True
assert m.cortado({**f(100), "hayMasFilas": False}) is False and m.cortado({**f(100), "hayMasFilas": True}) is True
assert m.LIMITE == 100
PY
exit $fail
