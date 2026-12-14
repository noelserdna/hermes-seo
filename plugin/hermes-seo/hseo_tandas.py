"""Tandas: mejorar páginas por grupos (no de una en una) con un grupo de control, para poder medir el efecto.

Una tanda = unas pocas páginas tratadas (≤4) + páginas de control parecidas que no se tocan + lo de antes guardado +
una ventana de medida (28 días si es título/meta, 56 si es contenido). Vive en clientes/<web>/tandas/<id>.json.
Las elige el código (no un modelo) desde metricas.db; el trabajo lo hace la pipeline cambio-seo en un solo encargo.

  hseo_tandas.py proponer <web>          candidatas y control (no crea nada)
  hseo_tandas.py crear <web>             crea la tanda siguiente con lo propuesto (guarda título, meta y H1 de antes)
  hseo_tandas.py lanzar <web> <id> [--forzar "<motivo>"]   lanza su encargo (cambio-seo) y lo apunta en la tanda
  hseo_tandas.py lista <web>  ·  hseo_tandas.py veredicto <web> <id>

Límites (se comprueban al crear y al lanzar): como mucho 4 páginas por tanda, las páginas en ventana abierta no
pasan del 40 % de las impresiones de la web, una página no está en dos tandas abiertas (ni como control).

Freno de Google: no se lanza con una actualización de Google en curso, terminada hace menos de 7 días o anunciada
(hseo_google.freno): lo que se moviera no se podría atribuir. Salida: --forzar "<motivo>", que queda en la tanda.

Método del veredicto. Cada tanda guarda al crearse el número de método con el que se la juzgará (`metodo`), para no
cambiar la regla con la ventana abierta:
  1  (hasta el 14-12-2026) clics esperados = impresiones después × CTR antes × (CTR del control después / antes);
     z ≥ 1,64; mínimos de 1.000 impresiones por lado y 10 clics esperados. Se conserva tal cual (_regla_1).
  2  (declarado el 14-12-2026) título/meta: la misma fórmula de esperados; contenido y enlaces (mueven la posición):
     esperados = clics antes × (clics del control después / antes). Prueba exacta de Poisson, p ≤ 0,05 a una cola.
     Mínimos: 5 clics esperados y 200 impresiones por lado. Si el grupo de control tiene menos de 20 clics antes, el
     control es el resto de la web no tratada. Si al acabar la ventana no llega al mínimo, se amplía una sola vez al
     doble. No baja el listón para dar más «funcionó»: con 5 esperados hacen falta 10 observados.
Las tandas creadas antes (sin `metodo`: T1-T3) se juzgan con el 2, declarado antes de mirar sus datos, y su veredicto
enseña los DOS resultados etiquetados (`veredictos`), el de la regla antigua con su ventana original.
"""
from __future__ import annotations

import html
import importlib.util
import json
import math
import os
import re
import sys
import time
import urllib.request
from datetime import date, timedelta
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
D = _cargar("hseo_datos")
Rechazo = B.Rechazo
MAX_PAGINAS = 4
MAX_CUOTA = 0.40
MIN_IMPRESIONES = 100
MIN_DIAS = 21
VENTANA = {"titulo-meta": 28, "contenido": 56, "enlaces": 56}
METODO = 2                # método de veredicto de las tandas nuevas (se guarda en cada tanda al crearla)
METODO_DECLARADO = "2026-12-14"
METODOS = {1: "regla antigua: z ≥ 1,64 sobre el CTR a igual posición; mínimos de 1.000 impresiones por lado y 10 clics esperados",
           2: "prueba exacta de Poisson (p ≤ 0,05 a una cola); mínimos de 5 clics esperados y 200 impresiones por lado; "
              "título/meta por CTR a igual posición, contenido y enlaces por clics; control «resto de la web» si el grupo "
              "tiene menos de 20 clics antes; una sola ampliación de ventana"}
POR_CLICS = ("contenido", "enlaces")   # jugadas que buscan subir de posición: se miden por clics, no por CTR a igual posición
MIN_ESPERADOS = 5         # clics esperados: con 5 hacen falta 10 observados para afirmar algo (P = 0,032)
MIN_IMP_LADO = 200        # impresiones de las tratadas antes y después
MIN_CLICS_CONTROL = 20    # clics antes del grupo de control; por debajo, el control es el resto de la web
MIN_CLICS_RESTO = 5       # y si ni el resto de la web llega a esto, no hay con qué descontar la tendencia
P_MAX = 0.05


def _dir(slug: str) -> Path:
    return C.carpeta(slug) / "tandas"


def _norm(u: str) -> str:
    return str(u or "").rstrip("/")


def listar(slug: str) -> list:
    d = _dir(slug)
    return [B.leer(f) for f in sorted(d.glob("T*.json")) if not f.stem.endswith("-veredicto")] if d.is_dir() else []


def abiertas(slug: str) -> list:
    return [t for t in listar(slug) if t and t.get("estado", "abierta") == "abierta"]


def _ocupadas(slug: str) -> set:
    s = set()
    for t in abiertas(slug):
        s |= {_norm(p["url"]) for p in t.get("paginas", [])} | {_norm(u) for u in t.get("control", [])}
    hace = time.time() - 28 * 86400
    for r in _cargar("hseo_estado")._jsonl(C.carpeta(slug) / "cambios.jsonl"):
        if _cargar("hseo_estado")._ts(r.get("ts")) >= hace:
            s |= {_norm(u) for u in [r.get("url")] + (r.get("urls") or []) if u}
    return s


def _paginas(slug: str) -> tuple[list, int]:
    """Páginas de los últimos 28 días con días de datos y estabilidad (impresiones de la 1.ª mitad frente a la 2.ª)."""
    con = D._db(slug)
    fin = D._ultimo(con)
    if not fin:
        con.close()
        return [], 0
    a, m, b = (fin - timedelta(days=27)).isoformat(), (fin - timedelta(days=14)).isoformat(), fin.isoformat()
    total = int(con.execute("SELECT COALESCE(SUM(impresiones),0) FROM gsc_dia WHERE fecha BETWEEN ? AND ?", (a, b)).fetchone()[0])
    filas = con.execute(
        "SELECT pagina, SUM(clics), SUM(impresiones), SUM(posicion*impresiones)/NULLIF(SUM(impresiones),0), COUNT(DISTINCT fecha), "
        "SUM(CASE WHEN fecha <= ? THEN impresiones ELSE 0 END) FROM gsc_pagina WHERE fecha BETWEEN ? AND ? GROUP BY pagina",
        (m, a, b)).fetchall()
    sube = {_norm(p["pagina"]): p for p in D.suben(slug, 28, con)}
    con.close()
    out = []
    for url, c, i, pos, dias, prim in filas:
        seg = i - prim
        out.append({"url": url, "clics": int(c), "impresiones": int(i), "posicion": round(pos, 1) if pos else None, "dias": dias,
                    "estable": bool(prim and seg and 0.5 <= seg / prim <= 2.0), "sube": sube.get(_norm(url)),
                    "esperados": round(i * D.ctr_esperado(pos), 1)})
    return out, total


def _excluida(url: str) -> bool:
    ruta = "/" + url.split("://", 1)[-1].split("/", 1)[-1] if "://" in url else url
    return ruta in ("/", "") or ruta.startswith(("/blog/tema/", "/tag/", "/categoria/"))


def proponer(slug: str, n: int = 3) -> dict:
    pags, total = _paginas(slug)
    ocup = _ocupadas(slug)
    validas = [p for p in pags if not _excluida(p["url"]) and _norm(p["url"]) not in ocup and p["posicion"]
               and p["impresiones"] >= MIN_IMPRESIONES and p["dias"] >= MIN_DIAS and p["estable"]]
    cand = sorted([p for p in validas if 4 <= p["posicion"] <= 20 and p["clics"] < p["esperados"]],
                  key=lambda p: p["esperados"] - p["clics"], reverse=True)
    # una página que sube sola (≥ +50 % y ≥ +5 clics frente a los 28 días anteriores) no se toca
    suben = [{"url": p["url"], "clics": p["sube"]["clics"], "clics_antes": p["sube"]["clics_antes"]} for p in cand if p["sube"]]
    cand = [p for p in cand if not p["sube"]]
    tratadas = cand[:min(n, MAX_PAGINAS)]
    for p in tratadas:
        p["jugada"] = "titulo-meta" if p["posicion"] <= 7 else ("contenido" if p["posicion"] <= 15 else "enlaces")
    usados = {_norm(p["url"]) for p in tratadas}
    pos_media = sum(p["posicion"] for p in tratadas) / len(tratadas) if tratadas else 8
    control = sorted([p for p in pags if _norm(p["url"]) not in usados | ocup and not _excluida(p["url"]) and p["posicion"]
                      and p["impresiones"] >= 50 and p["dias"] >= MIN_DIAS and p["estable"]],
                     key=lambda p: abs(p["posicion"] - pos_media))[:6]
    return {"tratadas": tratadas, "control": control, "total_impresiones": total, "no_tocar_suben": suben}


def _antes(url: str) -> dict:
    if os.environ.get("HSEO_SIN_RED"):
        return {}
    try:
        r = urllib.request.Request(url, headers={"User-Agent": "hermes-seo/0.1 (lectura)"})
        h = urllib.request.urlopen(r, timeout=20).read().decode("utf-8", "replace")
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        d = re.search(r'<meta name="description" content="(.*?)"', h)
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        return {"title": html.unescape(t.group(1).strip()) if t else "", "meta": html.unescape(d.group(1)) if d else "",
                "h1": re.sub(r"<[^>]+>", "", html.unescape(h1.group(1))).strip() if h1 else ""}
    except Exception as e:   # noqa: BLE001
        return {"error": str(e)[:120]}


def limites(slug: str, urls: list, excluir: str = "") -> None:
    if len(urls) > MAX_PAGINAS:
        raise Rechazo(f"Una tanda lleva como mucho {MAX_PAGINAS} páginas")
    pags, total = _paginas(slug)
    imp = {_norm(p["url"]): p["impresiones"] for p in pags}
    otras = [t for t in abiertas(slug) if t.get("id") != excluir]
    en_ventana = set()
    for t in otras:
        en_ventana |= {_norm(p["url"]) for p in t.get("paginas", [])}
        choque = {_norm(u) for u in urls} & ({_norm(p["url"]) for p in t.get("paginas", [])} | {_norm(u) for u in t.get("control", [])})
        if choque:
            raise Rechazo(f"{', '.join(sorted(choque))} ya está en la tanda {t['id']} (tratada o de control)")
    cuota = sum(imp.get(u, 0) for u in en_ventana | {_norm(u) for u in urls}) / total if total else 0
    if cuota > MAX_CUOTA:
        raise Rechazo(f"Con esta tanda, el {cuota:.0%} de las impresiones estaría en ventana abierta (máximo {MAX_CUOTA:.0%})")


def crear(slug: str, propuesta: dict | None = None) -> dict:
    pr = propuesta or proponer(slug)
    if not pr["tratadas"]:
        raise Rechazo("No hay páginas candidatas (≥100 impresiones, 21 días de datos, estables, posición 4-20 y pocos clics)")
    limites(slug, [p["url"] for p in pr["tratadas"]])
    n = len(listar(slug)) + 1
    tid = f"T{n}"
    while (_dir(slug) / f"{tid}.json").exists():
        n += 1; tid = f"T{n}"
    jugada = pr["tratadas"][0].get("jugada", "titulo-meta")
    t = {"id": tid, "estado": "abierta", "creada": date.today().isoformat(), "jugada": jugada, "metodo": METODO,
         "ventana_dias": VENTANA.get(jugada, 28), "tipo": "mejora medida con grupo de control",
         "paginas": [{"url": p["url"], "jugada": p.get("jugada"), "antes": _antes(p["url"]),
                      "linea_base": {k: p[k] for k in ("impresiones", "clics", "posicion")}} for p in pr["tratadas"]],
         "control": [p["url"] for p in pr["control"]]}
    _dir(slug).mkdir(parents=True, exist_ok=True)
    B.escribir(_dir(slug) / f"{tid}.json", t)
    return t


def leer(slug: str, tid: str) -> dict:
    t = B.leer(_dir(slug) / f"{tid}.json")
    if not t:
        raise Rechazo(f"No existe la tanda {tid}")
    return t


def lanzar(slug: str, tid: str, quien: str = "", forzar: str = "") -> dict:
    t = leer(slug, tid)
    if t.get("encargo"):
        return {"id": t["encargo"], "duplicado": True}
    limites(slug, [p["url"] for p in t["paginas"]], excluir=tid)
    # freno de Google: con una actualización en curso, recién terminada o anunciada no se lanza (no se podría medir)
    G = _cargar("hseo_google")
    try:
        G.actualizar()   # como mucho una descarga cada 20 h; si la red falla, vale la copia anterior
    except Exception:   # noqa: BLE001
        pass
    fr = G.freno()
    forzar = str(forzar or "").strip()
    if fr["frena"]:
        if not forzar:
            raise Rechazo(f"No lanzo la tanda {tid}: {fr['motivo']}. Lo que se mueva estos días puede ser cosa de Google "
                          f"y la tanda no se podría medir. Para lanzarla de todos modos: hseo tanda lanzar {slug} {tid} "
                          f'--forzar "<motivo>" (el motivo queda guardado en la tanda y sale en su veredicto).')
        t["forzada"] = {"motivo": forzar, "ts": B.ahora(), "quien": quien or "", "freno": fr["motivo"], "clase": fr["clase"]}
    a = fr.get("actualizacion") or {}
    t["google_al_lanzar"] = {"ts": B.ahora(), "frena": fr["frena"], "clase": fr["clase"], "motivo": fr["motivo"],
                             "actualizacion": a.get("nombre") or ""}
    lineas = [f"({i}) {p['url']}: {p['linea_base']['impresiones']} impresiones y {p['linea_base']['clics']} clics en 28 días, "
              f"posición {p['linea_base']['posicion']}" for i, p in enumerate(t["paginas"], 1)]
    hipotesis = "mejor posición y más clics" if t.get("jugada") in POR_CLICS else "más clics a igual posición"
    que = (f"Tanda {tid} ({t['jugada']}; mejora de resultados en Google, {len(t['paginas'])} páginas en un solo PR). Para cada una: "
           "título (40-60 caracteres) y meta descripción que respondan mejor a lo que se busca, primer párrafo con la respuesta "
           "arriba, y 2-4 enlaces internos entrantes desde páginas relacionadas. Páginas: " + "; ".join(lineas) +
           f". Lo de antes está guardado en tandas/{tid}.json. NO tocar las páginas de control: " +
           ", ".join(t["control"]) + f". Hipótesis: {hipotesis} en {t['ventana_dias']} días.")
    e = _cargar("hseo_encargos").lanzar(slug, "cambio-seo", {"que": que}, quien=quien or "tanda")
    t["encargo"] = e["id"]
    B.escribir(_dir(slug) / f"{tid}.json", t)
    return e


def _cola_poisson(k: int, lam: float, superior: bool) -> float:
    """Prueba exacta: P(X ≥ k) si `superior`, P(X ≤ k) si no, con X ~ Poisson(lam)."""
    if lam <= 0:
        return 1.0

    def acumulada(n: int) -> float:   # P(X ≤ n), sumando término a término (con logaritmos: no desborda con lam grande)
        if n < 0:
            return 0.0
        return min(1.0, sum(math.exp(i * math.log(lam) - lam - math.lgamma(i + 1)) for i in range(n + 1)))
    return max(0.0, 1.0 - acumulada(k - 1)) if superior else acumulada(k)


def _grupo(con, urls: list, rango: tuple, fuera: bool = False) -> dict:
    """Clics, impresiones y posición (ponderada) de un grupo de páginas en un rango; con `fuera`, de todas las demás."""
    claves = sorted({_norm(u) for u in urls})
    if not claves and not fuera:
        return {"clics": 0, "impresiones": 0, "posicion": None}
    donde = (f"AND rtrim(pagina,'/') {'NOT ' if fuera else ''}IN ({','.join('?' * len(claves))})") if claves else ""
    c, i, pos = con.execute("SELECT COALESCE(SUM(clics),0), COALESCE(SUM(impresiones),0), "
                            "SUM(posicion * impresiones) / NULLIF(SUM(impresiones), 0) FROM gsc_pagina "
                            f"WHERE fecha BETWEEN ? AND ? {donde}", (*rango, *claves)).fetchone()
    return {"clics": int(c), "impresiones": int(i), "posicion": round(pos, 1) if pos else None}


def _medir(slug: str, t: dict, d0: date, v_antes: int, v_despues: int, con) -> dict:
    """Las cifras de una ventana: tratadas, grupo de control y resto de la web no tratada (ni aquí ni en otra tanda).
    El «antes» son siempre los días de la ventana original, justo antes del cambio; si la ventana se amplía solo crece
    el «después» (el control, medido en los mismos días, lleva ya dentro la diferencia de duración)."""
    antes = ((d0 - timedelta(days=v_antes + 3)).isoformat(), (d0 - timedelta(days=4)).isoformat())
    despues = (d0.isoformat(), (d0 + timedelta(days=v_despues - 1)).isoformat())
    tr = [p["url"] for p in t["paginas"]]
    otras = [p["url"] for x in listar(slug) if x and x.get("id") != t.get("id") and x.get("encargo") for p in x.get("paginas", [])]
    return {"antes": antes, "despues": despues,
            "tratadas": {"antes": _grupo(con, tr, antes), "despues": _grupo(con, tr, despues)},
            "control": {"antes": _grupo(con, t.get("control") or [], antes), "despues": _grupo(con, t.get("control") or [], despues)},
            "resto": {"antes": _grupo(con, tr + otras, antes, fuera=True), "despues": _grupo(con, tr + otras, despues, fuera=True)}}


def _regla_1(m: dict) -> dict:
    """Método 1, la regla antigua, sin tocar: clics esperados de las tratadas = sus impresiones después × su CTR antes
    × (CTR del control después / antes). z = (observados − esperados) / √esperados. Tres salidas."""
    ca, ia = m["tratadas"]["antes"]["clics"], m["tratadas"]["antes"]["impresiones"]
    cd, id_ = m["tratadas"]["despues"]["clics"], m["tratadas"]["despues"]["impresiones"]
    kca, kia = m["control"]["antes"]["clics"], m["control"]["antes"]["impresiones"]
    kcd, kid = m["control"]["despues"]["clics"], m["control"]["despues"]["impresiones"]
    ctr_a = ca / ia if ia else 0
    factor = ((kcd / kid) / (kca / kia)) if kia and kid and kca else 1.0
    esperados = id_ * ctr_a * factor
    z = (cd - esperados) / math.sqrt(esperados) if esperados > 0 else 0.0
    if min(ia, id_) < 1000 or esperados < 10:
        salida, expl = "no-se-puede-saber", f"muy pocos datos ({ia} y {id_} impresiones; {esperados:.1f} clics esperados)"
    elif z >= 1.64:
        salida, expl = "funciono", f"{cd} clics frente a {esperados:.1f} esperados (z {z:.2f})"
    else:
        salida = "empeoro" if z <= -1.64 else "no-funciono"
        expl = f"{cd} clics frente a {esperados:.1f} esperados (z {z:.2f})"
    return {"metodo": 1, "regla": METODOS[1], "salida": salida, "explicacion": expl, "z": round(z, 2),
            "esperados": round(esperados, 1), "observados": cd, "control": "grupo de control",
            "ventana": {"antes": list(m["antes"]), "despues": list(m["despues"])}}


def _regla_2(jugada: str, m: dict) -> dict:
    """Método 2 (ver la cabecera). Devuelve además `ampliable`: no llega al mínimo, pero con el doble de «después»
    podría llegar (si lo que falta está en el «antes» o en el control, ampliar solo bloquearía las páginas)."""
    ta, td = m["tratadas"]["antes"], m["tratadas"]["despues"]
    ca, ia, cd, id_ = ta["clics"], ta["impresiones"], td["clics"], td["impresiones"]
    usado, k = "grupo de control", m["control"]
    if k["antes"]["clics"] < MIN_CLICS_CONTROL:
        usado, k = "resto de la web no tratada", m["resto"]
    kca, kia, kcd, kid = k["antes"]["clics"], k["antes"]["impresiones"], k["despues"]["clics"], k["despues"]["impresiones"]
    nota_control = "" if usado == "grupo de control" else (
        f"; control: el resto de la web no tratada, porque el grupo de control solo tiene {m['control']['antes']['clics']} "
        f"clics antes (mínimo {MIN_CLICS_CONTROL})")
    por_clics = jugada in POR_CLICS
    hay_control = kca >= (MIN_CLICS_CONTROL if usado == "grupo de control" else MIN_CLICS_RESTO) and (por_clics or (kia and kid))
    if por_clics:
        formula = "clics antes × (clics del control después / antes)"
        factor = kcd / kca if kca else 1.0
        esperados = ca * factor
    else:
        formula = "impresiones después × CTR antes × (CTR del control después / antes)"
        factor = ((kcd / kid) / (kca / kia)) if kia and kid and kca else 1.0
        esperados = id_ * (ca / ia if ia else 0) * factor
    frente = f"{cd} clics frente a {esperados:.1f} esperados"
    extra = ""
    if por_clics:   # estas jugadas buscan subir: se enseña también lo que pasó con las impresiones y la posición
        extra = (f"; impresiones {ia} → {id_}, posición {ta['posicion'] if ta['posicion'] is not None else '—'} → "
                 f"{td['posicion'] if td['posicion'] is not None else '—'}")
    p_sup, p_inf = _cola_poisson(cd, esperados, True), _cola_poisson(cd, esperados, False)
    ampliable = False
    if not hay_control:
        salida = "no-se-puede-saber"
        expl = (f"{frente} sin descontar la tendencia: no hay control fiable (el grupo de control tiene "
                f"{m['control']['antes']['clics']} clics antes y el resto de la web {m['resto']['antes']['clics']}; "
                f"mínimos {MIN_CLICS_CONTROL} y {MIN_CLICS_RESTO})")
    elif esperados < MIN_ESPERADOS or min(ia, id_) < MIN_IMP_LADO:
        salida = "no-se-puede-saber"
        faltas = []
        if esperados < MIN_ESPERADOS:
            faltas.append(f"menos de {MIN_ESPERADOS} clics esperados")
        if min(ia, id_) < MIN_IMP_LADO:
            faltas.append(f"{ia} impresiones antes y {id_} después (mínimo {MIN_IMP_LADO} por lado)")
        expl = f"{frente}: muy pocos datos ({'; '.join(faltas)})"
        ampliable = ia >= MIN_IMP_LADO and 2 * esperados >= MIN_ESPERADOS and 2 * id_ >= MIN_IMP_LADO
    elif p_sup <= P_MAX:
        salida, expl = "funciono", f"{frente} (Poisson exacta, p {p_sup:.3f})"
    elif p_inf <= P_MAX:
        salida, expl = "empeoro", f"{frente} (Poisson exacta, p {p_inf:.3f} por abajo)"
    else:
        salida, expl = "no-funciono", f"{frente} (Poisson exacta, p {p_sup:.3f}: no se distingue del azar)"
    return {"metodo": 2, "regla": METODOS[2], "salida": salida, "explicacion": expl + extra + nota_control,
            "formula": formula, "esperados": round(esperados, 1), "observados": cd,
            "p_mas": round(p_sup, 4), "p_menos": round(p_inf, 4), "control": usado, "ampliable": ampliable,
            "control_cifras": {"antes": [kca, kia], "despues": [kcd, kid]},
            "ventana": {"antes": list(m["antes"]), "despues": list(m["despues"])}}


def veredicto(slug: str, tid: str, hoy: date | None = None) -> dict:
    """Sin modelo. Día 0 = publicación + 3 días. Juzga el método 2 (ver la cabecera); las tandas creadas con el 1
    (sin `metodo`) dan además el resultado de la regla antigua, etiquetado. Tres salidas y «no se puede saber»."""
    t = leer(slug, tid)
    pub = next((r for r in _cargar("hseo_estado")._jsonl(C.carpeta(slug) / "cambios.jsonl")
                if t.get("encargo") and r.get("encargo") == t["encargo"]), None)
    if not pub:
        return {"tanda": tid, "listo": False, "motivo": "aún no está publicada"}
    d0 = date.fromisoformat(pub["ts"][:10]) + timedelta(days=3)
    v0 = int(t.get("ventana_dias") or 28)
    v = v0 * (2 if t.get("ventana_ampliada") else 1)
    con = D._db(slug)
    ultimo = D._ultimo(con)
    if not ultimo or (ultimo - d0).days < v - 1:
        con.close()
        return {"tanda": tid, "listo": False, "motivo": f"faltan datos: la ventana acaba el {(d0 + timedelta(days=v - 1)).isoformat()}"
                + (" (ampliada una vez al doble)" if t.get("ventana_ampliada") else "")}
    creada_con = int(t.get("metodo") or 1)
    m = _medir(slug, t, d0, v0, v, con)
    nueva = _regla_2(str(t.get("jugada") or "titulo-meta"), m)
    antigua = _regla_1(_medir(slug, t, d0, v0, v0, con)) if creada_con < 2 else None   # con su ventana original
    con.close()
    if nueva.pop("ampliable") and not t.get("ventana_ampliada"):
        # no llega al mínimo: se alarga la ventana una sola vez al doble antes de cerrar (y solo si así puede llegar)
        t["ventana_ampliada"] = True
        t["ampliada"] = {"ts": B.ahora(), "motivo": nueva["explicacion"], "hasta": (d0 + timedelta(days=2 * v0 - 1)).isoformat()}
        B.escribir(_dir(slug) / f"{tid}.json", t)
        return {"tanda": tid, "listo": False, "ventana_ampliada": True, "metodo": METODO,
                "motivo": f"a los {v0} días no llega al mínimo ({nueva['explicacion']}): la ventana se amplía una sola vez, "
                          f"hasta el {t['ampliada']['hasta']}"}
    salida = nueva["salida"]
    etiqueta = f"método {METODO}" + (f", declarado el {METODO_DECLARADO} con la tanda abierta" if antigua else "")
    expl = f"[{etiqueta}] {nueva['explicacion']}"
    if t.get("ventana_ampliada"):
        expl += f". Ventana ampliada una vez, de {v0} a {v} días"
    if antigua:
        expl += f". [método 1, la regla con la que se creó, a título informativo] {antigua['salida']}: {antigua['explicacion']}"
    ag, confianza = "", "normal"
    try:   # el grupo de control descuenta la tendencia, pero una actualización de Google puede mover distinto a cada página
        G = _cargar("hseo_google")
        ag = G.aviso(m["antes"][0], m["despues"][1])
        if G.solapes(*m["despues"]) and not G.solapes(*m["antes"]):
            confianza = "baja"   # la actualización cae solo en el «después»: la salida no cambia, la confianza sí
    except Exception:   # noqa: BLE001
        pass
    if ag:
        expl += f". ⚠️ {ag}"
    if confianza == "baja":
        expl += " Confianza baja: la actualización cae en el «después» y no en el «antes»."
    gl = t.get("google_al_lanzar") or {}
    if t.get("forzada"):
        expl += f". Se lanzó forzando el freno de Google ({t['forzada'].get('freno')}); motivo: «{t['forzada'].get('motivo')}»"
    elif gl.get("frena"):
        expl += f". Al lanzarla: {gl.get('motivo')}"
    veredictos = {f"nueva (método {METODO})": nueva}
    if antigua:
        veredictos["antigua (método 1)"] = antigua
    r = {"tanda": tid, "listo": True, "ts": B.ahora(), "metodo": METODO, "metodo_texto": METODOS[METODO],
         "metodo_al_crear": creada_con, "metodo_declarado": METODO_DECLARADO,
         "salida": salida, "explicacion": expl, "p": nueva["p_mas"], "z": antigua["z"] if antigua else None,
         "aviso_google": ag, "confianza": confianza, "google_al_lanzar": gl or None, "forzada": t.get("forzada"),
         "jugada": t.get("jugada"), "ventana_dias": v, "ventana_ampliada": bool(t.get("ventana_ampliada")),
         "tratadas": {"antes": [m["tratadas"]["antes"]["clics"], m["tratadas"]["antes"]["impresiones"]],
                      "despues": [m["tratadas"]["despues"]["clics"], m["tratadas"]["despues"]["impresiones"]],
                      "posicion": [m["tratadas"]["antes"]["posicion"], m["tratadas"]["despues"]["posicion"]]},
         "control": {"usado": nueva["control"], **nueva["control_cifras"]},
         "esperados": nueva["esperados"], "veredictos": veredictos,
         "coinciden": (antigua["salida"] == salida) if antigua else None}
    B.escribir(_dir(slug) / f"{tid}-veredicto.json", r)
    t["estado"] = "cerrada"
    B.escribir(_dir(slug) / f"{tid}.json", t)
    try:
        _cargar("hseo_wiki").regenerar_cambios(slug)
    except Exception:   # noqa: BLE001
        pass
    if salida == "empeoro":
        tr = [p["url"] for p in t["paginas"]]
        try:
            _cargar("hseo_puertas").abrir(slug, tipo="mantenimiento", titulo=f"🩺 La tanda {tid} empeoró los clics",
                                         texto=f"{expl}. Lo de antes está guardado en tandas/{tid}.json: se puede volver atrás.",
                                         hallazgos=[{"url": u, "accion": "revertir", "a": "lo guardado en la tanda"} for u in tr])
        except Exception:   # noqa: BLE001
            pass
    return r


def cerrar_por_encargo(slug: str, eid: str, motivo: str = "su encargo se descartó") -> list:
    """Si el encargo de una tanda se descarta, la tanda nunca se publicará: se cierra (sin veredicto) para que sus
    páginas dejen de estar reservadas. Devuelve los ids cerrados."""
    out = []
    for t in abiertas(slug):
        if eid and t.get("encargo") == eid:
            t["estado"] = "cerrada"
            t["cierre"] = {"motivo": motivo, "fecha": date.today().isoformat()}
            B.escribir(_dir(slug) / f"{t['id']}.json", t)
            out.append(t["id"])
    return out


def vencidas(slug: str) -> list:
    """Lo llama la recogida diaria: da el veredicto de las tandas publicadas cuya ventana ya acabó."""
    out = []
    for t in abiertas(slug):
        if t.get("encargo"):
            r = veredicto(slug, t["id"])
            if r.get("listo"):
                out.append(r)
    return out


def main(argv=None) -> int:
    a = list(argv if argv is not None else sys.argv[1:])
    forzar = None
    if "--forzar" in a:   # solo vale con «lanzar», y siempre con su motivo
        i = a.index("--forzar")
        forzar = a[i + 1].strip() if i + 1 < len(a) else ""
        del a[i:i + 2]
    try:
        if forzar is not None and (a[:1] != ["lanzar"] or not forzar):
            raise Rechazo('--forzar va con «lanzar» y con su motivo: hseo tanda lanzar <web> <id> --forzar "<motivo>"')
        if a[:1] == ["proponer"] and len(a) == 2:
            print(json.dumps(proponer(a[1]), ensure_ascii=False, indent=1))
        elif a[:1] == ["crear"] and len(a) == 2:
            print(json.dumps(crear(a[1]), ensure_ascii=False, indent=1))
        elif a[:1] == ["lanzar"] and len(a) == 3:
            e = lanzar(a[1], a[2], forzar=forzar or "")
            print(f"🚀 Tanda {a[2]}: encargo {e['id']}" + (" (ya estaba)" if e.get("duplicado") else "")
                  + (f" · forzada con el freno de Google puesto: «{forzar}»" if forzar and not e.get("duplicado") else ""))
        elif a[:1] == ["lista"] and len(a) == 2:
            for t in listar(a[1]):
                print(f"{t['id']:4} {t.get('estado', 'abierta'):8} {t.get('jugada', '')}: {len(t.get('paginas', []))} páginas, "
                      f"control {len(t.get('control', []))}, encargo {t.get('encargo') or '—'}, método {t.get('metodo') or 1}"
                      + (" · forzada" if t.get("forzada") else "") + (" · ventana ampliada" if t.get("ventana_ampliada") else ""))
        elif a[:1] == ["veredicto"] and len(a) == 3:
            print(json.dumps(veredicto(a[1], a[2]), ensure_ascii=False, indent=1))
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
