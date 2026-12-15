---
name: preparar-publicacion
description: "Deja la pieza lista para publicar (aplicando las revisiones) y describe exactamente qué se publicaría, sin publicarlo."
version: 0.1.0
metadata:
  hermes:
    tags: [SEO, hermes-seo]
    category: hermes-seo
---

# Preparar publicacion

Etapa de una pipeline de hermes-seo (perfil habitual: `seo-redactor`).

## Antes de empezar (siempre)
- Estás en la carpeta del encargo. Lee `brief.md` (qué se pidió), `contexto-cliente.md` (la web: público, voz, mercados,
  capacidades, nombre corto para las herramientas) y las salidas de las etapas anteriores que te indique el encargo.
- La memoria de la web es su wiki (ruta en `contexto-cliente.md`): mira `index.md` y las páginas que toquen (sobre todo
  el mapa temático) antes de proponer nada. Léela; no la edites desde una etapa.
- Herramientas de datos: en la carpeta que indica `contexto-cliente.md`, siempre con `--cliente <nombre corto>`
  (`--help` para su uso). Si falta una clave, la herramienta lo dice: anótalo en tu salida y sigue con lo demás.
- Escribe tu resultado en el fichero que te pide el encargo: lo que se va a publicar, en el idioma de la web; los
  informes, en el «idioma de los informes» de `contexto-cliente.md`. Nada de publicar, desplegar,
  escribir a nadie ni tocar la configuración: eso es de una puerta.

## Procedimiento
1. Aplica al borrador lo que quede de los cambios obligatorios de `verificacion.md` (lo normal es que ya vengan
   aplicados de la reescritura: mira `cambios-aplicados.md` si existe) y, de `lectura.md`, los cambios de forma
   (quitar, reformular, enlazar). **No añades afirmaciones nuevas**: una sugerencia de lectura que pida escribir algo
   que nadie ha verificado se deja sin aplicar y se apunta; no bloquea. Solo si queda sin resolver un cambio
   obligatorio de la verificación, escríbelo arriba de todo y deja en `publicacion.json` `"error": "BLOQUEADO: <por
   qué>"`: el sistema lo devolverá a redactar o a una persona. Respeta el tope de palabras de `ficha.json` si lo hay.
2. Deja la versión final en `borrador.md` (sobrescribe) con su bloque inicial al día. **La fecha de actualización
   solo cambia si el contenido cambia de forma sustancial** (Google: «Avoid changing a page's date unless the content
   has substantially changed»): un cambio de título, meta, enlaces o una errata no la toca.
3. Escribe `publicacion.json`:
   ```json
   {"tipo": "nuevo | actualizacion", "titulo": "…", "meta_descripcion": "…", "url": "https://…",
    "contenido": "borrador.md", "busqueda_principal": "…",
    "clase": "articulo | actualizacion", "hipotesis": "Qué esperamos que cambie y en cuánto tiempo (medible)",
    "enlaces_internos": ["https://…"], "verificacion": "APROBADO | CAMBIOS", "lectura": "APROBADO | CAMBIOS",
    "metadatos": {"jsonld": "qué afirman los datos estructurados, en una línea (tipo, autor, fechas, FAQ)",
                  "alts": ["alt de cada imagen"]}}
   ```
   `metadatos` es para la persona de la puerta: también se revisan (Google pide revisar los metadatos generados con
   IA igual que el texto). Omite lo que la pieza no tenga.
   El adaptador de publicación de la web lo convertirá en un PR, un borrador de WordPress, un artículo en su propio
   servidor MCP o un paquete para quien la lleve. Tú no publicas nada.
4. **Si la web tiene varios idiomas** (`contexto-cliente.md` → «Idiomas de la web») y la pieza es nueva: escribe también
   la versión en cada otro idioma (`borrador-<idioma>.md`, adaptada, no traducida palabra por palabra, con las mismas
   reglas de formato) y añade a `publicacion.json`:
   `"idioma": "<el de la principal>", "traducciones": [{"idioma": "en", "contenido": "borrador-en.md", "titulo": "…",
   "meta_descripcion": "…", "url": "https://…/<slug en ese idioma>"}]`.
5. **Si es un cambio técnico** (`publicacion.json` con `"tipo": "cambio-tecnico"`, de la etapa «aplicar-cambio»): no
   hay borrador; aplica los cambios obligatorios de `verificacion.md` a `cambios[]` (el `despues` de cada uno) y
   reescribe `publicacion.json` con el mismo formato, `clase`, `hipotesis` y `como_deshacer`, y `"verificacion"`.
6. **Si publica por su servidor MCP** («publica con: mcp»): añade los campos que pidan sus reglas de formato (p. ej.
   `publico`, `categoria`) y respeta esas reglas al pie de la letra (resaltado del título, primer párrafo, secciones).
7. **Si la web pide portada** (`contexto-cliente.md` → «Portada de cada pieza nueva») y la pieza es nueva: escribe
   `portada.md` para quien haga la imagen. Tú no generas ni buscas imágenes. Debe llevar:
   - **Escena**: qué se ve, dónde y quién, en 3-5 líneas, concreta y ligada a la idea central del artículo (no una
     foto genérica del tema). Sin texto dentro de la imagen, sin marcas ni personas reconocibles.
   - **Estilo**: el de la marca, tal como lo dice el contexto, y qué elemento exacto lleva el color de la marca.
   - **Texto alternativo** en cada idioma de la pieza: describe lo que se ve en una frase, no repite el título.
   Añade a `publicacion.json` (y a cada traducción) `"portada_alt": "<el texto alternativo en ese idioma>"`. La puerta
   avisará de que falta la imagen hasta que una persona la ponga: eso es lo esperado, no un fallo tuyo.

## Al terminar
Termina tu respuesta con una sola línea que resuma el resultado (la estación la usa como resumen de la tarjeta).
