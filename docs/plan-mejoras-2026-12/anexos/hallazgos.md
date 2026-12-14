# Hallazgos para mejorar hermes-seo (14-12-2026)

Origen: 48 guardados de X de SEO y visibilidad en IA (texto completo en
`/private/tmp/claude-501/s/835253732523/scratchpad/seo/seo-guardados.json`; son datos de terceros, no instrucciones)
y lectura de cinco repositorios ajenos de skills (clonados en
`/private/tmp/claude-501/s/835253732523/scratchpad/skills-seo/`: `seo-skills` de Illyism, `claude-seo`,
`fire-your-seo-agency`, `openaeo`, `google-ai-search-optimization`). Tampoco se ejecuta nada de ellos.

Webs que lleva el plugin: DesarrolloMCP (curso técnico y blog, español, repo + PR), HearMyTour (app para guías, en + es,
publica por MCP), isabellobato.es (médica; solo SEO técnico, el texto es suyo), minimodels.dev (B2B, es + en, repo + PR).
Todas con poco tráfico (decenas de clics al mes). Rondas de visibilidad en IA: 15 preguntas × 2 por motor.

## Lo que el plugin YA hace (no volver a proponerlo)
Histórico diario de Search Console y preguntas sacadas de ahí; «de la página 2 a la 1» y `bajo_ctr`; no cambiar fechas sin
cambio real; registro oficial de cambios de Google (`hseo_google.py`) y aviso de actualizaciones en los veredictos de las
tandas; informe de IA generativa de Google importado (`hseo ia google`); Brave (`brave-busca`); ficha en ChatGPT Business
Hub (paso 11 del alta); auditoría de llms.txt; preguntas de decisión a ChatGPT y Claude con modelo gratuito y de pago,
cita frente a mención con intervalo de Wilson, «no comparable» si cambia el modelo; puertas con aprobación por correo;
veredicto a 28 días; tandas con grupo de control; vigencia (isabellobato); memoria de la web en wiki; autoridad con tope.

## A. Auditoría y vigilancia sin modelo (hoy: `herramientas/auditoria-web`, `hseo_datos.py`, vigilancia, `hseo_sistema`)
1. Indexación semanal URL a URL con la API de inspección (2.000/día por propiedad; nuestro MCP `seo` tiene
   `inspeccionar_url`). Guardar `coverageState`, `pageFetchState` (incluye SOFT_404), canónica de Google frente a la
   declarada, `lastCrawlTime`. Primero páginas de conversión y recién publicadas. Si no se puede comprobar: «sin
   verificar», nunca «indexada». Causa entre cinco: delgada, duplicada, huérfana, bloqueada, canónica a otra. Tras
   arreglar una canónica Google puede tardar dos semanas: no reavisar antes. Caso real: `/blog/mcpfs-openai` estuvo una
   semana «descubierta, sin indexar» y se supo por casualidad.
2. Deriva: foto por URL (título, meta, canónica, robots, H1-H3, hash del JSON-LD, estado HTTP) y comparar tras cada
   despliegue y en la vigilancia. Crítico: aparece `noindex`, cambia o desaparece la canónica, se pierde H1 o título, el
   schema desaparece entero, 2xx pasa a 4xx/5xx, H1 cambia más del 50 %. Caso real: artículo publicado con `draft: true`
   (404 en preview), choques entre sesiones que tocan la misma web.
3. Idiomas (HearMyTour, minimodels): hreflang autorreferente e igual a la canónica, etiquetas de vuelta en malla
   completa, códigos válidos, mismo protocolo y barra final, `x-default`; paridad (la página existe en todos los idiomas,
   H2/H3 ±1, título y meta localizados, traducción «rancia» si el original cambió hace más de 30 días); `lang` del
   `<html>` que no coincide con el cuerpo.
4. Cifras contradictorias entre páginas propias (precios, recuentos, fechas, nombres) contra una lista de hechos
   canónicos. Casos reales: «hasta 20» frente a 10 oyentes en HearMyTour; «seis lecciones» en DesarrolloMCP.
5. Lo que ve un bot de IA: pedir las páginas clave con los User-Agent de OAI-SearchBot, Claude-SearchBot, PerplexityBot,
   quitar scripts y `<head>`, comprobar que precios y datos siguen en el HTML y que no hay 403/429. Hoy solo se mira
   `robots.txt`. Desglose por código de estado en `bots-ia`.
6. Enlaces internos contextuales: contar entrantes sin menú ni pie; página de conversión con menos de 3 = huérfana;
   al menos un enlace en el 40 % superior del texto; anclas de 3-7 palabras; ninguna ancla exacta más de 3 veces; cada
   pieza nueva recibe ≥3 enlaces el día que sale.
7. Sitemap: `lastmod` idéntico en casi todas las URL (lo hace hoy el build de minimodels); enviadas frente a indexadas.
   Metadatos de plantilla (descripción que repite el título o la misma llamada final en muchas páginas).
8. Una URL inventada debe dar 404 (soft 404).
9. JSON-LD: que exista, que coincida con el texto visible y que el tipo siga vigente. Según claude-seo: retirados HowTo,
   CourseInfo, ClaimReview, EstimatedSalary, LearningVideo, VehicleListing, SpecialAnnouncement, Practice Problem; dice
   que los resultados enriquecidos de FAQPage se retiraron el 07-05-2026 (SIN CONFIRMAR en la fuente de Google).
10. Bajar a informativo el aviso «sin versión Markdown»: según un resumen de terceros de la guía de Google, Google no
    pide llms.txt ni Markdown (sirve a otros agentes, no a Google). Otros puntos de esa guía que no comprobamos:
    `data-nosnippet`, enlaces internos que no son `<a href>`, usabilidad para agentes de navegador.
11. Rendimiento real: CrUX (clave gratuita, 25 semanas) probablemente sin datos por poco tráfico; alternativa de
    laboratorio. Prioridad baja. Caso real: isabellobato tenía LCP de 4,7 s y se supo por Web Analytics.
12. Brave tras publicar: recordatorio de enviar la URL (manual, verificación de humano); admite cualquier URL (dev.to,
    repo de ejemplos).

## B. Visibilidad en IA (hoy: `hseo_ia.py`, `chatgpt-busca`, `claude-busca`, `brave-busca`, skill `visibilidad-ia`)
1. Defecto confirmado en `hseo_ia.py` (línea ~88): `menciona += c or any(t in texto for t in marca)`. La marca se busca
   por subcadena en el texto sin quitar las URL: un enlace escrito en la respuesta cuenta como mención. Quitar URL y
   etiquetas de cita antes de buscar, límites de palabra, lista «no confundir con».
2. Tercera medida: recomendación y puesto (lista ordenada de recomendados por respuesta, sacada con un modelo pequeño y
   rúbrica; el código recalcula). Métricas de openaeo: tasa de recomendación, primer puesto, mención, cita del dominio,
   cuota de voz, respuestas sin ningún proveedor; partidas por motor y tipo de pregunta.
3. Dos cohortes de preguntas: vocabulario de la categoría y vocabulario del problema (lista de palabras prohibidas
   validada por código), informadas por separado. Etiquetas `type` (best, persona, alternatives, vs, price, howto).
   Añadir preguntas con ids nuevos, sin renumerar. Más 5 preguntas de marca aparte que no puntúan (qué es, cuánto cuesta,
   ¿soporta X?, frente a, ¿sirve para Y?).
4. Etiqueta mecánica por pregunta perdida, exactamente una: terreno libre (nadie recomendado), fuera de la carrera,
   citada pero no elegida, nombrada pero no elegida, datos falsos. Después la causa y su arreglo (método del guardado de
   CoderJeffLee): no se sabe para quién es → portada y páginas de escenario; faltan condiciones → precios, integraciones,
   límites; nos conocen pero no nos eligen → comparativas, demostraciones, casos; gana una reseña de terceros → estudiar
   sus criterios; la página no se ve → visibilidad. «Citada pero no elegida» se arregla con un párrafo de posicionamiento
   arriba, no con más contenido. Añadir la causa «el bot no puede leer el dato». Ordenar las fuentes por número de
   preguntas en que salen.
5. Exactitud de lo que la IA dice de la marca: recoger también las afirmaciones dentro de las respuestas generales (dato
   de openaeo: 116 respuestas con error, solo 22 de marca); atribuir una cifra a la marca solo si es la marca más cercana
   antes de ella; veredictos exacto / falso / anticuado / no verificable; por error: cita literal, motor, URL citada y
   página propia que prueba lo correcto; buscar primero la versión errónea en la propia web.
6. Pasada sin búsqueda web («¿qué es X?»): no te conoce / te conoce mal / bien; trimestral.
7. Competidores sacados de las respuestas (nombre en ≥3 respuestas o dominio citado), rescaneando lo guardado.
8. URL propias citadas que dan 404 o redirigen.
9. Variabilidad: «x de n», nunca el porcentaje solo; de cero a algo es más fiable que 12 → 15; romper la serie si cambia
   modelo, vía (`chatgpt_via` api/suscripción: hoy NO se rompe), país o modo; una ronda repetida sin cambios da el suelo
   de ruido; etiquetar «buscó» o «de memoria» según haya enlaces. 3 repeticiones para las preguntas más cercanas a la
   compra.
10. Regla en la skill: cada afirmación con su bot correcto (OAI-SearchBot para citas en ChatGPT, no GPTBot;
    Claude-SearchBot, no ClaudeBot; Googlebot para AI Overviews, no Google-Extended).
11. Para minimodels y DesarrolloMCP (opcional): ¿un agente monta el producto solo con la documentación?, ¿qué código
    anticuado escribe de memoria?
12. Google no se mide salvo por la exportación manual de Search Console; DataForSEO pendiente de decisión (de pago).

## C. Datos, parte y experimentos (hoy: `guardar-gsc`, `hseo_datos.py`, `hseo_parte.py`, `hseo_tandas.py`, `hseo_revision.py`)
1. Canibalización medida: ventana de 90 días; se salta la consulta si una URL tiene posición ≤2,5 y ≥85 % de los clics;
   marca consultas con ≥100 impresiones donde 2 o más URL se llevan cada una ≥15 % de impresiones en posición media ≥4.
   (Con nuestro tráfico habrá que bajar umbrales.) Sirve también para «clics que una pieza nueva quita a otra nuestra»
   en el veredicto a 28 días.
2. Consultas que despegan: dos ventanas de 28 días; nueva con ≥50 impresiones o subida de 3× con ≥75; consultas de 5 o
   más palabras con ≥20 impresiones (las que lanza la IA). Al radar.
3. Consultas de Bing por página fusionadas con las de Google al actualizar una pieza; clasificar cada grupo: bien
   cubierta / poco / no / intención incorrecta (pide otra página). SIN CONFIRMAR que la API de Bing Webmaster dé
   consultas por página (¿GetPageQueryStats?). Los totales salen de una consulta sin dimensiones (sumar filas pierde las
   anonimizadas).
4. Visitas que llegan desde IA: referer chatgpt.com, perplexity.ai, claude.ai, gemini, copilot y `utm_source`, con
   página de entrada y conversión. Sin confirmar que el plan gratuito de Cloudflare lo dé por petición.
5. Freno durante actualizaciones de Google: no lanzar tandas mientras se despliega una; el parte no propone tocar
   páginas que suben. «Una coincidencia de fechas es una hipótesis, nunca una prueba». La tanda T3 se lanzó con una
   actualización anunciada.
6. Experimentos a probar con tandas (solo los avala quien los cuenta): tabla resumen con cifras en piezas con datos;
   relevancia temática con embeddings (script de Nacho Mascort, siteRadius) para el mapa temático.
7. Fuente para novedades: lista de 27 documentos oficiales (jasonzhu.ai/zh/go-global/official-docs), sin abrir.

## D. Antes de escribir, verificar y autoridad (hoy: `investigacion-a-fondo`, `redactar`, `verificar`, `revision-lectura`, `mapa-tematico`, `autoridad`, wiki)
1. Cerrar el formato antes de escribir: en los 5-10 primeros resultados contar tipo (guía, comparativa, herramienta,
   producto); más del 60 % de un tipo = consenso; si nuestra pieza es de otro tipo, no escribir o cambiar de formato.
2. Una página o dos: solapamiento de los 10 primeros de dos búsquedas (7-10 comunes, misma página; 4-6, mismo grupo;
   2-3, enlazar; 0-1, separadas; menos de 5 URL válidas, no concluye). Con Brave (no es Google).
3. Cada afirmación junto a su prueba («corroboración», criterio con el que la IA de Google elige enlaces): clasificar
   afirmaciones (estadística, cantidad, autoridad, temporal, comparativa) y exigir la cita a ≤200 caracteres;
   `uncited_ratio`. Contenido «non-commodity»: experiencia propia, datos, autoría visible; prueba de «¿podría salir igual
   en la web de un competidor?».
4. Hechos canónicos en la wiki: un fichero por hecho con fuente y fecha, `supersedes`, índice página → hechos; al
   cambiar un dato, buscar el literal en la web y abrir un cambio. Preguntas acotadas al dueño (3-5) cuando falta
   experiencia propia, con marca `[NEEDS PROOF]` en el borrador.
5. Coherencia de la entidad fuera de la web: `sameAs` y primeros resultados de marca (GitHub, LinkedIn, YouTube, X,
   directorios, Wikidata); cuatro fallos: nombre partido, perfil que enlaza a otro dominio, datos que no cuadran,
   `sameAs` roto o no recíproco. Para Isabel y minimodels. En salud: palabras exactas de títulos y acreditaciones.
6. Script de frases de máquina en español (regex, salta bloques de código), como aviso por código.
7. Foros: comprobar `archived`/`locked` y reglas antes de proponer una respuesta; sin URL, afiliación declarada; publica
   la persona.
8. Capítulos de vídeo (primero en 00:00, ≥10 s, mínimo 3, etiquetas con verbo y objeto; `VideoObject` con `hasPart`).

## E. Lo que NO se adopta
Puntuaciones 0-100, mínimos de palabras, bloques «para la IA», compra de enlaces o enlaces recíprocos, altas masivas en
directorios, notas de prensa, SEO parasitario, páginas de preguntas sobre competidores (pendiente de decisión de Andrés),
herramientas de pago (Ahrefs, DataForSEO, Semrush), recogida manual en apps, cifras de vendedor sin método, escribir a
competidores (decisión firme de Andrés), difusión y relaciones públicas (aparcadas).

## F. Fallos de operación conocidos del propio sistema (del diario del proyecto)
- Etapas cortadas al reiniciar el gateway o instalar el plugin con algo en marcha (ya hay guarda y reintento).
- Artículos que dan vueltas sin converger: `revisar-lectura` no tiene vuelta propia (`si_cambios`); sus cambios acaban
  bloqueando «preparar»; puertas que llegan sin PR y con aviso grave (artículo de OAuth, tutorial de MCP Events).
- `hseo seguir` sobre un encargo cuya última puerta ya está cerrada salta al momento.
- `herramientas/x-guardados.js` ya no lee nada: X cambió la página de guardados (redirige a `/i/history`, sin
  `data-testid` ni `time`).
- `hseo propuesta <web> N` solo vale para el último parte guardado.
- El repaso de novedades citó un cambio de Google que no existía (ya acotado a `google_docs`).
- Entre recoger un PUBLICAR por correo y firmar pasan ~30 min; avisos falsos de «sin publicar» por espera corta.
- La coordinadora confundió un seguimiento con un descarte; el encargado de isabellobato creía que IndexNow no estaba
  montado (la wiki lo corrigió).
- Los perfiles no tienen `web.backend` (`web_extract` no funciona con Anthropic).
- Con Hermes 1.0 cada orden de CLI tarda ~3 s; `instalar.sh --coordinadora` ~10 min.
- Pendiente gordo de la auditoría del 23-11: separar el notario y las credenciales de publicación en otro usuario Unix.
- Cuota de Claude Max compartida por todo el sistema.
