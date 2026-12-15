# Tanda 2 · la web publicada (elementos 16, 19 y 20)

Notas de quien lo programó (15-12-2026). Código: `plugin/hermes-seo/hseo_web.py`, `herramientas/auditoria-web`,
`tests/web.sh` y cuatro casos nuevos en `tests/herramientas.sh`. Sin instalar y sin enganchar a la orden `hseo`, al
cron ni al guardia: eso está al final.

## Qué hace

**Foto diaria (16).** `hseo_web.foto(slug)` lee el sitemap, mira hasta `auditoria.max_paginas` páginas (150 por
defecto; primero las clave, después las que ya se miraban, después las nuevas) y guarda:

- `datos/web/<fecha>.json`: la foto. Por URL: `estado`, `url_final` si redirige, `indexable`, `noindex` («meta»,
  «cabecera» o vacío), `canonica`, `canonica_propia`, `titulo`, `meta`, `h1` (lista), `hreflang`, `lastmod`,
  `problemas` (lo que dice `comprobar_publicado`) y `hechos` (valores viejos que enseña). Además `urls` (el sitemap
  entero), `inventadas` y `llms`. Se conservan las 60 últimas.
- `datos/web/referencia.json`: cómo estaba cada página la última vez que se dio por buena, y desde cuándo está
  pendiente cada cambio.
- `datos/web/hallazgos.json`: lo que hay que contar, con gravedad `grave`, `aviso` o `info`, clase (`deriva`,
  `idiomas`, `sitemap`, `cifras`), URL y una línea en claro. De aquí salen las señales.

Si una página se puede indexar y si su canónica es suya lo decide `hseo_publicacion.comprobar_publicado` (se le pasa
la respuesta ya leída: una petición por página). El lector de páginas es el mismo (`_leer_web`) y se puede inyectar.

**Deriva.** Grave: aparece noindex, la canónica pasa a otra página o desaparece, se pierde el título o el H1, una
página que daba 200 da 4xx/5xx; en webs con dos idiomas o más, hreflang roto o perdido en una página clave. Aviso:
cambia el título o el H1, o una URL sale del sitemap, sin un cambio nuestro. Silencios: lo que figura en
`cambios.jsonl` (48 h antes de la comparación anterior), el espejo y lo que no se repite a los 60 s.

**Cifras (19).** Con `hechos.json` y `hseo_hechos.buscar_viejos` sobre título, meta, texto visible y JSON-LD de cada
página, y sobre `llms.txt`. `cifras(foto)` lo da por URL. Un valor de `valores_viejos` es aviso (grave en una página
clave); un acierto del patrón con otro valor es informativo.

**Sitemap, 404 y gravedad (20).** En la foto: URL del sitemap que no responden 200, que redirigen o que llevan
noindex (avisos); `lastmod` ausente, futuro o idéntico en ≥90 % con ≥10 URL, meta repetida en ≥3 páginas o igual al
título (informativo); una dirección inventada (`/hseo-<aleatorio>` y una por prefijo de idioma) que no da 404 o 410
(aviso). En `auditoria-web`: el informe va en «Bloquea», «Resta», «Informativo» y «Para otros agentes (Google no lo
pide)», con una línea de recuento; lo de llms.txt pasa al último grupo y no cuenta como fallo; se añaden las fechas
del sitemap, las metas repetidas, la dirección inventada y las páginas enlazadas que dan 200 y no están en el sitemap.

## Decisiones donde el anexo no cerraba

1. **Se compara con una referencia, no con la foto de ayer.** Comparando con ayer, un noindex que sigue puesto
   desaparece del aviso al día siguiente y la vigilancia lo daría por resuelto. Con la referencia, lo grave se cuenta
   mientras dura y se cierra solo cuando la página vuelve a estar como estaba; `hseo web aceptar` lo da por bueno. Los
   avisos (título, H1, URL fuera del sitemap) se dan por buenos solos a los 7 días.
2. **Nombres y sitios**, por el encargo y no por el anexo: módulo `hseo_web.py` (no `hseo_auditoria.py`), fotos en
   `datos/web/` (no `datos/paginas/fotos/`) y la foto la saca el módulo, no `auditoria-web --foto`.
3. **Cambio de título o H1: aviso**, no grave ni informativo (el anexo lo da por informativo y el encargo lo lista con
   lo grave). Perderlos sí es grave.
4. **URL que sale del sitemap: aviso** (el anexo dice grave). En las webs donde publica otra persona es normal
   despublicar, y un sitemap viejo servido un día daría un grave falso.
5. **Ventana de «cambio esperado»:** desde 48 h antes de la comparación anterior (no 48 h antes de ahora), para que un
   fin de semana de espejo no convierta en deriva lo publicado el viernes.
6. **Espejo:** con `auditoria.espejo {"cabecera", "contiene"}` se mira la cabecera de la portada; sin esa clave se usa
   la política `antes_de_publicar` de la web (`_web_en_ventana`, lo que ya usa el despliegue). Ese día se guarda una
   foto vacía marcada `espejo`, no se piden las páginas y los hallazgos anteriores siguen valiendo.
7. **hreflang roto** solo se juzga contra páginas que están en la foto: destino con error, destino con noindex o sin
   enlace de vuelta. Grave en página clave; en las demás, informativo (PLAN, sección 5). Sin `paginas_clave`, la única
   clave es la portada.
8. **«none»** en robots cuenta como noindex (lo añade `hseo_web`; `comprobar_publicado` solo mira «noindex»).
9. **Sin foto reciente no hay «bien»:** si los hallazgos tienen más de 3 días, `senales()` devuelve una sola señal
   «sin comprobar» (`toca_a: sistema`) y calla lo demás. Una web que nunca ha tenido foto devuelve `[]`.
10. **Señales:** lo grave, una línea por hallazgo (4 como mucho y «y N más»), `toca_a: persona`. Los avisos, una línea
    por tipo con recuento y ejemplo; solo las cifras viejas llevan `toca_a: persona`. Lo informativo, una línea con el
    recuento. `orden`: `hseo web ver <web>`.
    Cada señal lleva además `clave` (la lee `hseo_senales`), que no cambia cuando cambia el recuento de la línea.
11. **Web en pausa** (`politicas.pausado`): no se saca foto. En «solo observación» sí (es medir).
12. **«Página indexable enlazada que no está en el sitemap»** (2.7) va solo en `auditoria-web`, que es quien sigue los
    enlaces; allí «indexable» es «responde 200 y es HTML» (se pide con HEAD).

## Lo que falta por enganchar

- **Orden** en `hseo_cli.py`: `hseo web <foto|ver|deriva|cifras|senales|aceptar> <web> …` →
  `return _cargar("hseo_web").main(resto, quien())` (la forma de `hseo hechos`).
- **Cron diario**, sin modelo, tras la recogida de las 06:00. En `hseo_datos.recoger()`:
  `_cargar("hseo_web").foto(slug)` dentro de su `try`, apuntando el motivo en `fallos` si `ok` es falso y no es
  espejo. O como cron propio `hseo-web` (06:20): `hseo web foto <web> --callado`.
- **Guardia** (`encargado/guardia.py`): permitir al encargado `hseo web ver|deriva|cifras|senales <su web>` (solo
  lectura). `foto` sale a la red y `aceptar` cambia la referencia: mejor solo para la coordinadora o la persona.
- **Señales:** `hseo_senales.FUENTES` ya nombra `hseo_web`.
- **Vigilancia:** recordatorio de la clase `web` cada 7 días (anexo A, base común).
- **Configuración por web:** `auditoria.paginas_clave` en las cuatro; `auditoria.espejo` en las que tienen espejo
  (DesarrolloMCP: `{"cabecera": "server", "contiene": "Netlify"}`); `idiomas` en HearMyTour y minimodels.
- **Skills** `auditoria-inicial`, `plan-tecnico` y `revision-mensual`: siguen leyendo el Markdown de `auditoria-web`
  (que ya viene por gravedad); no leen `hallazgos.json`.

## Lo que no hace

- No guarda H2/H3, `lang`, hash del texto ni enlaces de contenido (2.5, 2.6 y 2.8 están aplazados).
- No comprueba tras publicar (`tras_publicar`): eso ya lo hace `estado_despliegue` con `comprobar_publicado`.
- No avisa por ningún canal ni abre incidencias: solo deja las señales.
- No detecta que el JSON-LD desaparezca entero (2.1 lo cita; no estaba en el encargo).
- El lector lee hasta 600 KB por respuesta: un sitemap mayor se queda corto.
