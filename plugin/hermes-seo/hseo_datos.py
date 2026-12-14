"""Telemetría de cada web: recoger los datos (sin IA) y tenerlos en una base consultable para decidir.

  clientes/<web>/datos/<fuente>/…   las fotos que dejan las herramientas (gsc, enlaces, bots, ia, competencia…)
  clientes/<web>/datos/metricas.db  SQLite con las series de Search Console (por día, consulta×página y página)

  hseo_datos.py recoger <web>             lanza las herramientas que su configuración permite y actualiza la base
  hseo_datos.py actualizar <web>          solo carga en la base las fotos que haya
  hseo_datos.py resumen <web> [--dias 28] últimos N días frente a los N anteriores, y consultas en posiciones 8-20
  hseo_datos.py preguntas <web> [--dias 28] consultas que son preguntas (qué, cómo, por qué…): lo que la gente pregunta de verdad
  hseo_datos.py comparar <web> <cambio>   antes y después de un cambio de cambios.jsonl (28 días)

`recoger` solo imprime si algo falla o si la web tiene páginas nuevas que nadie le ha pedido a Google (el cron lo
entrega tal cual; una salida vacía no avisa a nadie).

Páginas nuevas (cliente.json → indexacion: {avisar_nuevas: true, sitemap: "<URL>" opcional}): cada día se compara el
sitemap de la web con la foto de datos/paginas/sitemap.txt. Sirve para las webs donde publica otra persona desde su
panel: Google no se entera solo, y hay que pedirle la indexación a mano en Search Console.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sqlite3
import subprocess
import sys
import os
import urllib.request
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
PL = _cargar("hseo_pipelines")
Rechazo = B.Rechazo


def _num(fila: dict, *claves) -> float:
    for k in claves:
        if fila.get(k) is not None:
            try:
                return float(fila[k])
            except (TypeError, ValueError):
                pass
    return 0.0


def _db(slug: str) -> sqlite3.Connection:
    C.leer(slug)   # Rechazo si la web no existe (no se crean carpetas de webs inventadas)
    f = C.carpeta(slug) / "datos" / "metricas.db"
    f.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f)
    con.executescript("""
      CREATE TABLE IF NOT EXISTS gsc_dia (fecha TEXT PRIMARY KEY, clics REAL, impresiones REAL, ctr REAL, posicion REAL);
      CREATE TABLE IF NOT EXISTS gsc_consulta (fecha TEXT, consulta TEXT, pagina TEXT, clics REAL, impresiones REAL,
        ctr REAL, posicion REAL, PRIMARY KEY (fecha, consulta, pagina));
      CREATE TABLE IF NOT EXISTS gsc_pagina (fecha TEXT, pagina TEXT, clics REAL, impresiones REAL, ctr REAL,
        posicion REAL, PRIMARY KEY (fecha, pagina));
      CREATE TABLE IF NOT EXISTS gsc_pais (fecha TEXT, pais TEXT, clics REAL, impresiones REAL, ctr REAL,
        posicion REAL, PRIMARY KEY (fecha, pais));
      CREATE TABLE IF NOT EXISTS gsc_dispositivo (fecha TEXT, dispositivo TEXT, clics REAL, impresiones REAL, ctr REAL,
        posicion REAL, PRIMARY KEY (fecha, dispositivo));
      CREATE TABLE IF NOT EXISTS gsc_cobertura (fecha TEXT PRIMARY KEY, impresiones_filas REAL, impresiones_totales REAL,
        filas INTEGER, cortado INTEGER, marcado INTEGER);
    """)
    return con


TOPE_FILAS = 100   # filas de consulta×página que guarda `guardar-gsc` por día


def actualizar(slug: str) -> int:
    """Carga en metricas.db las fotos diarias de Search Console (idempotente). Devuelve cuántos días cargó."""
    d = C.carpeta(slug) / "datos" / "gsc"
    if not d.is_dir():
        return 0
    con = _db(slug)
    n = 0
    with con:
        for f in sorted(d.glob("????-??-??.json")):
            datos = B.leer(f) or {}
            fecha = f.stem
            t = datos.get("totales") or {}
            con.execute("INSERT OR REPLACE INTO gsc_dia VALUES (?,?,?,?,?)", (fecha, _num(t, "clics", "clicks"),
                        _num(t, "impresiones", "impressions"), _num(t, "ctr"), _num(t, "posicion", "position")))
            # cuánto no se ve: las filas de consulta×página son una muestra (tope de filas al día y consultas anónimas
            # que Google no enseña). Los ficheros antiguos no llevan la marca «cortado»: se deduce del número de filas
            cp = datos.get("consulta_pagina") or []
            marcado = isinstance(datos.get("cortado"), bool)
            con.execute("INSERT OR REPLACE INTO gsc_cobertura VALUES (?,?,?,?,?,?)", (
                fecha, sum(_num(r, "impresiones", "impressions") for r in cp), _num(t, "impresiones", "impressions"), len(cp),
                int(datos["cortado"] if marcado else len(cp) >= TOPE_FILAS), int(marcado)))
            con.execute("DELETE FROM gsc_consulta WHERE fecha = ?", (fecha,))
            for r in datos.get("consulta_pagina") or []:
                con.execute("INSERT OR REPLACE INTO gsc_consulta VALUES (?,?,?,?,?,?,?)", (
                    fecha, r.get("query") or r.get("consulta") or "", r.get("page") or r.get("pagina") or "",
                    _num(r, "clics", "clicks"), _num(r, "impresiones", "impressions"), _num(r, "ctr"),
                    _num(r, "posicion", "position")))
            con.execute("DELETE FROM gsc_pagina WHERE fecha = ?", (fecha,))
            for r in datos.get("pagina") or []:
                con.execute("INSERT OR REPLACE INTO gsc_pagina VALUES (?,?,?,?,?,?)", (
                    fecha, r.get("page") or r.get("pagina") or "", _num(r, "clics", "clicks"),
                    _num(r, "impresiones", "impressions"), _num(r, "ctr"), _num(r, "posicion", "position")))
            for tabla, filas, claves in (("gsc_pais", datos.get("pais"), ("country", "pais")),
                                         ("gsc_dispositivo", datos.get("dispositivo"), ("device", "dispositivo"))):
                con.execute(f"DELETE FROM {tabla} WHERE fecha = ?", (fecha,))
                for r in filas or []:
                    con.execute(f"INSERT OR REPLACE INTO {tabla} VALUES (?,?,?,?,?,?)", (
                        fecha, str(r.get(claves[0]) or r.get(claves[1]) or ""), _num(r, "clics", "clicks"),
                        _num(r, "impresiones", "impressions"), _num(r, "ctr"), _num(r, "posicion", "position")))
            n += 1
    con.close()
    return n


def _herramienta(nombre: str, slug: str, *args: str, timeout: int = 900) -> str:
    """Ejecuta una herramienta; devuelve "" si fue bien o el motivo si falló (sin claves: las herramientas las tapan)."""
    exe = PL.raiz() / "herramientas" / nombre
    if not exe.exists():
        return f"{nombre}: no está instalada"
    try:
        r = subprocess.run([sys.executable, str(exe), "--cliente", slug, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"{nombre}: tardó más de {timeout // 60} min"
    if r.returncode != 0:
        return f"{nombre}: {(r.stderr or r.stdout).strip().splitlines()[-1][:200] if (r.stderr or r.stdout).strip() else f'salió con {r.returncode}'}"
    return ""


def recoger(slug: str, hoy: date | None = None) -> list:
    cfg = C.leer(slug)
    if (cfg.get("politicas") or {}).get("pausado"):
        return []
    caps = C.capacidades(cfg)
    hoy = hoy or datetime.now(timezone.utc).date()
    fallos = []
    if "gsc" in caps:
        fallos.append(_herramienta("guardar-gsc", slug))
    if hoy.weekday() == 0:   # los lunes: enlaces y bots (fotos semanales)
        if "bing" in caps:
            fallos.append(_herramienta("enlaces-bing", slug))
        if "analitica:cloudflare" in caps:
            fallos.append(_herramienta("bots-ia", slug, "--dias", "7"))
    if "analitica:mcp" in caps:   # la analítica propia de la web, por su servidor MCP (solo lectura)
        try:
            recoger_analitica_mcp(slug, hoy)
        except Exception as e:   # noqa: BLE001
            fallos.append(f"analítica por MCP: {str(e)[:200]}")
    actualizar(slug)
    try:   # web nueva: su lista de pasos avanza sola con los datos (y lanza la línea base y la estrategia)
        avanzar_aterrizaje(slug)
    except Exception as e:   # noqa: BLE001
        fallos.append(f"lista de pasos: {str(e)[:150]}")
    try:   # calendario de actualizaciones de Google (global; se descarga como mucho una vez cada 20 h) y su página en la
        # memoria de la web. Un fallo de red no se avisa: se queda la copia anterior y se apunta en recogidas.jsonl
        G = _cargar("hseo_google")
        g = G.actualizar()
        if g:
            B.anotar(C.carpeta(slug) / "datos" / "recogidas.jsonl", {"ts": B.ahora(), "aviso": g})
        _cargar("hseo_wiki").escribir(slug, "actualizaciones-google", G.wiki_texto(), ["status.search.google.com"],
                                      "calendario de actualizaciones de Google")
    except Exception:   # noqa: BLE001
        pass
    try:   # páginas que ha publicado otra persona desde el panel de la web: avisar para pedir su indexación
        aviso = paginas_nuevas(slug)
        if aviso:
            AVISOS[slug] = aviso
    except Exception as e:   # noqa: BLE001
        fallos.append(f"páginas nuevas: {str(e)[:150]}")
    try:   # veredicto (sin modelo) de las tandas cuya ventana ya acabó
        _cargar("hseo_tandas").vencidas(slug)
    except Exception as e:   # noqa: BLE001
        fallos.append(f"veredicto de tandas: {str(e)[:150]}")
    B.anotar(C.carpeta(slug) / "datos" / "recogidas.jsonl", {"ts": B.ahora(), "fallos": [f for f in fallos if f]})
    return [f for f in fallos if f]


AVISOS: dict = {}   # web → aviso de páginas nuevas de la última recogida (lo imprime `recoger`)
UA = "hermes-seo/0.1 (+https://github.com/noelserdna/hermes-seo)"


def _leer_url(url: str) -> str:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
            return r.read(20_000_000).decode("utf-8", "replace")
    except Exception:   # noqa: BLE001
        return ""


def urls_sitemap(inicio: str, limite: int = 40) -> set:
    """Todas las URL de un sitemap (siguiendo los índices). Vacío si no se pudo leer."""
    pend, vistos, urls = [inicio], set(), set()
    while pend and len(vistos) < limite:
        u = pend.pop(0)
        if u in vistos:
            continue
        vistos.add(u)
        xml = _leer_url(u)
        locs = re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", xml)
        if "<sitemapindex" in xml:
            pend += locs
        else:
            urls.update(locs)
    return urls


def paginas_nuevas(slug: str) -> str:
    """Compara el sitemap de la web con la foto anterior y devuelve el aviso de las páginas nuevas ("" si no hay, si
    la web no lo tiene activado o si es la primera foto). La foto solo crece: un sitemap viejo servido un día (una
    copia de respaldo, una caché) no hace que al siguiente se avise otra vez de lo mismo."""
    cfg = C.leer(slug)
    conf = cfg.get("indexacion") or {}
    if not conf.get("avisar_nuevas"):
        return ""
    urls = urls_sitemap(str(conf.get("sitemap") or f"{str(cfg.get('url') or '').rstrip('/')}/sitemap.xml"))
    if not urls:
        B.anotar(C.carpeta(slug) / "datos" / "recogidas.jsonl",
                 {"ts": B.ahora(), "aviso": "páginas nuevas: no se pudo leer el sitemap"})
        return ""
    foto = C.carpeta(slug) / "datos" / "paginas" / "sitemap.txt"
    foto.parent.mkdir(parents=True, exist_ok=True)
    antes = set(foto.read_text().split()) if foto.exists() else None
    foto.write_text("\n".join(sorted(urls | (antes or set()))) + "\n")
    if antes is None:
        return ""
    nuevas = sorted(urls - antes)
    if not nuevas:
        return ""
    B.anotar(foto.parent / "nuevas.jsonl", {"ts": B.ahora(), "urls": nuevas})
    nombre = cfg.get("nombre") or slug
    n = len(nuevas)
    lineas = [f"🆕 {nombre}: hay 1 página nueva en la web." if n == 1 else f"🆕 {nombre}: hay {n} páginas nuevas en la web."]
    lineas += [f"- {u}" for u in nuevas[:30]]
    if n > 30:
        lineas.append(f"- … y {n - 30} más (lista completa en datos/paginas/nuevas.jsonl)")
    lineas.append("Google no se entera solo: falta pedir su indexación en Search Console (Inspección de URLs → "
                  "Solicitar indexación; admite unas 10 al día).")
    texto = "\n".join(lineas)
    try:
        HC = _cargar("hseo_correo")
        if HC.por_correo(slug):
            plural = "s" if n != 1 else ""
            HC.encolar(slug, f"🆕 {nombre}: {n} página{plural} nueva{plural} sin pedir a Google", texto, tipo="aviso")
    except Exception:   # noqa: BLE001 — el aviso nunca frena la recogida
        pass
    return texto


def avanzar_aterrizaje(slug: str) -> str:
    """Vuelve a comprobar la lista de pasos de una web nueva (cada día, tras recoger) y avisa a su contacto de lo que
    avanza. Sin esto, un paso que depende del tiempo (los primeros datos de Google) no se cerraría nunca."""
    AT = _cargar("hseo_aterrizaje")
    e = AT.estado(slug)
    if not e or (e.get("completo") and e["lanzados"].get("estrategia")):
        return ""
    hechos = lambda x: {k for k, v in x["pasos"].items() if v.get("ok") or v.get("omitido")}
    antes, lanzados_antes = hechos(e), set(e.get("lanzados") or {})
    e2 = AT.comprobar(slug)
    nuevos = sorted(hechos(e2) - antes, key=int)
    lanzados = [k for k in e2.get("lanzados") or {} if k not in lanzados_antes and not k.endswith("-error")]
    if not nuevos and not lanzados:
        return ""
    titulos = {str(n): t for n, t, _, _ in AT.PASOS}
    cfg = C.leer(slug)
    if nuevos:   # un paso hecho enciende tareas periódicas (métricas, revisión mensual…): se crean ya, no en la próxima instalación
        script = next((p for p in (B.home() / "actual" / "encargado.sh",) if p.exists()), None)
        if script and not os.environ.get("HSEO_SIN_ENCARGADO"):
            subprocess.run(["bash", str(script), "crons", slug], capture_output=True, text=True, timeout=600)
    l = [f"Hola,\n\nEl alta de {cfg.get('nombre') or slug} va en {len(hechos(e2))} de {len(AT.PASOS)}."]
    if nuevos:
        l.append("Hecho ahora: " + "; ".join(titulos.get(n, n) for n in nuevos) + ".")
    nombres = {"linea-base": "la línea base (cómo está la web hoy, para medir lo que cambie)",
               "estrategia": "la estrategia y el mapa de temas (te llegará para que la apruebes)"}
    for k in lanzados:
        l.append(f"He puesto en marcha {nombres.get(k, k)}.")
    texto = "\n\n".join(l)
    try:
        HC = _cargar("hseo_correo")
        if HC.por_correo(slug):
            HC.encolar(slug, f"🛬 {cfg.get('nombre') or slug}: el alta avanza", texto, tipo="aviso")
    except Exception:   # noqa: BLE001 — el aviso nunca frena la recogida
        pass
    return texto


CAMPOS_EMBUDO = {"visitas": "visits", "descargas": "downloads", "pagos": "checkouts", "ventas": "sales"}


def recoger_analitica_mcp(slug: str, hoy: date | None = None) -> Path | None:
    """capacidades.analitica: {adaptador: mcp, embudo: {herramienta, args}, blog: {herramienta, args}} → una foto al
    día en datos/analitica/<fecha>.json con lo que devuelvan (embudo del negocio y efecto del blog)."""
    conf = (C.leer(slug).get("capacidades") or {}).get("analitica") or {}
    X = _cargar("hseo_mcp")
    foto = {}
    for clave in ("embudo", "blog"):
        h = conf.get(clave) or {}
        if h.get("herramienta"):
            foto[clave] = X.llamar(slug, h["herramienta"], h.get("args") or {})
    if not foto:
        return None
    hoy = hoy or datetime.now(timezone.utc).date()
    f = C.carpeta(slug) / "datos" / "analitica" / f"{hoy.isoformat()}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    B.escribir(f, {"fecha": hoy.isoformat(), **foto})
    return f


def analitica(slug: str) -> dict | None:
    """Lo último guardado de la analítica propia: este mes y el anterior del embudo, y el blog del mes."""
    d = C.carpeta(slug) / "datos" / "analitica"
    fotos = sorted(d.glob("*.json")) if d.is_dir() else []
    if not fotos:
        return None
    x = B.leer(fotos[-1]) or {}
    campos = {**CAMPOS_EMBUDO, **((((C.leer(slug).get("capacidades") or {}).get("analitica") or {}).get("campos")) or {})}
    meses = ((x.get("embudo") or {}).get("months")) or []
    def mes(m):
        return {k: int(_num(m, v)) for k, v in campos.items()} | {"mes": m.get("month", "")} if m else None
    blog = (x.get("blog") or {})
    bm = (blog.get("months") or [{}])[-1] if blog.get("months") else {}
    return {"fecha": x.get("fecha"), "mes": mes(meses[-1]) if meses else None, "anterior": mes(meses[-2]) if len(meses) > 1 else None,
            "blog": {"visitas": int(_num(bm, "visits")), "buscadores": int(_num(bm, "buscadores")), "ia": int(_num(bm, "ia")),
                     "publicados": int(_num(blog.get("posts") or {}, "published"))} if blog else None}


def _suma(con, desde: str, hasta: str, pagina: str | None = None) -> dict:
    if pagina:
        r = con.execute("SELECT COALESCE(SUM(clics),0), COALESCE(SUM(impresiones),0), "
                        "SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0), COUNT(DISTINCT fecha) "
                        "FROM gsc_pagina WHERE fecha BETWEEN ? AND ? AND rtrim(pagina,'/') = rtrim(?,'/')",
                        (desde, hasta, pagina)).fetchone()
    else:
        r = con.execute("SELECT COALESCE(SUM(clics),0), COALESCE(SUM(impresiones),0), "
                        "SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0), COUNT(*) "
                        "FROM gsc_dia WHERE fecha BETWEEN ? AND ?", (desde, hasta)).fetchone()
    clics, imp, pos, dias = r
    return {"clics": int(clics), "impresiones": int(imp), "ctr": round(clics / imp * 100, 2) if imp else 0.0,
            "posicion": round(pos, 1) if pos else None, "dias": dias}


# CTR de referencia por posición (orientativo, mezcla de escritorio y móvil). Es la única que se usa: la curva propia
# de cada web no se calcula (ninguna tiene clics para estimarla), y `resumen()` lo dice tal cual en `curva_ctr`.
CURVA_REFERENCIA = {1: 0.28, 2: 0.15, 3: 0.10, 4: 0.07, 5: 0.05, 6: 0.04, 7: 0.03, 8: 0.025, 9: 0.02, 10: 0.017}


def ctr_esperado(posicion: float | None) -> float:
    if not posicion:
        return 0.0
    p = max(1, round(posicion))
    return CURVA_REFERENCIA.get(p, 0.01 if p <= 20 else 0.003)


def _grupo(con, tabla: str, campo: str, desde: str, hasta: str, limite: int) -> list:
    filas = con.execute(
        f"SELECT {campo}, SUM(clics), SUM(impresiones), SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0) "
        f"FROM {tabla} WHERE fecha BETWEEN ? AND ? GROUP BY {campo} ORDER BY SUM(impresiones) DESC LIMIT ?",
        (desde, hasta, limite)).fetchall()
    return [{campo: k, "clics": int(c), "impresiones": int(i), "ctr": round(c / i * 100, 2) if i else 0.0,
             "posicion": round(p, 1) if p else None} for k, c, i, p in filas]


def _marca(slug: str) -> list:
    cfg = C.leer(slug)
    terminos = [str(t).lower() for t in (cfg.get("marca") or []) if str(t).strip()]
    if not terminos:
        base = str(cfg.get("dominio") or slug).lower().split(".")[0]
        terminos = [base] + ([str(cfg.get("nombre")).lower()] if cfg.get("nombre") else [])
    return sorted(set(terminos))


def _ultimo(con) -> date | None:
    r = con.execute("SELECT MAX(fecha) FROM gsc_dia").fetchone()[0]
    return date.fromisoformat(r) if r else None


# Consultas que son preguntas (español, inglés y portugués): lo que la gente pregunta de verdad, para el radar y los
# artículos. Una interrogativa al principio, o con tilde / entre signos en cualquier parte, o fórmulas de duda.
_PREGUNTA = re.compile(
    r"^(qu[eé]|c[oó]mo|cu[aá]l(es)?|cu[aá]nto?s?|cu[aá]ndo|d[oó]nde|por ?qu[eé]|para qu[eé]|qui[eé]n(es)?|se puede|puedo|"
    r"debo|es (bueno|malo|normal|seguro|peligroso)|hay que|diferencias? entre|"
    r"what|how|why|when|where|which|who|can|does|do|is|are|should|will|o que|como|quanto|qual|porque)\b"
    r"|\b(qu[eé]|c[oó]mo|cu[aá]l|cu[aá]ndo|d[oó]nde|por qu[eé]|para qu[eé] sirve)\b.*|¿|\?|\bvs\b|\bdiferencias? entre\b",
    re.I)


def es_pregunta(consulta: str) -> bool:
    q = (consulta or "").strip().lower()
    if not q:
        return False
    # «que»/«como» sin tilde en medio de la frase son conjunciones casi siempre: solo cuentan al principio
    if _PREGUNTA.match(q):
        return True
    return bool(re.search(r"[¿?]|\b(qué|cómo|cuál|cuándo|dónde|por qué|para qué sirve)\b|\bvs\b|\bdiferencias? entre\b", q))


def preguntas(slug: str, dias: int = 28, limite: int = 30, con=None) -> list:
    """Consultas-pregunta de los últimos N días: impresiones, clics, posición media y la página que más sale."""
    propia = con is None
    con = con or _db(slug)
    fin = _ultimo(con)
    if not fin:
        if propia:
            con.close()
        return []
    a, b = (fin - timedelta(days=dias - 1)).isoformat(), fin.isoformat()
    filas = {}
    for q, p, i, c, pos in con.execute(
            "SELECT consulta, pagina, SUM(impresiones), SUM(clics), SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0) "
            "FROM gsc_consulta WHERE fecha BETWEEN ? AND ? GROUP BY consulta, pagina", (a, b)):
        if not es_pregunta(q):
            continue
        f = filas.setdefault(q, {"consulta": q, "impresiones": 0, "clics": 0, "_pos": 0.0, "pagina": p, "_imp_pag": -1})
        f["impresiones"] += int(i or 0); f["clics"] += int(c or 0); f["_pos"] += (pos or 0) * (i or 0)
        if (i or 0) > f["_imp_pag"]:
            f["pagina"], f["_imp_pag"] = p, i or 0
    if propia:
        con.close()
    out = []
    for f in filas.values():
        f["posicion"] = round(f.pop("_pos") / f["impresiones"], 1) if f["impresiones"] else None
        f.pop("_imp_pag")
        out.append(f)
    return sorted(out, key=lambda f: f["impresiones"], reverse=True)[:limite]


# Página que sube sola: no se propone tocarla (no se arregla lo que funciona, y un cambio encima no se podría medir).
# Relativo y absoluto a la vez, para que pasar de 1 clic a 2 no cuente.
SUBE_FACTOR = 1.5   # ≥ +50 % de clics frente al periodo anterior
SUBE_CLICS = 5      # y ≥ +5 clics


def suben(slug: str, dias: int = 28, con=None) -> list:
    """Páginas con ≥ +50 % y ≥ +5 clics en los últimos N días frente a los N anteriores. Lista vacía si el periodo
    anterior no es comparable (menos del 90 % de los días): con una web recién llegada todo «sube»."""
    propia = con is None
    con = con or _db(slug)
    try:
        fin = _ultimo(con)
        if not fin:
            return []
        ini = fin - timedelta(days=dias - 1)
        a0 = ini - timedelta(days=dias)
        d_ahora = _suma(con, ini.isoformat(), fin.isoformat())["dias"]
        d_antes = _suma(con, a0.isoformat(), (ini - timedelta(days=1)).isoformat())["dias"]
        if not d_ahora or d_antes < 0.9 * d_ahora:
            return []
        out = []
        for url, ahora_, antes in con.execute(
                "SELECT MAX(pagina), SUM(CASE WHEN fecha >= ? THEN clics ELSE 0 END), SUM(CASE WHEN fecha < ? THEN clics ELSE 0 END) "
                "FROM gsc_pagina WHERE fecha BETWEEN ? AND ? GROUP BY rtrim(pagina,'/')",
                (ini.isoformat(), ini.isoformat(), a0.isoformat(), fin.isoformat())):
            ahora_, antes = int(ahora_ or 0), int(antes or 0)
            if ahora_ - antes >= SUBE_CLICS and ahora_ >= SUBE_FACTOR * antes:
                out.append({"pagina": url, "clics": ahora_, "clics_antes": antes})
        return sorted(out, key=lambda p: p["clics"] - p["clics_antes"], reverse=True)
    finally:
        if propia:
            con.close()


def cobertura_consultas(con, desde: str, hasta: str) -> dict:
    """Qué parte de las impresiones cubren las consultas que se ven (filas de consulta×página ÷ total sin dimensiones).
    El resto son consultas anónimas que Google no enseña y, los días «cortados», filas que no cupieron en el tope.
    Al agrupar por página Google cuenta una impresión por cada página propia que sale: puede pasar de 100 (se topa)."""
    filas, total, n, cortados, inferidos = con.execute(
        "SELECT COALESCE(SUM(impresiones_filas),0), COALESCE(SUM(impresiones_totales),0), COUNT(*), COALESCE(SUM(cortado),0), "
        "COALESCE(SUM(CASE WHEN cortado AND NOT marcado THEN 1 ELSE 0 END),0) FROM gsc_cobertura WHERE fecha BETWEEN ? AND ?",
        (desde, hasta)).fetchone()
    return {"impresiones_filas": int(filas), "impresiones_totales": int(total),
            "porcentaje": min(100, round(filas / total * 100)) if total else None,
            "dias": int(n), "dias_cortados": int(cortados), "dias_corte_deducido": int(inferidos), "tope_filas": TOPE_FILAS}


def resumen(slug: str, dias: int = 28) -> dict:
    con = _db(slug)
    fin = _ultimo(con)
    if not fin:
        con.close()
        return {"hay_datos": False}
    ini = fin - timedelta(days=dias - 1)
    ahora_ = _suma(con, ini.isoformat(), fin.isoformat())
    antes = _suma(con, (ini - timedelta(days=dias)).isoformat(), (ini - timedelta(days=1)).isoformat())
    serie = [{"fecha": f, "clics": int(c), "impresiones": int(i)} for f, c, i in con.execute(
        "SELECT fecha, clics, impresiones FROM gsc_dia WHERE fecha >= ? ORDER BY fecha", ((fin - timedelta(days=89)).isoformat(),))]
    cerca = [{"consulta": q, "pagina": p, "impresiones": int(i), "clics": int(c), "posicion": round(pos, 1)} for q, p, i, c, pos in con.execute(
        "SELECT consulta, pagina, SUM(impresiones) i, SUM(clics), SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0) pos "
        "FROM gsc_consulta WHERE fecha BETWEEN ? AND ? GROUP BY consulta, pagina HAVING pos BETWEEN 8 AND 20 ORDER BY i DESC LIMIT 15",
        (ini.isoformat(), fin.isoformat()))]
    # lejos: consultas en las que la página casi no aparece (más allá del puesto 20). El parte mira si alguna es justo
    # la que esa página debería ganar; «página dos» (8-20) no las ve
    lejos = [{"consulta": q, "pagina": p, "impresiones": int(i), "clics": int(c), "posicion": round(pos, 1)} for q, p, i, c, pos in con.execute(
        "SELECT consulta, pagina, SUM(impresiones) i, SUM(clics), SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0) pos "
        "FROM gsc_consulta WHERE fecha BETWEEN ? AND ? GROUP BY consulta, pagina HAVING pos > 20 ORDER BY i DESC LIMIT 40",
        (ini.isoformat(), fin.isoformat()))]
    a, b = ini.isoformat(), fin.isoformat()
    paginas = _grupo(con, "gsc_pagina", "pagina", a, b, 25)
    for p in paginas:   # clics que tendría con el CTR de referencia de su posición
        p["clics_esperados"] = round(p["impresiones"] * ctr_esperado(p["posicion"]), 1)
    bajo = sorted([p for p in paginas if p["impresiones"] >= 100 and p["clics"] < 0.5 * p["clics_esperados"]],
                  key=lambda p: p["clics_esperados"] - p["clics"], reverse=True)
    terminos = _marca(slug)
    marca = {"terminos": terminos, "consultas": 0, "clics": 0, "impresiones": 0}
    for q, c, i in con.execute("SELECT consulta, SUM(clics), SUM(impresiones) FROM gsc_consulta WHERE fecha BETWEEN ? AND ? "
                               "GROUP BY consulta", (a, b)):
        if any(t in (q or "").lower() for t in terminos):
            marca["consultas"] += 1; marca["clics"] += int(c); marca["impresiones"] += int(i)
    out = {"hay_datos": True, "hasta": fin.isoformat(), "dias": dias, "actual": ahora_, "anterior": antes,
           "serie": serie, "pagina_dos": cerca, "lejos": lejos, "paginas": paginas, "bajo_ctr": bajo[:10],
           "paises": _grupo(con, "gsc_pais", "pais", a, b, 10), "dispositivos": _grupo(con, "gsc_dispositivo", "dispositivo", a, b, 5),
           "marca": marca, "preguntas": preguntas(slug, dias, 20, con),
           "suben": suben(slug, dias, con), "cobertura_consultas": cobertura_consultas(con, a, b),
           "curva_ctr": "referencia (genérica por posición; la propia de la web no se calcula)"}
    con.close()
    return out


def comparar(slug: str, cambio_id: str, dias: int = 28) -> dict:
    """Antes/después de un cambio publicado: sus URL y el conjunto de la web (para descontar la tendencia)."""
    cambio = None
    try:
        for l in (C.carpeta(slug) / "cambios.jsonl").read_text().splitlines():
            r = json.loads(l)
            if r.get("id") == cambio_id or r.get("encargo") == cambio_id:
                cambio = r
    except OSError:
        pass
    if not cambio:
        raise Rechazo(f"No encuentro el cambio {cambio_id} en cambios.jsonl")
    dia = date.fromisoformat(cambio["ts"][:10])
    con = _db(slug)
    ultimo = _ultimo(con)
    if not ultimo or (ultimo - dia).days < dias:
        con.close()
        return {"cambio": cambio, "listo": False,
                "motivo": f"Aún no hay {dias} días de datos después del cambio (hay {max(0, (ultimo - dia).days) if ultimo else 0})"}
    a = ((dia - timedelta(days=dias)).isoformat(), (dia - timedelta(days=1)).isoformat())
    d = ((dia + timedelta(days=1)).isoformat(), (dia + timedelta(days=dias)).isoformat())
    urls = [u for u in ([cambio.get("url")] + (cambio.get("urls") or [])) if u]
    out = {"cambio": cambio, "listo": True, "web": {"antes": _suma(con, *a), "despues": _suma(con, *d)},
           "urls": {u: {"antes": _suma(con, *a, pagina=u), "despues": _suma(con, *d, pagina=u)} for u in urls}}
    try:   # una actualización de Google en la ventana medida invalida el «antes y después» como prueba de nuestro cambio
        G = _cargar("hseo_google")
        out["actualizaciones_google"] = G.solapes(a[0], d[1])
        out["aviso_google"] = G.aviso(a[0], d[1])
    except Exception:   # noqa: BLE001
        pass
    con.close()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="hseo_datos.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("recoger", "actualizar"):
        sub.add_parser(n).add_argument("web")
    r = sub.add_parser("resumen"); r.add_argument("web"); r.add_argument("--dias", type=int, default=28)
    c = sub.add_parser("comparar"); c.add_argument("web"); c.add_argument("cambio")
    q = sub.add_parser("preguntas"); q.add_argument("web"); q.add_argument("--dias", type=int, default=28)
    x = ap.parse_args(argv)
    try:
        if x.cmd == "recoger":
            fallos = recoger(x.web)
            if fallos:
                print(f"⚠️ No se pudieron recoger todos los datos de {x.web}:\n" + "\n".join(f"- {f}" for f in fallos))
            if AVISOS.get(x.web):
                print(AVISOS[x.web])
        elif x.cmd == "actualizar":
            print(f"{actualizar(x.web)} días cargados")
        elif x.cmd == "resumen":
            print(json.dumps(resumen(x.web, x.dias), ensure_ascii=False, indent=1))
        elif x.cmd == "preguntas":
            print(json.dumps(preguntas(x.web, x.dias), ensure_ascii=False, indent=1))
        elif x.cmd == "comparar":
            print(json.dumps(comparar(x.web, x.cambio), ensure_ascii=False, indent=1))
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
