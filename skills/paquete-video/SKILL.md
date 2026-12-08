---
name: paquete-video
description: "Con el guion de un vídeo práctico ya aprobado, prepara lo que necesita quien lo graba y lo monta: cómo dejar listo el ejemplo, qué se enseña en cada toma y qué no debe verse."
version: 0.1.0
metadata:
  hermes:
    tags: [SEO, hermes-seo, video]
    category: hermes-seo
---

# Paquete para grabar un vídeo

Etapa de la pipeline `video-producir` de hermes-seo (perfil habitual: `seo-redactor`).

## Antes de empezar (siempre)
- Estás en la carpeta del encargo. El guion (`guion.txt`) ya lo aprobó una persona: **no lo cambies**. Es la única
  fuente de las frases y de las acciones. Si una toma no se puede grabar como está escrita, no la arregles: apúntalo
  en «Dudas» de `paquete.md`.
- Ya tienes hecho, sin modelo, el texto de la voz de cada toma (`voz/toma-NN.txt`) y `voz/indice.json` (frases,
  acciones y notas de cada toma, palabras y segundos estimados). No los edites ni los copies a otros ficheros.
- Lee `contexto-cliente.md` (su línea «Vídeo»), `guion-notas.md`, `verificacion-guion.md`, la pieza de origen y el
  código del ejemplo. No generas voz, no grabas y no publicas.

## Qué dejas (el paquete que recibe quien graba y monta)
Los nombres de fichero y de campo son un contrato con el programa que monta: respétalos tal cual.

1. **`video.json`**:
   `{"video": "<nombre corto, en minúsculas con guiones: inicial del nivel y número de lección, y el tema; p. ej. a02-apis-externas>", "titulo": "<título de la pieza>",
   "nivel": "<nivel o serie, si la pieza lo tiene>", "leccion": <número, si lo tiene>, "idioma": "<el de la web>",
   "presentador": false, "marca": "<nombre corto de la web>", "web": true}`
2. **`tomas.json`**: una lista con un objeto por toma y SOLO lo que el guion no dice:
   `{"n": 1, "bloque": "<capítulo: las tomas «(1/3)», «(2/3)» comparten bloque>",
   "comprobaciones": ["<texto que debe verse en pantalla en esa toma: un nombre, una cifra, un mensaje>"],
   "estado_antes": "<lo que hay que dejar listo antes de grabarla, o cadena vacía>",
   "resaltar": [{"que": "<lo que la voz nombra y hay que señalar>", "en_frase": "<la frase del guion, literal>"}],
   "rotulos": [{"tipo": "titulo" | "lista" | "cierre", "texto": "<texto literal>", "en_frase": "<frase literal>" | null}]}`
   Nada de frases, acciones, palabras ni segundos: ya están en el guion y en la voz. Cada `en_frase` tiene que ser una
   línea del guion copiada letra a letra (compruébalo contra `voz/indice.json`).
3. **`entorno.json`**: `{"entorno": {…}, "privacidad": {…}}`, cómo se deja listo el ejemplo en un ordenador limpio.
   - `entorno.codigo`: el código viaja DENTRO del paquete, porque quien graba trabaja en otro ordenador. Si el ejemplo
     es una carpeta o un .zip de este servidor, deja una copia en `codigo/<nombre>.zip` (con `zip -qr`, sin
     `node_modules`, cachés ni ficheros de secretos como `.env`) y pon
     `{"tipo": "zip", "origen": "codigo/<nombre>.zip"}`, ruta relativa al paquete. Solo si es un repositorio público:
     `{"tipo": "repo", "origen": "<url>", "ref": "<rama o commit>"}`. Nunca una ruta absoluta de este servidor. Di en
     `notas` en qué carpeta queda la raíz del proyecto al descomprimir.
   - `entorno.preparar`: órdenes, en orden, que dejan el proyecto listo (al menos una).
   - `entorno.reiniciar`: órdenes para volver al estado de partida entre tomas.
   - `entorno.servidores`: `[{"nombre", "orden", "puerto", "listo": "<texto de su salida cuando ya responde>"}]`
   - `entorno.claude_code` (solo si el vídeo usa ese cliente de IA): `{"argumentos": [], "permitidas": ["<tools que no
     piden permiso>"], "prohibidas": [], "mcp_config": "<fichero que crea una orden de preparar>"}`. Una tool que debe
     pedir permiso en pantalla NO va en `permitidas`; dilo en `notas`.
   - `entorno.notas`: lo que no cabe en los campos (qué carpeta se abre, paneles, pestañas abiertas al empezar).
   - `privacidad`: `{"tapar": ["<puede salir, se tapa al montar>"], "no_mostrar": ["<no puede salir nunca>"]}`
   Solo órdenes que existen en el ejemplo (míralas en su `package.json`, su LÉEME o equivalente) y que has comprobado
   leyendo el código. Lo que no hayas podido comprobar va en «Dudas», no aquí.
4. **`paquete.md`**, para la persona (el programa no lo lee): tabla | Toma | Bloque | Qué se ve | Usa el cliente de
   IA | Segundos |; los capítulos; tomas, palabras, caracteres y minutos de `voz/indice.json` con sus avisos; y
   **Dudas**: lo que no cuadra o no has podido comprobar.

Antes de terminar, comprueba que los tres JSON se leen (`python3 -m json.tool <fichero>`) y que `tomas.json` tiene
una entrada por cada toma del guion.

## Al terminar
Termina tu respuesta con una sola línea que resuma el resultado (tomas, minutos, capítulos y si hay dudas).
