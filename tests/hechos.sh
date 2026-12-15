#!/usr/bin/env bash
# Hechos canónicos: un fichero por web (hechos.json) con formato único; al cambiar un valor, el anterior queda como
# viejo; buscar_viejos los encuentra en un texto (respetando «salvo»); la página de wiki sale del fichero y las etapas
# que reciben «negocio» reciben también los hechos, en corto.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas" HSEO_SIN_ENCARGADO=1
mkdir -p "$HOME"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"; HSEO="python3 $P/hseo_cli.py"; F="$HERMES_SEO_HOME/clientes"
python3 "$P/hseo_clientes.py" alta hearmytour hearmytour.com --nombre HearMyTour >/dev/null
python3 "$P/hseo_clientes.py" alta desarrollomcp desarrollomcp.com --nombre DesarrolloMCP >/dev/null
W="$F/hearmytour/wiki"; mkdir -p "$W/concepts"; printf '# Wiki\n\n## Concepts\n' > "$W/index.md"; : > "$W/log.md"

# 1. sin fichero: lista vacía, nunca error
[ ! -e "$F/hearmytour/hechos.json" ] && $HSEO hechos hearmytour | grep -q "aún no tiene hechos" \
  && [ "$($HSEO hechos hearmytour --json)" = "[]" ] && [ ! -e "$W/concepts/hechos.md" ] \
  && ok "sin hechos.json: lista vacía, sin error y sin página de wiki" || bad "fichero ausente"

# 2. poner, cambiar el valor (el anterior pasa a viejos con su fecha) y repetir sin cambios
$HSEO hechos hearmytour poner oyentes "Oyentes por guía" "hasta 20 oyentes" --fuente "https://hearmytour.com/pricing" >/dev/null
OUT=$($HSEO hechos hearmytour poner oyentes "Oyentes por guía" "10 oyentes" --fuente "decisión de Andrés por correo" \
        --patron '(\d+) (?:oyentes|listeners)' --viejo "hasta 20" --salvo /blog/historia-de-la-app)
HOY=$(date +%Y-%m-%d)
echo "$OUT" | grep -q "antes «hasta 20 oyentes»" && jq -e --arg hoy "$HOY" 'length == 1 and .[0].valor == "10 oyentes" and .[0].fecha == $hoy
    and (.[0].valores_viejos | map(.valor) == ["hasta 20 oyentes", "hasta 20"]) and .[0].valores_viejos[0].hasta == $hoy
    and .[0].patron == "(\\d+) (?:oyentes|listeners)" and .[0].salvo == ["/blog/historia-de-la-app"]
    and (.[0] | keys - ["id","nombre","valor","patron","valores_viejos","fuente","fecha","salvo"] == [])' "$F/hearmytour/hechos.json" >/dev/null \
  && ok "cambiar el valor mueve el anterior a valores_viejos con su fecha; formato único" || bad "poner y cambiar ($OUT)"
$HSEO hechos hearmytour poner oyentes "Oyentes por guía" "10 oyentes" --fuente "decisión de Andrés por correo" | grep -q "ya estaba así" \
  && [ "$(grep -c '"accion": "hecho"' "$F/hearmytour/config.jsonl")" = 2 ] && ok "repetir lo mismo no cambia nada; los cambios quedan en el historial" || bad "sin cambios"

# 3. lo que no vale se rechaza y no se escribe
antes=$(shasum "$F/hearmytour/hechos.json")
{ $HSEO hechos hearmytour poner precio "Precio" "9 €" 2>&1; echo "rc=$?"; } | grep -q "rc=2" \
  && { $HSEO hechos hearmytour poner Mal "X" "1" --fuente f 2>&1 || true; } | grep -q "minúsculas" \
  && { $HSEO hechos hearmytour poner malo "X" "12 cosas" --fuente f --patron '(\d+' 2>&1 || true; } | grep -q "expresión regular" \
  && { $HSEO hechos hearmytour poner corto "X" "12 cosas" --fuente f --viejo 6 2>&1 || true; } | grep -q "demasiado corto" \
  && { $HSEO hechos hearmytour quitar no-existe 2>&1 || true; } | grep -q "no tiene el hecho" \
  && { $HSEO hechos no-existe 2>&1 || true; } | grep -q "No conozco" \
  && [ "$antes" = "$(shasum "$F/hearmytour/hechos.json")" ] && ok "sin fuente, id o patrón malos, viejo de 1 carácter, web o hecho que no existen: rechazo sin escribir" || bad "rechazos"

# 4. la página de wiki se regenera desde el fichero (y no pisa una escrita a mano)
grep -q "\*\*Oyentes por guía\*\* (\`oyentes\`): 10 oyentes" "$W/concepts/hechos.md" && grep -q "ya no vale: ~~hasta 20~~" "$W/concepts/hechos.md" \
  && grep -q "\[\[hechos\]\]" "$W/index.md" && grep -q "hechos canónicos" "$W/log.md" && ok "la página de wiki «hechos» sale del fichero, con índice y log" || bad "wiki"
$HSEO hechos hearmytour poner licencia "Prueba gratis" "60 días" --fuente "https://hearmytour.com/pricing" >/dev/null
grep -q "60 días" "$W/concepts/hechos.md" && $HSEO hechos hearmytour quitar licencia | grep -q "quitado" && ! grep -q "60 días" "$W/concepts/hechos.md" \
  && ok "poner y quitar regeneran la página" || bad "regenerar"
W2="$F/desarrollomcp/wiki"; mkdir -p "$W2/concepts"; printf '# Wiki\n\n## Concepts\n' > "$W2/index.md"; : > "$W2/log.md"
printf -- '---\ntitle: Hechos\n---\n\n# Hechos\n\n## Hechos\n- escrito a mano _(fuente: x · 2026-12-01)_\n' > "$W2/concepts/hechos.md"
$HSEO hechos desarrollomcp poner lecciones "Lecciones del curso" "33 lecciones (17 básico, 10 avanzado, 6 experto)" --fuente "https://desarrollomcp.com/aprende" \
   --patron '(\d+|seis|treinta y dos) lecciones' --viejo "seis lecciones" --viejo "32 lecciones" >/dev/null
$HSEO hechos desarrollomcp poner precio-avanzado "Precio del nivel Avanzado" "10 €" --fuente "https://desarrollomcp.com/planes" >/dev/null
$HSEO hechos desarrollomcp poner precio-experto "Precio del nivel Experto" "25 €" --fuente "https://desarrollomcp.com/planes" >/dev/null
$HSEO hechos desarrollomcp poner garantia "Garantía de devolución" "14 días" --fuente "https://desarrollomcp.com/planes" --patron 'garantía de (\d+ días)' >/dev/null
grep -q "escrito a mano" "$W2/concepts/hechos.md" && [ "$(jq length "$F/desarrollomcp/hechos.json")" = 4 ] \
  && { $HSEO wiki apuntar desarrollomcp hechos "33 lecciones" --fuente https://x 2>&1 || true; } | grep -q "la escribe hermes-seo sola" \
  && ok "una página «hechos» escrita a mano no se pisa; y «hechos» ya no se escribe con apuntar" || bad "página a mano"

# 5. buscar_viejos: valor viejo con su línea, patrón con otro valor, valor vigente, «salvo» y fichero estropeado
python3 - "$P" <<'PY' && ok "buscar_viejos: «hasta 20 oyentes» → grave con su línea; el patrón con otro valor → aviso; en una ruta de «salvo», nada" || bad "buscar_viejos"
import importlib.util, os, sys
from pathlib import Path
P = Path(sys.argv[1])
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
H = m("hseo_hechos")
hmt, dmcp = H.leer("hearmytour"), H.leer("desarrollomcp")
texto = "# Radioguía en el móvil\n\nCada guía habla para un grupo.\nAdmite hasta 20 oyentes por\nlicencia, y hasta 200 metros.\n\nCon 10 oyentes va sobrado. Otros dan 25 listeners.\n"
r = H.buscar_viejos(texto, hmt)
assert [(x["gravedad"], x["codigo"], x["linea"]) for x in r] == [("grave", "hecho-viejo", 4), ("aviso", "hecho-distinto", 7)], r
assert set(r[0]) >= {"gravedad", "codigo", "linea", "detalle"} and "10 oyentes" in r[0]["detalle"] and r[0]["encontrado"] == "hasta 20 oyentes", r
assert r[1]["encontrado"] == "25 listeners"
# el valor viejo partido en dos líneas se encuentra; «hasta 200» no es «hasta 20»
assert [x["linea"] for x in H.buscar_viejos("Caben hasta\n20 personas.\nY hasta 200 metros.\n", hmt)] == [1]
# la misma frase en una ruta donde el valor viejo es legítimo: nada (ruta, URL o varias); otra ruta parecida, sí
for ruta in ("/blog/historia-de-la-app", "https://hearmytour.com/blog/historia-de-la-app/", ["borrador.md", "/es/blog/historia-de-la-app"]):
    assert H.buscar_viejos(texto, hmt, ruta) == [], ruta
assert len(H.buscar_viejos(texto, hmt, "/blog/historia-de-la-app-2")) == 2
# DesarrolloMCP: «seis lecciones» y «32 lecciones» son viejos (graves); «17 lecciones» solo casa el patrón (aviso); 33, bien
r = H.buscar_viejos("El curso tiene seis lecciones.\nSon 33 lecciones.\nEl básico, 17 lecciones.\nAntes eran 32 lecciones.\nGarantía de 14 días. Garantía de 30 días.\n", dmcp)
assert [(x["gravedad"], x["linea"], x["hecho"]) for x in r] == [("grave", 1, "lecciones"), ("aviso", 3, "lecciones"), ("grave", 4, "lecciones"), ("aviso", 5, "garantia")], r
assert H.buscar_viejos("Cuesta 10 € o 25 €, con 33 lecciones.", dmcp) == [] and H.buscar_viejos("lo que sea", []) == []
assert H.compacto(dmcp)[1] == {"id": "precio-avanzado", "nombre": "Precio del nivel Avanzado", "valor": "10 €", "fuente": "https://desarrollomcp.com/planes"}
# viejos como textos sueltos (formato que pueden escribir A y B a mano) también valen
suelto = [{"id": "x", "nombre": "X", "valor": "10", "valores_viejos": ["hasta 20"], "fuente": "f"}]
assert H.validar(suelto) == [] and H.buscar_viejos("hasta 20", [H.normalizar(suelto[0])])[0]["linea"] == 1
# un fichero estropeado no rompe a quien lee (vacío), pero no se deja cambiar
f = H.ruta("hearmytour"); bueno = f.read_text(); f.write_text("{esto no es json")
assert H.leer("hearmytour") == [] and H.errores("hearmytour")
try: H.poner("hearmytour", "otro", "Otro", "1 cosa", "f"); raise SystemExit("escribió sobre un fichero estropeado")
except H.Rechazo: pass
f.write_text('[{"id": "bueno", "nombre": "B", "valor": "1 x", "fuente": "f"}, {"id": "MALO"}, "basura"]')
assert [h["id"] for h in H.leer("hearmytour")] == ["bueno"] and len(H.errores("hearmytour")) >= 2
f.write_text(bueno)
PY

# 6. las etapas que reciben «negocio» reciben los hechos en corto (id, nombre, valor, fuente), enteros y aparte del tope
python3 - "$P" <<'PY' && ok "preparar, comprobar, redactar y verificar reciben los hechos en corto; metricas (sin negocio), no; no se cortan por la cola" || bad "hechos en las etapas"
import importlib.util, sys
from pathlib import Path
P = Path(sys.argv[1])
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
C, WK, H = m("hseo_clientes"), m("hseo_wiki"), m("hseo_hechos")
C.config("hearmytour", "negocio.publico", "Guías turísticos " + "x" * 9000)   # negocio.md llena el tope él solo
for etapa in ("preparar", "comprobar", "redactar", "verificar", "revisar-lectura"):
    t = WK.para_etapa("hearmytour", etapa)
    assert "### Hechos canónicos" in t and "- Oyentes por guía (`oyentes`): **10 oyentes** — fuente: decisión de Andrés por correo" in t, (etapa, t[-300:])
    assert "hasta 20" not in t and len(t) <= WK.MAX_LEER + WK.MAX_HECHOS + 2
assert "Hechos canónicos" not in WK.para_etapa("hearmytour", "metricas")
assert "10 oyentes" in WK.para_etapa("hearmytour", "metricas", ["cambios-y-veredictos", "hechos"])   # o si la etapa los pide
ET = m("hseo_etapa")
assert "10 oyentes" in ET.contexto("hearmytour", "comprobar")
# muchos hechos: entran enteros hasta el tope y se dice cuántos faltan
for i in range(40):
    H.poner("hearmytour", f"dato-{i:02}", f"Dato número {i} de la web", f"{i + 100} unidades de prueba", "https://hearmytour.com/datos")
t = WK.hechos_para_etapa("hearmytour")
assert len(t) <= WK.MAX_HECHOS + 200 and "más en" in t and all(l.startswith("- ") and ("fuente:" in l or "más en" in l) for l in t.splitlines()[1:]), t[-300:]
assert "hechos" in WK.sembrar("hearmytour")
PY
exit $fail
