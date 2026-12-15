# Estado

| Fase | Qué | Estado |
|---|---|---|
| F0 | Repo, esqueleto, licencia, diseño, lanzador de pruebas | ✅ |
| F1 | Núcleo: clientes, pipelines como datos, encargos y etapas, ejecutores (Claude Code, Hermes), puertas + notario + deshacer, modelos por etapa, CLI `hseo` con tres niveles y guardia, plugin (Telegram, bucle, comandos, foto en el prompt), cartas de los perfiles, `instalar.sh` | ✅ |
| F2 | Herramientas de datos por cliente (auditoría, demanda y enlaces de Bing, sitemaps de la competencia, Brave, ChatGPT, Search Console, bots de IA) y skills de etapa | ✅ |
| F3 | Publicación: `repo-pr`, `wordpress`, `entrega`, política «antes de publicar», `cambios.jsonl` | ✅ · analítica GA4 y Plausible: pendiente |
| F4 | Encargado por web (perfil, guardia, wiki, tema de Telegram, tareas periódicas), revisión mecánica en puertas | ✅ |
| F5 | Telemetría (`metricas.db`, resumen 28/28, «página 2», antes/después) y pestaña «SEO» del panel (solo lectura) | ✅ |
| F6 | Instalación en el Hermes del VPS y migración de desarrollomcp | ✅ 14-11 |
| v2 · Entrega 1 | Asegurar, limpiar, corregir, saber (ver abajo) | ✅ 15-11 |
| v2 · Entrega 2 | Memoria de la web sin modelo, tandas con control y veredicto, autoridad y presencia | ✅ 15-11 |
| v2 · Entrega 3 | Correo (buzón único en Cloudflare, botones con código) y aterrizaje guiado | ✅ 15-11 |
| v2 · Entrega 4 | Visibilidad en IA mensual, cuaderno del método y costes, novedades y puerta `mejora` | ✅ 15-11 |

## v2 · Entrega 1 (15-11-2026)
- **Asegurar:** `copia.sh` (copia diaria cifrada a R2, comprobada al subir), `latido/` (Worker de Cloudflare que avisa
  por Telegram desde fuera; el servidor reinicia el gateway una vez antes), `instalar.sh` por versión y commit +
  `volver.sh` (ensayado en vivo en los dos sentidos).
- **Limpiar:** fuera Jev; el panel no decide; con un aviso grave no se aprueba (`decidir-local --forzar MOTIVO`).
- **Ruido:** los informes no abren puerta; sin lanzamientos duplicados; máximo 3 decisiones por web; sin recordatorios.
- **Corregir:** una vuelta automática a redactar cuando la verificación pide cambios (`si_cambios`); crons
  reconciliados por nombre (reinstalar no cambia ids); despliegues fuera del cgroup del gateway; el resultado del
  despliegue contesta a la puerta (y con modo liga la reabre).
- **Saber:** estado real por turno (`pre_llm_call`) para el encargado y la coordinadora; parte semanal sin modelo
  (lunes 10:30) con hasta 3 propuestas y «haz la N» (`hseo propuesta`); datos con país, dispositivo, posición
  ponderada, `bajo_ctr` y marca; `prepara: ["resumen"]` (las cifras las pone el código).
- **Vigilar:** vigilancia sin modelo por web (`hseo_vigilancia`, cada 5 min: un intento de arreglo y aviso solo si
  sigue; probada en vivo) y salud del servidor fuera de Hermes (`hseo_sistema revisar` en el crontab; `avisos` en un
  cron sin IA). Fuera el vigía con modelo.
- **Coordinar:** `hseo preguntar|ordenar <web>` (sesión continua «coordinador» del encargado, registrada).
- **Guardia del encargado:** herramientas de una lista cerrada (matcher `.*`), sin aprobaciones, `--brief web otra`
  ya no engaña.

## v2 · Entrega 2 (15-11-2026)
- **Memoria de la web sin modelo** (`hseo_wiki`): páginas fijas `negocio`, `mapa-tematico`, `linea-base`,
  `decisiones`, `correcciones` y `cambios-y-veredictos`, escritas en su momento (configuración, cierre de pipelines con
  «memoria», firma de cada puerta, publicación) e idempotentes; cada etapa recibe «## Memoria que te toca».
  `hseo wiki sembrar <web>`.
- **Tandas** (`hseo_tandas`, `hseo tanda …`): candidatas por código con control, ≤4 páginas, ≤40 % de impresiones en
  ventana, una página no se toca por otro lado; veredicto diario sin modelo (funcionó / no funcionó / no se puede saber;
  si empeoró, puerta para volver atrás). El parte propone la tanda siguiente.
- **Autoridad y presencia** (`hseo_autoridad`, pipeline `autoridad`, sustituye a difusión): dónde citan las IA y los
  buscadores a otros y no a la web; ≤4 gestiones; puerta «Todas / Solo algunas / No»; las tuyas en el parte hasta
  `hseo gestion hecha`. Cron mensual (día 2).

## v2 · Entrega 3 (15-11-2026)
- **Correo** (`correo/` Worker `hermes-correo` + `hseo_correo`): un buzón (`hermes_seo@leonbohorquez.dev`, regla de
  Email Routing al Worker) y envío desde el subdominio `seo.leonbohorquez.dev` (Email Sending, Reply-To al buzón). Solo
  entra lo auténtico (primera `Authentication-Results` de `mx.cloudflare.net` con `dmarc=pass`) y no automático. Cada
  web tiene un contacto único (`hseo contacto <web> <correo> --canal correo|ambos|telegram`); un correo auténtico desde
  él lo deja comprobado. Puertas con texto legible y botones `mailto:` con un código de un solo uso por opción: decide
  el código (remitente de esa web, puerta suya, contenido sin cambios), con confirmación y DESHACER (30 min); un «sí»
  suelto o el texto libre van al encargado (sesión «correo»), que contesta en el hilo. Parte, incidencias y resultados
  también por correo. Probado en vivo el 15-11 (entrega, respuesta del encargado, descartar por botón).
- **Aterrizaje guiado** (`hseo_aterrizaje`, `hseo aterrizaje …`): 10 pasos que se comprueban solos; ningún cron arranca
  sin su acceso comprobado (las webs anteriores, «legado», no cambian); con los mínimos (1, 2, 3, 5) se lanza la línea
  base una vez y al cerrarla la estrategia; la vigilancia lo vuelve a comprobar cada 30 min y cuenta los cambios.
  `alta` pasa a informe. Claves solo por terminal (`hseo secreto guardar`).

## v2 · Entrega 4 (15-11-2026)
- **Visibilidad en IA:** `chatgpt-busca` distingue sin saldo (para, código 3) de ritmo (espera Retry-After) y
  `--reanudar` solo pregunta lo que falta; `hseo ia resumen` (sin modelo): cita y mención por motor con intervalo de
  Wilson y «sube/baja» solo si no se solapan. Mensual por defecto.
- **Cuaderno del método** (`hseo cuaderno apuntar`, cron de la coordinadora lunes 07:00, sin mensaje): fallos por etapa,
  «la verificación pidió cambios», puertas y horas hasta decidir, incidencias, correos, coste por web y por perfil;
  solo método, en la wiki global (`concepts/metodo-cifras.md`).
- **Estar al día** (`hseo novedad …`, cron de la coordinadora día 3 09:00, con modelo): versiones sin fetch ni canary;
  lo que sube clics o citas llega como puerta «🆕 adoptar» del sistema (≤3 al mes; aprobar solo lo apunta); lo demás,
  a `novedades-descartadas.md`. Nunca actualiza ni instala.
- **Mejoras del plugin** (`hseo mejora proponer <rama>`): pruebas en verde, nada que toque lo que vigila al sistema ni
  pida reinicio, ≤3 al mes → puerta «⬆️ mejora»; aprobarla instala esa versión a una carpeta nueva (vuelta: volver.sh).
- Las puertas del sistema van al coordinador (cliente `__cartera__`, tema 📊 Cartera).

## Cómo se deshace cada cosa
| Qué | Cómo |
|---|---|
| Código del plugin | `bash ~/.hermes/hermes-seo/actual/volver.sh` (a la instalación anterior) o `volver.sh <carpeta>` |
| Crons y config de los perfiles | `volver.sh … --config ~/backups-hermes-seo/previo-v2-*.tgz` |
| Datos de las webs | copia diaria en R2 (`hermes-copias`, clave en `~/.config/hermes-seo/copia.key` y en el Mac) |
| Latido externo | `wrangler delete` del Worker `hermes-latido` y quitar la línea del crontab |
| Salud del servidor | quitar la línea `hseo_sistema.py revisar` del crontab y el cron `hseo-sistema` |
| Correo | quitar la regla «hermes-seo buzón» de Email Routing, el subdominio de envío y el Worker `hermes-correo`; `contacto.canal = telegram` |
| Publicaciones | no se deshacen solas: se revierte el PR (`hseo lanzar <web> cambio-seo --param que="Revertir el PR #N"`) |

## 15-11, tarde: puesta en marcha sin esperar

En DesarrolloMCP se lanzó a mano lo que iba a esperar a su fecha: datos, métricas, parte, cuaderno, novedades,
visibilidad en IA y autoridad. Aterrizaje probado con una web de laboratorio (borrada): con 0 pasos solo arranca la
vigilancia; sin Search Console no hay línea base; `omitir` solo admite 6, 7 y 8. Esta nota llegó por la puerta «mejora».

## 15-11, noche: primeras decisiones por correo y paso a solo correo

- Tres decisiones reales de Andrés por correo, todas publicadas (lección 04, #103 y la gestión de cifras del curso).
- Correo: asunto único por puerta, con fecha y hora en la zona de la web (con el mismo asunto, Gmail juntaba la puerta
  nueva con las viejas). Un código de una puerta ya sustituida contesta cuál vale. El tope diario (10) solo cuenta los
  textos libres: antes descartó en silencio un PUBLICAR válido.
- Pruebas negativas en vivo: remitente ajeno auténtico → «remitente desconocido»; contenido cambiado tras el correo →
  no decide y se reenvía. El From falsificado no se pudo enviar en vivo (Cloudflare lo rechaza, error 10202, y el puerto
  25 de salida está cerrado); lo cubre `autentico()` del Worker y su prueba.
- DesarrolloMCP pasa a `contacto.canal = correo` (`hseo_correo.py contacto <web> <correo> --canal correo`; para volver,
  `--canal ambos`). El tema de Telegram y `/seo_puertas` quedan de reserva.
- Queda por ver: una semana sin intervenir (cuaderno, métricas y parte del lunes) y un artículo de punta a punta.

## 16-11: primera alta real (HearMyTour) y webs que publican por su propio MCP

Prueba de punta a punta hablando con la coordinadora por Telegram. Fallos encontrados y arreglados:
- `hseo alta` ya lo hace todo con la aprobación: la web, su encargado (`encargado.sh crear`), la lista de 10 pasos y,
  con `--correo`, el contacto con su correo de confirmación. Antes la coordinadora no creaba el encargado («es
  instalación») y el alta se quedaba a medias. `--idiomas en,es` (el primero es el principal; nuevo campo `idiomas`).
- La plantilla no traía `negocio.conversion`, que el paso 1 exige. `hseo preguntas <web>` guarda las preguntas para la
  IA donde las leen las herramientas y el paso 8. Bing solo cuenta como conectado con su clave.
- `poner_contacto` conserva la comprobación si la dirección no cambia (antes la borraba).
- La carta de la coordinadora: mirar la web antes de preguntar, preguntar la analítica (no deducirla del HTML),
  conversión aparte del objetivo, no narrar mientras trabaja. Las skills que Hermes escriba sola en el perfil principal
  piden aprobación (`skills.write_approval`).
- Adaptador de publicación `mcp` y `hseo_mcp.py`: acceso por auth.md (`service_auth`: código de 6 cifras que aprueba
  una persona con acceso al panel; la aserción renueva el token 90 días), lectura solo con herramientas de lectura, y
  publicación del artículo con sus traducciones enlazadas al aprobarse la puerta. Pruebas: `tests/mcp.sh`.
- Segunda vuelta con la coordinadora (16-11, mañana): la recogida diaria de una web nueva esperaba al paso 5 (datos de
  Search Console), que solo trae esa misma recogida: nunca arrancaba. Ahora arranca en cuanto hay alguna fuente. El
  paso 5 distingue «el acceso funciona, Google aún no tiene datos» de un fallo real. `hseo config` vuelve a comprobar
  la lista de pasos. La carta: varios idiomas ya es un ajuste (`idiomas`); no prometer tareas periódicas que no existen.
  En Telegram, sin comentarios intermedios del modelo (`display.interim_assistant_messages false`).
- Contacto con etiqueta (`nombre+web@gmail.com`, para una segunda web de la misma persona): Gmail responde siempre desde
  la dirección principal. Ahora la web de un correo entrante sale del hilo (In-Reply-To frente a `enviados.jsonl`), del
  código de la puerta o de la dirección exacta; la identidad que decide es la dirección guardada de esa web.
- La lista de pasos de una web nueva no se volvía a comprobar sola: un paso que depende del tiempo (los primeros
  datos de Google) no se cerraba nunca, ni se lanzaban la línea base y la estrategia. Ahora la recogida diaria la
  comprueba (`hseo_datos.avanzar_aterrizaje`) y avisa por correo al contacto de lo que avanza.
- Insistir hasta terminar un alta (petición de Andrés): tarea diaria `hseo-aterrizaje` (10:00, solo mientras dure el
  alta) que pide a la persona lo que le falta por el canal de la web, como mucho una vez al día y solo lo suyo (no lo
  que es esperar); y en cada turno la coordinadora ve «LE TOCA A LA PERSONA» y lo recuerda al final de su respuesta.
- Lo omitido del alta (pasos 6-8) queda «aplazado»: no se pide a diario, pero sale en el parte de los lunes con cómo
  hacerlo y en el estado de la coordinadora; se sigue comprobando y se cierra solo cuando se hace (antes, omitir un
  paso lo olvidaba para siempre: Bing en HearMyTour).
- Comprobación final (16-11, primera prueba de artículo en HearMyTour): «preparar» decía haber aplicado los cambios
  obligatorios de la segunda verificación, pero la versión inglesa seguía con la frase que había que quitar. Nueva
  etapa `comprobar` (skill `comprobar-cambios`, `seo-verificador`) al final de `articulo` y `actualizacion`: comprueba
  cada cambio obligatorio en cada versión (principal y traducciones); si falta algo vuelve una vez a `preparar` (contador
  propio por etapa); si todo está, el CAMBIOS de la verificación deja de ser aviso grave. Las pipelines propias de
  DesarrolloMCP (`extensiones/pipelines`) no la tienen aún.

## 16-11 noche: herencia de pipelines y redacción con Hermes (0.1.0-bc80237)

- Pipelines de una web con `hereda` + `cambia`/`añade`/`quita` (ver `hseo_pipelines.py`). Las 3 de DesarrolloMCP que adaptaban
  una del plugin ya heredan (comprobado que el resultado es idéntico al de antes). Deshacer: copiar
  `~/backups-hermes-seo/pipelines-dmcp-pre-herencia-20261116/*.json` a `clientes/desarrollomcp/extensiones/pipelines/`.
- `redactar` (articulo, actualizacion) y `aplicar-cambio` (cambio-seo) con ejecutor `hermes`: Opus por el perfil `seo-redactor`.
  Prueba de coste: créditos de uso desactivados, 0,00 € tras la llamada.
- HearMyTour: A y B publicados por MCP en dos idiomas a partir de un PUBLICAR por correo cada uno.

## 17-11: escribir es igual en todas las webs (0.1.0-17e99f4)

Principio (Andrés): el plugin tiene un solo objetivo para todos los proyectos; las pipelines cambian por tipo de trabajo,
no por web. Lo único que cambia entre webs es **cómo se lleva el texto revisado a su sitio**:
- `capacidades.publicacion.preparar` {skill, ejecutor, max_runtime}: sustituye la etapa «preparar» de las pipelines del
  plugin para esa web (DesarrolloMCP: `dmcp-abrir-pr` con Claude Code: worktree, MDX, componentes, comprobaciones, PR).
- `capacidades.publicacion.guias`: ficheros o URL de voz y estilo que se leen antes de escribir (salen en el contexto).
- `capacidades.publicacion.reglas`: reglas de formato del texto (ya existía).
- Redactar: siempre la skill del plugin con Hermes y Opus; solo texto, los gráficos como `[GRÁFICO: …]`.
- `cambio-seo` acaba como los demás (preparar + comprobar). `comprobar-cambios`, con PR, comprueba la fidelidad: lo que
  va al repo no añade afirmaciones al borrador revisado.
- DesarrolloMCP: fuera sus copias de `articulo`, `actualizacion` y `cambio-seo` y las skills `dmcp-redactar` y
  `dmcp-aplicar-cambio`; `caso`, `temario` y `uso-escribir` redactan con Hermes y llevan al repo con `dmcp-abrir-pr`.
  Copia previa: `~/backups-hermes-seo/dmcp-homogeneo-20261117/` (`extensiones-y-cliente.tgz` + `retirado/`).
- Prueba en vivo: `actualizacion-desarrollomcp-com-blog-mcp-vs-ap-ced5` (/blog/mcp-vs-api-rest-function-calling).

### 17-11, mediodía: la carpeta de trabajo se quita al publicar, en el plugin
Al publicar, el worktree del encargo se quedaba: el plugin dejaba esa limpieza al script de despliegue de cada web y
el de DesarrolloMCP lo buscaba por el slug del artículo, no por el encargo (quedaron 5 carpetas de PR ya fusionados).
Ahora, cuando el despliegue termina bien (`_resultado_despliegue`), el plugin llama a
`limpiar_worktree(..., publicado=True)`: igual para todas las webs con repo, sin mirar el remoto (la rama puede estar
borrada o reescrita al fusionar), nunca con cambios sin guardar, y borra también la rama local `hermes/…`.

### 17-11 (noche) / 18-11: retirar páginas publicadas, con su puerta
Andrés pidió quitar los dos artículos que hizo Hermes en HearMyTour y la coordinadora contestó que no se podía (el
sistema solo sabía publicar). Ahora es igual en todas las webs:
- `hseo retirar <web> <url>… [--motivo T]` (coordinadora o encargado, nivel «sola»: solo pide). Comprueba que son de
  esa web y que están publicadas.
- **MCP o WordPress:** abre la puerta `retirar` (🗑 Retirar / ↩️ Dejarlas), que llega por correo o Telegram como
  todas. Al aprobarla (con la ventana para deshacer), el notario las despublica: MCP con
  `capacidades.publicacion.retirar` `{buscar, herramienta, args}` (p. ej. `articulos` → `despublicar_articulo`
  `{"articulo": "{id}", "confirmar": true}`), WordPress pasándolas a borrador. Si alguna ya no está publicada, no se
  toca nada. Queda en `cambios.jsonl` (clase `retirada`) y en la wiki.
- **Repo y PR:** lanza un `cambio-seo` que prepara el PR que las quita; esa es la decisión.
- **Sin forma de publicar:** se dice que es a mano.
Cartas de la coordinadora y del encargado: nunca contestar que no se puede; usar `hseo retirar` con cada idioma.

## 23-11: auditoría con cuatro agentes y primeros arreglos (0.1.0-92b1db5)

Auditoría de código, seguridad, operación y eficacia SEO. Lo arreglado ese día:

- **Botones del correo.** El botón repite «VERBO código» en asunto y cuerpo; se casaba el asunto y «lo añadido» era el
  cuerpo entero con el código dentro («Solo algunas: 2» aprobaba gestiones con los dígitos del código; «Cambios» nunca
  preguntaba qué cambiar). Ahora se busca primero en el cuerpo, se quitan los textos de ejemplo, «algunas» solo admite
  números de la lista (`PU.seleccion`, comprobado al decidir) y un código en un correo citado sin «>» no decide.
- **Bucle de puertas.** Cada puerta va aislada (`_una`): una que falla no deja sin correo ni firma a las demás. El
  notario pasa a «error» también con excepciones inesperadas (antes reintentaba cada 5 s).
- **Consultar no envía.** `hseo parte <web>` enseña el último parte; `--no-guardar` es la vista previa; `--enviar` lo
  genera y lo envía (solo el cron, y una vez al día: rehacerlo cambia los códigos del correo). `hseo vigilancia <web>`
  lista las incidencias vivas; `--ciclo` es el del cron. La guardia no deja esas opciones a los agentes.
- **Incidencias.** Una incidencia viva se recuerda cada 24 h. Cualquier herramienta que falla dos recogidas seguidas
  es incidencia (`recogida`). El parte abre con lo que sigue roto y no propone sobre datos parados.
- **Parte.** Embudo de la web antes que Google; sin porcentaje si el periodo anterior está incompleto. Propuestas: nada
  de búsquedas con menos de 28 días de datos («arranque»), 50 impresiones mínimas en «página dos», sin marca, una por
  página, título solo en primera página y con ≥3 clics de ganancia, y la clase nueva «consulta objetivo lejos del top 20».
- **Lo aprobado es lo que se ejecuta.** La huella de la puerta cubre texto, `publicacion.json`, borrador y traducciones
  y el commit del PR; se recomprueba al firmar (si cambió, se reabre y se reenvía) y viaja al despliegue en
  `HSEO_PR_SHA`. `tipo` y `al_aprobar` salen de la pipeline, no de `encargo.json`. `instalar:` solo en la puerta de
  mejoras del sistema. Más bloqueos de lectura y escritura en el ejecutor de Claude Code.

**Pendiente de la auditoría (no hecho):**
- Separar el notario, las puertas, los aprobadores y las credenciales de publicación en otro usuario Unix. Hoy todo
  corre como el mismo usuario que los agentes: la puerta protege de errores, no de un agente desviado. Los bloqueos del
  ejecutor son una lista negra y `Bash(cat:*)` los salta.
- Guardar los códigos de las puertas como hash; token MCP de solo lectura para los agentes.
- Que el radar y las métricas lleguen a la persona (hoy acaban en «hecho» sin enviarse) y que el parte use sus propuestas.
- Embudo de DesarrolloMCP en el parte (se perdió en la migración); veredicto de los cambios sueltos a los 28 días;
  cerrar las tandas cuyo encargo se descarta; `cambios.jsonl` al terminar el despliegue y no al lanzarlo.
- Respaldo de proveedor en los perfiles `seo-*`; vigilancia de la entrada del correo; ensayo de restauración de la copia.
- Puerta de «tema y ángulo» tras investigar y freno de coste cuando el techo es bajo; `negocio.producto` obligatorio.

## 02-12: la IA de Google según Search Console (`hseo ia google`)

Desde el 01-12, el informe «Funciones de IA generativa» de Search Console (AI Overviews y AI Mode) da clics, impresiones
y CTR. La API no lo expone: `searchanalytics.query` no tiene `type` para IA y `searchAppearance` no la distingue
(comprobado el 02-12 con DesarrolloMCP: solo `PRODUCT_SNIPPETS`). Por eso se importa la exportación del panel:

- `hseo ia google <web> importar <export.zip>`: lee los CSV (español o inglés; días, páginas, países, dispositivos) y
  guarda `datos/ia-google/<desde>_<hasta>.json`. Sin CSV de días, pide `--desde/--hasta`.
- `hseo ia google <web>`: último periodo, la búsqueda normal en esos días (de `metricas.db`), el periodo anterior del
  mismo largo y las páginas que la IA enseña ≥100 veces con menos de un 0,5 % de clic.
- El parte lleva una línea «🤖 IA de Google…» y, si la web tiene Search Console y no hay periodo de los últimos 35 días,
  pide la exportación en «Falta:». La coordinadora importa el .zip que le llegue por Telegram (carta).
- Pendiente: la «cuota de impresiones» por grupos de consultas (Insights) aún no sale en nuestras propiedades; cuando
  salga, ver si la exportación la incluye.

## 02-12: vigencia del contenido (`hseo vigencia`, pipeline y skill `vigencia`)

Petición de Andrés para isabellobato.es: revisar cada día una pieza (publicada o borrador) contra fuentes de hoy, sobre
todo medicamentos y desabastecimiento; las recomendaciones van **solo por correo** a la autora y decide ella (sin puerta,
el texto no se toca). Código sin modelo: inventario por el MCP (`content_list` de las colecciones de
`capacidades.publicacion.seo`), foto diaria de problemas de suministro de la AEMPS (CIMA `psuministro?practiv1=`) para
`vigencia.farmacos`, elección de la pieza del día (desabastecimiento: semanal o al día siguiente de un cambio en la
AEMPS; luego nunca revisadas, publicadas antes; luego la más antigua) y correo con `encolar(..., para=vigencia.correo)`
solo si `vigencia.json` trae `recomendaciones > 0`. Se activa con `crons.vigencia` (cron `vigencia dia`). La etapa
(`seo-investigador`) recibe `datos-vigencia.json` (`prepara: ["vigencia"]`); el gancho es `"al_terminar": "vigencia"`.

## 03-12: etapas cortadas, registro de cambios de Google y controles de IA en la auditoría

- **Etapa cortada.** Si el proceso de una etapa muere antes de que `etapa.sh` apunte nada (un reinicio del gateway,
  una caída), la tarjeta se rinde (`gave_up`) y el encargo se quedaba «en curso» sin que nadie lo retomara: solo
  salía a las 12 h como «no avanza», sin arreglo. Pasó el 02-12 con dos artículos, al reiniciar el gateway para
  instalar el plugin. Ahora la vigilancia mira el tablero (una llamada por web y ciclo, solo si hay encargos en
  curso): tarjeta `blocked` con `gave_up` → incidencia «parada» con arreglo `reintentar`, en el ciclo siguiente.
  Un bloqueo puesto a propósito (sin `gave_up`) no se toca. Sigue valiendo «una vez por etapa».
- **Registro de cambios de la documentación de Google** (`hseo_google.py docs`, `google/documentacion.json`): se lee
  la página https://developers.google.com/search/updates (su RSS va con días de retraso) y `hseo novedad recoger`
  lo entrega en `google_docs` (45 días: fecha, título, qué, por qué, enlaces). El repaso mensual del 03-12 citó un
  cambio de Google «del 7 de noviembre» que no existe: la búsqueda web del perfil fallaba y el modelo rellenó de
  memoria. El aviso del cron ahora dice: de Google, solo lo que venga en `google_docs`; si algo falla, se dice.
- **Auditoría** (`auditoria-web`): avisa de `nosnippet` / `max-snippet:0` en una URL del sitemap y de los bots de
  buscadores o de IA con toda la web cerrada en `robots.txt` (Googlebot, Google-Extended, Bingbot, OAI-SearchBot,
  ChatGPT-User, GPTBot, Claude-SearchBot, Claude-User, ClaudeBot, PerplexityBot). Sale de la página nueva de Google
  sobre los controles de su IA. El control «IA generativa de la Búsqueda» de Search Console no tiene API: la
  revisión mensual lo deja en «Lo que no sabemos» hasta que la persona lo confirme.
- **Pendiente:** los perfiles no tienen `web.backend`; Hermes cae en `openai-native`, que solo funciona con el
  proveedor `openai-codex`, y `web_extract` no existe. Las etapas de investigación usan el MCP `exa`, así que solo
  afecta a los crons con modelo del perfil principal.
- **Preparación bloqueada (03-12, tarde).** Si la preparación deja `"error": "BLOQUEADO…"` en `publicacion.json` (lo
  pendiente pide reescribir y ella no puede añadir afirmaciones sin verificar), la comprobación ya no la devuelve a
  «preparar», que se bloquearía igual: vuelve a la etapa `puerta.rehacer` (redactar), una vez (`vueltas_bloqueo`),
  con lo que dejó dicho la preparación y la orden de aplicar `verificacion.md` y `lectura.md`. Caso real: el
  artículo de OAuth de DesarrolloMCP, con 5 cambios de verificación y los de lectura sin aplicar.
- **Puerta de publicar sin nada que publicar (03-12, tarde).** En ese mismo artículo la segunda comprobación aprobó
  (solo mira los cambios de la verificación) y se abrió la puerta sin avisos graves, con `publicacion.json` en
  `BLOQUEADO` y sin PR. Ahora: un `error` en `publicacion.json` es aviso grave (`preparacion-error`) y la vuelta a
  redactar por bloqueo se da también cuando la comprobación aprueba.
- **No instalar con etapas en marcha (03-12, tarde).** `instalar.sh` reescribe el plugin y la configuración de los
  perfiles; hacerlo con una redacción viva la dejó sin resultado (la tarjeta se bloqueó con «el JSON final no trae
  outcome» y la sesión del redactor siguió sola). Ahora el instalador se niega (código 3) si algún encargo tiene un
  cerrojo `.estado/lock/pid` vivo; `--forzar` lo salta.

## 04-12: portada obligatoria en las piezas nuevas

- `capacidades.publicacion.portada` = `{estilo, subir: {herramienta, args}}` (`subir`, solo con adaptador `mcp`). El
  sistema no genera imágenes: «preparar» deja `portada.md` (escena, qué lleva el color de la marca, texto alternativo
  por idioma) y `portada_alt` en `publicacion.json`.
- La puerta de un artículo nuevo nace con el aviso grave `portada-falta` («Portada: falta») y no se puede aprobar.
- `hseo portada <web> <encargo> <imagen>` (JPG, PNG o WebP, hasta 5 MB) la deja en la carpeta del encargo; si la puerta
  está abierta, se revisa de nuevo (`hseo_puertas.refrescar`) y se vuelve a enviar con sus opciones de ahora.
- Al publicar por MCP se sube a la pieza principal tras guardarla. Si la web la rechaza, el artículo queda publicado y
  el resultado lo dice. La imagen entra en la huella del correo: cambiarla después del correo reabre la puerta.

## 08-12: vídeos prácticos de una pieza (primer tramo, sin instalar)

- `capacidades.video` = `{estilo, duracion, pantalla, marca, guias: [], siglas: []}`: la web puede pedir vídeos
  (pantalla grabada con voz en off) de sus piezas. Sale en `contexto-cliente.md` como línea «Vídeo».
- Pipeline `video` (`--param pieza=…`): `guion` (skill `guion-video`, redactor) → `verificar-guion` (skill
  `verificar-guion-video`; con cambios vuelve al guion una vez) → puerta `decision` con el guion. Aprobarla lanza
  `video-producir`. No cuenta como pieza nueva.
- Pipeline `video-producir`: antes de la etapa, el código corta el guion aprobado en `voz/toma-NN.txt` y
  `voz/indice.json` (`prepara: voz-textos`, `hseo_video.py`; también `hseo video textos <web> <encargo>`); la etapa
  `paquete` (skill `paquete-video`) deja `video.json`, `tomas.json`, `entorno.json` y `paquete.md`, con los nombres
  que acordó Claqueta el 08-12 (su referencia será `docs/PAQUETE.md` de Claqueta; ella genera la hoja de montaje con
  `claqueta-encargo importar`). La entrega vuelve con `entrega.json` (`estado` ok|revisar|fallo y `ficheros`). Acaba sin puerta.
- Voz (08-12): `capacidades.video.voz` = `{perfil, servidor, url, generar, estado, args}`. El servicio de voz es un
  MCP conectado a un perfil de Hermes (`seo-voz`, que no hace etapas); `hseo video voz <web> <encargo> [--tomas]` y el
  paso previo de `paquete` generan `voz/toma-NN.mp3`, una llamada por toma. `voz/audios.json` evita pagar dos veces lo
  ya generado con el mismo texto. Probado en vivo con Artlist desde el VPS.
- Falta: llevar el paquete
  al ordenador que graba, recibir la entrega (MP4, subtítulos, capítulos) y la puerta de publicar el vídeo.
- Pruebas: `tests/video.sh`.

## 14-12: tanda 0 del plan de mejoras (rama `mejoras-tanda0`, SIN instalar)

Plan completo en `docs/plan-mejoras-2026-12/PLAN.md`. Esta tanda arregla lo que daba datos o avisos falsos:

- **Visibilidad en IA, método 2** (`hseo_ia.py`, `*-busca`): la mención se busca en la prosa sin URL y con límites de
  palabra; la cita, por host exacto; competidores por nombre o host; cifras por pregunta («x de 15») y acuerdo entre
  repeticiones; Brave aparte (`brave`: top 3, 10 y 20); ronda con filas fallidas = «incompleta»; «no comparable»
  también si cambia la vía, el país o el idioma. La cifra antigua queda en `menciona_metodo1`. El número escrito
  delante de cada pregunta es su id y no se renumera (`hseo preguntas <web> añadir|listar`). `claude-busca` tiene
  `--reanudar` y se para al primer fallo de cuota. Los ficheros de rondas antiguas se leen sin migrar.
- **Tandas, método 2** (`hseo_tandas.py`): Poisson exacta, mínimos de 5 clics esperados y 200 impresiones, medida por
  clics en `contenido` y `enlaces`, control «resto de la web» si el grupo de control tiene menos de 20 clics, una sola
  ampliación de ventana. Las tandas creadas antes (T1-T3) dan los dos resultados, antiguo y nuevo, etiquetados. Una
  tanda cuyo encargo se descarta se cierra sola.
- **Freno de Google**: `tanda lanzar` se rechaza con una actualización anunciada, en curso o terminada hace menos de
  7 días (salvo `--forzar "<motivo>"`, que pide aprobación de la persona); el parte no propone cambios de búsqueda
  mientras tanto ni toca páginas que suben (≥ +50 % y ≥ +5 clics).
- **Cuánto no se ve**: `guardar-gsc` marca el corte a 100 filas; el parte dice qué parte de las impresiones cubren las
  consultas visibles. `hseo propuesta` admite una referencia estable (`p-xxxxxx`).
- **Despliegue comprobado** (`hseo_publicacion.comprobar_publicado`): el silencio de 2 h ya no es «falló», es «sin
  confirmar» (se vuelve a mirar cada 30 min hasta 72 h). `cambios.jsonl` se escribe al terminar el despliegue.
- **Cuota**: `executors/hermes.sh` también escribe `cuota.json`; `seo-estacion` pasa a Haiku (`seo.json →
  modelo_estacion`, `"-"` lo deja como esté); crons mensuales escalonados por web con el valor `"auto"`.
- **Pequeños**: `hseo seguir` no salta con una puerta ya cerrada; `x-guardados.js` lee la página nueva de X (sin probar
  contra X); contadores de intervenciones y avisos (`hseo cuaderno contadores`).

Al instalar (con todo parado y reiniciando el gateway): poner `marca` (alias) e `ia.competidores` con nombre y dominio
en los cuatro `cliente.json`; revisar que ningún `preguntas-decision.md` tenga números repetidos; decidir los días de
`visibilidad-ia` y `revision-mensual` por web; regla de Email Routing para que `hermes@seo…` también reciba.

Sin verificar: nada se ha probado en el servidor ni contra servicios reales, salvo el recuento de IA sobre las rondas
reales del 01-12 (copiadas): las cifras de cita no cambian y Platzi aparece citado en 24 de 30 respuestas de Claude.

## 15-12: tanda 1 del plan de mejoras (rama `mejoras-tanda1`, SIN instalar)

- **Piezas que cierran** (`hseo_etapa.py`, `hseo_encargos.py`, `hseo_puertas.py`, pipelines `articulo` y
  `actualizacion`): la investigación deja `ficha.json` (lector, qué se explica, qué se enlaza; el tope lo pone el código
  desde `capacidades.publicacion.limites`); orden nuevo redactar → revisar-lectura → verificar; al acabar verificar se
  decide con todo junto (verificación, obligatorios de lectura, tope contado por código, pendientes del redactor y
  chequeo sin modelo) y hay UNA reescritura, con las rutas de los informes enteros. Contador único `reescrituras`
  (tope 2 redacciones). Si no cierra, puerta `no-converge` con salidas (subir el tope, enlazar en vez de explicar, solo
  lo de verificación, otra cosa, descartar); la decisión se apunta en la ficha y da una vuelta nueva, igual que «cambios»
  en la puerta de publicar. Los informes llevan `OBLIGATORIOS: N` arriba; el redactor deja `cambios-aplicados.md` con
  `PENDIENTES: N`. Los encargos ya lanzados conservan su orden. En el correo, las salidas nuevas van como `ELEGIR <código>`.
- **Hechos de la web** (`hseo_hechos.py`, `clientes/<web>/hechos.json`, `hseo hechos <web> [poner|quitar]`; fijar uno
  pide aprobación): la página de wiki `hechos` se genera de ahí y las etapas la reciben. **Chequeo sin modelo**
  (`hseo_texto.py`, `hseo texto <fichero> --web <web>`): palabras (regla única), tope, `draft`, enlaces, cifras sin
  fuente, frases de máquina, cifras retiradas y demostración. En el flujo deja `chequeo.json` y solo obligan a
  reescribir la cifra retirada y la demostración que falta (`capacidades.publicacion.demostracion: true`).
- **Instalar sin cortar** (`hseo_quieto.py`, `hseo quieto [--esperar N]`): tarjetas, cerrojos, despliegues, rondas de IA,
  crons con modelo. `instalar.sh` lo usa (código 3) y deja `instalaciones.jsonl`. La vigilancia da una etapa por colgada
  a `max_runtime` × 1,5 sin señales; una tarjeta `blocked` sin fallo apuntado se reintenta a los 15 min; los cortes por
  reinicio o instalación (`cortes.jsonl`) no gastan reintento (máximo 2 por etapa).

Al instalar: `limites` de DesarrolloMCP (`{"palabras": 1800, "margen": 2000}`); sembrar `hechos.json` de cada web; mover
`revisar-lectura` delante de `verificar` en las pipelines propias `caso`, `temario` y `uso-escribir` y dar a sus skills
`dmcp-*` el párrafo de reescritura. Pendiente: `volver.sh` no consulta `quieto`; la segunda vuelta de `comprobar` sigue
yendo a la puerta de publicar con aviso grave. Sin verificar en el servidor: `gateway-starts.log`, el esquema de
`cron/executions.db` y los campos de `kanban list --json` en Hermes 1.0.2; nada probado con un modelo real.

## 15-12: política «solo observación»
`politicas.solo_observar: true` (commit `0a09d36`): la web solo se mide. El parte no propone (`hseo_parte.generar`), `hseo_pipelines.politicas` rechaza cualquier lanzamiento salvo excepción, y el resumen de la web lo dice. Prueba en `tests/parte.sh`. Primera web: colonia.dev (también con `crons` radar, autoridad y revision-mensual a `null`). Pendiente de decidir: que en este modo el parte calle lo aplazado del alta y el aviso del informe de IA de Google.

## 15-12: tanda 2 del plan de mejoras («ver la web»), en la rama `mejoras-tanda2`, sin instalar
- **Foto diaria y deriva (16), cifras viejas (19), auditoría por gravedad (20):** `hseo_web.py` (`hseo web ver|deriva|cifras|senales|foto|aceptar <web>`), datos en `clientes/<web>/datos/web/` (`<fecha>.json`, `referencia.json`, `hallazgos.json`). Compara con una referencia aceptada, no con ayer. `auditoria-web` ordena por gravedad y `llms.txt` es informativo. Notas: `docs/plan-mejoras-2026-12/tanda2-web.md`.
- **Indexación URL a URL (17):** `hseo_indexacion.py` (`hseo indexacion <web> [ver|mirar <url>|pedida <url>…|revisar]`), estado en `datos/indexacion/estado.json`, lote diario de 20 con espera creciente, plazo de 7 días (`indexacion.plazo_dias`). El cliente MCP de Search Console se sacó de `guardar-gsc` a `herramientas/_comun.py`. Notas: `tanda2-indexacion.md`.
- **Señales y «Necesita atención» (18):** `hseo_senales.py` junta `senales(slug)` de los módulos (FUENTES) con puertas que no se pueden aprobar, encargos en marcha, incidencias, cuota o pausa y lo que el alta espera de la persona. Lo enseñan el estado por turno, la cartera y el parte; la vigilancia convierte lo grave de los módulos en incidencia (clase `senal`: un aviso y recordatorio diario). Orden `hseo atencion <web>`.
- **Crons nuevos sin modelo:** `hseo-indexacion` 06:20 (solo con Search Console) y `hseo-web` 06:40. El guardia deja al encargado leer (`ver`, `deriva`, `cifras`, `mirar`, `pedida`); `web foto` e `indexacion revisar` son del cron y `web aceptar` pide aprobación.
- **Probado:** 47 ficheros de `tests/todo.sh` en verde en el Mac; foto real desde el Mac contra minimodels (26 páginas, 2 s), colonia y HearMyTour, sin graves y con hreflang leído. **Sin probar:** `inspeccionar_url` desde el servidor (solo con un doble), una ventana de espejo, la integración en el VPS.
- **Al instalar:** todo parado; `encargado.sh crons <web>` en las cinco webs para crear las dos tareas; decidir `auditoria.paginas_clave` por web, `auditoria.espejo` (`{"cabecera":"server","contiene":"Netlify"}`) en DesarrolloMCP e isabellobato. La primera `indexacion revisar` da por antiguas las URL que ya estaban: puede salir un aviso por cada página que Google no tenga.
- **Tanda 2 instalada el 15-12 (19:41 UTC, `0.1.0-7c53668` + dos arreglos copiados a mano, ver abajo):** todo parado, crons `hseo-web` y `hseo-indexacion` creados en las cinco webs, `auditoria.espejo` en DesarrolloMCP e isabellobato, gateway y panel reiniciados. Primera foto real: 0 graves y 0 avisos en las cinco. Primer lote de indexación contra Search Console real: minimodels 19 de 20 (Google no conoce `/en/blog/ens-decision-models`), DesarrolloMCP 20 de 20. Dos fallos vistos y arreglados: sin `sitemap.xml` no encontraba el sitemap (ahora prueba los de robots.txt y `sitemap-index.xml`); y un 401 a mitad del lote cuando otro proceso renueva el token (el cliente MCP vuelve a leer el token una vez y repite). colonia tenía un texto en `politicas.antes_de_publicar` que la foto tomaba por una comprobación: vaciado.
