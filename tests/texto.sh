#!/usr/bin/env bash
# Comprobaciones de un borrador sin modelo (hseo_texto): palabras (sin código ni front matter), tope, draft, enlaces,
# fuente única, hechos viejos, frases de máquina, cifras sin fuente y demostración alojada. Solo hallazgos con su línea.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HERMES_SEO_HOME="$T/home" HOME="$T/casa" HERMES_BIN="$ROOT/tests/dobles/hermes" FALSO_LLAMADAS="$T/llamadas" HSEO_SIN_ENCARGADO=1
mkdir -p "$HOME"
fail=0; ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
P="$ROOT/plugin/hermes-seo"; HSEO="python3 $P/hseo_cli.py"
py() { python3 - "$P" "$T" <<PY
import importlib.util, json, sys
from pathlib import Path
P, T = Path(sys.argv[1]), Path(sys.argv[2])
def m(n):
    s = importlib.util.spec_from_file_location(n, P / f"{n}.py"); x = importlib.util.module_from_spec(s); sys.modules[n] = x; s.loader.exec_module(x); return x
TX = m("hseo_texto")
def cod(h, gravedad=None): return [(x["codigo"], x["linea"]) for x in h if gravedad in (None, x["gravedad"])]
$1
PY
}

py '
texto = """---
title: "Qué es MCP: guía con ejemplos"
description: Una frase de doce palabras que no cuenta para nada aquí
draft: false
---
import Aviso from "../components/Aviso.astro";

# Qué es MCP

MCP conecta **modelos** con herramientas. Cuesta 10 € al mes.

\x60\x60\x60python
# estas palabras no cuentan aunque sean muchas muchas muchas
servidor = Servidor(puerto=8080)
\x60\x60\x60

<Aviso tipo="nota" titulo="esto tampoco cuenta">Lee la [guía oficial](https://modelcontextprotocol.io/docs) antes.</Aviso>

![Diagrama del protocolo con muchas palabras](./diagrama.webp)

1. Primer paso con \x60npm install\x60
- Segundo paso — rápido

| Columna | Otra |
|---|---|
| uno | dos |

{/* comentario que no cuenta */}
<!-- ni este
ni esta línea -->
~~~
otro bloque sin contar
~~~
[ref]: https://ejemplo.com/no-cuenta
"""
pl = TX.palabras_por_linea(texto)
assert len(pl) == len(texto.split("\n"))
# título 3 + frase 9 («€» solo no es palabra) + Aviso 5 + lista 5 + 3 + tabla 2 + 2
assert TX.contar(texto) == 29, (TX.contar(texto), [(i, n) for i, n in enumerate(pl, 1) if n])
assert pl[7] == 3 and pl[9] == 9 and sum(pl[10:15]) == 0 and pl[16] == 5 and pl[18] == 0 and pl[20] == 5 and pl[21] == 3
assert TX.contar("") == 0 and TX.contar("---\ntitle: x\n---\n") == 0 and TX.contar("uno dos\n\x60\x60\x60\nsin cerrar tres cuatro\n") == 2
assert TX.contar("un texto --- sin front matter\n---\nsigue aquí") == 7
assert TX.front_matter(texto) == {"title": "Qué es MCP: guía con ejemplos", "description": "Una frase de doce palabras que no cuenta para nada aquí", "draft": False}
' && ok "palabras: no cuentan front matter, bloques de código, import, comentarios, etiquetas, imágenes ni URL; sí títulos, listas, tablas y código en línea" || bad "contar"

py '
assert TX.tope(1500, None) == [] and TX.tope(1500, {}) == [] and TX.tope(1800, {"palabras": 1800, "margen": 2000}) == []
r = TX.tope(1900, {"palabras": 1800, "margen": 2000}, 44)
assert cod(r, "aviso") == [("tope-en-margen", 44)] and "1900" in r[0]["detalle"]
r = TX.tope(2001, {"palabras": 1800, "margen": 2000})
assert cod(r, "grave") == [("tope-superado", 0)] and "sobran 1" in r[0]["detalle"], r
assert cod(TX.tope(1801, {"palabras": 1800}), "grave") == [("tope-superado", 0)]           # sin margen, el tope es el máximo
assert cod(TX.tope(1900, {"palabras_max": 1800, "margen": 200}), "aviso") == [("tope-en-margen", 0)]   # margen como palabras de más
assert TX.limite({"palabras": 1800, "margen": 2000}) == (1800, 2000) and TX.limite({"palabras": "mal"}) == (0, 0)
borrador = "---\ntitle: T\n---\n" + "\n".join("palabra " * 10 for _ in range(30)) + "\n"
cfg = {"capacidades": {"publicacion": {"limites": {"palabras": 100, "margen": 200}}}}
r = TX.revisar_texto(borrador, cfg)
assert r["palabras"] == 300 and cod(r["hallazgos"], "grave") == [("tope-superado", 14)], r    # la línea donde se pasa del tope
assert TX.revisar_texto(borrador, {})["hallazgos"] == []                                     # sin regla no hay tope
assert cod(TX.revisar_texto(borrador, cfg, ficha={"palabras_max": 250, "margen": 400})["hallazgos"]) == [("tope-en-margen", 29)]  # la ficha manda
' && ok "tope: superado → grave; dentro del margen → aviso; sin regla, nada; la ficha de la pieza manda sobre la web" || bad "tope"

py '
d = "---\ntitle: T\ndraft: true   # quitar al publicar\n---\nTexto.\n"
assert cod(TX.borrador_draft(d), "grave") == [("draft-true", 3)]
assert cod(TX.borrador_draft(d, nueva=False), "aviso") == [("draft-true", 3)]
assert TX.borrador_draft("---\ntitle: T\ndraft: false\n---\nx") == [] and TX.borrador_draft("draft: true\n\nsin front matter") == []
assert TX.borrador_draft("---\ntitle: T\n---\n\x60\x60\x60yaml\ndraft: true\n\x60\x60\x60\n") == []
assert cod(TX.revisar_texto(d, {})["hallazgos"], "grave") == [("draft-true", 3)]
assert cod(TX.revisar_texto(d, {}, ficha={"tipo": "actualizacion"})["hallazgos"], "grave") == []
' && ok "draft: true en una pieza nueva → grave con su línea; en una actualización, aviso; en un bloque de código, nada" || bad "draft"

py '
t = """Texto con [bueno](https://ejemplo.com/a), [interno](/blog/x), [ancla](#seccion) y [correo](mailto:a@b.es).
Uno [relativo](../otra/pagina.md) y otro [sin esquema](www.ejemplo.com/x).
Roto: [vacío]() y [relleno](URL) y [espacios](https://ejemplo.com/a b).
Mal escrito: [uno](https:/ejemplo.com) y [dos](http//ejemplo.com).
Sin cerrar: [tres](https://ejemplo.com/abierto
Con espacio: [cuatro] (https://ejemplo.com/x)
Por referencia: [cinco][def] y [seis][no-def]; una matriz[i][j] no es un enlace.
![imagen relativa](./portada.webp) y [con título](https://ejemplo.com/t "Título con espacios")

\x60\x60\x60md
[en código](relativo.md) y [otro]()
\x60\x60\x60
Y en línea \x60[x](y.md)\x60 tampoco.

[def]: https://ejemplo.com/def
"""
r = TX.enlaces(t)
assert all(x["gravedad"] == "aviso" for x in r)
assert cod(r) == [("enlace-relativo", 2), ("enlace-relativo", 2), ("enlace-roto", 3), ("enlace-roto", 3), ("enlace-roto", 3),
                  ("enlace-roto", 4), ("enlace-roto", 4), ("enlace-roto", 5), ("enlace-roto", 6), ("enlace-roto", 7)], cod(r)
assert "https://" in r[1]["detalle"] and "no-def" in r[-1]["detalle"]
uno = "Según [la norma](https://spec.dev/a) pasa esto.\n\nY [otra vez](https://spec.dev/a/) y [otra](https://spec.dev/a#parte).\nMás en [nuestra guía](https://web.com/guia).\n"
assert cod(TX.fuente_unica(uno, "web.com")) == [("fuente-unica", 3)]
assert TX.fuente_unica(uno + "Y [otra fuente](https://otra.org/b).\n", "web.com") == [] and TX.fuente_unica("Solo [una](https://spec.dev/a).") == []
' && ok "enlaces relativos o rotos → aviso con su línea (imágenes y código, no); todos los enlaces externos a la misma dirección → fuente única" || bad "enlaces"

py '
t = """---
title: T
description: El 90 % de las empresas, en la descripción, no se mira
---
El 73 % de los equipos ya usa MCP en producción y nadie sabe de dónde sale el dato.

""" + ("Relleno sin cifras para alejar el enlace de la frase de arriba. " * 5) + """

Según [el informe de 2026](https://ejemplo.com/informe), el 41 % lo probó y gastó 2,5 millones de dólares.

""" + ("Más relleno sin cifras para separar los párrafos del todo, que hace falta. " * 4) + """

\x60\x60\x60bash
curl --retry 3 --max-time 90 https://api.ejemplo.com/v1   # 100 % dentro del código, 5000 usuarios
\x60\x60\x60

""" + ("Otro relleno largo sin cifras ni enlaces para que el bloque de arriba quede lejos de todo. " * 4) + """

Espera 30 segundos, usa el puerto 8080 y la versión 2.5.0 con \x60timeout: 50%\x60; son 3 pasos.

""" + ("Y otro relleno más, largo, sin cifras ni enlaces, para aislar la línea que sigue. " * 4) + """

Cuesta 10 € al mes y antes costaba 40 €, con 22.500 descargas y un rendimiento 10x mayor.
"""
hechos = [{"id": "precio", "nombre": "Precio", "valor": "10 €", "fuente": "https://web.com/planes", "valores_viejos": []}]
r = TX.cifras_sin_fuente(t, hechos)
assert all(x["gravedad"] == "aviso" and x["codigo"] == "cifra-sin-fuente" for x in r), r
lineas = t.split("\n")
assert [lineas[x["linea"] - 1][:8] for x in r] == ["El 73 % ", "Cuesta 1"], r          # ni front matter, ni la que tiene enlace, ni código, ni medidas
assert "73 %" in r[0]["detalle"] and "40 €" in r[1]["detalle"] and "22.500 descargas" in r[1]["detalle"] and "10x" in r[1]["detalle"]
assert "10 €" not in r[1]["detalle"].split("En:")[0]                                   # el hecho canónico tiene su fuente en hechos.json
assert TX.cifras_sin_fuente("\x60\x60\x60\nel 99 % y 1.000 usuarios\n\x60\x60\x60\n") == []
assert TX.cifras_sin_fuente("El 12 % cae[^1].\n\n[^1]: Informe X.") == [] and TX.cifras_sin_fuente("Sube un 12 % (fuente: INE).") == []
' && ok "cifra con unidad sin enlace ni cita a 200 caracteres → aviso; con enlace cerca, en código o si es un hecho canónico → nada" || bad "cifras"

py '
t = """---
title: En conclusión, un título que no se mira
---
En el vertiginoso mundo de la IA, MCP juega un papel crucial.

Además, por otro lado, el servidor responde — y lo hace rápido.

Es importante destacar que no es solo un protocolo, sino un cambio.

\x60\x60\x60
En conclusión: los expertos coinciden (dentro del código no cuenta)
\x60\x60\x60

Aquí nuestra frase prohibida   de  marca y un regalo-sorpresa.
"""
r = TX.frases_maquina(t)
assert all(x["gravedad"] == "aviso" and x["codigo"] == "frase-maquina" for x in r)
assert [x["linea"] for x in r] == [4, 4, 8, 8], r
r2 = TX.frases_maquina(t, ["frase prohibida de marca", "re:regalo-\\w+", "re:(sin cerrar"])
assert [x["linea"] for x in r2] == [4, 4, 8, 8, 14, 14], r2
limpio = "MCP es un protocolo abierto. Además, define tres primitivas: herramientas, recursos y prompts.\n"
assert TX.frases_maquina(limpio) == []
cfg = {"capacidades": {"publicacion": {"frases_maquina": ["frase prohibida de marca"]}}}
assert cod(TX.revisar_texto(t, cfg)["hallazgos"], "grave") == [] and ("frase-maquina", 14) in cod(TX.revisar_texto(t, cfg)["hallazgos"])
' && ok "frases de máquina → aviso, nunca grave; fuera el código, el front matter y los conectores normales; ampliable desde cliente.json" || bad "frases"

py '
si = {"capacidades": {"publicacion": {"demostracion": True}}}
demo = {"repo": "noelserdna/desarrollomcp-ejemplos", "ruta": "articulos/tutorial-mcp-events", "commit": "1fea67e"}
texto = "---\ntitle: T\n---\nCuerpo.\n"
assert cod(TX.revisar_texto(texto, si)["hallazgos"], "grave") == [("demo-falta", 0)]
assert TX.revisar_texto(texto, {})["hallazgos"] == [] and TX.revisar_texto(texto, {"capacidades": {"publicacion": {"demostracion": False}}})["hallazgos"] == []
assert TX.revisar_texto(texto, si, ficha={"demo": demo})["hallazgos"] == []
anidado = "---\ntitle: T\ndemo:\n  repo: https://github.com/noelserdna/desarrollomcp-ejemplos\n  ruta: articulos/x\n  commit: 1fea67e0c2\n---\nCuerpo.\n"
assert TX.front_matter(anidado)["demo"] == {"repo": "https://github.com/noelserdna/desarrollomcp-ejemplos", "ruta": "articulos/x", "commit": "1fea67e0c2"}
assert TX.revisar_texto(anidado, si)["hallazgos"] == []
enlinea = "---\ndemo: {repo: a/b, ruta: ../fuera, commit: main}\n---\nCuerpo.\n"
r = TX.revisar_texto(enlinea, si)["hallazgos"]
assert cod(r, "grave") == [("demo-forma", 2)] and "ruta" in r[0]["detalle"] and "commit" in r[0]["detalle"] and "repo (" not in r[0]["detalle"], r
assert TX.revisar_texto(enlinea, {})["hallazgos"] == []                                # sin la regla no se mira ni la forma
assert cod(TX.demostracion({}, {"demo": "pendiente"}, True), "grave") == [("demo-forma", 0)] and TX.demostracion({}, None, False) == []
' && ok "demostración: con la regla, falta o mal formada → grave (ficha o front matter); sin la regla, nada" || bad "demo"

# todo junto, con los hechos de la web, «salvo» y la línea de órdenes
python3 "$P/hseo_clientes.py" alta hearmytour hearmytour.com --nombre HearMyTour >/dev/null
$HSEO hechos hearmytour poner oyentes "Oyentes por guía" "10 oyentes" --fuente "https://hearmytour.com/pricing" \
   --patron '(\d+) (?:oyentes|listeners)' --viejo "hasta 20 oyentes" --salvo /blog/historia-de-la-app >/dev/null
mkdir -p "$T/enc"
cat > "$T/enc/borrador.md" <<'MD'
---
title: Radioguía en el móvil sin internet
description: Con hasta 20 oyentes por guía
---
# Radioguía en el móvil

Cada guía habla para su grupo y admite hasta 20 oyentes a la vez.

```text
hasta 20 oyentes (esto es un ejemplo de pantalla y no se mira)
```

En conclusión, funciona con 10 oyentes sin cobertura. Más en [la web](precios.md).
MD
py '
H = m("hseo_hechos")
hechos = H.leer("hearmytour")
r = TX.revisar(T / "enc/borrador.md", {"dominio": "hearmytour.com"}, hechos)
assert set(r) == {"palabras", "hallazgos"} and r["palabras"] == 30, r["palabras"]
assert all(set(x) == {"gravedad", "codigo", "linea", "detalle"} for x in r["hallazgos"])
assert cod(r["hallazgos"], "grave") == [("hecho-viejo", 3), ("hecho-viejo", 7)], r                 # la descripción también; el código, no
assert cod(r["hallazgos"], "aviso") == [("enlace-relativo", 13), ("frase-maquina", 13)], r
assert [x["linea"] for x in r["hallazgos"]] == sorted(x["linea"] for x in r["hallazgos"])
# la misma pieza, si es la histórica donde el valor viejo es legítimo: ningún hecho viejo
assert cod(TX.revisar(T / "enc/borrador.md", {}, hechos, ficha={"url": "https://hearmytour.com/blog/historia-de-la-app"})["hallazgos"], "grave") == []
assert cod(TX.revisar_texto((T / "enc/borrador.md").read_text(), {}, hechos, ruta="/blog/historia-de-la-app")["hallazgos"], "grave") == []
assert TX.hechos_viejos("hasta 20 oyentes", [])  == [] and TX.revisar_texto("", None, None)["hallazgos"] == []
r = TX.revisar(T / "no-existe.md", {}, [])
assert r["palabras"] == 0 and cod(r["hallazgos"], "grave") == [("sin-borrador", 0)]
' && ok "revisar(): {palabras, hallazgos} por línea; «hasta 20 oyentes» → grave en su línea (no en el código); en la ruta de «salvo», nada" || bad "revisar"

OUT=$($HSEO texto "$T/enc/borrador.md" --web hearmytour); rc=$?
[ $rc = 1 ] && echo "$OUT" | head -1 | grep -q "borrador.md: 30 palabras · 2 grave(s) · 2 aviso(s)" && echo "$OUT" | grep -q "⛔ *L7 \[hecho-viejo\]" \
  && ok "hseo texto <fichero> --web: informe con líneas; sale con 1 si hay graves" || bad "cli con web ($rc: $OUT)"
OUT=$($HSEO texto "$T/enc/borrador.md"); rc=$?
[ $rc = 0 ] && echo "$OUT" | grep -q "0 grave(s) · 2 aviso(s)" && ok "hseo texto sin --web: sin hechos ni reglas de la web, solo lo general" || bad "cli sin web ($rc: $OUT)"
echo '{"url": "/blog/historia-de-la-app", "palabras_max": 20}' > "$T/enc/ficha.json"
OUT=$($HSEO texto "$T/enc/borrador.md" --web hearmytour --json); rc=$?
[ $rc = 1 ] && echo "$OUT" | jq -e '.palabras == 30 and ([.hallazgos[] | select(.gravedad == "grave") | .codigo] == ["tope-superado"])' >/dev/null \
  && ok "la ficha que está junto al borrador se usa sola (tope y ruta de la pieza); --json" || bad "cli con ficha ($rc: $OUT)"
$HSEO texto "$T/no-existe.md" >/dev/null 2>&1; [ $? = 2 ] && [ "$(python3 "$P/hseo_texto.py" contar "$T/enc/borrador.md")" = 30 ] \
  && ok "fichero que no existe: código 2; hseo_texto.py contar" || bad "cli errores"
exit $fail
