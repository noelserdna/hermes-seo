# C. Datos, parte semanal y experimentos

## 1. Estado actual

- `herramientas/guardar-gsc`: un JSON por día en `datos/gsc/` (totales, consulta×página **con tope de 100 filas**, página, país, dispositivo). No guarda días a cero.
- `hseo_datos.py`: `actualizar()` carga `metricas.db`; `resumen()` da 28 días frente a los 28 anteriores, `pagina_dos` (8-20), `lejos` (>20), `bajo_ctr` (≥100 impresiones), marca y `preguntas()`; `comparar()` da el antes y después de un cambio; `recoger()` lanza cada día GSC y los lunes `enlaces-bing` y `bots-ia`, y cierra las tandas vencidas.
- `hseo_parte.py`: `propuestas()` con catálogo cerrado (`bajo-ctr`, `pagina-dos`, `objetivo-lejos`, `tanda`, `sin-mapa`, `parada`). No propone con menos de 28 días, con Search Console caído, sobre páginas cambiadas hace menos de 28 días ni sobre lo descartado.
- `hseo_tandas.py`: `proponer()` (≥100 impresiones, 21 días, estable, posición 4-20), `limites()` (4 páginas, 40 % de impresiones), `veredicto()` (clics esperados = impresiones después × CTR antes × factor del control; z ≥ 1,64).
- `hseo_google.py`: calendario de `status.search.google.com` (`solapes`, `aviso`, `anunciadas`) y registro de cambios de la documentación. **Solo avisa**: ni `crear()` ni `lanzar()` ni `propuestas()` lo consultan.
- Bing: solo `demanda-bing` (GetRelatedKeywords) y `enlaces-bing`. No se guarda el rendimiento propio en Bing.
- Visitas desde IA: solo HearMyTour (campo `ia` de su MCP). `bots-ia` cuenta bots, no personas.
- No hay canibalización ni consultas que despegan en ningún sitio.

## 2. Mejoras, de más a menos valor

### C1. Veredicto de tandas que sirva con poco tráfico (M)
**Problema.** `veredicto()` exige `min(ia, id_) ≥ 1000` impresiones y `esperados ≥ 10` clics. Con 2-90 clics por web en 28 días, casi todas las tandas acabarán en «no se puede saber». Además, la fórmula solo mide CTR a igual posición: en las jugadas `contenido` y `enlaces` (T3) el efecto esperado es subir de posición, y eso hoy no se mide. Y el factor del control sale de muy pocos clics (`kca` puede ser 1-3): es ruido.
**Cambio** en `hseo_tandas.veredicto()`:
- Jugada `titulo-meta`: fórmula actual. Jugadas `contenido` y `enlaces`: esperados = clics antes × (clics del control después / antes), y se informa también de impresiones y posición antes y después.
- Si el control tiene menos de 20 clics antes, el control pasa a ser «el resto de la web no tratada» y el veredicto lo dice.
- Prueba exacta de Poisson (p ≤ 0,05 a una cola) en vez de z, que falla con esperados pequeños.
- Mínimos: esperados ≥ 5 y ≥ 200 impresiones por lado. Por debajo, «no se puede saber», siempre con «x clics frente a y esperados».
- Si al acabar la ventana no llega al mínimo, se alarga una sola vez al doble (`ventana_ampliada: true`) antes de cerrar.
**Por qué esos umbrales.** Con 5 esperados hacen falta 10 observados para afirmar algo: es el mínimo honesto. Con 10 exigidos no concluiría ninguna tanda.
**Prueba.** `tests/tandas.sh`: tres bases de juguete (CTR sube, posición sube, control pobre), casos de 4 frente a 5 y 11 frente a 5, y la ampliación única.
**Riesgo.** Ampliar la ventana bloquea esas páginas más tiempo. **No hace:** no baja el listón para dar más «funcionó».

### C2. Freno real durante actualizaciones de Google (S)
**Problema.** T3 se lanzó con una actualización anunciada; el aviso existe, pero nada frena.
**Cambio.**
- `hseo_google.freno(hoy)` → `{"frena": bool, "motivo"}`: frena si hay una «en curso» o terminó hace menos de 7 días.
- `hseo_tandas.lanzar()`: `Rechazo` con el motivo si frena; salida con `hseo tanda lanzar … --forzar "<motivo>"`, que queda en la tanda. Con una «anunciada» no se rechaza, pero se guarda `google_al_lanzar` y el veredicto lo cita.
- `hseo_parte.propuestas()`: con freno no ofrece `tanda`, `bajo-ctr` ni `pagina-dos`; el parte dice «Sin propuestas de búsqueda: Google está desplegando X (hipótesis: lo que se mueva puede ser suyo)».
- Página que sube: no se propone tocar una página con ≥ +50 % y ≥ +5 clics frente a los 28 días anteriores (relativo y absoluto, para que 1 → 2 no cuente).
- Veredicto: si la actualización cae en el «después» y no en el «antes», añade `confianza: baja`; la salida no cambia.
**Prueba.** `tests/google.sh` y `tests/tandas.sh` con `HSEO_URL_GOOGLE_ESTADO` apuntando a un fichero: en curso, terminada hace 3 y 10 días, anunciada, `--forzar`.
**No hace:** no frena artículos nuevos ni arreglos técnicos.

### C3. Decir cuánto no se ve (S)
**Problema.** Las filas de consulta×página se cortan a 100 al día y Google oculta las consultas anónimas. Todo lo que se cuenta por consulta sale de una muestra y el parte no lo dice.
**Cambio.** `guardar-gsc` guarda `cortado: true` si llegan 100 filas y pide los totales sin dimensiones (hoy salen de la llamada consulta×página: confirmar qué devuelve el MCP). `resumen()` añade `cobertura_consultas`: impresiones de las filas ÷ impresiones totales. El parte y `metricas.md` lo ponen en «Lo que no sabemos»: «las consultas visibles son el 62 % de las impresiones». De paso: `curva_ctr` dice «propia» con ≥500 clics, pero el código siempre usa la de referencia; corregir la etiqueta.
**Prueba.** `tests/datos.sh` con un día de 100 filas.

### C4. Canibalización medida (M)
**Cambio.** `hseo_datos.canibalizacion(slug, dias=90)` y `hseo datos canibalizacion <web>`; entra en `datos-resumen.json`.
- Marca la consulta si: ≥ máx(30, 0,5 % de las impresiones de la web) en 90 días; dos o más URL con ≥ 20 % de las impresiones cada una; cada URL aparece en ≥ 5 días distintos; posición media conjunta ≥ 4.
- Se salta: una URL con posición ≤ 3 y ≥ 80 % de los clics; consultas de marca; **pares de idioma de la misma página** (HearMyTour y minimodels: `/x` y `/es/x` no compiten; se emparejan por el mapa de idiomas de `cliente.json` o por hreflang guardado).
- Parte: como mucho una línea y una propuesta `canibalizacion` → `cambio-seo` («decidir página principal y enlazar o fusionar»), con las dos URL y sus cifras.
- `comparar()` añade `clics_quitados`: para las consultas de la URL nueva, clics de las demás URL propias antes y después.
**Por qué.** 100 impresiones por consulta es casi toda la web en las pequeñas; 30 en 90 días y 5 días distintos evitan marcar una coincidencia de un día.
**Prueba.** `tests/datos.sh`: caso positivo, dominante, marca, par de idioma y un solo día. `tests/parte.sh`: no repite lo descartado.
**Riesgo.** El tope de 100 filas esconde la segunda URL en webs mayores (depende de C3). **No hace:** no fusiona ni redirige nada solo.

### C5. Consultas que despegan, al radar (S)
**Cambio.** `hseo_datos.despegan(slug)`, dos ventanas de 28 días (exige 56 días de datos; si no, lista vacía con el motivo):
- nueva: 0 antes y ≥ máx(10, 1 % de las impresiones de la web) ahora;
- subida: ×3 con ≥ 15 impresiones ahora;
- larga: 5 o más palabras con ≥ 5 impresiones (las que lanzan los asistentes).
Sale en `datos-resumen.json`; la skill `radar` lo lee en el paso 3, junto a `preguntas`. Cada fila lleva la página que sale y si la responde (posición ≤ 10). No genera propuestas del parte.
**Prueba.** `tests/datos.sh` con las tres clases y marca excluida; `tests/skills.sh` comprueba que `radar` nombra la clave.
**Riesgo.** Una consulta «nueva» puede ser una que antes no cabía en las 100 filas: se marca «(día cortado)».

### C6. Visitas de personas desde asistentes de IA (M)
**Cambio.** Herramienta `visitas-ia --cliente <web> [--dias 7]` (los lunes en `recoger()`, con `analitica:cloudflare`): Web Analytics, `rumPageloadEventsAdaptiveGroups` agrupado por `refererHost` y `requestPath`, filtrando chatgpt.com, chat.openai.com, perplexity.ai, claude.ai, gemini.google.com, copilot.microsoft.com. Foto en `datos/visitas-ia/<fecha>.json`. Línea del parte: «Desde IA, 7 días: ≈N visitas (ChatGPT a, Perplexity b); entran por /x, /y». Hace falta `capacidades.analitica.sitio_rum` (siteTag) por web. HearMyTour sigue con su MCP y la misma línea.
**Umbrales.** Ninguno: recuento absoluto con «≈». Es una muestra (de 10 en 10): «0 no es ninguna».
**Prueba.** `tests/herramientas.sh` con respuesta GraphQL de juguete; `tests/parte.sh` con y sin foto.
**No hace:** no mide conversión por origen ni cuenta apps que no envían referer. Va a «Lo que no sabemos».

### C7. Consultas de Bing por página al actualizar una pieza (M)
**Cambio.** Herramienta `consultas-bing --cliente <web> [--pagina URL]`: sin página, foto semanal (`GetQueryStats`, `GetPageStats`) en `datos/bing/<fecha>.json`; con página, `GetPageQueryStats(siteUrl, page)`. La pipeline `actualizacion` deja `consultas-pagina.json` (Google 90 días + Bing, por consulta, con origen); la skill clasifica cada grupo: bien cubierta, poco, no, intención incorrecta (pide otra página).
**Prueba.** Doble con `HSEO_URL_BING`; fusión sin duplicar; Bing vacío no rompe.
**Riesgo.** Con estas webs Bing puede devolver vacío; se dice «Bing: sin datos». **No hace:** no entra en las propuestas del parte.

### C8. Experimento «tabla resumen con cifras» (S, después de C1)
Jugada nueva `tabla-resumen` en `VENTANA` (56 días), solo en piezas que ya tienen datos propios. Sin C1 no se puede juzgar.

## 3. Lo que descarto

- **Umbrales fijos de los repos ajenos** (100 impresiones, 200, 75): se quedan los relativos de arriba.
- **Relevancia con embeddings (siteRadius):** dependencia nueva y ninguna tanda podría medir su efecto con este tráfico.
- **`claude-seo/data/google-updates.json` como fuente:** es de terceros. Nuestra fuente es el panel de estado de Google.
- **Lista de 27 documentos oficiales:** sin abrir; `novedades/fuentes.json` ya tiene 12 y el tope es 3 propuestas al mes. Revisarla a mano una vez.
- **Curva de CTR propia:** ninguna web llega a 500 clics.
- **Conversión por origen de IA en Cloudflare:** no la da el plan gratuito.

## 4. Dudas

**Resueltas**
- (a) Bing sí da consultas por página: `GetPageQueryStats(siteUrl, page)` devuelve `Query`, `Impressions`, `Clicks`, `AvgImpressionPosition`, `AvgClickPosition`, `Date`; también existen `GetPageStats(siteUrl)`, `GetQueryStats(siteUrl)`, `GetQueryPageStats(siteUrl, query)` y `GetQueryPageDetailStats(siteUrl, query, page)`. No hay parámetros de fecha y «los datos se actualizan cada semana». Fuente: learn.microsoft.com, `IWebmasterApi` y `IWebmasterApi.GetPageQueryStats`.
- (b) Web Analytics gratuito sí agrupa por `refererHost`: lo usa en producción `oracle/hermes-config/scripts/devto-metricas` (`refererHost_like`, muestreado de 10 en 10). El referer por petición (`clientRefererHost` en `httpRequestsAdaptiveGroups`) no está en el plan gratuito, según ese mismo script y el diario. **No lo pude confirmar en la documentación de Cloudflare**: las páginas consultadas no hablan de planes ni de esas dimensiones.

**Abiertas**
- Qué periodo y qué grano devuelve Bing (¿filas semanales de seis meses?) y cómo hay que escribir `page` en JSON (el ejemplo oficial lo pone entre comillas escapadas).
- Si el MCP `seo` calcula `totales` sin dimensiones o sumando filas.
- Si isabellobato y minimodels tienen la baliza de Web Analytics y cuál es su `siteTag`.
- Si chatgpt.com y los demás envían referer siempre, y si Web Analytics deja leer `utm_source`.
- Con «anunciada»: ¿rechazar o solo sellar? Propongo sellar; decide Andrés.

## 5. Orden

1. **Tanda 1, medir sin engañarse:** C2, C1, C3. Afecta a T1-T3, ya abiertas.
2. **Tanda 2, ver más con lo que hay:** C4, C5, C6.
3. **Tanda 3, fuentes nuevas:** C7 y C8, tras una llamada real a Bing que cierre las dudas.
