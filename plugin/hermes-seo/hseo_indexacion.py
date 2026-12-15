"""Indexación URL a URL: qué páginas del sitemap de cada web están en Google, sin modelo y sin enterarse por casualidad.

  clientes/<web>/datos/indexacion/estado.json     por URL: veredicto, cobertura, último rastreo, canónica de Google
                                                  frente a la declarada, cuándo se miró y cuándo se vio por primera vez
  clientes/<web>/datos/indexacion/historial.jsonl una línea por cada mirada (solo crece)

  hseo_indexacion.py revisar <web> [--callado] [--tope N]  el lote del día (para el cron): pregunta a Search Console
  hseo_indexacion.py ver <web> [--todas] [--json]          la tabla, con los problemas primero (solo lee lo guardado)
  hseo_indexacion.py mirar <web> <url>                     una sola URL ahora (cuenta en el tope del día)
  hseo_indexacion.py pedida <web> <url>…                   apunta que ya se pidió su indexación a mano

Pregunta con la tool `inspeccionar_url` del servidor MCP de Search Console (el mismo acceso que `guardar-gsc`). Google da
2.000 inspecciones al día por propiedad y el servidor pide no usarla en bucle: cada día se mira un lote pequeño con
tope (20 por defecto), nunca dos veces la misma URL. Orden del lote: primero las URL nuevas o nunca miradas, después
las que no están indexadas (con espera creciente entre miradas: 1, 2, 4, 7 y 14 días) y por último las indexadas que
llevan más tiempo sin mirarse.

Qué es un problema:
  desindexada   estaba en Google y ha dejado de estarlo (grave, desde el primer día)
  sin-indexar   lleva en el sitemap más días que el plazo y Google no la tiene. Una página recién publicada no es un
                problema hasta pasar el plazo
  canonica      Google toma otra dirección como principal, distinta de la que declara la página
No se pide la indexación desde aquí (no hay API): eso lo hace una persona en Search Console, y se apunta con `pedida`.

cliente.json → indexacion: {tope_diario: 20, plazo_dias: 7, repaso_dias: 7, sitemap: "<URL>" (opcional)}

Para las demás piezas: `senales(slug)` (contrato de hseo_senales; solo lee), `linea(slug)` (la del parte) y
`resumen(slug)`. La llamada a Search Console se puede cambiar por un inspector falso: `revisar(slug, inspector=f)`.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import statistics
import sys
import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _cargar(nombre: str):
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, AQUI / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


B = _cargar("hseo_base")
C = _cargar("hseo_clientes")
Rechazo = B.Rechazo

TOPE_DIARIO = 20          # inspecciones al día por web (Google da 2.000 por propiedad; el servidor pide prudencia)
PLAZO_DIAS = 7            # días en el sitemap sin indexar a partir de los que es un problema
REPASO_DIAS = 7           # una página indexada no se vuelve a mirar antes de estos días
ESPERAS = (1, 2, 4, 7, 14)   # días entre miradas de una página que sigue sin indexar (la última se repite)
REPOSO_CANONICA = 14      # días sin avisar de la canónica tras un cambio apuntado en cambios.jsonl
SIN_COMPROBAR_DIAS = 3    # con el acceso caído, días sin un lote bueno a partir de los que se dice «sin comprobar»
ERRORES_SEGUIDOS = 3      # fallos seguidos del servidor que cortan el lote
INDEXADA, SIN_INDEXAR, DESCONOCIDO = "indexada", "sin-indexar", "desconocido"


class SinSearchConsole(Exception):
    """La web no tiene propiedad de Search Console configurada: no hay nada que mirar."""


class SinAcceso(Exception):
    """El acceso a Search Console está caído (sin token, caducado, servidor que rechaza): el mensaje dice qué hacer."""


# ── configuración y estado guardado ──────────────────────────────────────────────────────────────────────────────────
def conf(cfg: dict) -> dict:
    c = cfg.get("indexacion") if isinstance(cfg.get("indexacion"), dict) else {}

    def entero(clave, defecto, minimo):
        try:
            return max(minimo, int(c.get(clave)))
        except (TypeError, ValueError):
            return defecto
    return {"tope_diario": entero("tope_diario", TOPE_DIARIO, 0), "plazo_dias": entero("plazo_dias", PLAZO_DIAS, 1),
            "repaso_dias": entero("repaso_dias", REPASO_DIAS, 1),
            "sitemap": str(c.get("sitemap") or f"{str(cfg.get('url') or '').rstrip('/')}/sitemap.xml")}


def _dir(slug: str) -> Path:
    return C.carpeta(slug) / "datos" / "indexacion"


def leer(slug: str) -> dict:
    e = B.leer(_dir(slug) / "estado.json")
    if not isinstance(e, dict) or not isinstance(e.get("urls"), dict):
        e = {"version": 1, "urls": {}, "consumo": {}}
    e.setdefault("consumo", {})
    return e


def _guardar(slug: str, estado: dict) -> None:
    B.escribir(_dir(slug) / "estado.json", estado)


def _hoy(ahora: datetime | None = None) -> date:
    return (ahora or datetime.now(timezone.utc)).date()


def _ts(ahora: datetime | None = None) -> str:
    return ahora.strftime("%Y-%m-%dT%H:%M:%SZ") if ahora else B.ahora()


def _dia(texto) -> date | None:
    try:
        return date.fromisoformat(str(texto)[:10])
    except ValueError:
        return None


def _igual(a: str, b: str) -> bool:
    return str(a or "").strip().rstrip("/") == str(b or "").strip().rstrip("/")


def _corta(url: str) -> str:
    """La ruta de la URL (sin dominio), que es lo que reconoce quien lleva la web."""
    p = urllib.parse.urlsplit(url)
    return (p.path or "/") + (f"?{p.query}" if p.query else "")


# ── lo que dice Google de una URL ────────────────────────────────────────────────────────────────────────────────────
def clasificar(res: dict) -> str:
    """Por el veredicto, no por el texto de la cobertura (cambia con el idioma y con Google): PASS y PARTIAL son
    «indexada»; FAIL y NEUTRAL, «sin indexar»; sin veredicto reconocible, «desconocido» (no es un problema: se remira)."""
    v = str((res or {}).get("veredicto") or "").strip().upper()
    if v in ("PASS", "PARTIAL"):
        return INDEXADA
    if v in ("FAIL", "NEUTRAL"):
        return SIN_INDEXAR
    return DESCONOCIDO


def _apuntar(u: dict, url: str, res: dict, ahora: datetime | None) -> str:
    """Lleva al estado de la URL una respuesta de `inspeccionar_url`. Devuelve su clasificación."""
    hoy = _hoy(ahora).isoformat()
    antes, ahora_ = u.get("estado"), clasificar(res)
    can = res.get("canonica") if isinstance(res.get("canonica"), dict) else {}
    g, d = str(can.get("google") or ""), str(can.get("declarada") or "")
    coinciden = can.get("coinciden") if isinstance(can.get("coinciden"), bool) else (_igual(g, d) if g and d else None)
    u.update({"mirada": _ts(ahora), "miradas": int(u.get("miradas") or 0) + 1, "estado": ahora_,
              "veredicto": str(res.get("veredicto") or ""), "cobertura": str(res.get("cobertura") or "")[:200],
              "indexacion": str(res.get("indexacion") or ""), "robots": str(res.get("robotsTxt") or ""),
              "obtencion": str(res.get("obtencion") or ""), "ultimo_rastreo": str(res.get("ultimoRastreo") or ""),
              "canonica_google": g, "canonica_declarada": d, "canonica_coincide": coinciden,
              "enlace": str(res.get("enlaceInforme") or "")})
    u.pop("error", None)
    if ahora_ == INDEXADA:
        u["seguidas"] = 0
        u.setdefault("indexada_el", hoy)   # primera vez que la vemos en Google (para «días de publicada a indexada»)
        u["indexada_vista"] = hoy
        for k in ("desindexada", "pedida"):
            u.pop(k, None)
    else:
        u["seguidas"] = int(u.get("seguidas") or 0) + 1
        if ahora_ == SIN_INDEXAR and antes == INDEXADA:
            u["desindexada"] = hoy
            u["seguidas"] = 1   # se vuelve a mirar mañana
    return ahora_


def _apuntar_error(u: dict, motivo: str, ahora: datetime | None) -> None:
    u.update({"mirada": _ts(ahora), "miradas": int(u.get("miradas") or 0) + 1, "error": motivo[:200],
              "seguidas": int(u.get("seguidas") or 0) + 1})
    u.setdefault("estado", DESCONOCIDO)


# ── qué URL hay y cuándo aparecieron ─────────────────────────────────────────────────────────────────────────────────
def _fechas_conocidas(slug: str) -> dict:
    """URL (sin barra final) → día más antiguo en que consta publicada: nuevas.jsonl (páginas nuevas del sitemap) y
    cambios.jsonl (lo publicado por hermes-seo). Sirve para no dar por vieja una página recién salida el primer día."""
    out: dict = {}

    def poner(url, ts):
        d, k = _dia(ts), str(url or "").strip().rstrip("/")
        if d and k and (k not in out or d < out[k]):
            out[k] = d
    for fichero in (C.carpeta(slug) / "datos" / "paginas" / "nuevas.jsonl", C.carpeta(slug) / "cambios.jsonl"):
        try:
            lineas = fichero.read_text().splitlines()
        except OSError:
            continue
        for l in lineas:
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if not isinstance(r, dict):
                continue
            for url in [r.get("url")] + [x for x in (r.get("urls") or []) if isinstance(x, str)]:
                poner(url, r.get("ts"))
    return out


def _fechas_recientes(slug: str) -> dict:
    """URL (sin barra final) → día del último cambio apuntado en cambios.jsonl."""
    out: dict = {}
    try:
        lineas = (C.carpeta(slug) / "cambios.jsonl").read_text().splitlines()
    except OSError:
        return out
    for l in lineas:
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if not isinstance(r, dict):
            continue
        d = _dia(r.get("ts"))
        for url in [r.get("url")] + [x for x in (r.get("urls") or []) if isinstance(x, str)]:
            k = str(url or "").strip().rstrip("/")
            if d and k and (k not in out or d > out[k]):
                out[k] = d
    return out


def sincronizar(slug: str, estado: dict, urls, hoy: date) -> int:
    """Pone el estado al día con las URL del sitemap. Devuelve cuántas son nuevas. La primera vez todas las URL son
    «previas» (ya estaban cuando se empezó a mirar): se dan por antiguas salvo que conste que salieron hace poco."""
    primera = not estado.get("empezado")
    estado.setdefault("empezado", hoy.isoformat())
    conocidas = _fechas_conocidas(slug) if urls else {}
    vistas, nuevas = set(), 0
    for url in sorted({str(x).strip() for x in urls if str(x).strip().startswith("http")}):
        vistas.add(url)
        u = estado["urls"].get(url)
        if u is None:
            f = conocidas.get(url.rstrip("/"))
            if primera:
                u = {"primera_vez": f.isoformat() if f else None, "previa": True}
            else:
                u = {"primera_vez": min(f, hoy).isoformat() if f else hoy.isoformat()}
                nuevas += 1
            estado["urls"][url] = u
        u["en_sitemap"] = True
    for url, u in estado["urls"].items():
        if url not in vistas:
            u["en_sitemap"] = False   # salió del sitemap: ni se mira ni se avisa; si vuelve, conserva su historia
    return nuevas


def _urls_web(slug: str, cfg: dict) -> set:
    """Las URL del sitemap de la web (sale a la red: solo desde `revisar`). Vacío si no se pudo leer."""
    D = _cargar("hseo_datos")
    urls = D.urls_sitemap(conf(cfg)["sitemap"])
    if urls or (cfg.get("indexacion") or {}).get("sitemap"):   # uno escrito a mano se respeta aunque falle
        return urls
    # sin sitemap.xml: los que anuncia robots.txt y los nombres habituales (DesarrolloMCP lo llama sitemap-index.xml)
    sitio = str(cfg.get("url") or "").rstrip("/")
    try:
        anunciados = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", D._leer_url(f"{sitio}/robots.txt"))
    except Exception:   # noqa: BLE001
        anunciados = []
    for candidato in list(dict.fromkeys(anunciados + [f"{sitio}/sitemap-index.xml", f"{sitio}/sitemap_index.xml"])):
        urls = D.urls_sitemap(candidato)
        if urls:
            return urls
    return set()


# ── el lote del día ──────────────────────────────────────────────────────────────────────────────────────────────────
def cola(estado: dict, hoy: date, cf: dict) -> list:
    """Las URL que toca mirar hoy, en orden (sin aplicar el tope). Nunca una ya mirada hoy."""
    nuevas, pendientes, repaso = [], [], []
    for url, u in estado["urls"].items():
        if not u.get("en_sitemap"):
            continue
        mirada = _dia(u.get("mirada"))
        if mirada is None:
            # las publicadas después de empezar, antes (la más reciente primero); luego las que ya estaban
            nuevas.append((1 if u.get("previa") else 0, -(_dia(u.get("primera_vez")) or date.min).toordinal(), url))
            continue
        if mirada >= hoy:
            continue
        dias = (hoy - mirada).days
        if u.get("estado") == INDEXADA and not u.get("error"):
            if dias >= cf["repaso_dias"]:
                repaso.append((str(u.get("mirada")), url))
        else:
            espera = ESPERAS[min(max(int(u.get("seguidas") or 1), 1), len(ESPERAS)) - 1]
            if dias >= espera:
                pendientes.append((0 if u.get("desindexada") else 1, str(u.get("mirada")), url))
    return [x[-1] for x in sorted(nuevas)] + [x[-1] for x in sorted(pendientes)] + [x[-1] for x in sorted(repaso)]


def _es_de_acceso(e: Exception) -> bool:
    if isinstance(e, SinAcceso):
        return True
    if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403):
        return True
    t = str(e).lower()
    return any(x in t for x in ("caducado", "reconectar", "unauthorized", "invalid_token", "no autorizado"))


def _es_de_cuota(e: Exception) -> bool:
    if isinstance(e, urllib.error.HTTPError) and e.code == 429:
        return True
    t = str(e).lower()
    return any(x in t for x in ("cuota", "quota", "rate limit", "too many requests"))


def _tapar(texto: str) -> str:
    H = sys.modules.get("hseo_herramientas")
    return H.tapar(texto) if H else texto


def _herramientas():
    """Las piezas comunes de las herramientas (cliente del servidor MCP y su token): herramientas/_comun.py."""
    if "hseo_herramientas" in sys.modules:
        return sys.modules["hseo_herramientas"]
    f = _cargar("hseo_pipelines").raiz() / "herramientas" / "_comun.py"
    spec = importlib.util.spec_from_file_location("hseo_herramientas", f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hseo_herramientas"] = mod
    spec.loader.exec_module(mod)
    return mod


def _inspector_real(slug: str, cfg: dict):
    """Una función url → respuesta de `inspeccionar_url`, con el acceso de la web a Search Console (el de guardar-gsc).
    SinSearchConsole si la web no lo tiene; SinAcceso si falta el token, ha caducado o el servidor no responde."""
    bus = (cfg.get("capacidades") or {}).get("busqueda") or {}
    sitio = str(bus.get("gsc") or "")
    if not sitio:
        raise SinSearchConsole(f"{cfg.get('nombre') or slug} no tiene Search Console configurado (capacidades.busqueda.gsc)")
    url = os.environ.get("HSEO_GSC_MCP") or str(bus.get("gsc_mcp") or "")
    if not url:
        raise SinAcceso("falta la URL del servidor MCP de Search Console (capacidades.busqueda.gsc_mcp o HSEO_GSC_MCP)")
    H = _herramientas()
    try:
        token = H.token_mcp(bus.get("gsc_perfil") or "seo-analista", bus.get("gsc_mcp_nombre") or "seo")
    except H.AccesoCaido as e:
        raise SinAcceso(str(e))
    def renovar():   # con un 401 a mitad del lote: el token vigente (otro proceso pudo renovarlo)
        try:
            return H.token_mcp(bus.get("gsc_perfil") or "seo-analista", bus.get("gsc_mcp_nombre") or "seo")
        except H.AccesoCaido:
            return None
    cliente = H.ClienteMCP(url, sitio, token, renovar)
    try:
        cliente.iniciar("hermes-seo-indexacion")
    except Exception as e:   # noqa: BLE001
        raise SinAcceso(H.tapar(f"el servidor de Search Console no responde ({type(e).__name__}: {str(e)[:150]})"))
    idioma = str(cfg.get("idioma") or "es")

    def inspeccionar(u: str) -> dict:
        H.pausa(1)   # de cortesía: el servidor pide no encadenar inspecciones
        return cliente.herramienta("inspeccionar_url", {"siteUrl": sitio, "url": u, "idioma": idioma})
    return inspeccionar


def _consumo(estado: dict, hoy: date) -> int:
    return int((estado.get("consumo") or {}).get(hoy.isoformat()) or 0)


def _gastar(estado: dict, hoy: date) -> None:
    c = estado.setdefault("consumo", {})
    c[hoy.isoformat()] = int(c.get(hoy.isoformat()) or 0) + 1
    for k in sorted(c)[:-14]:   # se guardan dos semanas
        c.pop(k, None)


def _mirar_una(slug: str, estado: dict, url: str, inspector, hoy: date, ahora: datetime | None) -> str:
    """Una inspección: gasta del tope, apunta el resultado y lo deja en el historial. Propaga los fallos de acceso y de
    cuota (cortan el lote); cualquier otro fallo queda apuntado en la URL y devuelve «error»."""
    u = estado["urls"][url]
    _gastar(estado, hoy)
    try:
        res = inspector(url)
        if not isinstance(res, dict):
            raise RuntimeError("respuesta sin datos")
    except Exception as e:   # noqa: BLE001
        if _es_de_acceso(e) or _es_de_cuota(e):
            c = estado["consumo"]   # no llegó a mirarse: no cuenta
            c[hoy.isoformat()] = max(0, int(c.get(hoy.isoformat()) or 1) - 1)
            raise
        _apuntar_error(u, _tapar(f"{type(e).__name__}: {e}"), ahora)
        _guardar(slug, estado)
        return "error"
    clase = _apuntar(u, url, res, ahora)
    B.anotar(_dir(slug) / "historial.jsonl", {"ts": u["mirada"], "url": url, "estado": clase, "veredicto": u["veredicto"],
                                              "cobertura": u["cobertura"], "canonica_google": u["canonica_google"]})
    _guardar(slug, estado)
    return clase


def _intento(slug: str, estado: dict, ok: bool, motivo: str, ahora: datetime | None) -> None:
    estado["ultimo_intento"] = {"ts": _ts(ahora), "ok": ok, "motivo": motivo[:300]}
    if ok:
        estado["ultimo_lote"] = _ts(ahora)
    _guardar(slug, estado)


def revisar(slug: str, inspector=None, urls=None, ahora: datetime | None = None, tope: int | None = None) -> dict:
    """El lote del día. `inspector` (url → dict) y `urls` (las del sitemap) se pueden dar hechos; si no, se usa el
    acceso real y se lee el sitemap. Devuelve {ok, motivo, sin_gsc, miradas, errores, nuevas, tope, gastadas,
    pendientes, problemas}. Nunca lanza por un acceso caído: lo dice en `motivo` y lo deja apuntado."""
    cfg = C.leer(slug)
    cf = conf(cfg)
    hoy = _hoy(ahora)
    base = {"ok": True, "motivo": "", "sin_gsc": False, "miradas": 0, "errores": 0, "nuevas": 0, "pendientes": 0}
    if (cfg.get("politicas") or {}).get("pausado"):
        return {**base, "motivo": "la web está en pausa", "tope": 0, "gastadas": 0, "problemas": []}
    if not ((cfg.get("capacidades") or {}).get("busqueda") or {}).get("gsc"):
        return {**base, "ok": False, "sin_gsc": True, "tope": 0, "gastadas": 0, "problemas": [],
                "motivo": f"{cfg.get('nombre') or slug} no tiene Search Console configurado: no se mira la indexación"}
    estado = leer(slug)
    tope = cf["tope_diario"] if tope is None else max(0, int(tope))
    lista = _urls_web(slug, cfg) if urls is None else urls
    aviso = ""
    if lista:
        base["nuevas"] = sincronizar(slug, estado, lista, hoy)
        estado["sitemap_leido"] = _ts(ahora)
    else:   # sitemap caído o vacío: se sigue con las URL ya conocidas, sin dar ninguna por retirada
        aviso = "no se pudo leer el sitemap: se miran las páginas ya conocidas"
    if inspector is None:
        try:
            inspector = _inspector_real(slug, cfg)
        except (SinAcceso, SinSearchConsole) as e:
            _intento(slug, estado, False, str(e), ahora)
            return {**base, "ok": False, "motivo": str(e), "tope": tope, "gastadas": _consumo(estado, hoy), "problemas": problemas(slug, hoy, estado)}
    pend = cola(estado, hoy, cf)
    seguidos, motivo = 0, ""
    for url in pend:
        if _consumo(estado, hoy) >= tope:
            break
        try:
            clase = _mirar_una(slug, estado, url, inspector, hoy, ahora)
        except Exception as e:   # noqa: BLE001 — acceso o cuota: se corta el lote
            t = _tapar(str(e))[:200]
            if isinstance(e, SinAcceso):
                motivo = t
            elif _es_de_acceso(e):
                motivo = f"el acceso a Search Console está caído ({t})"
            else:
                motivo = f"Search Console corta las inspecciones ({t})"
            break
        if clase == "error":
            base["errores"] += 1
            seguidos += 1
            if seguidos >= ERRORES_SEGUIDOS:
                motivo = f"el servidor de Search Console falló {seguidos} veces seguidas: {estado['urls'][url].get('error', '')[:120]}"
                break
        else:
            seguidos = 0
            base["miradas"] += 1
    base["pendientes"] = len(cola(estado, hoy, cf))
    _intento(slug, estado, not motivo, motivo or aviso, ahora)
    return {**base, "ok": not motivo, "motivo": motivo or aviso, "tope": tope, "gastadas": _consumo(estado, hoy),
            "problemas": problemas(slug, hoy, estado)}


def mirar(slug: str, url: str, inspector=None, ahora: datetime | None = None) -> dict:
    """Una sola URL ahora. Respeta el tope del día y no repite una ya mirada hoy (devuelve lo guardado)."""
    cfg = C.leer(slug)
    hoy = _hoy(ahora)
    estado = leer(slug)
    clave = next((k for k in estado["urls"] if _igual(k, url)), url.strip())
    u = estado["urls"].get(clave)
    if u and _dia(u.get("mirada")) == hoy:
        return {"ok": True, "url": clave, "repetida": True, **u}
    if _consumo(estado, hoy) >= conf(cfg)["tope_diario"]:
        raise Rechazo(f"Hoy ya se han hecho las {conf(cfg)['tope_diario']} inspecciones del tope diario de {slug}")
    if inspector is None:
        try:
            inspector = _inspector_real(slug, cfg)
        except (SinAcceso, SinSearchConsole) as e:
            raise Rechazo(str(e)[:1].upper() + str(e)[1:])
    if u is None:   # fuera del sitemap: se guarda, pero no entra en el lote ni en los avisos
        u = estado["urls"].setdefault(clave, {"primera_vez": hoy.isoformat(), "en_sitemap": False})
    try:
        clase = _mirar_una(slug, estado, clave, inspector, hoy, ahora)
    except Exception as e:   # noqa: BLE001
        raise Rechazo(f"No he podido mirarla: {_tapar(str(e))[:200]}")
    return {"ok": clase != "error", "url": clave, **estado["urls"][clave]}


def pedida(slug: str, urls: list, ahora: datetime | None = None) -> list:
    """Apunta que una persona ya pidió la indexación de esas URL en Search Console: dejan de salir como «te toca»
    durante el plazo. Devuelve las que conoce."""
    C.leer(slug)
    estado = leer(slug)
    hechas = []
    for url in urls:
        clave = next((k for k in estado["urls"] if _igual(k, url)), None)
        if clave:
            estado["urls"][clave]["pedida"] = _hoy(ahora).isoformat()
            hechas.append(clave)
    if hechas:
        _guardar(slug, estado)
    return hechas


# ── problemas, resumen y señales (solo leen lo guardado) ─────────────────────────────────────────────────────────────
def _situacion(slug: str, url: str, u: dict, hoy: date, plazo: int, cambios: dict) -> dict | None:
    """Cómo está una URL del sitemap ya mirada: {clase, problema, dias, …} (None si aún no se ha mirado)."""
    if not u.get("mirada") or u.get("estado") is None:
        return None
    base = {"url": url, "cobertura": u.get("cobertura") or "", "ultimo_rastreo": u.get("ultimo_rastreo") or "",
            "mirada": u.get("mirada"), "enlace": u.get("enlace") or "", "problema": False, "dias": None}
    g, d = u.get("canonica_google") or "", u.get("canonica_declarada") or ""
    if u.get("estado") != INDEXADA and u.get("desindexada"):
        desde = _dia(u["desindexada"]) or hoy
        return {**base, "clase": "desindexada", "problema": True, "gravedad": "grave", "dias": (hoy - desde).days,
                "desde": desde.isoformat()}
    if g and u.get("canonica_coincide") is False:
        c = cambios.get(url.rstrip("/"))
        if c and (hoy - c).days < REPOSO_CANONICA:   # se acaba de tocar: Google aún no la ha vuelto a leer
            return {**base, "clase": "canonica-reciente", "canonica_google": g, "canonica_declarada": d}
        return {**base, "clase": "canonica", "problema": True, "gravedad": "aviso", "canonica_google": g, "canonica_declarada": d}
    if u.get("estado") == INDEXADA:
        return {**base, "clase": "indexada"}
    if u.get("estado") == DESCONOCIDO:
        return {**base, "clase": "desconocido", "error": u.get("error") or ""}
    if d and not _igual(d, url):   # la propia página dice que la buena es otra: no estar en Google es lo esperado
        return {**base, "clase": "canonica-a-otra", "canonica_declarada": d}
    desde = _dia(u.get("primera_vez"))
    dias = (hoy - desde).days if desde else None
    info = {**base, "dias": dias, "desde": desde.isoformat() if desde else ""}
    if desde and dias < plazo:
        return {**info, "clase": "en-plazo"}
    ped = _dia(u.get("pedida"))
    if ped and (hoy - ped).days < plazo:
        return {**info, "clase": "pedida", "pedida": ped.isoformat()}
    return {**info, "clase": "sin-indexar", "problema": True, "gravedad": "aviso", "pedida": ped.isoformat() if ped else ""}


def situaciones(slug: str, hoy: date | None = None, estado: dict | None = None) -> list:
    estado = estado or leer(slug)
    hoy = hoy or _hoy()
    plazo = conf(C.leer(slug))["plazo_dias"]
    cambios = _fechas_recientes(slug)
    out = []
    for url, u in sorted(estado["urls"].items()):
        if u.get("en_sitemap"):
            s = _situacion(slug, url, u, hoy, plazo, cambios)
            out.append(s or {"url": url, "clase": "sin-mirar", "problema": False, "dias": None, "cobertura": "", "mirada": None})
    return out


ORDEN_CLASE = ("desindexada", "sin-indexar", "canonica", "pedida", "en-plazo", "desconocido", "canonica-reciente",
               "canonica-a-otra", "sin-mirar", "indexada")


def problemas(slug: str, hoy: date | None = None, estado: dict | None = None) -> list:
    """Solo lo que es un problema, lo grave primero y, dentro de cada clase, lo que más tiempo lleva."""
    p = [s for s in situaciones(slug, hoy, estado) if s["problema"]]
    return sorted(p, key=lambda s: (ORDEN_CLASE.index(s["clase"]), -(s["dias"] if s["dias"] is not None else 10 ** 6), s["url"]))


def resumen(slug: str, hoy: date | None = None, estado: dict | None = None) -> dict:
    """Recuentos para el parte: {hay, total, comprobadas, indexadas, sin_comprobar, problemas, dias_a_indexar, …}."""
    estado = estado or leer(slug)
    hoy = hoy or _hoy()
    sit = situaciones(slug, hoy, estado)
    comprobadas = [s for s in sit if s["clase"] not in ("sin-mirar", "desconocido")]
    dias = []
    for u in estado["urls"].values():   # solo las que vimos salir: de las que ya estaban no se sabe cuándo se publicaron
        a, b = _dia(u.get("primera_vez")), _dia(u.get("indexada_el"))
        if a and b and not u.get("previa") and b >= a:
            dias.append((b - a).days)
    ult = estado.get("ultimo_intento") or {}
    return {"hay": bool(estado["urls"]), "total": len(sit), "comprobadas": len(comprobadas),
            "indexadas": sum(1 for s in sit if estado["urls"][s["url"]].get("estado") == INDEXADA and s["clase"] != "sin-mirar"),
            "sin_comprobar": len(sit) - len(comprobadas), "problemas": sum(1 for s in sit if s["problema"]),
            "dias_a_indexar": statistics.median(dias) if dias else None, "medidas": len(dias),
            "ultimo_lote": estado.get("ultimo_lote") or "", "ultimo_intento_ok": ult.get("ok"), "motivo": ult.get("motivo") or "",
            "gastadas_hoy": _consumo(estado, hoy)}


def linea(slug: str, hoy: date | None = None) -> str:
    """La línea del parte: «Indexadas: 27 de 29 comprobadas; 2 sin comprobar». Vacía si aún no se ha mirado nada."""
    r = resumen(slug, hoy)
    if not r["hay"] or not r["total"]:
        return ""
    t = f"Indexadas: {r['indexadas']} de {r['comprobadas']} comprobadas"
    if r["sin_comprobar"]:
        t += f"; {r['sin_comprobar']} sin comprobar"
    if r["dias_a_indexar"] is not None:
        t += f"; de publicada a indexada, {r['dias_a_indexar']:g} días de mediana ({r['medidas']} páginas)"
    return t


def _lista(urls: list, maximo: int = 3) -> str:
    """Hasta tres rutas y «y N más»."""
    cortas = [_corta(u) for u in urls]
    if len(cortas) <= maximo:
        return ", ".join(cortas[:-1]) + (" y " if len(cortas) > 1 else "") + cortas[-1]
    return ", ".join(cortas[:maximo]) + f" y {len(cortas) - maximo} más"


def _n(n: int, una: str, varias: str) -> str:
    return f"1 {una}" if n == 1 else f"{n} {varias}"


def _clave(nombre: str, urls: list) -> str:
    """Estable mientras el grupo de URL no cambie: una página nueva en el grupo es una señal nueva."""
    return f"{nombre}-{hashlib.sha1(' '.join(sorted(urls)).encode()).hexdigest()[:8]}"


def senales(slug: str, hoy: date | None = None) -> list:
    """Contrato de hseo_senales: [{gravedad, linea, orden, toca_a, clave}]. No sale a la red: lee lo guardado.
    Sin estado guardado (la web no se mira) o sin nada que contar, lista vacía."""
    try:
        cfg = C.leer(slug)
    except Rechazo:
        return []
    estado = leer(slug)
    if not estado["urls"] and not estado.get("ultimo_intento"):
        return []
    hoy = hoy or _hoy()
    orden = f"hseo indexacion {slug}"
    plazo = conf(cfg)["plazo_dias"]
    prob = problemas(slug, hoy, estado)
    out = []
    des = [p["url"] for p in prob if p["clase"] == "desindexada"]
    if des:
        out.append({"gravedad": "grave", "toca_a": "persona", "orden": orden, "clave": _clave("desindexada", des),
                    "linea": f"Indexación: {_n(len(des), 'página que estaba en Google ha dejado de estarlo', 'páginas que estaban en Google han dejado de estarlo')}. "
                             f"Hay que revisarla{'s' if len(des) > 1 else ''} y volver a pedir su indexación en Search Console: {_lista(des)}"})
    sin = [p["url"] for p in prob if p["clase"] == "sin-indexar" and not p.get("pedida")]
    if sin:
        # de las que ya estaban cuando se empezó a mirar no se sabe cuánto llevan: no se afirma
        viejas = all(p["dias"] is None for p in prob if p["clase"] == "sin-indexar" and not p.get("pedida"))
        cuanto = (("que ya estaba en la web" if len(sin) == 1 else "que ya estaban en la web") + " cuando se empezó a mirar"
                  if viejas else f"desde hace más de {plazo} días")
        out.append({"gravedad": "aviso", "toca_a": "persona", "orden": orden, "clave": _clave("sin-indexar", sin),
                    "linea": f"Indexación: {_n(len(sin), 'página', 'páginas')} sin indexar {cuanto}. "
                             f"Hay que pedir su indexación a mano en Search Console: {_lista(sin)}"})
    tras = [p["url"] for p in prob if p["clase"] == "sin-indexar" and p.get("pedida")]
    if tras:
        out.append({"gravedad": "aviso", "toca_a": "sistema", "orden": orden, "clave": _clave("tras-pedir", tras),
                    "linea": f"Indexación: {_n(len(tras), 'página sigue', 'páginas siguen')} sin indexar más de {plazo} días después de "
                             f"pedirlo. Hay que buscar la causa (contenido, enlaces, duplicado): {_lista(tras)}"})
    can = [p["url"] for p in prob if p["clase"] == "canonica"]
    if can:
        out.append({"gravedad": "aviso", "toca_a": "sistema", "orden": orden, "clave": _clave("canonica", can),
                    "linea": f"Indexación: en {_n(len(can), 'página', 'páginas')} Google toma como principal otra dirección distinta "
                             f"de la que declara la página: {_lista(can)}"})
    ult = estado.get("ultimo_intento") or {}
    if ult and ult.get("ok") is False:   # sin lote bueno reciente: «sin comprobar», nunca «bien»
        bueno = _dia(estado.get("ultimo_lote"))
        if bueno is None or (hoy - bueno).days >= SIN_COMPROBAR_DIAS:
            desde = f"desde el {bueno.strftime('%d-%m')}" if bueno else "todavía"
            out.append({"gravedad": "info", "toca_a": None, "orden": orden, "clave": "sin-comprobar",
                        "linea": f"Indexación: sin comprobar {desde} ({str(ult.get('motivo') or 'el último intento falló')[:120]})"})
    return out


# ── la tabla ─────────────────────────────────────────────────────────────────────────────────────────────────────────
TITULOS = {"desindexada": "🔴 Han dejado de estar en Google", "sin-indexar": "🟠 Sin indexar pasado el plazo",
           "canonica": "🟠 Google toma otra dirección como principal", "pedida": "⏳ Indexación pedida, a la espera de Google",
           "en-plazo": "⏳ Sin indexar todavía, dentro del plazo", "desconocido": "❔ Sin respuesta clara de Google",
           "canonica-reciente": "⏳ Canónica recién cambiada (Google aún no la ha releído)",
           "canonica-a-otra": "· Fuera de Google porque la página declara otra dirección como principal",
           "sin-mirar": "· Sin mirar todavía", "indexada": "✅ En Google"}


def _fila(s: dict) -> str:
    extra = []
    if s.get("cobertura"):
        extra.append(s["cobertura"])
    if s["clase"] in ("sin-indexar", "en-plazo", "pedida"):
        extra.append(f"{s['dias']} días en el sitemap" if s.get("dias") is not None else "ya estaba cuando se empezó a mirar")
    if s.get("pedida"):
        extra.append(f"pedida el {s['pedida']}")
    if s["clase"] == "desindexada":
        extra.append(f"desde el {s.get('desde')}")
    if s["clase"] in ("canonica", "canonica-reciente"):
        extra.append(f"Google: {s.get('canonica_google')} · declarada: {s.get('canonica_declarada') or '(ninguna)'}")
    if s["clase"] == "canonica-a-otra":
        extra.append(f"declara {s.get('canonica_declarada')}")
    if s.get("error"):
        extra.append(f"error: {s['error']}")
    if s.get("mirada"):
        extra.append(f"mirada el {str(s['mirada'])[:10]}")
    return f"  {_corta(s['url'])}" + (f" — {' · '.join(extra)}" if extra else "")


def tabla(slug: str, todas: bool = False, hoy: date | None = None) -> str:
    cfg = C.leer(slug)
    nombre = cfg.get("nombre") or slug
    if not ((cfg.get("capacidades") or {}).get("busqueda") or {}).get("gsc"):
        return f"{nombre} no tiene Search Console configurado: no se mira la indexación."
    estado = leer(slug)
    hoy = hoy or _hoy()
    if not estado["urls"]:
        ult = estado.get("ultimo_intento") or {}
        return (f"Aún no se ha mirado la indexación de {nombre}" + (f" (último intento: {ult['motivo']})" if ult.get("motivo") else "")
                + f". Se mira con: hseo indexacion {slug} revisar")
    sit = situaciones(slug, hoy, estado)
    cf = conf(cfg)
    l = [f"Indexación de {nombre} · {linea(slug, hoy) or 'sin páginas en el sitemap'}",
         f"Último lote: {(estado.get('ultimo_lote') or 'ninguno')[:16].replace('T', ' ')} · hoy {_consumo(estado, hoy)} de {cf['tope_diario']} "
         f"inspecciones · plazo {cf['plazo_dias']} días"]
    ult = estado.get("ultimo_intento") or {}
    if ult.get("ok") is False:
        l.append(f"⚠️ El último intento ({str(ult.get('ts'))[:10]}) no pudo comprobar: {ult.get('motivo')}")
    elif ult.get("motivo"):
        l.append(f"Nota: {ult['motivo']}")
    cortas = ("sin-mirar", "indexada")
    for clase in ORDEN_CLASE:
        grupo = sorted((s for s in sit if s["clase"] == clase), key=lambda s: (-(s["dias"] or 0), s["url"]))
        if not grupo:
            continue
        if clase in cortas and not todas:
            l.append(f"{TITULOS[clase]}: {len(grupo)}" + (" (--todas las lista)" if len(grupo) else ""))
            continue
        l.append(f"{TITULOS[clase]} ({len(grupo)}):")
        l += [_fila(s) for s in grupo]
    if not any(s["problema"] for s in sit):
        l.append("Sin problemas de indexación en lo comprobado.")
    else:
        l.append("Pedir la indexación es a mano (Search Console → Inspección de URLs → Solicitar indexación). "
                 f"Después: hseo indexacion {slug} pedida <url>")
    return "\n".join(l)


# ── órdenes ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="hseo_indexacion.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("revisar"); r.add_argument("web")
    r.add_argument("--callado", action="store_true", help="sin salida (para el cron: avisan las señales, no esta orden)")
    r.add_argument("--tope", type=int, help="inspecciones de hoy como mucho (por defecto, indexacion.tope_diario)")
    v = sub.add_parser("ver"); v.add_argument("web"); v.add_argument("--todas", action="store_true"); v.add_argument("--json", action="store_true")
    m = sub.add_parser("mirar"); m.add_argument("web"); m.add_argument("url")
    p = sub.add_parser("pedida"); p.add_argument("web"); p.add_argument("urls", nargs="+")
    x = ap.parse_args(argv)
    try:
        if x.cmd == "revisar":
            res = revisar(x.web, tope=x.tope)
            if not res["ok"]:
                if not x.callado:
                    print(f"⚠️ Indexación de {x.web} sin comprobar: {res['motivo']}")
                return 2 if res["sin_gsc"] else 3
            if not x.callado:
                print(f"Indexación de {x.web}: {res['miradas']} miradas ahora ({res['gastadas']} de {res['tope']} hoy)"
                      + (f", {res['errores']} con error" if res["errores"] else "")
                      + (f", {res['nuevas']} páginas nuevas" if res["nuevas"] else "")
                      + (f", {res['pendientes']} en cola para otro día" if res["pendientes"] else "")
                      + f". {linea(x.web) or 'Sin páginas'}. Problemas: {len(res['problemas'])}."
                      + (f" ({res['motivo']})" if res["motivo"] else ""))
        elif x.cmd == "ver":
            if x.json:
                print(json.dumps({"resumen": resumen(x.web), "paginas": situaciones(x.web), "senales": senales(x.web)},
                                 ensure_ascii=False, indent=1))
            else:
                print(tabla(x.web, x.todas))
        elif x.cmd == "mirar":
            u = mirar(x.web, x.url)
            s = _situacion(x.web, u["url"], u, _hoy(), conf(C.leer(x.web))["plazo_dias"], _fechas_recientes(x.web))
            print(("(ya mirada hoy) " if u.get("repetida") else "") + (TITULOS.get(s["clase"], s["clase"]) if s else "Sin datos") + ":")
            print(_fila(s) if s else f"  {x.url}" + (f" — error: {u.get('error')}" if u.get("error") else ""))
            if u.get("enlace"):
                print(f"  {u['enlace']}")
        elif x.cmd == "pedida":
            hechas = pedida(x.web, x.urls)
            if not hechas:
                raise Rechazo(f"No conozco esas URL en {x.web} (se apuntan las del sitemap ya vistas: hseo indexacion {x.web} ver --todas)")
            print(f"Apuntado: indexación pedida de {_lista(hechas, 10)}")
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
