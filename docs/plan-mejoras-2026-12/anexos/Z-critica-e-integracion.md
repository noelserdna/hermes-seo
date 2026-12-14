# Z. Crítica e integración del plan (14-12-2026)

Juicio de conjunto: las cinco partes están bien fundadas en el código, pero sumadas son unos 45 cambios, 6 módulos y unas 10 herramientas nuevas para cuatro webs de decenas de clics al mes. Cuatro quintas partes mejoran la medición o la fiabilidad; casi nada cambia por sí solo el tráfico o las ventas. Propongo quedarse con 25 elementos, y que ningún detector se construya sin decir qué acción dispara.

## 1. Solapes y choques: quién se lo queda

| Tema | Quién lo propone | Decisión |
|---|---|---|
| **Artículos que no convergen** | D (M1-M4) y E (E3) | Se lo queda **D**. E3 se retira. Chocan en dos puntos: E da vuelta propia a `revisar-lectura` y 3 vueltas; D adelanta la lectura y pone tope de 2 redacciones. Vale lo de D (menos llamadas). Un solo nombre de puerta: `no-converge`. E solo enseña en el estado «vueltas gastadas». |
| **Hechos canónicos** | A (`auditoria.hechos`), B (`ia.hechos`), D (página de wiki) | Se lo queda **D**, con formato único: `clientes/<web>/hechos.json`, lista de `{id, nombre, valor, patron?, valores_viejos[], fuente, fecha, salvo[]}`. La página de wiki `hechos` se genera desde ese fichero (no al revés: el Markdown escrito por modelos no se analiza bien por código). A y B solo leen. Empezar con 5-10 hechos por web. |
| **Despliegue comprobado** | A (`tras_publicar`) y E (E2) | Una sola función, `comprobar_publicado(urls, titulo)` (200, indexable, canónica propia, título). **E2** la usa ya para no dar «sin publicar» en falso; A la reutiliza después en la deriva. |
| **Señales en el estado y en el parte** | A (clase `web`, línea de salud), B (línea de IA), C (tres líneas), E (E1, E5, E6) | Contrato único de **E**: cada módulo exporta `senales(slug) → [{gravedad, linea, orden, toca_a}]`. Estado, parte y vigilancia leen de ahí. La «cola de tareas» de E5 no es un fichero nuevo: es una señal con `toca_a: persona` que se cierra sola. |
| **Clics entre páginas propias** | C (C4, `clics_quitados`) y de refilón A (canónica distinta) | Se lo queda **C**. A no avisa de canibalización. |
| **Parar antes de escribir** | D (M6, `si_parar`) y la auditoría del 23-11 («puerta de tema y ángulo») | Es lo mismo. Versión barata de D: veredicto en `investigacion.md` + `si_parar`, sin herramienta de solapamiento. |
| **Crédito de Brave y cuota de modelo** | B (más preguntas, extractor), D (3-5 búsquedas por pieza), E7 (evals con modelo) | Nadie suma el total. Se aplaza lo que gasta (extractor, `serp-forma`, evals grandes) hasta ver enero. |

## 2. Lo que sobra o se aplaza

- **Extractor con modelo de «recomendación y puesto» (B M3) y lo que cuelga de él (M6; M8):** con 15 preguntas y 2 citas de 30, el puesto es ruido. La skill ya lee las respuestas. Se decide tras la ronda de enero contada con el método nuevo.
- **Árbitro por código completo (D M3, M-L):** analizar tablas escritas por modelos es frágil. Primero M1+M2+M4; del M3 solo lo barato: informes enteros (sin corte a 4.000) y que el verificador reciba su informe anterior.
- **Tabla única de órdenes y fichas de ayuda (E6):** rehacer 45 órdenes para que los agentes «consulten la ayuda» es mucho riesgo. Queda la página de wiki `como-esta-montada` generada por código.
- **Notario en otro usuario, paso 2 (E10, L):** no ha habido incidente y rompe la publicación si sale mal. Aplazado; del paso 1, solo cerrar `Bash(cat:*)` y los códigos como hash.
- **Idiomas con paridad, traducción rancia y detección de `lang` (A 2.5); candidatas de enlaces (A 2.6); coherencia de JSON-LD (A 2.8); bots con User-Agent fingido (A 2.4):** nadie va a actuar sobre «H2 ±1». Queda solo hreflang roto en páginas clave, dentro de la deriva.
- **Consultas de Bing por página (C7):** Bing da casi cero en estas webs. **Experimento tabla-resumen (C8):** hay tres tandas abiertas y ninguna concluida.
- **Canibalización (C4):** con el tope de 100 filas y este tráfico saldrán 0-2 casos al trimestre. Más adelante.
- **Evals con 13 casos (E7):** 5 casos, solo al cambiar una carta o Hermes. Lo valioso es el contador de intervenciones, que no gasta modelo.
- **Portadas automáticas con Artlist, `hseo drenar`, verificador con otra familia, autoridad por configuración entera (D M9):** fuera por ahora.
- **Foto diaria de todo:** se mantiene (es barata), pero solo avisa de lo grave; lo demás, una línea.

## 3. Lo que falta

1. **El plan mide mejor, pero no produce más.** Ninguna parte toca el ritmo de piezas ni las ventas. Pendientes de la auditoría del 23-11 que nadie recogió (`docs/estado.md`, líneas 214-223): el **embudo de DesarrolloMCP en el parte** (único dato de ventas), que el radar y las métricas lleguen a la persona, el veredicto de los cambios sueltos a 28 días, cerrar las tandas cuyo encargo se descarta y el ensayo de restauración de la copia.
2. **Carga de avisos sobre el dueño.** A añade avisos de web e indexación; B y C, líneas en el parte; D, dos tipos de puerta nuevos; E, un recordatorio diario. Nadie pone un tope ni mide cuántos avisos acaban en acción.
3. **Cambiar la regla del veredicto con T1-T3 abiertas** es mover la portería. Hay que declarar el método antes de mirar y enseñar los dos resultados.
4. **`cambios.jsonl` se escribe al lanzar el despliegue, no al terminar** (pendiente del 23-11). El «cambio esperado, no avises» de A y la regla de 28 días de C se apoyan en él.
5. **Coste de mantenimiento:** unas 15 pruebas nuevas sobre 37, instalación de 10 minutos y cada actualización de Hermes. No hay criterio de retirada: si una comprobación no ha generado una acción en tres meses, se quita.
6. **Día 1 de enero:** coinciden revisión mensual, visibilidad de varias webs y vigencia diaria con Opus sobre una cuota compartida. Nadie escalona la ronda.
7. **`x-guardados.js` roto** (hallazgo F): E lo cita de pasada, pero no está en ninguna tanda.
8. **Idioma de las preguntas de IA:** HearMyTour vende a guías de fuera y solo se pregunta en el primer idioma (duda de B sin dueño).

## 4. Comprobación contra el código y errores de hecho

Comprobé 16 afirmaciones; **las 16 son ciertas**:

1. `hseo_ia.py:88` — mención = cita o subcadena sobre el texto con URL. Cierto (y `:86`, `:90` igual).
2. `hseo_ia.py:106` — «no comparable» solo por `modelo`. Cierto.
3. `_comun.py:121-131` — `es_nuestro` existe y no se usa en `hseo_ia.py` ni `hseo_autoridad.py`; `leer_preguntas` ignora el número. Cierto.
4. `brave-busca:28,77` — pide 20, guarda `top10`. Cierto.
5. `claude-busca` sin `--reanudar` ni parada (sí en `chatgpt-busca:155-195`). Cierto.
6. `hseo_parte.py:265-313` — solo lee `hseo_ia_google`, no el resumen de IA. Cierto.
7. `hseo_tandas.py:236-238` — mínimos de 1.000 impresiones y 10 esperados, z ≥ 1,64; `:48-50`. Cierto.
8. `hseo_google` solo se usa en `hseo_tandas.py:244` (aviso) y `hseo_parte.py:258`; no frena. Cierto.
9. `guardar-gsc:62,144` — tope de 100 filas y totales tomados de consulta×página. Cierto.
10. `hseo_datos.py:465` — etiqueta «propia» con ≥500 clics aunque siempre se usa `CURVA_REFERENCIA`. Cierto.
11. `hseo_etapa.py:247-265` — vueltas y cortes a 4.000 y 2.200; `hseo_encargos.py:243` solo suma `rondas`. Cierto.
12. `pipelines/articulo.json` — `revisar-lectura` sin `si_cambios`; `cambio-seo.json` sin lectura. Cierto.
13. `hseo_wiki.py:62-71,210-211` — `preparar` y `comprobar` solo reciben `negocio`; 6.000 caracteres, corte por la cola. Cierto.
14. `hseo_autoridad.py:41-47` — dominios de MCP en el código. Cierto.
15. `hseo_publicacion.py:283-284` — fallo por silencio de 2 h. Cierto.
16. `executors/hermes.sh:35` no escribe `cuota.json` (solo `claude.sh:25`); `evals/` vacía; 37 pruebas `.sh`; cartas de 98 y 46 líneas; `hseo_seguir.py:87-89`; `hseo_vigilancia.py:123` (12 h). Cierto.

Errores o incoherencias (ninguno de código):
- **C2 no resuelve el caso que cita.** Dice que T3 se lanzó con una actualización *anunciada*, pero su freno solo rechaza con una «en curso»; con «anunciada» solo sella. T3 se habría lanzado igual.
- **E3 dice «cinco rondas»** en el artículo de OAuth; el diario habla de ronda 4 de verificación. No se puede comprobar aquí.
- **D, duda 4:** las pipelines `articulo`, `actualizacion` y `cambio-seo` propias de DesarrolloMCP se retiraron el 17-11 (según el diario); las seis propias que quedan son otras (uso, caso, temario…). El cambio de orden sí llega a los artículos.
- **B, «no instalar antes de la ronda del 15-12»:** el diario dice a la vez «mensual» y «días 1 y 15». Confirmar en el servidor.
- Sin comprobar: que `auditoria-web` solo corra dentro de pipelines con modelo, y lo que devuelve `inspeccionar_url`.

## 5. Plan integrado (25 elementos)

**★ = instalado antes del 1 de enero.** Instalar con todo parado, entre el 16 y el 30-12.

### Tanda 0 — defectos que hoy dan datos o avisos falsos
| # | Nombre | Área | Qué se gana | Tam. | Depende de |
|---|---|---|---|---|---|
| 1 ★ | Contar bien la IA (mención, cita por host, competidores, «x de 15 preguntas», Brave aparte) | B M1 | Cifras de IA fiables | S-M | Decisión 2 |
| 2 ★ | Ids estables de pregunta, metadatos de ronda, «no comparable» por vía y país, freno de `claude-busca` | B M2 | Enero abre una serie que no se rompe | M | Decisión 1 |
| 3 ★ | Despliegue comprobado (`comprobar_publicado`) | E2 + A | Fin de los «sin publicar» falsos | S | — |
| 4 ★ | `cambios.jsonl` al terminar el despliegue; cerrar tandas de encargos descartados | Auditoría 23-11 | Base cierta para deriva y 28 días | S | 3 |
| 5 ★ | Freno de Google (rechaza «en curso»; sella «anunciada»; no tocar lo que sube) | C2 | No lanzar a ciegas | S | Decisión 3 |
| 6 ★ | Veredicto con poco tráfico (Poisson, mínimos 5 y 200, posición en `contenido`/`enlaces`, una ampliación) | C1 | Que T1-T3 digan algo honesto | M | Decisión 3 |
| 7 | Decir cuánto no se ve (cobertura de consultas, etiqueta de la curva) | C3 | Parte sin falsa precisión | S | — |
| 8 | Arreglos pequeños: `seguir`, `propuesta`, buzón que rebota, `x-guardados.js`; contador de intervenciones y de avisos | E9 + E7 + F | Menos confusiones; línea de partida | S | — |
| 9 ★ | Cuota: `hermes.sh` escribe `cuota.json`, estación con modelo barato, ronda de enero escalonada | E8 | La ronda del 1 no se come la cuota | S | — |

### Tanda 1 — lo que hoy más horas cuesta (enero)
| # | Nombre | Área | Qué se gana | Tam. | Depende de |
|---|---|---|---|---|---|
| 10 | Ficha de la pieza con tope de palabras | D M1 | Lectura y verificación dejan de chocar | M | Decisión 4 |
| 11 | Lectura antes de verificar, una reescritura con los dos informes enteros | D M2 (+M3 barato) | Menos Opus, menos vueltas | M | 10 |
| 12 | Puerta `no-converge` con salidas concretas | D M4 (= E3d) | Fin de las puertas sin PR | M | 11 |
| 13 | Instalar sin cortar etapas: `hseo quieto`, «sin avanzar» por `max_runtime`, cortes que no gastan reintento | E4 reducido | Fin de las etapas colgadas | M | — |
| 14 | Hechos canónicos, formato único | D M7 | Una fuente para A, B y D | S-M | — |
| 15 | Chequeo sin modelo tras redactar (palabras, `draft`, enlaces, hecho viejo, demo alojada) | D M5 + M8 | Los revisores no gastan en lo mecánico | S-M | 10, 14 |

### Tanda 2 — ver la web (enero-febrero)
| # | Nombre | Área | Qué se gana | Tam. | Depende de |
|---|---|---|---|---|---|
| 16 | Foto diaria y deriva grave (noindex, canónica, título/H1, 4xx, hreflang roto en clave) | A base + 2.1 | Enterarse el mismo día | M | 3, 4 |
| 17 | Indexación URL a URL | A 2.2 | No más «sin indexar» por casualidad | M | Qué devuelve `inspeccionar_url` |
| 18 | Contrato `senales()` y bloque «Necesita atención» (incluye «te toca») | E1 + E5 reducido | Un solo sitio donde mirar | M | 16, 17 |
| 19 | Cifras contradictorias en la web publicada | A 2.3 | Caza «hasta 20» y «seis lecciones» | S | 14, 16 |
| 20 | Sitemap, 404 inventado, informe por gravedad, llms.txt a informativo | A 2.7 + 2.9 | Auditoría legible | S | 16 |

### Tanda 3 — resultado y aprendizaje (febrero-marzo)
| # | Nombre | Área | Qué se gana | Tam. | Depende de |
|---|---|---|---|---|---|
| 21 | Embudo de ventas y línea de IA en el parte | Auditoría 23-11 + B M7 | El parte habla de resultados | S | 1 |
| 22 | Visitas de personas desde asistentes de IA | C6 | Saber si las citas traen gente | S-M | `siteTag` por web |
| 23 | Consultas que despegan, al radar; parar antes de escribir (`si_parar`) | C5 + D M6 reducido | Mejores temas; no escribir sin ángulo | M | — |
| 24 | Etiqueta por pregunta perdida, fuentes por preguntas, regla de bots en la skill | B M4 sin extractor | De la ronda sale una acción | S | 1, 2 |
| 25 | Evals mínimas (5 casos) y página `como-esta-montada` | E7 + E6 reducidos | Agentes que no niegan lo que existe | M | — |

**Más adelante (decidir tras enero):** extractor de recomendación (B M3, M6, M8); dos vocabularios completos (M5); canibalización (C4); árbitro completo (D M3); autoridad por configuración (D M9); notario paso 2 (E10); idiomas, enlaces y JSON-LD (A 2.5, 2.6, 2.8); verificador con otra familia.

**Descartado:** consultas de Bing (sin datos); tabla-resumen (no medible); bots con User-Agent fingido (falsos 403); portadas automáticas (el dueño quiere verlas); tabla única de órdenes (riesgo sin retorno); `tareas.jsonl` como cola aparte (duplica las señales); `hseo drenar` (basta `quieto`).

## 6. Decisiones del dueño antes de empezar

1. **Preguntas de la ronda de enero: ¿se añaden o se congelan?** Recomiendo añadir como mucho 5 «de problema» por web antes del 1 y no tocar nada más en el trimestre.
2. **Alias de marca y competidores de las cuatro webs** (los de minimodels son provisionales). Aprobar la lista en una pasada antes del 20-12.
3. **Con qué regla se juzgan T1-T3 y qué pasa con una actualización «anunciada».** Regla nueva declarada hoy, mostrando también la antigua; «anunciada» rechaza salvo `--forzar` con motivo.
4. **Tope de palabras y vueltas.** DesarrolloMCP 1.800 con margen a 2.000; las demás, sin tope; una vuelta nueva tras cada decisión.
5. **Presupuesto de avisos.** Lo grave, al momento; lo demás, un resumen diario por web como máximo y el parte del lunes.
6. **Idioma de las preguntas en HearMyTour y minimodels.** HearMyTour, en inglés como serie principal; no duplicar rondas.
7. **Notario en otro usuario.** Aplazar el paso 2; hacer ya lo pequeño.
8. **Reparto del tiempo.** Si el trabajo del plugin frena la pieza semanal de cada web, se para el plugin.

## 7. Cómo sabremos en marzo que ha servido

1. **Clics de Google en 28 días por web** y, en DesarrolloMCP, altas y ventas del embudo, frente a diciembre.
2. **Preguntas con cita o mención, «x de 15» por motor**, enero frente a marzo con el mismo método; y visitas desde IA (22).
3. **Redacciones por artículo** (objetivo ≤2) y puertas que llegan con aviso grave o sin PR (objetivo 0).
4. **Intervenciones del operador por semana** (`--forzar`, reintentos a mano): debe bajar a la mitad.
5. **Avisos al dueño por semana y cuántos acabaron en acción**; avisos falsos, 0. Lo que no genere acción se retira.
6. **Días de publicada a indexada** (mediana) y tandas con veredicto distinto de «no se puede saber» (al menos 1 de 3).

Si en marzo 3-5 mejoran y 1-2 no, el sistema es más cómodo pero no más útil: el siguiente esfuerzo debe ir a contenido y distribución, no al plugin.
