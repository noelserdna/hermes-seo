# D. Antes de escribir, escribir, verificar y autoridad

## 1. Estado actual

- `articulo.json` y `actualizacion.json`: investigar → redactar → verificar → revisar-lectura → preparar → comprobar → puerta. `cambio-seo.json` no tiene revisión de lectura.
- Vueltas (`hseo_etapa.fin`): solo las etapas con `si_cambios` devuelven. `verificar` → `redactar` una vez (`vueltas_verificacion`); `comprobar` → `preparar` una vez (`vueltas_comprobar`); si `publicacion.json` trae `error: BLOQUEADO`, `comprobar` → `puerta.rehacer` una vez (`vueltas_bloqueo`). Los contadores no se reinician cuando la persona pide «cambios» (`rehacer_desde` solo suma `rondas`).
- `revisar-lectura` va después de verificar y no devuelve nada: sus cambios los aplica `preparar`, que no puede añadir afirmaciones sin verificar y se declara bloqueada.
- El aviso de vuelta se corta: 4.000 caracteres de `verificacion.md` (2.200 en bloqueo); `lectura.md` no viaja, solo se nombra.
- La segunda verificación relee todo sin saber qué se aprobó antes (`verificacion-1.md` se guarda pero nadie lo lee).
- No existe tope de palabras por código: vive en la prosa de las `guias`. `hseo_revision._publicar` solo avisa de menos de 150 palabras.
- La investigación dice «si no hay ángulo, dilo en la primera línea», pero la puerta llega tras redactar entero.
- Wiki: `para_etapa` reparte 6.000 caracteres y corta por la cola; `preparar` y `comprobar` solo reciben `negocio`. `apuntar` ya admite hechos con fuente, `--sustituye` y `--conflicto`.
- Autoridad: `hseo_autoridad.CLASES` lleva dominios de MCP escritos en el código; «nunca a un competidor» lo aplica solo el modelo.

## 2. Mejoras, de más a menos valor

### M1. Ficha de la pieza con presupuesto de palabras (M)
- **Problema:** OAuth (03-12): la verificación pedía 2 retoques, la lectura 6 explicaciones, borrador en 1.795 de 1.800. Decidió Andrés a mano («para quien ya conoce OAuth»).
- **Cambio:** `investigacion-a-fondo` termina con `ficha.json`: lector (qué sabe ya), conceptos que se explican y conceptos que solo se enlazan, formato, `palabras_max`. El tope sale de una clave nueva `capacidades.publicacion.limites` (`{palabras_max, margen}`) en `cliente.json`; sin clave, no hay tope. Módulo nuevo `hseo_texto.py contar` (sin frontmatter ni bloques de código). `redactar`, `verificar` y `revision-lectura` leen la ficha; a lectura se le inyecta «quedan N palabras».
- **Regla en `revision-lectura`:** solo exige explicar lo que la ficha marca «se explica»; lo demás se resuelve con un enlace. Todo añadido propone qué recortar.
- **Modelo:** ninguna llamada nueva; evita vueltas de Opus.
- **Prueba:** caso fijo con la ficha de OAuth: lectura que pide 6 explicaciones fuera de ficha → el árbitro (M3) las convierte en enlaces. Prueba de `contar` con MDX y código.
- **Riesgo:** una ficha mal puesta deja el texto duro; se ve en la puerta. **No hace:** mínimos de palabras ni puerta nueva.

### M2. Una sola reescritura con todo junto (M)
- **Problema:** hoy lectura llega tarde. OAuth y Events (26 cambios de lectura sin aplicar, puerta sin PR).
- **Cambio en `articulo.json` y `actualizacion.json`:** redactar → revisar-lectura → verificar (`si_cambios: redactar`) → preparar → comprobar. Los dos revisores leen el mismo borrador; la vuelta a redactar lleva los dos informes y la verificación siguiente ya ve lo añadido. `lectura.md` pasa a tabla: `id | tipo (QUITAR, REFORMULAR, ENLAZAR, AÑADIR) | obligatorio | línea | antes → después`. En `fin()`: verificación aprobada y lectura con AÑADIR obligatorios → misma vuelta única; solo cambios de forma → los aplica `preparar` (no añaden hechos, no hay bloqueo).
- **Modelo:** ahorra. Peor caso hoy: 3 redacciones + 3 verificaciones + 2 preparaciones; después: 2 + 2 + 1.
- **Prueba:** pruebas de pipeline con ejecutores dobles: las cuatro combinaciones de veredictos y recuento de etapas lanzadas. `validar-todas` sobre las pipelines heredadas de cada web.
- **Riesgo:** lectura revisa un texto que la verificación aún puede cambiar; lo cubre la tabla con ids. **No hace:** segunda pasada de lectura.

### M3. Árbitro por código y verificación «solo lo cambiado» (M-L)
- **Problema:** aviso cortado a 4.000 caracteres; rondas 3 y 4 de verificación con pegas nuevas sobre texto ya aprobado.
- **Cambio:** `hseo_convergencia.py` (nuevo) lee `verificacion.md` y `lectura.md` y escribe `cambios.json` con ids estables (V1…, L1…). Reglas fijas: manda la verificación; un AÑADIR que no cabe en el presupuesto pasa a ENLAZAR; si lectura pide ampliar lo que verificación manda quitar, se anula. El redactor recibe el fichero entero (no un recorte) y deja `cambios-aplicados.md` por id. En la segunda ronda, `verificar` recibe el diff entre `borrador-1.md` y `borrador.md` (difflib) y la lista V*: comprueba los ids y las frases nuevas; sobre frases intactas solo puede abrir `NUEVO-GRAVE` (error de hecho). `comprobar-cambios` usa los mismos ids.
- **Modelo:** ahorra (segunda verificación corta; `comprobar` más mecánico).
- **Prueba:** unidad del árbitro con los ficheros reales de OAuth y Events como casos; prueba de que un aviso de 12.000 caracteres llega entero.
- **Riesgo:** analizar tablas escritas por un modelo; si no se pueden leer, la etapa revisora falla y se reintenta (no se sigue a ciegas). **No hace:** decidir contenido; solo ordena y resuelve choques con reglas.

### M4. Salida clara cuando no converge (M)
- **Problema:** puertas de «publicar» con aviso grave y sin PR (g6b113ff7e98747, g6b1d5ea99b2503); una persona lo arregla a mano.
- **Cambio:** contador único `redacciones` por encargo, tope 2 automáticas. Al agotarlo con ids pendientes, no se abre puerta de publicar: se abre puerta `decision` «no converge» con los ids pendientes y 2-3 salidas generadas por código (subir el tope a N, tratar como lector experto y enlazar, publicar sin las sugerencias de lectura, descartar). La respuesta se guarda en la ficha y en `correcciones`, y concede **una** vuelta nueva (hoy no se concede ninguna). `preparar` deja siempre contenido o PR si no quedan ids obligatorios de verificación; los de lectura no obligatorios no bloquean.
- **Modelo:** neutro. **Prueba:** encargo doble que agota vueltas → tipo de puerta, opciones y reinicio tras decidir.
- **No hace:** aprobar nada solo.

### M5. Comprobaciones sin modelo tras redactar (S-M)
- **Problema:** revisores gastando modelo en lo mecánico; «draft: true»; código sin alojar (Events).
- **Cambio:** `hseo_texto.py revisar` en `fin()` de redactar → `chequeo.json`: palabras frente al tope, título y meta, un solo H1, enlaces internos que existen y externos que responden, marcas `[GRÁFICO]` y `[FALTA PRUEBA]`, frases de máquina en español (regex, salta código; hallazgo D6), cifras sin enlace a menos de 200 caracteres (D3, lista, sin nota). Se inyecta a los revisores y entra en `cambios.json` como ids C*. En la puerta, avisos no graves.
- **Modelo:** ahorra algo. **Prueba:** unidad por regla con textos fijos. **No hace:** puntuaciones ni devolver a redactar por estilo.

### M6. Decidir formato y «una página o dos» antes de escribir (M)
- **Problema:** D1 y D2; hoy una pieza sin ángulo se redacta entera antes de la puerta.
- **Cambio:** herramienta `serp-forma` sobre `brave-busca`: solapamiento de los 10 primeros entre la búsqueda principal, las secundarias y las búsquedas de las páginas vecinas del mapa (7-10 misma página, 4-6 mismo grupo, 2-3 enlazar, 0-1 separadas; menos de 5 URL, no concluye). El investigador clasifica el tipo de los resultados que ya abre. `investigacion.md` acaba con `VEREDICTO: ESCRIBIR | NO-ESCRIBIR | FUSIONAR-CON <url>`; si no es ESCRIBIR, clave nueva `si_parar` en la etapa abre puerta de decisión antes de redactar. `mapa-tematico` usa la misma herramienta.
- **Modelo:** ahorra una cadena entera cuando para. Coste: 3-5 consultas de Brave por pieza.
- **Riesgo:** Brave no es Google; se dice en el informe. **Prueba:** unidad del solapamiento; pipeline con `si_parar`.

### M7. Hechos canónicos en la wiki (M)
- **Problema:** «seis lecciones», «hasta 20» oyentes (D4).
- **Cambio:** página `hechos` por web con `apuntar` (ya da fuente, fecha y sustitución). `LEE` añade `hechos` a redactar, verificar, preparar y comprobar; `para_etapa` deja de cortarla por la cola. `hseo_texto` avisa si el borrador usa un literal tachado. Al sustituir un hecho, `hseo wiki` lista dónde sigue el literal viejo (el barrido de la web publicada es del área A).
- **Modelo:** ninguno. **Prueba:** unidad con hecho sustituido y borrador con el viejo.

### M8. Demostración como dato comprobable (DesarrolloMCP) (S en plugin, M en la web)
- **Problema:** Events llegó a la puerta con el código sin alojar.
- **Cambio:** clave `capacidades.publicacion.demostracion: true`; `publicacion.json` debe traer `demo: {repo, ruta, commit}` o aviso grave por código. La etapa que ejecuta el código es propia de la web (hereda `articulo`, añade `demostrar` tras investigar), para que el texto narre salidas reales.
- **No hace:** aplicarse a otras webs.

### M9. Autoridad por configuración (S-M)
- **Cambio:** `CLASES` a `cliente.json → autoridad.clases` (con valores por defecto genéricos); competidores de la config filtrados por código en `datos-citas.json`; no reproponer destinos de `gestiones.jsonl` de los últimos 90 días; foros: comprobar archivado o cerrado (D7); `pagina-nueva` pasa su brief en fichero (hoy se corta a 1.500 caracteres). Coherencia de entidad (`sameAs`, D5) como informe por código para isabellobato y minimodels.
- **Prueba:** unidad de filtro y de repetidos.

## 3. Descartado
- Segunda revisión de lectura tras la reescritura: otra llamada y otro foco de bucle.
- Más vueltas automáticas sin árbitro: gasta Opus sin converger.
- `uncited_ratio` como nota o umbral, mínimos de palabras, las «5 categorías de prueba» obligatorias, bloques para la IA.
- DataForSEO (de pago) y respuestas en foros hechas por el sistema.
- Capítulos de vídeo (D8): poco valor ahora; se deja para el área de vídeo.
- Tocar el texto médico de isabellobato: M1-M6 no se le aplican.

## 4. Dudas
1. ¿Quién fija el lector de la ficha: el investigador con la wiki, o una pregunta a Andrés en piezas técnicas?
2. Tope por web: ¿DesarrolloMCP 1.800 con margen a 2.000? ¿Las demás sin tope?
3. Tras una decisión de persona, ¿una vuelta nueva o dos?
4. ¿Vale cambiar el orden (lectura antes de verificar) en las 6 pipelines propias de DesarrolloMCP que no heredan?
5. ¿La demostración la ejecuta hermes-seo (Claude Code en el VPS) o la sesión del repo?
6. ¿`si_parar` abre puerta por correo o basta con avisar en el parte?
7. Crédito de Brave: ¿caben 3-5 consultas por pieza junto a las rondas de visibilidad?

## 5. Orden
- **Tanda 1 (convergencia):** M1, M2, M3, M4. Se entrega junta, con los casos de OAuth y Events como pruebas fijas.
- **Tanda 2 (antes de escribir y por código):** M5, M6, M7.
- **Tanda 3:** M8, M9.
