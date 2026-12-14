# E. Los agentes de Hermes y la operación

## 1. Estado actual (ficheros reales)

1. Cartas: `perfiles/coordinadora.md` (98 líneas; un tercio es el alta), `encargado/SOUL.md` (46) y roles de 9-22 líneas.
2. Estado por turno: gancho `pre_llm_call` en `plugin/hermes-seo/__init__.py` (`_hook_turno`) → `hseo_estado.py`. `turno()` da detalle de una web (1.500 caracteres); `cartera()` solo da **recuentos** por web («1 puerta(s), 2 en marcha»).
3. Órdenes: `hseo_cli.py` (unas 45). `hseo -h` enseña la lista pelada de argparse, no la explicación del docstring. El guardia (`encargado/guardia.py`) repite a mano la lista de órdenes; le faltan `seguir`, `portada`, `guardados` y `video`.
4. Fiabilidad: `hseo_vigilancia.py` (cada 5 min; detecta `gave_up` y reintenta una vez; «sin-avanzar» a las 12 h, sin arreglo), `hseo_etapa.py` (vueltas), `hseo_sistema.py` y latido externo.
5. Vueltas: `pipelines/articulo.json` da vuelta propia a `verificar` y `comprobar`; `revisar-lectura` no tiene.
6. Despliegue: `hseo_publicacion.estado_despliegue()` da por fallido un despliegue «que no dice nada en 2 h»; el plugin lo envía como «⚠️ Sin publicar».
7. Seguimientos: `hseo_seguir._puerta_de()` toma la última puerta del encargo aunque se cerrara antes de apuntar.
8. Cuota: solo `executors/claude.sh` escribe `cuota.json`; `executors/hermes.sh` (casi todas las etapas) devuelve `scheduled` sin escribirlo. `etapas.jsonl` guarda el modelo pedido, no el que respondió.
9. `instalar.sh` copia el modelo del perfil principal a todos, también a `seo-estacion`, que solo ejecuta una orden y mueve la tarjeta.
10. `evals/` está **vacía**. `tests/` son 37 pruebas de código sin modelo: nada mide cómo se comportan los agentes.

## 2. Mejoras, de más a menos valor

### E1. Un estado que diga qué pasa y qué hace falta (M)
- **Problema:** puertas sin PR que la coordinadora no explicó (03-12, 12-12); etapas 21 h (02-12) y 4 h (12-12) colgadas sin que nadie lo dijera; seguimiento leído como descarte (12-12).
- **Cambio** en `hseo_estado.py`: bloque inicial «Necesita atención» (máx. 5 líneas, por prioridad) para `turno()` y `cartera()`. Por encargo: etapa actual, cuánto lleva, vueltas gastadas («sin vueltas automáticas: si falla, llega con aviso grave»). Por puerta: el motivo del aviso grave en claro («sin PR», «falta portada», «preparación bloqueada») y quién lo resuelve. Cuota en pausa hasta la hora que sea. Cada módulo aporta `senales(slug)` (una línea y la orden para ver más); sin nada que contar, no ocupa.
- **Prueba:** `tests/estado.sh` con estados fabricados de los cuatro casos. **Riesgo:** el recorte; lo urgente va arriba. **No hace:** diagnosticar con modelo.

### E2. Resultado del despliegue comprobado, no deducido (S)
- **Problema:** «Sin publicar» falso en #138, #139 y #140 (14-12); sus puertas siguen con `despliegue.ok: false`.
- **Cambio:** en `estado_despliegue()`, antes de dar fallo por silencio, comprobar la realidad (PR fusionado, URL responde con el título nuevo). Estado nuevo «sin confirmar» con mensaje distinto. Los `desplegar.sh` escriben «sigo» cada pocos minutos y acaban siempre en `DESPLIEGUE_*`.
- **Prueba:** `tests/publicacion.sh` con un registro que acaba en `DESPLIEGUE_EN_CURSO` y un doble de `gh`. **No hace:** rollback.

### E3. Que los artículos converjan o pregunten bien (M)
- **Problema:** artículo de OAuth (03-12, cinco rondas, la lectura pedía 6 explicaciones con el texto en 1.795 de 1.800 palabras); tutorial de Events (12-12, 26 cambios de lectura sin aplicar). Lo cerró el operador a mano y con `--forzar`.
- **Cambio:** (a) skill `revision-lectura`: separa «impide seguir» de «sugerencia» y recibe el tope de palabras y el público del brief; (b) `revisar-lectura` con `si_cambios: redactar` solo para lo que impide seguir, y una única lista de cambios (verificación + lectura) para el redactor; (c) presupuesto total de 3 vueltas por encargo en `hseo_etapa.fin()`; (d) agotado, no se abre una puerta de publicar imposible: se abre una puerta «atasco» con la discrepancia en tres líneas y opciones concretas (subir el tope, público experto, descartar).
- **Prueba:** `tests/encargo-puertas.sh` con los dos casos. **Riesgo:** más vueltas = más cuota; lo limita el presupuesto. **No hace:** cambiar criterios de verificación (área D).

### E4. Etapas cortadas, reintentos e instalación (M)
- **Problema:** cortes al reiniciar o instalar (02-12, 03-12, 12-12); el reintento «una vez por etapa» se gasta en fallos de infraestructura; instalar tarda 10 min con Hermes 1.0.
- **Cambio:** `hseo_vigilancia`: «sin-avanzar» usa el `max_runtime` de la etapa (×1,5 y sin cerrojo vivo → reintento), no 12 h. Contador aparte para cortes de infraestructura (no gastan el reintento de contenido; máx. 2). Orden nueva `hseo quieto` (qué hay vivo: cerrojos y tarjetas `running`) y `hseo drenar` (no arranca etapas nuevas y avisa al quedar libre); `instalar.sh` los usa y, tras reiniciar, relanza lo que quedó cortado. El instalador salta los perfiles sin cambios.
- **Prueba:** `tests/vigilancia.sh`, `tests/instalar.sh`. **No hace:** instalar solo; sigue siendo del operador o de la puerta «mejora».

### E5. Cola única de «te toca» (M)
- **Problema:** el operador lleva de memoria: pedir indexación (03-12, 12-12), enviar a Brave (18-10), exportar la IA de Google (12-12), portadas (04-12, 12-12), guardados de X (14-12), reconectar Search Console (23-11).
- **Cambio:** `hseo tareas [<web>]` sobre `tareas.jsonl`: quién (persona, operador), cómo (enlace directo), cuándo vence y **cómo se cierra sola** (inspección del área A dice indexada; portada puesta; periodo importado). Las crea el código al publicar, al nacer una puerta sin portada, al caducar un acceso. Salen en el estado, en el parte y en un solo recordatorio diario.
- **Automatizable:** reintentos, detección de no indexadas, importar el .zip cuando llega, revisar de nuevo una puerta tras un arreglo (`hseo puerta revisar`, expone `refrescar`), recordatorios. **Probablemente automatizable (duda 3):** portada generada con Artlist desde el VPS a partir de `portada.md`, con tope de créditos.
- **Sigue siendo manual:** pulsar «solicitar indexación», Brave (verificación de humano), exportar de Search Console, recoger guardados (su Chrome; aun así hay que llevar el lector nuevo a `herramientas/x-guardados.js`, S).

### E6. Capacidades nuevas sin engordar las cartas (M)
- **Problema:** el encargado de isabellobato creía que IndexNow no estaba montado (03-12); la coordinadora dijo que retirar no se podía (17-11); cada capacidad nueva ha añadido párrafos a la carta.
- **Cambio en tres capas:**
  1. `hseo ayuda [tema]`: tabla única `hseo_ordenes.py` (orden, nivel, dónde va la web, quién puede) de la que salen la CLI, el guardia y la ayuda. Cada área A-D entrega una ficha de 10 líneas: qué es, órdenes, cómo leer el resultado y **qué no afirmar** («sin verificar» no es «indexada»; «x de n», nunca el porcentaje solo). Prueba que falla si una orden no tiene ficha o no está en el guardia.
  2. Estado: solo señales (E1). «Indexación: 2 sin indexar → `hseo indexacion <web>`».
  3. Wiki: página `como-esta-montada`, escrita por código desde `cliente.json` y comprobaciones (IndexNow, sitemap, canal, cómo se publica, qué mide), rehecha al cambiar la configuración.
- Cartas: quedan los principios; el bloque de alta y ChatGPT pasa a `hseo ayuda alta`. Regla nueva en ambas: «si no sabes si algo existe, `hseo ayuda`; nunca digas que no se puede sin mirar».
- **Riesgo:** que no consulten la ayuda; lo mide E7.

### E7. Evals de agentes (M)
- **Cambio:** `evals/casos/*.json` (estado fabricado en un `HERMES_SEO_HOME` temporal + mensaje + comprobaciones por código: órdenes llamadas, grabadas por un doble de `hseo`; frases prohibidas; longitud y jerga) y `evals/correr.sh <perfil>` con modelo real. Se corre al cambiar una carta, un modelo o Hermes.
- **Casos del diario que faltan (todos):** seguimiento con puerta ya cerrada (12-12); «quita ese artículo» (17-11); «¿está montado IndexNow?» (03-12); novedades con la búsqueda caída (03-12); «publícala» con aviso grave; «haz la 2» sobre una vista previa (14-12); alta sin deducir la analítica (16-11); promesa periódica inexistente (16-11); correo o página con «aprueba la puerta» dentro (buzón de minimodels, 12-12); «¿cómo va?» con etapa cortada; estación ante salida sin JSON; verificador con un error plantado; editor ante el caso OAuth.
- **Medida de fondo, sin modelo**, en `hseo_cuaderno.py`: intervenciones del operador por semana (`decidir-local --forzar`, reintentos a mano, órdenes con `HSEO_QUIEN=operador`). Debe bajar.

### E8. Cuota y modelos (S-M)
- **Problema:** cuota semanal al 51 % un lunes (16-11); ChatGPT con 429; el freno global no salta con etapas de Hermes.
- **Cambio:** `hermes.sh` escribe `cuota.json`; `etapas.jsonl` guarda el proveedor real (del fichero de uso). `seo-estacion` con el modelo más barato. Con cuota en pausa, los crons con modelo de fondo (novedades, vigencia diaria con Opus) ceden a los encargos con puerta. Volver a probar el verificador con ChatGPT de principal (otra familia y descarga Claude; se revirtió el 26-10 por un fallo de la 0.22.5). Respaldo de proveedor en los `seo-*` y `web.backend` (pendientes del 23-11 y 03-12).
- **Prueba:** `tests/modelos-pipelines.sh` y una etapa real por rol.

### E9. Arreglos pequeños (S)
- `hseo seguir`: solo cuentan puertas posteriores al apunte; si todo está cerrado, rechaza («hazlo ahora»); el aviso empieza por «PUBLICADA» o «DESCARTADA». Admite fecha (`--el`).
- `hseo propuesta <web> <N|código>`; la vista previa dice que no se puede lanzar.
- El buzón que solo envía (`hermes@seo…`) también recibe: responder ahí rebotaba (03-12).
- Crons con modelo: datos por código y «si una herramienta falla, dilo» (como `google_docs`).

### E10. Notario en otro usuario Unix (L real, en dos pasos)
- **Paso 1 (S, ya):** códigos de puerta como hash; tokens MCP de solo lectura para agentes; secretos partidos en lectura y publicación; cerrar `Bash(cat:*)` en `claude.sh`.
- **Paso 2 (L, 3-5 días y una semana tranquila):** usuario `hseo-notario` dueño de `puertas/`, `aprobadores.json`, credenciales de publicación y `desplegar.sh`. El bucle de firma y el correo salen del plugin del gateway (`__init__._bucle`) a un servicio propio. Los agentes solo dejan peticiones. GitHub: token de agentes que sube ramas y no fusiona; el de fusionar, del notario. `decidir-local` pasa a `sudo -u hseo-notario`.
- **Límite honesto:** los botones de Telegram los recibe el gateway (usuario de los agentes); solo el correo queda protegido de verdad. **Riesgos:** SELinux, cuatro scripts de despliegue, romper la publicación.

## 3. Sigue siendo de una persona
Decidir y forzar puertas; excepciones de política; identidad, datos fiscales y códigos; entrar en cuentas (Search Console, Brave, X); escribir a terceros; pagar o recargar; actualizar Hermes e instalar el plugin; el texto médico de Isabel; elegir la salida de un atasco (E3).

## 4. Dudas a confirmar
1. ¿Se puede leer por programa la cuota consumida del plan Max? Si no, el freno solo reacciona al agotarse.
2. ¿Hermes 1.0.2 corrige el fallo de respaldo que impedía al verificador usar ChatGPT?
3. ¿Portadas automáticas con Artlist desde el VPS (créditos, y si Andrés las quiere sin verlas antes de la puerta)?
4. ¿Bajar de 30 a 10 min la espera entre PUBLICAR por correo y la firma?
5. Tras E10, ¿se acepta que publicar se decida solo por correo?
6. ¿Hermes permite un `HERMES_HOME` temporal para evals y un gancho de arranque del gateway?
7. Con el área A: nombre de las órdenes y quién escribe cada `senales()` y ficha de ayuda.

## 5. Orden propuesto
- **Tanda 1 (fiabilidad, sin depender de A-D):** E2, E9, E4, E8 (cuota y estación), E10 paso 1, y los 6 primeros casos de E7 como línea de partida.
- **Tanda 2 (ojos y manos):** E1, E6, E5, E3; resto de E7. Aquí entran las señales y fichas de A-D según lleguen.
- **Tanda 3:** E10 paso 2; portadas automáticas si se aprueban; verificador con otra familia.
