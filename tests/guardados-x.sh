#!/usr/bin/env bash
# Lector de guardados de X (herramientas/x-guardados.js): las funciones puras y la lectura de un artículo, con la forma
# antigua de la página y con la nueva. Sin navegador ni X: artículos de mentira.
command -v node >/dev/null || { echo "ok   (sin node: se salta)"; exit 0; }
exec node "$(dirname "$0")/guardados-x.mjs"
