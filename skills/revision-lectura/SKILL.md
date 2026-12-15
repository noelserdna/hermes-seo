---
name: revision-lectura
description: "Revisión como la haría el lector que llega desde un buscador: claridad, jerga, saltos, frases de máquina, respuesta arriba."
version: 0.1.0
metadata:
  hermes:
    tags: [SEO, hermes-seo]
    category: hermes-seo
---

# Revision lectura

Etapa de una pipeline de hermes-seo (perfil habitual: `seo-editor`).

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
1. Lee el borrador como alguien del público de la web que llega por primera vez desde un buscador o una IA. Si
   hay `ficha.json`, ese lector es el de la ficha (`lector`): lo que la ficha le da por sabido no se le explica.
2. Marca, con la línea: términos sin explicar, saltos lógicos, pasos que se dan por sabidos, frases que suenan a
   máquina, párrafos que no aportan, apartados que no empiezan respondiendo, título o descripción que prometen otra
   cosa.
3. Lee también lo que no se ve en el cuerpo: título, meta descripción, alt de las imágenes (describe la imagen y
   sirve a quien no la ve) y, si los hay, los textos de los datos estructurados (preguntas y respuestas de una FAQ).
   Que prometan lo mismo que el texto, ni más ni menos.
4. Comprueba la estructura SEO legible: respuesta en las dos primeras frases, un H1, apartados que responden
   preguntas reales, enlaces internos con texto descriptivo.
5. Separa **obligatorio** de **sugerencia**. Obligatorio es solo: (a) algo que la ficha dice que la pieza explica
   (`explica`) y no está explicado, y (b) lo que impide seguir los pasos o entender la respuesta (un paso que falta,
   una orden que no se puede ejecutar tal cual, una promesa del título que el texto no cumple). Todo lo demás
   (un término que la ficha solo enlaza, estilo, frases de máquina, orden, párrafos que sobran) es sugerencia: un
   término fuera de `explica` se resuelve con un enlace, no con una explicación. Si la pieza tiene tope de palabras,
   cada cosa que pidas añadir dice qué recortar a cambio. Sin ficha, obligatorio es solo (b).
6. Escribe `lectura.md`. **Primera línea: `OBLIGATORIOS: N`** (el sistema lee esa línea: con N mayor que 0 el texto
   vuelve una vez a redactar). Después dos listas, «Obligatorios» y «Sugerencias», con cambios concretos línea a
   línea (antes → después), y en la última línea `VEREDICTO: CAMBIOS` (N mayor que 0) o `VEREDICTO: APROBADO`.

## Al terminar
Termina tu respuesta con una sola línea que resuma el resultado (la estación la usa como resumen de la tarjeta).
