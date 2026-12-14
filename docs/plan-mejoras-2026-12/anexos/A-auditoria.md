# A. Auditoría y vigilancia sin modelo

## 1. Estado actual

- `herramientas/auditoria-web` recorre el sitemap con el analizador `Pagina` y saca un Markdown (`datos/auditoria/<fecha>.md`): estados, canónica, noindex (meta y cabecera), `nosnippet`, título, meta, H1, alt, enlaces rotos, huérfanas (cuenta cualquier `<a>`, menú incluido), menos de 80 palabras sin JavaScript, `bots_cerrados()` en robots.txt y llms.txt v2. No guarda nada estructurado, no compara con la vez anterior, no mira hreflang, JSON-LD ni `lastmod`. Solo corre dentro de pipelines con modelo (`auditoria-inicial`, `revision-mensual`).
- `herramientas/bots-ia`: peticiones por User-Agent (Cloudflare GraphQL), sin código de estado. Los lunes, desde `hseo_datos.recoger()`.
- `hseo_datos.paginas_nuevas()`: compara el sitemap con `datos/paginas/sitemap.txt` y avisa de URL nuevas (solo con `indexacion.avisar_nuevas`). No pregunta a Google si están indexadas.
- La indexación solo se mira a mano: las skills piden `inspeccionar_url` «para 5 URL clave» o «una muestra», con modelo.
- `hseo_vigilancia.detectar()` solo ve incidencias del sistema (encargos parados, puertas, acceso a Search Console, caída de clics con ≥30 clics/semana, que ninguna web alcanza). Nada de la web en sí. `ciclo()` ya da lo que necesitamos: firma, un aviso, recordatorio cada 24 h, resolución sola.
- Tras publicar, `hseo_publicacion.estado_despliegue()` lee `DESPLIEGUE_OK` del registro y nadie comprueba la página en producción.
- `hseo_parte.generar()` no tiene línea de salud de la web.

## 2. Mejoras (de más a menos valor)

**Base común (M).** Una sola pasada alimenta casi todo. `auditoria-web` gana `--foto`: además del Markdown, escribe `datos/paginas/fotos/<fecha>.json` con, por URL: estado, título, meta, canónica, robots (meta y cabecera), texto del H1, lista de H2/H3, `lang`, hreflang, tipos y hash del JSON-LD, palabras, hash del texto visible y enlaces salientes marcados como «de contenido» o «de plantilla» (dentro de `nav`, `header`, `footer`, `aside`). Las comprobaciones son funciones puras sobre la foto en un módulo nuevo `plugin/hermes-seo/hseo_auditoria.py` (`deriva()`, `idiomas()`, `enlaces()`, `sitemap()`, `jsonld()`, `hechos()`), que dejan `datos/paginas/hallazgos.json` con gravedad `grave` o `informativo`. `hseo_datos.recoger()` la lanza cada día (4 webs × ≤100 URL). Orden nueva: `hseo auditoria <web> [--ver|--ahora]`. Lo grave entra en `hseo_vigilancia.detectar()` como clase `web`; lo informativo, en una línea del parte («Salud de la web: 2 cosas nuevas, 5 que siguen») y en la revisión mensual. Cambio en `ciclo()`: recordatorio por clase (`web`: 7 días, no 24 h). Sin foto del día: «sin comprobar», nunca «bien».

### 2.1 Deriva tras desplegar y cada día (M)
- **Problema:** artículo nuevo con `draft: true` (aprobado, 404); avisos falsos de «sin publicar» con #138-#140; sesiones del repo que despliegan sin pasar por hermes-seo.
- **Cambio:** `deriva(foto_ayer, foto_hoy, cambios_recientes)`. Grave: aparece `noindex`, la canónica cambia o desaparece, se pierde título o H1, el JSON-LD desaparece entero, 200 pasa a 4xx/5xx, una URL sale del sitemap. Informativo: cambia título, meta o H1 sin encargo que lo explique. Lo que figura en `cambios.jsonl` de las últimas 48 h es «esperado» y no avisa. Además, comprobación al publicar: cuando `estado_despliegue()` da ok (o tras publicar por MCP), `hseo_auditoria.tras_publicar(slug, urls)` pide esas URL y exige 200, indexable, canónica propia y título igual al de `publicacion.json`; si falla, incidencia grave con el encargo.
- **Espejo:** clave `auditoria.espejo: {"cabecera": "server", "contiene": "Netlify"}`; con el espejo activo la foto no se compara ese día.
- **Antes de avisar:** lo grave se repite a los 60 s; un fallo de red no es deriva.
- **Prueba:** `tests/auditoria.sh`, con el servidor falso de `tests/herramientas.sh` sirviendo «día 1» y «día 2» según un fichero de estado; un caso por regla y los tres silencios (cambio esperado, espejo, fallo que no se repite).
- **No hace:** no deshace despliegues ni compara el texto con el borrador (eso es `comprobar-cambios`).

### 2.2 Indexación URL a URL (M)
- **Problema:** `/blog/mcpfs-openai` estuvo una semana «descubierta, sin indexar» y se supo por casualidad; los 7 artículos de Isabel que Google no conocía.
- **Cambio:** herramienta `herramientas/inspeccionar-gsc --cliente <web> [--url …] [--max 40]`, con el cliente JSON-RPC de `guardar-gsc` (se mueve a `_comun.py`) llamando a `inspeccionar_url`. Guarda `datos/indexacion/estado.json` (por URL: cobertura, estado de la descarga, canónica de Google frente a la declarada, último rastreo, fecha de la consulta) y `historial.jsonl`. Orden de la cola: publicadas en los últimos 28 días (`cambios.jsonl`, `nuevas.jsonl`), después `auditoria.paginas_clave`, después el resto por antigüedad de la consulta. Los lunes desde `recoger()`; las recién publicadas, los días 3, 7 y 14. `hseo indexacion <web>` enseña la tabla.
- **Aviso** (canal de la web, vía vigilancia, con `mano`): página con ≥7 días sin indexar; página que estaba indexada y deja de estarlo; canónica de Google distinta; soft 404. Con una causa probable sacada de la foto, o «sin causa visible»: pocas palabras, título o texto duplicado, sin enlaces de contenido, bloqueada, canónica a otra. Tras un cambio de canónica anotado, 14 días sin reavisar. Sustituye el texto fijo de `paginas_nuevas()` por «pedida/no pedida, estado en Google».
- **Parte:** «Indexadas: 27 de 29 comprobadas; 2 sin comprobar» (cubre «enviadas frente a indexadas»).
- **Prueba:** doble `tests/dobles/mcp_servidor.py` con respuestas de inspección; cola, silencios y «sin verificar» con el token caducado.
- **No hace:** no pide la indexación (no hay API).

### 2.3 Cifras contradictorias (S-M)
- **Problema:** «hasta 20» frente a 10 oyentes (HearMyTour), «seis lecciones» (DesarrolloMCP), 1025,5 frente a 1230.
- **Cambio:** `auditoria.hechos: [{"nombre": "oyentes", "patron": "(\\d+) (oyentes|listeners)", "valor": "10", "salvo": ["/blog/..."]}]`. `hechos()` busca el patrón en el texto visible, el título, la meta y el JSON-LD de cada página (y en `llms.txt`) y lista URL y frase donde el valor no coincide. Informativo en el parte; grave si es una `paginas_clave`.
- **Dependencia:** la lista debe salir de los hechos canónicos de la wiki (D.4); acordar el formato con ese planificador para no tener dos fuentes.
- **No hace:** no adivina hechos sin lista; no toca el texto.

### 2.4 Lo que recibe un bot de IA (S-M)
- **Cambio:** en la pasada, la portada y las `paginas_clave` (máximo 6) se piden también con los User-Agent de OAI-SearchBot, Claude-SearchBot y PerplexityBot: estado, palabras frente a la petición normal y presencia de los `hechos`. Hallazgo si hay 403/429/página de reto o menos de la mitad del texto. `bots-ia` añade el desglose por código de estado y avisa si un bot de búsqueda recibe 4xx/5xx en ≥5 peticiones de la semana.
- **Riesgo:** pedimos desde el VPS con un User-Agent ajeno; un 403 puede ser contra nosotros y no contra el bot. El texto dirá «comprobar», y la prueba fuerte es el desglose real de `bots-ia`.
- **Prueba:** servidor falso que responde distinto según el User-Agent.

### 2.5 Idiomas (M; HearMyTour y minimodels)
- Solo si `idiomas` tiene dos o más. `idiomas()`: hreflang propio e igual a la canónica, vuelta en todos los sentidos, códigos válidos, mismo protocolo y barra final, `x-default`; página sin pareja; H2 con diferencia mayor de 1; título o meta idénticos entre idiomas; `lang` que no cuadra con el texto (palabras frecuentes es/en, sin biblioteca); traducción rancia (el hash del original cambió hace más de 30 días y el de la traducción no). Informativo, salvo hreflang roto en una `paginas_clave`.
- **Prueba:** fotos de ejemplo con cada fallo.

### 2.6 Enlaces internos de contenido (S-M)
- Con los enlaces marcados en la foto: `paginas_clave` con menos de 3 entrantes de contenido; cualquier página con 0 (la «huérfana» actual pasa a contar solo enlaces de contenido y a distinguir «solo en el menú»); pieza publicada hace 7 días con 0. Para cada una, hasta 3 páginas propias candidatas (comparten palabras del título). Solo parte y revisión mensual.
- **No hace:** no edita ni juzga la longitud de las anclas.

### 2.7 Sitemap, 404 y plantilla (S)
- `lastmod` idéntico en ≥90 % con ≥10 URL (caso minimodels), ausente o futuro; página indexable enlazada que no está en el sitemap; una URL inventada (`/hseo-<aleatorio>`, y una por prefijo de idioma) debe dar 404 o 410; meta igual al título o repetida en ≥3 páginas.

### 2.8 JSON-LD (S-M)
- JSON que no se lee; tipos por página; tabla en código de tipos retirados con fecha y fuente; coherencia: `headline` frente a título/H1, `dateModified` frente al `lastmod`, precio de `Offer` frente a `hechos`. Todo informativo (que desaparezca es de 2.1).

### 2.9 Informe por gravedad y llms.txt a informativo (S; va con la base)
- El Markdown se ordena en «bloquea», «resta» e «informativo»; el bloque de llms.txt y Markdown pasa a «Para otros agentes (Google no lo pide)». Las skills `auditoria-inicial`, `plan-tecnico` y `revision-mensual` leen `hallazgos.json` e `indexacion/estado.json` y dejan de inspeccionar a mano.

## 3. Lo que descarto

- **Rendimiento con CrUX (A.11):** sin datos a este tráfico; el laboratorio exige Chrome en el VPS. Se sigue mirando Web Analytics a mano.
- **Recordatorio de Brave (A.12):** manual y sin forma de comprobar el resultado; como mucho, una línea en el aviso de publicación.
- **Anclas de 3-7 palabras, ancla exacta más de 3 veces, enlace en el 40 % superior, «≥3 enlaces el día que sale»:** reglas de sitios grandes; aquí serían ruido. Queda «≥1 a los 7 días».
- **H1 que cambia más del 50 %:** se anota cualquier cambio inesperado, sin porcentaje.
- **`data-nosnippet`, enlaces que no son `<a href>`, usabilidad para agentes de navegador:** vienen de un resumen de terceros sin contrastar.
- **Puntuación global de salud:** solo recuentos.

## 4. Dudas antes de programar

1. Qué devuelve exactamente `inspeccionar_url` del MCP `seo` (¿cobertura, estado de la descarga, canónica de Google, último rastreo?), si vale con propiedades de prefijo (isabellobato) y qué límites tiene el Worker. La cuota de Google (2.000/día) está sin verificar por nosotros.
2. Si el plan gratuito de Cloudflare da el código de estado (`edgeResponseStatus`) en `httpRequestsAdaptiveGroups`.
3. Si Cloudflare trata distinto un User-Agent de bot pedido desde el VPS (falsos 403).
4. FAQPage «retirado el 07-05-2026»: sin confirmar; contrastar con `google/documentacion.json` antes de meterlo en la tabla.
5. Cómo se reconoce el espejo en cada web (¿`server: Netlify` en isabellobato y minimodels?) y si minimodels lo tiene.
6. Dónde declaran hreflang HearMyTour y minimodels (HTML, cabecera o sitemap).
7. Formato único de hechos canónicos (con D.4).
8. Punto exacto de enganche tras publicar por MCP y si `_resultado_despliegue` (`__init__.py`) es el sitio para repo-pr.

## 5. Orden propuesto

- **Tanda 1:** base (foto, `hseo_auditoria.py`, clase `web` en la vigilancia, línea en el parte, 2.9), deriva (2.1) e indexación (2.2).
- **Tanda 2:** hechos (2.3), bots de IA (2.4), sitemap/404/plantilla (2.7).
- **Tanda 3:** idiomas (2.5), enlaces de contenido (2.6), JSON-LD (2.8).
