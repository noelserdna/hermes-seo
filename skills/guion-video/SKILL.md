---
name: guion-video
description: "Escribe el guion hablado de un vídeo práctico (pantalla grabada con voz en off) a partir de una lección o pieza ya publicada, toma a toma, en el formato que entiende quien lo graba."
version: 0.1.0
metadata:
  hermes:
    tags: [SEO, hermes-seo, video]
    category: hermes-seo
---

# Guion de un vídeo práctico

Etapa de la pipeline `video` de hermes-seo (perfil habitual: `seo-redactor`).

## Antes de empezar (siempre)
- Estás en la carpeta del encargo. Lee `brief.md`, `contexto-cliente.md` y, si las hay, las «Guías de la web» y
  la sección «Vídeo» de `contexto-cliente.md` (voz, duración, qué se enseña en pantalla, marca): mandan sobre lo de abajo.
- Lee la pieza de origen entera (la lección o el artículo; si la web vive en un repo que puedes leer, su fichero) y el
  código del ejemplo que la acompaña. El vídeo enseña a hacer lo que la pieza explica: no añade materia nueva.
- Escribes texto. No generas voz, no grabas, no publicas: eso es de las etapas siguientes y de la puerta.

## Qué es este vídeo
Pantalla grabada (editor, terminal, cliente de IA), sin cámara, con voz en off. Quien lo ve no tiene la lección
delante: tiene que entenderlo solo con lo que oye y lo que ve.

## Cómo se escribe
1. **Prosa hablada**, de quien guía una clase: frases completas, con sujeto y verbo, enlazadas. Nada de estilo
   telegráfico («Abrimos. Miramos. Tres tools.»), ni analogías de adorno, ni muletillas, ni imitar un habla coloquial.
2. **Presentación (toma 1)**: saludo, en qué punto del curso o de la serie estamos, qué se va a ver y en qué orden
   (la lista corta de partes, que luego se enseña como rótulo), de dónde viene el ejemplo (si continúa algo anterior,
   decirlo, y decir que se puede seguir sin haberlo hecho) y qué se verá en pantalla.
3. **Contexto en cada bloque**: cada toma empieza situando («Vamos con la segunda decisión», «Nos queda el otro fallo
   del principio…»). Si aparece un nombre que se presentó hace minutos (una persona, un archivo, un fallo), se recuerda
   en media frase.
4. **Lo que se nombra, se ve**: cada cosa que la voz menciona (un archivo, una función, un valor de la salida) tiene
   que estar en pantalla en ese momento. Si no se puede enseñar, no se dice.
5. **Solo se usa el cliente de IA cuando se le pregunta algo**: en las tomas que solo explican código, pantalla para
   el código. Indícalo en la acción de la toma.
6. **Cierre (última toma)**: qué se ha hecho, en dos o tres frases, y qué viene después; termina con la pantalla de
   cierre de la marca.
7. Solo afirmas lo que está en la pieza de origen o lo que has comprobado en el código del ejemplo. Las salidas que la
   voz lee (cifras, identificadores, mensajes de error) son las reales del ejemplo, no inventadas.
8. Duración: la que diga la sección «Vídeo»; si no dice nada, entre 10 y 20 minutos (unas 150 palabras por minuto) y
   tomas de alrededor de un minuto, una idea por toma.

## Formato de `guion.txt`
```
=== TOMA 1 · Presentación · demo ===
>> Rótulo de título: <nivel o serie> · <título de la pieza>
Hola, y bienvenidos a …
Esta es la primera lección, y en ella …

>> Rótulo: <las partes del vídeo>
Vamos a tomar seis decisiones …

=== TOMA 2 · <etiqueta del bloque> · demo ===
>> Abre src/tools.ts, sin el panel del cliente de IA
Este es el archivo donde …
>> teclear: npm run definiciones
(( nota para quien graba: reiniciar el servidor antes de esta toma ))
```
- Una frase por línea. Línea en blanco = pausa. MAYÚSCULAS = énfasis (con mesura: una o dos palabras por toma).
- `>> acción`: lo que pasa en pantalla justo después de la frase anterior (o al empezar, si va la primera).
  `>> teclear: …` para lo que se escribe en la terminal o en el cliente de IA, literal.
- `(( … ))`: notas para quien graba (estado que hay que preparar, qué no debe verse). La voz no las lee.
  Cada nota en UNA línea que empieza por `((` y acaba en `))`; si necesitas varias, una línea por nota.
- El plano de la cabecera es `demo` (pantalla en la que pasan cosas) o `pantalla` (pantalla quieta); ningún otro.
- Las etiquetas de tomas del mismo bloque se repiten con «(1/3)», «(2/3)»: de ahí salen los capítulos.
- Siglas y nombres raros: escríbelos como deben sonar solo si la voz los leería mal; apunta cada caso al final del
  fichero, una línea `(( pronunciación: … ))` por caso.

## Además del guion
Escribe `guion-notas.md` con: palabras y duración estimada por toma y en total; el estado que necesita el ejemplo
antes de cada toma (datos, servidores, permisos del cliente de IA); lo que no debe verse por privacidad; y las dudas
que no hayas podido resolver con la pieza y el código.

## Al terminar
Termina tu respuesta con una sola línea que resuma el resultado (tomas, palabras, minutos estimados).
