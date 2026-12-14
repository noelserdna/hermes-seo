# B. Visibilidad en IA: plan de mejoras

## 1. Estado actual

- Recogida: `herramientas/chatgpt-busca` (API o suscripción; guarda `modelo`, `via`, `pais`, `filas[{n, pregunta, repeticion, respuesta, citas, busquedas}]`), `claude-busca` (`claude -p` con WebSearch; las «citas» son las URL que el propio modelo lista bajo `SOURCES:`) y `brave-busca` (`indexadas`, `preguntas[{n, puesto, top10}]`). Las tres leen `preguntas-decision.md` con `_comun.leer_preguntas`.
- Recuento sin modelo: `hseo_ia.py → resumen()`; lo llama `hseo ia resumen` y lo usa la skill `visibilidad-ia`. `hseo_autoridad.citas()` saca los dominios citados para la skill `autoridad`. `hseo_ia_google.py` va aparte (exportación de Search Console) y es lo único de IA que lee el parte: no he encontrado que `hseo_parte.py` lea el resumen, aunque el docstring de `hseo_ia.py` lo dice.
- **Defecto de la mención, confirmado** (`hseo_ia.py:88`): `menciona += c or any(t in texto for t in marca)`. Tres fallos juntos: (a) la mención incluye la cita, así que no se puede saber «nombrada sin enlace»; (b) subcadena sobre el texto con las URL dentro (en Claude, además, con el bloque `SOURCES:`); (c) la marca por defecto es `dominio.split(".")[0]` + `nombre`: «isabellobato» nunca sale en prosa («Isabel Lobato») y da falsos negativos.
- **Competidores por subcadena** (`:90`, `k in u` / `k in texto`): «Atla» (minimodels) casa con «Atlassian»; un nombre corto casa con cualquier URL.
- **Cita por subcadena** (`:86`, `dom in u`): cuenta `?ref=desarrollomcp.com` o `otrodesarrollomcp.com`. `_comun.es_nuestro` existe y no se usa aquí ni en `hseo_autoridad.py`.
- **`puesto`** (`:86`): en Brave «cita» = salir entre 20 resultados (`count=20`), aunque solo se guarda `top10`; se mezcla bajo la misma palabra con las citas de ChatGPT. Una búsqueda de Brave sin resultados se salta en vez de contar como «no salimos».
- **Filas fallidas**: se excluyen de `n` (bien), pero se compara 22 de 30 con 30 de 30 sin avisar. Wilson trata 30 respuestas como independientes cuando son 15 preguntas × 2: intervalo demasiado estrecho.
- **Ids**: `leer_preguntas` ignora el número escrito; `n` es la posición. `hseo preguntas` (`hseo_cli.py` ~125-141) reescribe y renumera todo. Insertar o reordenar rompe el histórico sin aviso.
- **«No comparable»** solo si cambia `modelo`; no si cambia `via`, país, preguntas o repeticiones.
- `claude-busca` no tiene `--reanudar` ni freno: con la cuota agotada lanza las 30 llamadas. El nombre del fichero lleva la fecha del día: una ronda reanudada al día siguiente se parte en dos.
- `hseo_autoridad.citas()` mezcla todas las rondas de la historia y cuenta «veces», no preguntas.
- Tests: `tests/datos.sh` (~107-131), `tests/herramientas.sh` (229-268), `tests/claude-busca.sh`. Ninguno cubre mención, competidores ni filas fallidas.

## 2. Mejoras (de más a menos valor)

### M1. Contar bien (S-M) · 0 llamadas
- **Problema:** las cifras de mención, competidores y Brave no son fiables.
- **Cambio** en `hseo_ia.py`: `_prosa(texto)` (quita URL, etiquetas de cita tipo `(dominio.com)` y lo que sigue a `SOURCES:`); `_patron(nombre)` con límites de palabra y sin distinguir tildes; `es_nuestro` por host para cita y competidores. Por motor, cuatro cuentas excluyentes: `cita_y_nombra`, `solo_cita`, `solo_nombra`, `nada`. Cada cifra en dos formas: por respuestas («9 de 30») y **por preguntas** («6 de 15 con alguna cita»); el intervalo y el «sube/baja» pasan a calcularse por preguntas. Brave sale de «cita»: `top3`, `top10`, `top20` y `sin_resultados`. Además `acuerdo`: en cuántas preguntas coinciden las dos repeticiones (suelo de ruido, gratis).
- **`cliente.json`:** `marca` (alias reales, obligatorio revisar en las cuatro webs), `ia.no_confundir` (lista; una frase que la contenga no cuenta como mención), `ia.competidores` admite `{"nombre", "dominio", "alias"}` además de cadenas. Validación en `hseo_clientes.py`.
- **Histórico:** los crudos no se tocan. `resumen()` ya recalcula la ronda anterior desde los crudos, así que ambas se cuentan con el mismo método. `resumen-<fecha>.json` lleva `"metodo": 2`; no se comparan resúmenes guardados de métodos distintos.
- **Prueba** (`tests/datos.sh`): URL propia en el texto sin nombre → no es mención; «Atlassian» no suma a «Atla»; `?ref=dominio` no es cita; frase de `no_confundir`; ronda con todo fallado.
- **Riesgo:** las menciones bajarán al recalcular; se explica una vez en el informe. **No hace:** distinguir recomendación de advertencia (M3).

### M2. Ids estables, metadatos de ronda y freno de cuota (M) · 0 llamadas (ahorra)
- **Problema:** histórico frágil y llamadas tiradas.
- **`preguntas-decision.md`:** sigue «N. texto», pero **N pasa a ser el id** (hoy coincide con la posición: migración sin tocar nada). Etiquetas opcionales al final: `16. ¿…? {voc=problema tipo=vs rep=3}`. Retirar: `- retirada 7. …` (la expresión regular no la lee; el 7 no se reutiliza). Preguntas de marca: `b1. …`. Cambiar el texto = retirar e id nuevo. `leer_preguntas` devuelve `[{id, texto, etiquetas}]` y rechaza ids repetidos.
- **`hseo preguntas`:** pasa a `añadir | retirar | listar`; la forma actual (reescribir todo) solo en el alta o con `--reemplazar`, que apunta «serie nueva» en `config.jsonl`.
- **JSON:** cada fila añade `id` (se mantiene `n`) y `busco` (ChatGPT: hay `busquedas`; Claude: `num_turns > 1`). Cabecera: `via`, `pais`, `idioma`, `repeticiones`, `ronda` y `metodo_recogida`. Ficheros viejos sin `id`: se usa `n`, y se empareja solo si el texto de la pregunta coincide.
- **Comparación:** solo sobre ids presentes en las dos rondas («comparadas 14 de 15»). «No comparable» si cambia modelo, `via`, país o idioma. «Incompleta» con menos del 80 % de las filas.
- **`claude-busca`:** `--reanudar` y parada tras 3 fallos seguidos, como `chatgpt-busca`. `--ronda AAAA-MM-DD` en las tres herramientas para el nombre del fichero.
- **Prueba:** insertar una pregunta en medio no mueve cifras anteriores; `via` distinta → «no comparable»; Claude falso que falla siempre → 3 llamadas, no 30.
- **Riesgo:** cambia la salida de `leer_preguntas` (tres herramientas, juntas). **No hace:** renumerar ni migrar ficheros.

### M3. Recomendación y puesto (M) · +1 llamada pequeña por cada 10 respuestas (≈12 por ronda y web con dos motores y dos modelos)
- **Problema:** citar o nombrar no es recomendar.
- **Cambio:** herramienta nueva `herramientas/ia-extrae --cliente <web> [--ronda]`. Manda la prosa de 10 respuestas por llamada a un modelo pequeño sin herramientas y pide, por respuesta: `recomendados` en orden, copiados literalmente, y `afirmaciones` sobre la marca con cita literal (alimenta M6). Rúbrica de openaeo: en «alternativas a X», X no cuenta; lo nombrado en un «pero evita» no cuenta; con «depende», cuentan todos. El código descarta lo que no aparezca literalmente en la prosa, unifica alias y calcula `recomendada`, `primer_puesto`, `puesto` («2.º de 5»), `cuota_de_voz` y `sin_proveedor`, por motor, tipo y vocabulario. Se guarda aparte: `datos/ia/extraccion-<fichero>.json`, con clave por hash de la respuesta (no se repite ni se paga dos veces) y `rubrica: 1`.
- **Prueba:** modelo falso que devuelve un nombre inventado → descartado; segunda pasada → 0 llamadas.
- **Riesgo:** deriva del extractor; si cambia el modelo extractor, «no comparable» solo en estas medidas. **No hace:** puntuación ni ponderación por puesto.

### M4. Etiqueta por pregunta perdida y fuentes por preguntas (S, tras M3) · 0 llamadas
- `resumen()` añade `perdidas`: una etiqueta por pregunta y motor (terreno libre, fuera de la carrera, citada pero no elegida, nombrada pero no elegida, datos falsos si M6 lo marca). Sin M3 solo salen «fuera de la carrera» y «citada o nombrada».
- `hseo_autoridad.citas()`: solo las dos últimas rondas, host exacto y orden por número de preguntas distintas.
- `skills/visibilidad-ia/SKILL.md`: la tabla de huecos parte de `perdidas`; tabla causa → arreglo (incluida «el bot no puede leer el dato»); regla de «cada afirmación con su bot» (OAI-SearchBot, Claude-SearchBot, Googlebot). Sigue el máximo de 3 acciones.
- **Prueba:** casos de cada etiqueta en `tests/datos.sh`; `tests/skills.sh` comprueba la tabla.

### M5. Dos vocabularios y preguntas de marca (S de código) · +10 a +15 llamadas por motor y ronda
- `{voc=categoria|problema}` y `tipo`; `ia.palabras_categoria` en `cliente.json`: una pregunta `voc=problema` que contenga alguna se rechaza al guardar. El resumen parte las cifras por vocabulario. Hasta 5 preguntas nuevas de problema (ids 16-20) y 5 de marca `b1-b5` (una repetición, solo modelo principal, no puntúan). `rep=3` como mucho en 3 preguntas de compra.
- **Prueba:** validador; las `b*` no entran en las tasas. **No hace:** tocar las 15 actuales.

### M6. Exactitud y enlaces propios rotos (M) · 0 llamadas extra
- Con las `afirmaciones` de M3: el código comprueba que la cita es literal y compara cifras con `ia.hechos` (provisional hasta los hechos canónicos del área D): exacto, falso o «no verificable». Por error: cita, motor, URL citada.
- Comprobación de las URL propias citadas: 404 o redirección → aviso en el resumen. **No hace:** corregir nada; propone una acción.

### M7. Competidores nuevos y línea en el parte (S) · 0 llamadas
- `competidores_nuevos`: nombre recomendado en 3 o más respuestas, o dominio citado en 3 o más preguntas, fuera de la lista. Propone; añade la coordinadora.
- `hseo_parte.py`: una línea con la última ronda («citada en 2 de 15; recomendada en 1 de 15»).

### M8. Pasada sin búsqueda, trimestral (S) · +5 llamadas por motor y trimestre
- `--sin-busqueda` con las `b*`: no te conoce, te conoce mal o bien. Serie aparte.

## 3. Descartado
- Puntuaciones 0-100, ponderar por puesto, DataForSEO y recogida manual (ya decidido).
- Repetir la ronda entera para medir el ruido: caro; lo cubre `acuerdo`.
- Tres repeticiones para todo, motores nuevos (Perplexity, Gemini) y la prueba «un agente monta el producto»: gastan cuota y no mejoran una decisión hoy.
- Reescribir el histórico crudo.

## 4. Dudas
1. `marca`, `competidores` y formato real de `preguntas-decision.md` en las cuatro webs (solo están en el servidor): ¿numeración seguida?, ¿se reescribieron entre rondas?
2. Extractor de M3: Haiku (cuota de Max) o `gpt-5.6-luna` por la suscripción Plus (no toca Max). Propongo el segundo.
3. Citas de Claude: ¿seguimos con las declaradas en `SOURCES:` o se leen las reales de la búsqueda (cambia la serie)?
4. HearMyTour y minimodels tienen dos idiomas y solo se pregunta en el primero: ¿un fichero por idioma?
5. Tope de preguntas por web (propongo 20 más 5 de marca) y si la ronda quincenal de DesarrolloMCP sigue.
6. `ia.hechos`: coordinar con el área D.

## 5. Orden
- **Tanda 1 (antes del 1 de enero): M1 + M2.** No instalar antes de la ronda del 15-12 ni con una ronda en marcha. Antes del 1: alias de marca y competidores revisados en las cuatro webs, y preguntas nuevas (M5) decididas, para que enero sea la primera ronda de la serie nueva (diciembre ya la rompió por el cambio de modelo).
- **Tanda 2 (enero): M3 + M4 + M7**, aplicadas también sobre las rondas guardadas.
- **Tanda 3: M5 (validador), M6 y M8.**
