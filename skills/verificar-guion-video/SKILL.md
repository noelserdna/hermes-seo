---
name: verificar-guion-video
description: "Comprueba el guion de un vídeo práctico contra la pieza de origen y el código del ejemplo, y que se pueda grabar tal como está escrito; veredicto APROBADO o CAMBIOS."
version: 0.1.0
metadata:
  hermes:
    tags: [SEO, hermes-seo, video]
    category: hermes-seo
---

# Verificar el guion de un vídeo

Etapa de la pipeline `video` de hermes-seo (perfil habitual: `seo-verificador`).

## Antes de empezar (siempre)
- Estás en la carpeta del encargo. Lee `brief.md`, `contexto-cliente.md` (y su línea «Vídeo», si la trae), `guion.txt` y
  `guion-notas.md`. Lee la pieza de origen entera y el código del ejemplo. Con desconfianza: no has escrito el guion.
- Escribe tu resultado en `verificacion-guion.md`, en el idioma de los informes. No corrijas el guion: di qué cambiar.

## Qué se comprueba
1. **Hechos.** Cada afirmación de la voz está en la pieza de origen o se comprueba en el código. Lo que la voz lee de
   la pantalla (nombres de archivos y funciones, cifras, identificadores, mensajes de error, salidas de órdenes) es lo
   que sale de verdad: si puedes ejecutar el ejemplo sin secretos ni red ajena, ejecútalo; si no, compáralo con el
   código y dilo. Una salida inventada o que no puedes confirmar es un cambio obligatorio.
2. **Se puede grabar.** Cada `>> acción` es algo concreto que una persona puede hacer en ese orden; cada
   `>> teclear:` es una orden que existe en el ejemplo; el estado que necesita cada toma está en una nota `(( … ))` o
   en `guion-notas.md` (qué reiniciar, qué permisos, qué datos). Una toma que depende de algo que una toma anterior
   cambió, y no lo dice, es un cambio obligatorio.
3. **Lo que se nombra, se ve.** Cada cosa que la voz menciona está en pantalla en ese momento según las acciones.
4. **Se entiende sin la pieza delante.** La toma 1 presenta dónde estamos, qué se va a ver y de dónde viene el
   ejemplo; cada bloque empieza situando; los nombres presentados hace rato se recuerdan; la última toma cierra y dice
   qué viene después.
5. **Voz.** Prosa hablada con frases completas; sin estilo telegráfico, relleno ni analogías de adorno. Una frase por
   línea. Señala las frases de más de 35 palabras (la voz las lee mal).
6. **Formato y duración.** Cabeceras `=== TOMA n · etiqueta · plano ===` numeradas sin saltos; ninguna toma vacía;
   la duración total (150 palabras por minuto) dentro de lo que pida la línea «Vídeo» o, si no dice, de 10 a 20 minutos.
7. **Privacidad.** Nada del guion obliga a enseñar datos personales, cuentas, claves ni proyectos ajenos al ejemplo.

## Salida
`verificacion-guion.md`: tabla | Toma | Qué dice o hace | ¿Correcto? | Cambio |, la lista de cambios obligatorios,
palabras y minutos por toma y en total, y en la última línea `VEREDICTO: APROBADO` o `VEREDICTO: CAMBIOS`. Nunca
«aprobado con reservas».

## Al terminar
Termina tu respuesta con una sola línea que resuma el resultado.
