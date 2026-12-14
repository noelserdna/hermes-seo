"""Resumen de visibilidad en IA, sin modelo: de las salidas de chatgpt-busca, claude-busca y brave-busca de una ronda
(datos/ia/<motor>-<fecha>.json), qué parte de las respuestas CITA la web (un enlace cuyo host es el nuestro) y cuál la
NOMBRA en la prosa (alias de marca con límites de palabra, sin contar las URL ni el bloque de fuentes), por motor, y
qué competidores salen y cuánto. Cita y mención se cuentan por separado, y cada cifra va por respuestas y por
preguntas («x de N preguntas»): el intervalo de Wilson y el «sube/baja» se calculan por preguntas, sobre las que
están en las dos rondas. Brave no es una cita: va aparte, como «aparece entre los N primeros».

Método 2 (14-12-2026). El método 1 contaba la mención por subcadena y con la cita dentro; su cifra se conserva como
`menciona_metodo1`. Las dos rondas se recalculan siempre desde los crudos, así que se comparan con el mismo método.

Aquí viven también las preguntas de decisión (clientes/<web>/preguntas-decision.md): el número escrito delante de
cada una es su id y no se renumera nunca.

  hseo_ia.py resumen <web> [--fecha AAAA-MM-DD]   → datos/ia/resumen-<fecha>.json (lo usa la skill)
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

AQUI = Path(__file__).resolve().parent
METODO = 2
MINIMO_COMPARABLE = 0.8   # con menos filas válidas que esto, la ronda no se compara con otra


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


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round(max(0.0, (c - m) / d), 3), round(min(1.0, (c + m) / d), 3)


# ---------- preguntas de decisión: el número escrito es el id ----------

_PREGUNTA = re.compile(r"^(\d+)\.\s+(.+)$")
_RETIRADA = re.compile(r"^\s*[-*•]\s*retirada\s+(\d+)\.", re.I)
_ETIQUETAS = re.compile(r"\s*\{([^{}]*)\}\s*$")
_CABECERA = re.compile(r"^(# Preguntas de decisión) \(\d+\)")


def _igual(texto: str) -> str:
    """Para saber si dos preguntas son la misma: sin mayúsculas ni espacios de más."""
    return " ".join(str(texto or "").casefold().split())


def _lineas(archivo: Path) -> list:
    return Path(archivo).read_text().splitlines() if Path(archivo).exists() else []


def _ids_gastados(lineas: list) -> set:
    """Ids que ya no se pueden dar: los de las preguntas vivas y los de las retiradas («- retirada 7. …»)."""
    ids = set()
    for l in lineas:
        m = _PREGUNTA.match(l) or _RETIRADA.match(l)
        if m:
            ids.add(int(m.group(1)))
    return ids


def leer_preguntas(archivo: Path) -> list:
    """[{id, texto, etiquetas}] de las líneas «N. texto»; N es el id (no la posición). Un id repetido se rechaza."""
    out, vistos = [], set()
    for l in _lineas(archivo):
        m = _PREGUNTA.match(l)
        if not m:
            continue
        pid, texto = int(m.group(1)), m.group(2).strip()
        if pid in vistos:
            raise B.Rechazo(f"{archivo}: el número {pid} está en dos preguntas; cada pregunta lleva el suyo y no se repite")
        vistos.add(pid)
        etiquetas = {}
        e = _ETIQUETAS.search(texto)
        if e and "=" in e.group(1):   # etiquetas opcionales al final: {voc=problema tipo=vs}
            etiquetas = dict(p.split("=", 1) for p in e.group(1).split() if "=" in p)
            texto = texto[:e.start()].strip()
        out.append({"id": pid, "texto": texto, "etiquetas": etiquetas})
    return out


def _sin_numero(linea: str) -> str:
    """El texto de una línea que es una pregunta sin número (viñeta, o línea suelta acabada en «?»), o ""."""
    l = linea.strip()
    if not l or l.startswith("#") or _PREGUNTA.match(l) or _RETIRADA.match(l):
        return ""
    v = re.match(r"^[-*•]\s+(.+)$", l)
    texto = (v.group(1) if v else l).strip()
    return texto if len(texto) > 8 and (v or texto.endswith("?")) else ""


def _escribir(archivo: Path, lineas: list) -> None:
    n = sum(1 for l in lineas if _PREGUNTA.match(l))
    if lineas and _CABECERA.match(lineas[0]):
        lineas = [_CABECERA.sub(rf"\1 ({n})", lineas[0])] + lineas[1:]
    archivo = Path(archivo)
    tmp = archivo.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text("\n".join(lineas).rstrip("\n") + "\n")
    tmp.replace(archivo)


def numerar(archivo: Path) -> int:
    """Da id a las preguntas escritas sin número (una vez: desde entonces lo llevan escrito). Las demás no se tocan.
    Devuelve cuántas ha numerado."""
    lineas = _lineas(archivo)
    siguiente = max(_ids_gastados(lineas), default=0) + 1
    nuevas = 0
    for i, l in enumerate(lineas):
        texto = _sin_numero(l)
        if texto:
            lineas[i] = f"{siguiente}. {texto}"
            siguiente += 1
            nuevas += 1
    if nuevas:
        _escribir(archivo, lineas)
    return nuevas


def _archivo(slug: str) -> Path:
    return C.carpeta(slug) / "preguntas-decision.md"


def anadir_preguntas(slug: str, textos: list) -> list:
    """Añade preguntas al final, cada una con un id nuevo (nunca uno ya usado ni retirado). Las que ya están no se
    repiten. Devuelve las añadidas [{id, texto}]."""
    f = _archivo(slug)
    numerar(f)
    lineas = _lineas(f) or [f"# Preguntas de decisión (0) · {time.strftime('%d-%m-%Y')}", ""]
    ya = {_igual(p["texto"]) for p in leer_preguntas(f)}
    siguiente = max(_ids_gastados(lineas), default=0) + 1
    nuevas = []
    for t in textos:
        t = str(t).strip()
        if not t or _igual(_ETIQUETAS.sub("", t)) in ya:
            continue
        ya.add(_igual(_ETIQUETAS.sub("", t)))
        nuevas.append({"id": siguiente, "texto": t})
        lineas.append(f"{siguiente}. {t}")
        siguiente += 1
    if nuevas:
        _escribir(f, lineas)
    return nuevas


def guardar_preguntas(slug: str, textos: list) -> dict:
    """Deja la lista de preguntas como se da, sin renumerar: la que ya estaba (mismo texto) conserva su id, la nueva
    recibe uno nuevo y la que desaparece queda apuntada como retirada, para que su id no se reutilice."""
    f = _archivo(slug)
    numerar(f)
    viejas = leer_preguntas(f)
    lineas = _lineas(f)
    por_texto = {_igual(p["texto"]): p for p in viejas}
    siguiente = max(_ids_gastados(lineas), default=0) + 1
    cuerpo, usados, nuevas = [], set(), 0
    for t in textos:
        t = str(t).strip()
        v = por_texto.get(_igual(_ETIQUETAS.sub("", t)))
        if v and v["id"] in usados:
            continue
        if v:
            pid = v["id"]
        else:
            pid, siguiente, nuevas = siguiente, siguiente + 1, nuevas + 1
        usados.add(pid)
        cuerpo.append(f"{pid}. {t}")
    retiradas = [l for l in lineas if _RETIRADA.match(l)]
    retiradas += [f"- retirada {p['id']}. {p['texto']}" for p in viejas if p["id"] not in usados]
    salida = [f"# Preguntas de decisión ({len(cuerpo)}) · {time.strftime('%d-%m-%Y')}", ""] + cuerpo
    if retiradas:
        salida += ["", "Retiradas (su número no se vuelve a usar):"] + retiradas
    _escribir(f, salida)
    return {"preguntas": len(cuerpo), "nuevas": nuevas if viejas else 0, "retiradas": len(retiradas),
            "conservadas": len(cuerpo) - nuevas if viejas else 0}


# ---------- contar: cita por host, mención en la prosa ----------

def es_nuestro(netloc: str, dominio: str) -> bool:
    """La misma regla que herramientas/_comun.es_nuestro (host exacto o subdominio); el plugin no importa de allí."""
    n = str(netloc or "").lower().split("@")[-1].split(":")[0].rstrip(".")
    d = str(dominio or "").lower()
    return bool(d) and (n == d or n.endswith("." + d))


def _host(url: str) -> str:
    u = str(url or "").strip()
    return urlparse(u if "://" in u else "//" + u).netloc.lower()


def _dominio(texto: str) -> str:
    """El dominio de una entrada de configuración («otra.com», «https://www.otra.com/blog»), o "" si es un nombre."""
    t = str(texto or "").strip()
    if not t:
        return ""
    h = _host(t.split()[0]).split(":")[0].removeprefix("www.")
    return h if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", h) else ""


def _plano(texto: str) -> str:
    """Sin mayúsculas ni tildes, para comparar nombres."""
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "").casefold()) if unicodedata.category(c) != "Mn")


def _patron(nombre: str):
    """El nombre como palabra entera: «Atla» no casa con «Atlassian», ni «web.com» con «otraweb.com» o «web.com.ar»."""
    partes = [re.escape(p) for p in _plano(nombre).split()]
    if not partes:
        return None
    return re.compile(r"(?<![\w-])" + r"\s+".join(partes) + r"(?![\w-]|\.\w)")


_ENLACE_MD = re.compile(r"\[([^\]]*)\]\((?:https?://|www\.)[^)\s]*\)")
_URL = re.compile(r"(?:https?://|www\.)[^\s)\]>\"']+|[\w-]+(?:\.[\w-]+)+/[^\s)\]>\"']+")   # también «web.com/ruta»
_ES_DOMINIO = re.compile(r"[\w-]+(\.[\w-]+)+(/\S*)?", re.I)
_FUENTES = re.compile(r"^\W*SOURCES\b.*", re.M | re.S)
_ENTRE_PARENTESIS = re.compile(r"\(\s*[\w-]+(?:\.[\w-]+)+(?:[\s,;·|]+[\w-]+(?:\.[\w-]+)+)*\s*\)")


def _prosa(texto: str) -> str:
    """Lo que el modelo dice con palabras: sin el bloque final de fuentes (SOURCES:), sin URL y sin las etiquetas de
    cita («([web.com](https://web.com/a))» o «(web.com)»). Un enlace con texto propio conserva su texto."""
    t = _FUENTES.sub("", str(texto or ""))
    t = _ENLACE_MD.sub(lambda m: "" if _ES_DOMINIO.fullmatch(m.group(1).strip()) else m.group(1), t)
    t = _URL.sub(" ", t)
    return _ENTRE_PARENTESIS.sub(" ", t)


def _nombra(prosa: str, patrones: list, evitar: list) -> bool:
    """¿La prosa lleva algún alias de la marca? Si la frase donde sale lleva algo de «no confundir con», no cuenta."""
    for p in patrones:
        for m in p.finditer(prosa):
            if not evitar:
                return True
            ini = max(prosa.rfind(c, 0, m.start()) for c in ".!?\n") + 1
            fines = [x for x in (prosa.find(c, m.end()) for c in ".!?\n") if x != -1]
            if not any(e.search(prosa[ini:min(fines) if fines else len(prosa)]) for e in evitar):
                return True
    return False


def _marca(cfg: dict) -> list:
    """Alias con los que la web sale nombrada: cliente.json → marca; si no hay, su nombre, su dominio y la primera
    parte del dominio (si no es demasiado corta para ser solo suya)."""
    m = cfg.get("marca")
    if isinstance(m, list) and any(str(t).strip() for t in m):
        return [str(t).strip() for t in m if str(t).strip()]
    dom = str(cfg.get("dominio") or "")
    etiqueta = dom.split(".")[0]
    return [t for t in (str(cfg.get("nombre") or "").strip(), dom, etiqueta if len(etiqueta) >= 5 else "") if t]


def _competidores(cfg: dict) -> list:
    """[{nombre, dominios, patrones}] de ia.competidores (o competidores). Cada entrada es un dominio («otra.com»), un
    nombre («Atla») o {"nombre", "dominio", "alias": [...]}. Un dominio suelto solo casa por host o escrito entero."""
    ia = cfg.get("ia") if isinstance(cfg.get("ia"), dict) else {}
    out = []
    for c in (ia.get("competidores") or cfg.get("competidores") or []):
        if isinstance(c, dict):
            dom = _dominio(c.get("dominio") or "")
            alias = c.get("alias") if isinstance(c.get("alias"), list) else []
            nombres = [str(x) for x in [c.get("nombre"), *alias, dom] if x]
            etiqueta = str(c.get("nombre") or dom).strip()
        else:
            dom = _dominio(c)
            nombres = [dom or str(c)]
            etiqueta = str(c).strip().lower()
        if etiqueta:
            out.append({"nombre": etiqueta, "dominios": [dom] if dom else [],
                        "patrones": [p for p in map(_patron, nombres) if p]})
    return out


def _clave(r: dict, i: int) -> str:
    """El id de la pregunta de una fila; en los ficheros anteriores a los ids, su número (la posición de entonces)."""
    v = r.get("id", r.get("n"))
    return str(v) if v is not None else f"fila-{i}"


def _valida(r: dict) -> bool:
    return "error" not in r and bool(str(r.get("respuesta") or "").strip())


def _cabecera(d: dict) -> dict:
    return {k: d.get(k) for k in ("modelo", "via", "pais", "idioma") if d.get(k)}


def _motor(d: dict, cfg: dict) -> dict:
    """Las cuentas de un fichero de ChatGPT o de Claude."""
    dom = str(cfg.get("dominio") or "").lower()
    marca = [p for p in map(_patron, _marca(cfg)) if p]
    ia = cfg.get("ia") if isinstance(cfg.get("ia"), dict) else {}
    evitar = [p for p in map(_patron, ia.get("no_confundir") or []) if p] if isinstance(ia.get("no_confundir"), list) else []
    competidores = _competidores(cfg)
    marca1 = [t.lower() for t in (cfg.get("marca") or [dom.split(".")[0], str(cfg.get("nombre") or "")]) if t]   # método 1
    filas = [r for r in (d.get("filas") or []) if isinstance(r, dict)]
    cuenta = {"cita": 0, "menciona": 0, "cita_y_nombra": 0, "solo_cita": 0, "solo_nombra": 0, "nada": 0, "menciona_metodo1": 0}
    comp = {c["nombre"]: {"cita": 0, "nombra": 0, "respuestas": 0, "preguntas": set()} for c in competidores}
    preguntas: dict = {}
    for i, r in enumerate(filas):
        k = _clave(r, i)
        p = preguntas.setdefault(k, {"id": r.get("id", r.get("n")), "pregunta": str(r.get("pregunta") or ""),
                                     "con_id": "id" in r, "respuestas": 0, "fallidas": 0, "cita": 0, "menciona": 0, "_pares": []})
        if not _valida(r):
            p["fallidas"] += 1
            continue
        urls = [u for u in (r.get("citas") or []) if isinstance(u, str)]
        hosts = [_host(u) for u in urls]
        texto = str(r.get("respuesta") or "")
        prosa = _plano(_prosa(texto))
        cita = any(es_nuestro(h, dom) for h in hosts)
        nombra = _nombra(prosa, marca, evitar)
        p["respuestas"] += 1; p["cita"] += cita; p["menciona"] += nombra; p["_pares"].append((cita, nombra))
        cuenta["cita"] += cita; cuenta["menciona"] += nombra
        cuenta["cita_y_nombra" if cita and nombra else "solo_cita" if cita else "solo_nombra" if nombra else "nada"] += 1
        cuenta["menciona_metodo1"] += any(dom and dom in u.lower() for u in urls) or any(t in texto.lower() for t in marca1)
        for c in competidores:
            cc = any(es_nuestro(h, d2) for h in hosts for d2 in c["dominios"])
            cn = any(pt.search(prosa) for pt in c["patrones"])
            v = comp[c["nombre"]]
            v["cita"] += cc; v["nombra"] += cn
            if cc or cn:
                v["respuestas"] += 1; v["preguntas"].add(k)
    n = sum(p["respuestas"] for p in preguntas.values())
    base = {**_cabecera(d), "filas": len(filas), "respuestas": n, "fallidas": len(filas) - n}
    if not n:   # todas las filas con error: se dice, no se cuenta como 0 %
        return {**base, "estado": "sin datos", "cita": 0, "menciona": 0, "cita_pct": None, "intervalo_cita": None,
                "competidores": {}, "sin_datos": "todas las preguntas fallaron", "_preguntas": preguntas}
    con = [p for p in preguntas.values() if p["respuestas"]]
    repetidas = [p for p in con if p["respuestas"] >= 2]
    con_cita = sum(1 for p in con if p["cita"])
    lo, hi = wilson(cuenta["cita"], n)
    return {**base, "estado": "completa" if n == len(filas) else "incompleta", **cuenta,
            "cita_pct": round(cuenta["cita"] / n * 100, 1), "intervalo_cita": [lo, hi],
            "preguntas": {"total": len(preguntas), "con_respuesta": len(con), "con_cita": con_cita,
                          "con_mencion": sum(1 for p in con if p["menciona"]),
                          "con_cita_o_mencion": sum(1 for p in con if p["cita"] or p["menciona"]),
                          "intervalo_cita": list(wilson(con_cita, len(con))),
                          # en cuántas preguntas todas las repeticiones dicen lo mismo: el suelo de ruido de la ronda
                          "acuerdo": {"con_repeticiones": len(repetidas),
                                      "coinciden_cita": sum(1 for p in repetidas if p["cita"] in (0, p["respuestas"])),
                                      "coinciden_mencion": sum(1 for p in repetidas if p["menciona"] in (0, p["respuestas"])),
                                      "coinciden": sum(1 for p in repetidas if len(set(p["_pares"])) == 1)}},
            "competidores": {k: v["respuestas"] for k, v in comp.items() if v["respuestas"]},
            "competidores_preguntas": {k: len(v["preguntas"]) for k, v in comp.items() if v["respuestas"]},
            "competidores_detalle": {k: {"cita": v["cita"], "nombra": v["nombra"]} for k, v in comp.items() if v["respuestas"]},
            "_preguntas": preguntas}


def _brave(d: dict, cfg: dict) -> dict:
    """Brave es un buscador: no cita, nos pone (o no) entre sus primeros resultados. Por preguntas."""
    filas = [r for r in (d.get("preguntas") or d.get("filas") or []) if isinstance(r, dict)]
    preguntas: dict = {}
    out = {"top3": 0, "top10": 0, "top20": 0, "sin_resultados": 0}
    for i, r in enumerate(filas):
        k = _clave(r, i)
        p = preguntas.setdefault(k, {"id": r.get("id", r.get("n")), "pregunta": str(r.get("pregunta") or ""),
                                     "con_id": "id" in r, "respuestas": 0, "fallidas": 0, "cita": 0, "puesto": None})
        if "error" in r:
            p["fallidas"] += 1
            continue
        puesto = r.get("puesto") if isinstance(r.get("puesto"), int) else None
        p["respuestas"] += 1; p["puesto"] = puesto
        p["cita"] = int(bool(puesto and puesto <= 10))   # lo que se compara entre rondas: estar entre los 10 primeros
        if not puesto and not (r.get("resultados") if "resultados" in r else r.get("top10")):
            out["sin_resultados"] += 1   # la búsqueda no devolvió nada: cuenta como «no salimos», y se dice
        for tope in (3, 10, 20):
            out[f"top{tope}"] += bool(puesto and puesto <= tope)
    n = sum(p["respuestas"] for p in preguntas.values())
    return {"pais": d.get("pais"), "idioma": d.get("idioma"), "indexadas": len(d.get("indexadas") or []),
            "preguntas": n, "fallidas": len(filas) - n,
            "estado": "sin datos" if not n else "completa" if n == len(filas) else "incompleta", **out,
            "por_pregunta": [{"id": p["id"], "puesto": p["puesto"]} for p in preguntas.values() if p["respuestas"]],
            "_preguntas": preguntas}


def _parejas(act: dict, prev: dict) -> list:
    """Preguntas que están en las dos rondas, [(clave ahora, clave antes)]. Con id en las dos, por id; si alguna es
    de antes de los ids, su número solo vale si el texto de la pregunta es el mismo (y si no, se busca por el texto)."""
    por_texto = {}
    for k, p in prev.items():
        if p["pregunta"]:
            por_texto.setdefault(_igual(p["pregunta"]), k)
    out = []
    for k, p in act.items():
        q = prev.get(k)
        if q and ((p["con_id"] and q["con_id"]) or _igual(p["pregunta"]) == _igual(q["pregunta"])):
            out.append((k, k))
        elif p["pregunta"] and not (p["con_id"] and (q or {}).get("con_id")) and _igual(p["pregunta"]) in por_texto:
            out.append((k, por_texto[_igual(p["pregunta"])]))
    return out


def _totales(r: dict) -> tuple:
    """(válidas, pedidas): respuestas y filas de un motor; preguntas con respuesta y preguntas de Brave."""
    return (r["respuestas"], r["filas"]) if "filas" in r else (r["preguntas"], r["preguntas"] + r["fallidas"])


def _comparar(v: dict, p: dict) -> tuple:
    """(veredicto, detalle) de una ronda frente a la anterior, por preguntas presentes y respondidas en las dos."""
    for campo, nombre in (("modelo", "usó"), ("via", "fue por la vía"), ("pais", "preguntó desde"), ("idioma", "fue en")):
        if p.get(campo) and v.get(campo) and p[campo] != v[campo]:
            return f"no comparable: la ronda anterior {nombre} {p[campo]} y esta {v[campo]}", None
    for r, cual in ((v, "esta ronda"), (p, "la ronda anterior")):
        validas, total = _totales(r)
        if total and validas / total < MINIMO_COMPARABLE:
            return f"no comparable: {cual} está incompleta ({validas} de {total})", None
    pares = [(a, b) for a, b in _parejas(v["_preguntas"], p["_preguntas"])
             if v["_preguntas"][a]["respuestas"] and p["_preguntas"][b]["respuestas"]]
    if not pares:
        return "no comparable: ninguna pregunta está en las dos rondas", None
    ahora = sum(1 for a, _ in pares if v["_preguntas"][a]["cita"])
    antes = sum(1 for _, b in pares if p["_preguntas"][b]["cita"])
    ia, ib = wilson(antes, len(pares)), wilson(ahora, len(pares))
    veredicto = "sube" if ib[0] > ia[1] else ("baja" if ib[1] < ia[0] else "sin cambio que se pueda afirmar")
    detalle = {"preguntas_comparadas": len(pares), "de": len(v["_preguntas"]), "antes": antes, "ahora": ahora,
               "intervalo_antes": list(ia), "intervalo_ahora": list(ib)}
    incompletas = [c for r, c in ((v, "esta ronda"), (p, "la anterior")) if r.get("estado") == "incompleta"]
    if incompletas:   # se compara lo que hay en las dos, y se dice: no es una comparación de rondas completas
        detalle["aviso"] = f"{' y '.join(incompletas)} incompleta: solo se comparan las preguntas respondidas en las dos"
        veredicto += f" (ronda incompleta: comparadas {len(pares)} de {len(v['_preguntas'])} preguntas)"
    return veredicto, detalle


def _rondas(slug: str) -> dict:
    """{fecha: {motor: fichero}} con las salidas de las herramientas."""
    out: dict = {}
    for f in sorted((C.carpeta(slug) / "datos" / "ia").glob("*.json")):
        # con un modelo que no es el principal: <motor>-<modelo>-<fecha> → motor «chatgpt · <modelo>»
        v = re.match(r"^(chatgpt|claude|brave)-(.+)-(\d{4}-\d{2}-\d{2})$", f.stem)
        if v:
            out.setdefault(v.group(3), {})[f"{v.group(1)} · {v.group(2)}"] = f
            continue
        m = re.match(r"^(?:decision-)?(\d{4}-\d{2}-\d{2})?-?(chatgpt|claude|brave)(?:-(\d{4}-\d{2}-\d{2}))?$", f.stem) or \
            re.match(r"^(chatgpt|claude|brave)-(\d{4}-\d{2}-\d{2})$", f.stem)
        if not m:
            continue
        g = [x for x in m.groups() if x]
        motor = next(x for x in g if x in ("chatgpt", "claude", "brave"))
        fecha = next((x for x in g if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)), "")
        if fecha:
            out.setdefault(fecha, {})[motor] = f
    return out


def _ronda(cfg: dict, ficheros: dict) -> tuple:
    """(motores, brave) de una ronda, con las preguntas de cada uno en «_preguntas» (para comparar; no se guarda)."""
    motores, brave = {}, None
    for motor, f in sorted(ficheros.items()):
        d = B.leer(f) or {}
        if motor.startswith("brave"):
            brave = _brave(d, cfg) if motor == "brave" else brave
        else:
            motores[motor] = _motor(d, cfg)
    return motores, brave


def _limpio(v: dict) -> dict:
    """Lo que se guarda de un motor: sin lo interno, y con una línea por pregunta."""
    out = {k: x for k, x in v.items() if not k.startswith("_")}
    if "sin_datos" not in v and "top10" not in v:
        out["por_pregunta"] = [{"id": p["id"], "respuestas": p["respuestas"], "cita": p["cita"], "menciona": p["menciona"]}
                               for p in v["_preguntas"].values()]
    return out


def resumen(slug: str, fecha: str | None = None) -> dict:
    cfg = C.leer(slug)
    rondas = _rondas(slug)
    if not rondas:
        return {"hay_datos": False}
    fecha = fecha or max(rondas)
    motores, brave = _ronda(cfg, rondas.get(fecha, {}))
    anteriores = sorted(f for f in rondas if f < fecha)
    cambios, comparacion = {}, {}
    if anteriores:
        prev, brave_prev = _ronda(cfg, rondas[anteriores[-1]])
        for motor, v in motores.items():
            p = prev.get(motor)
            if p and p["respuestas"] and v["respuestas"]:   # una ronda sin respuestas (cuota, 429) no dice nada
                cambios[motor], detalle = _comparar(v, p)
                if detalle:
                    comparacion[motor] = detalle
        if brave and brave_prev and brave["preguntas"] and brave_prev["preguntas"]:
            brave["cambio_top10"], detalle = _comparar(brave, brave_prev)
            if detalle:
                brave["comparacion"] = detalle
    # mismo motor con otro modelo (p. ej. el de la versión gratuita) frente al principal, en la misma ronda
    modelos = {}
    for motor, v in motores.items():
        if " · " not in motor or not v.get("respuestas"):
            continue
        base, otro = motor.split(" · ", 1)
        p = motores.get(base)
        if p and p.get("respuestas"):
            a, b = p["preguntas"]["intervalo_cita"], v["preguntas"]["intervalo_cita"]
            modelos[motor] = {"frente_a": p.get("modelo") or base, "cita_pct": v["cita_pct"], "cita_pct_principal": p["cita_pct"],
                              "preguntas_con_cita": v["preguntas"]["con_cita"],
                              "preguntas_con_cita_principal": p["preguntas"]["con_cita"],
                              "diferencia": "más citas" if b[0] > a[1] else ("menos citas" if b[1] < a[0]
                                                                              else "sin diferencia que se pueda afirmar")}
    incompletas = sorted([m for m, v in motores.items() if v["estado"] != "completa"]
                         + (["brave"] if brave and brave["estado"] != "completa" else []))
    r = {"hay_datos": True, "metodo": METODO, "fecha": fecha, "motores": {m: _limpio(v) for m, v in motores.items()},
         "brave": _limpio(brave) if brave else None, "incompleta": incompletas,
         "frente_a": anteriores[-1] if anteriores else None, "cambios": cambios, "comparacion": comparacion, "modelos": modelos}
    return r


def guardar(slug: str, fecha: str | None = None) -> dict:
    r = resumen(slug, fecha)
    if r.get("hay_datos"):
        B.escribir(C.carpeta(slug) / "datos" / "ia" / f"resumen-{r['fecha']}.json", r)
    return r


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["resumen"] and len(a) >= 2:
        f = a[a.index("--fecha") + 1] if "--fecha" in a else None
        print(json.dumps(guardar(a[1], f), ensure_ascii=False, indent=1))
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
