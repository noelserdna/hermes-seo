# Tanda 2, elemento 17: indexación URL a URL (notas de quien lo programó, 15-12-2026)

Estado: **programado y con prueba; sin enganchar** (falta la orden en `hseo_cli.py`, el cron diario y el permiso del
guardia) y **sin probar contra el servidor real**.

## Qué hay

- `plugin/hermes-seo/hseo_indexacion.py`: estado por URL en `clientes/<web>/datos/indexacion/estado.json` e
  `historial.jsonl` (una línea por mirada).
- `herramientas/_comun.py`: `ClienteMCP`, `token_mcp()` y `AccesoCaido` (el cliente JSON-RPC y la lectura y renovación
  del token que antes vivían en `guardar-gsc`). `guardar-gsc` los usa; su salida y sus códigos no cambian.
- `tests/indexacion.sh` (28 casos, sin red). `tests/todo.sh` recorre `tests/*.sh`: no hubo que tocarlo.

## Órdenes

| Orden | Qué hace | Códigos |
|---|---|---|
| `revisar <web> [--callado] [--tope N]` | El lote del día: lee el sitemap, pone el estado al día y pregunta a Search Console hasta el tope. Para el cron. | 0 bien · 2 sin Search Console o web desconocida · 3 acceso caído, cuota o servidor que falla |
| `ver <web> [--todas] [--json]` | La tabla, problemas primero. Solo lee lo guardado. | 0 siempre (2 si la web no existe) |
| `mirar <web> <url>` | Una URL ahora. Cuenta en el tope; si ya se miró hoy enseña lo guardado. | 0 · 2 si no se puede |
| `pedida <web> <url>…` | Apunta que una persona ya pidió la indexación. | 0 · 2 si no conoce las URL |

Para otras piezas: `senales(slug)`, `linea(slug)` (la del parte: «Indexadas: 27 de 29 comprobadas; 2 sin
comprobar», más la mediana de días de publicada a indexada cuando hay páginas medidas), `resumen(slug)`,
`problemas(slug)` y `revisar(slug, inspector=…, urls=…, ahora=…)`.

## Configuración (todo opcional)

`cliente.json → indexacion`: `tope_diario` (20), `plazo_dias` (7), `repaso_dias` (7), `sitemap` (el mismo que usa
`paginas_nuevas`; por defecto `<url>/sitemap.xml`). El acceso es el de `guardar-gsc` (`capacidades.busqueda.*`).

## Reglas

- **Lote:** primero las nunca miradas (las publicadas después de empezar, antes que las que ya estaban), después las
  no indexadas a las que les toca (espera de 1, 2, 4, 7 y 14 días según las veces seguidas sin indexar; una
  desindexada va delante y se remira al día siguiente), por último las indexadas con más de `repaso_dias` sin mirar,
  la más antigua primero. Nunca más del tope ni dos veces la misma URL en un día.
- **Indexada o no** se decide por `veredicto` (PASS y PARTIAL sí; FAIL y NEUTRAL no; otra cosa, «desconocido», que no
  es problema). `cobertura` se guarda tal cual y solo se enseña.
- **Problemas:** `desindexada` (grave, desde el primer día), `sin-indexar` (pasado el plazo desde que se vio por
  primera vez) y `canonica` (Google toma otra distinta de la declarada).
- **No son problema:** dentro del plazo; `pedida` hace menos del plazo; canónica distinta con un cambio de esa URL en
  `cambios.jsonl` en los últimos 14 días; página que declara como canónica otra dirección (no estar en Google es lo
  esperado); URL que ya no está en el sitemap; un error del servidor al mirar.
- **Señales:** desindexadas (grave, persona), sin indexar sin pedir (aviso, persona, con hasta 3 rutas y «y N más»),
  sin indexar tras pedirlo y pasado el plazo (aviso, sistema), canónica (aviso, sistema) y «sin comprobar» (info) si
  el último intento falló y hace 3 días o más del último lote bueno. Cada una lleva `clave` con la huella de sus URL.

## Lo que decidí donde el anexo era ambiguo

1. **Módulo del plugin y no herramienta `inspeccionar-gsc`.** Lo pedía el encargo; el cliente MCP sí está en
   `_comun.py`, como decía el anexo.
2. **Lote diario pequeño en vez de «los lunes y los días 3, 7 y 14».** La espera creciente da casi lo mismo para una
   página nueva (días 0, 1, 3, 7, 14, 28) y no hace falta calendario.
3. **Plazo de 7 días** (el del anexo; el encargo ponía 14 de ejemplo). Se cambia con `indexacion.plazo_dias`.
4. **El primer día.** Las URL que ya estaban en el sitemap se dan por antiguas: si no están en Google son problema
   desde la primera mirada. Excepción: las que constan en `nuevas.jsonl` o `cambios.jsonl` toman esa fecha. Riesgo:
   una página publicada por fuera de hermes-seo justo antes de instalar daría un aviso adelantado.
5. **«Pedida».** El anexo quería «pedida/no pedida» pero no hay forma de saberlo: lo apunta la orden `pedida`. Sin
   ella la señal sigue diciendo «te toca» hasta que Google la indexe.
6. **Soft 404 y «causa probable sacada de la foto»:** no hay clase aparte. El soft 404 sale como sin indexar con su
   cobertura a la vista; la causa depende de la foto del elemento 16 y queda para cuando exista.
7. **`paginas_clave` en la cola:** no existe aún esa clave en la configuración; no se usa.
8. **No sustituí el texto de `paginas_nuevas()`** ni llamo desde `recoger()`: son ficheros de otra pieza.
9. **Web en pausa:** `revisar` no hace nada y sale con 0, como `recoger`.
10. **Fallos:** uno suelto queda en la URL y el lote sigue; tres seguidos, un 401/403, un 429 o un texto de cuota lo
    cortan. Lo que corta el lote no gasta del tope.

## Qué falta enganchar (líneas propuestas)

`hseo_cli.py` (la señal manda a `hseo indexacion <web>`, así que la web va primero y la acción por defecto es `ver`):

```python
x = sub.add_parser("indexacion"); x.add_argument("cliente"); x.add_argument("accion", nargs="?", default="ver", choices=("ver", "revisar", "mirar", "pedida")); x.add_argument("args", nargs=argparse.REMAINDER)
...
elif a.cmd == "indexacion":
    sys.exit(_cargar("hseo_indexacion").main([a.accion, a.cliente, *a.args]))
```

`hseo_crons.py`: en `DEFECTO`, `"indexacion": "20 6 * * *"` (tras `datos`, que es a las 06:00 y renueva el token), y:

```python
if nombre == "indexacion":   # sin modelo: el lote del día; avisan las señales, no el cron
    if "gsc" in C.capacidades(cfg):
        out.append({"nombre": "indexacion", "horario": horario, "orden": ["indexacion", slug, "revisar", "--callado"]})
    continue
```

Alternativa sin cron nuevo: en `hseo_datos.recoger()`, tras `guardar-gsc`,
`_cargar("hseo_indexacion").revisar(slug)` dentro de un `try` (devuelve `ok` y `motivo`; no lanza por acceso caído).

`encargado/guardia.py`: añadir `"indexacion"` a `HSEO_SOLA` y a la línea de `cliente_de` que devuelve `pos[0]`
(`if sub in ("hechos", "atencion", "indexacion")`). `revisar` y `mirar` gastan inspecciones: si se quiere que el
encargado solo lea, limitar ahí a `ver` y `pedida`.

`hseo_senales.py` ya tiene `hseo_indexacion` en `FUENTES`. `hseo_parte.py`: `_cargar("hseo_indexacion").linea(slug)`.

## Sin comprobar

- Nada contra el servidor MCP real ni en el servidor de producción: la forma de la respuesta es la del ejemplo del
  encargo; el doble local devuelve eso mismo.
- Qué veredicto da de verdad una URL que Google no conoce (se supone NEUTRAL o FAIL; si llegara otro valor quedaría
  como «desconocido», sin avisar).
- Propiedades de prefijo (isabellobato) y los límites del Worker.
- Que el sitemap de cada web solo traiga páginas (un sitemap con ficheros `.md` o imágenes las metería en la cola).
- El comportamiento con el espejo de los días de partido (un sitemap viejo marca «fuera del sitemap» ese día y lo
  deshace al siguiente; no avisa, pero tampoco mira esas URL).
