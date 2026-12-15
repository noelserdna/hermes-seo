"""Comprobaciones de un borrador (Markdown o MDX) que no necesitan modelo. Funciones puras: reciben texto o rutas y
devuelven hallazgos con su línea. Sin puntuaciones, sin red y sin tocar el texto.

  hseo_texto.py revisar <fichero> [--web <web>] [--ficha <ficha.json>] [--json]
  hseo_texto.py contar <fichero>

Cada hallazgo: {gravedad: "grave"|"aviso", codigo, linea, detalle}. `linea` cuenta desde 1 sobre el fichero entero
(front matter incluido); 0 = no es de una línea, es del documento.

CÓMO SE CUENTAN LAS PALABRAS (la misma regla para todos: redactor, revisores y tope):
  cuenta lo que lee una persona en el cuerpo. Una palabra es un trozo entre espacios con al menos una letra o cifra
  («10 €» es 1; «paso-a-paso», 1; una URL suelta, 1).
  · NO cuentan: el front matter; los bloques de código con valla (``` o ~~~), vallas incluidas; las líneas `import` y
    `export` de MDX; los comentarios (<!-- … --> y {/* … */}); las etiquetas HTML o JSX con sus atributos; las imágenes
    (ni su texto alternativo); la URL de un enlace; las definiciones de enlaces por referencia; los números y marcas de
    las listas, las almohadillas de los títulos y las rayas de las tablas.
  · SÍ cuentan: títulos, listas, citas, celdas de tabla, el texto visible de un enlace, el texto entre etiquetas y el
    código en línea (`así`), que forma parte de la frase.

QUÉ ES GRAVE (pocas reglas y seguras; un grave falso bloquea una pieza buena): tope de palabras superado, `draft: true`
en una pieza nueva, un valor viejo de un hecho canónico escrito tal cual y, si la web lo pide, la demostración que
falta o está mal formada. Todo lo demás es aviso. De las frases de máquina, 0 aciertos es necesario, no suficiente.

Lo que lee de cliente.json (todo opcional), en capacidades.publicacion:
  limites: {palabras | palabras_max: 1800, margen: 200}   margen menor que el tope = palabras de más que se toleran;
                                                           mayor o igual = el máximo absoluto («1.800 con margen a 2.000»)
  demostracion: true          la pieza debe traer demo: {repo, ruta, commit} (en la ficha o en el front matter)
  frases_maquina: ["…"]       frases propias que añadir a la lista (literales; con «re:» delante, expresión regular)
De la ficha de la pieza (si la hay): palabras_max y margen (mandan sobre la web), tipo o nueva, demo, url o ruta.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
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


H = _cargar("hseo_hechos")

DISTANCIA_FUENTE = 200   # caracteres a cada lado de una cifra donde debe haber un enlace o una cita


def _h(gravedad: str, codigo: str, linea: int, detalle: str) -> dict:
    return {"gravedad": gravedad, "codigo": codigo, "linea": linea, "detalle": detalle}


def _corto(s: str, n: int = 110) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1] + "…"


# ── capas del fichero: front matter, código y prosa ─────────────────────────────────────────────────────────────────
_VALLA = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_MDX = re.compile(r"^(?:import\s+(?:[\w{*].*\sfrom\s+)?['\"][^'\"]+['\"];?\s*$|export\s+(?:const|let|var|default|function|async)\b)")


def capas(texto: str) -> tuple:
    """(líneas, tipos): de cada línea, «fm» (front matter, con sus rayas), «codigo» (bloque con valla, vallas incluidas)
    o «texto». Una valla sin cerrar llega hasta el final, como en Markdown."""
    lineas = texto.lstrip("﻿").split("\n")
    tipos = ["texto"] * len(lineas)
    i = 0
    if lineas and lineas[0].strip() == "---":
        for j in range(1, len(lineas)):
            if lineas[j].strip() in ("---", "..."):
                for k in range(j + 1):
                    tipos[k] = "fm"
                i = j + 1
                break
    valla = None
    for j in range(i, len(lineas)):
        m = _VALLA.match(lineas[j])
        if valla:
            tipos[j] = "codigo"
            if m and m.group(1)[0] == valla[0] and len(m.group(1)) >= len(valla) and not lineas[j].strip().strip(valla[0]):
                valla = None
        elif m:
            valla = m.group(1)
            tipos[j] = "codigo"
    return lineas, tipos


def _sin_saltos(m: re.Match) -> str:
    return " " + "\n" * m.group(0).count("\n")


def _prosa(texto: str, con_fm: bool = False, sin_codigo_en_linea: bool = False) -> list:
    """Una cadena por línea del fichero (mismos números de línea): vacía donde hay código, front matter (salvo
    `con_fm`), import/export de MDX o comentarios. Conserva la sintaxis de enlaces."""
    lineas, tipos = capas(texto)
    out = []
    for l, t in zip(lineas, tipos):
        if t == "codigo" or (t == "fm" and not con_fm) or (t == "texto" and _MDX.match(l)):
            out.append("")
        else:
            out.append(l)
    junto = "\n".join(out)
    junto = re.sub(r"<!--.*?-->|\{/\*.*?\*/\}", _sin_saltos, junto, flags=re.S)
    if sin_codigo_en_linea:
        junto = re.sub(r"(`+)[^`\n]+?\1", lambda m: " " * len(m.group(0)), junto)
    return junto.split("\n")


# ── palabras ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _visible(junto: str) -> str:
    s = re.sub(r"</?[A-Za-z][^<>]*>", _sin_saltos, junto)                    # etiquetas HTML/JSX (también de varias líneas)
    s = re.sub(r"(?m)^[ \t]*\[[^\]\n]+\]:[ \t]+\S.*$", "", s)                 # definiciones de enlaces por referencia
    s = re.sub(r"!\[[^\]\n]*\]\([^)\n]*\)", " ", s)                           # imágenes
    s = re.sub(r"\[([^\]\n]*)\]\([^)\n]*\)", r"\1", s)                        # [texto](url) → texto
    s = re.sub(r"\[\^[^\]\n]+\]", " ", s)                                     # llamadas a notas
    s = re.sub(r"\[([^\]\n]+)\]\[[^\]\n]*\]", r"\1", s)                       # [texto][ref] → texto
    s = re.sub(r"(?m)^[ \t]*(?:>[ \t]?)*[ \t]*(?:\d+[.)]|[-*+])[ \t]+", "", s)   # marcas de lista (y de cita delante)
    return re.sub(r"[—–]", " ", s)


def palabras_por_linea(texto: str) -> list:
    """Las palabras que cuenta cada línea del fichero, con la regla del módulo (ver arriba)."""
    return [sum(1 for t in l.split() if re.search(r"[^\W_]", t)) for l in _visible("\n".join(_prosa(texto))).split("\n")]


def contar(texto: str) -> int:
    """Palabras del borrador: sin front matter, sin bloques de código y sin marcas (la regla, en la cabecera)."""
    return sum(palabras_por_linea(texto))


def limite(limites: dict | None) -> tuple:
    """(tope, máximo) de {palabras|palabras_max, margen}; (0, 0) si no hay tope."""
    if not isinstance(limites, dict):
        return 0, 0
    try:
        tope_ = int(limites.get("palabras") or limites.get("palabras_max") or 0)
        margen = int(limites.get("margen") or 0)
    except (TypeError, ValueError):
        return 0, 0
    if tope_ <= 0:
        return 0, 0
    return tope_, (margen if margen >= tope_ else tope_ + max(0, margen))


def tope(palabras: int, limites: dict | None, linea: int = 0) -> list:
    """Tope de palabras: por encima del máximo (tope + margen), grave; entre el tope y el máximo, aviso. Sin `limites`
    no hay tope. `linea`: dónde se cruza (la calcula revisar())."""
    tope_, maximo = limite(limites)
    if not tope_ or palabras <= tope_:
        return []
    if palabras > maximo:
        return [_h("grave", "tope-superado", linea, f"El borrador tiene {palabras} palabras y el máximo es {maximo}"
                   + (f" (tope {tope_} con margen)" if maximo != tope_ else "") + f": sobran {palabras - maximo}")]
    return [_h("aviso", "tope-en-margen", linea, f"El borrador tiene {palabras} palabras: pasa del tope de {tope_}, "
               f"dentro del margen (máximo {maximo}). Lo que se añada tiene que quitar otra cosa")]


def _linea_del_tope(texto: str, n: int) -> int:
    suma = 0
    for i, p in enumerate(palabras_por_linea(texto), 1):
        suma += p
        if suma > n:
            return i
    return 0


# ── front matter ────────────────────────────────────────────────────────────────────────────────────────────────────
def _escalar(v: str):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    v = re.sub(r"\s+#.*$", "", v)
    return {"true": True, "false": False}.get(v.lower(), v)


def _flujo(v: str) -> dict:
    d = {}
    for trozo in v.strip()[1:-1].split(","):
        if ":" in trozo:
            k, x = trozo.split(":", 1)
            d[k.strip().strip("\"'")] = _escalar(x)
    return d


def _fm(texto: str) -> tuple:
    """(datos, líneas): las claves de primer nivel del front matter y la línea de cada una. Lee lo justo sin PyYAML:
    `clave: valor`, un nivel anidado con sangría y la forma en línea `clave: {a: b, c: d}`. Las listas no se leen."""
    lineas, tipos = capas(texto)
    datos, donde, actual = {}, {}, None
    for i, (l, t) in enumerate(zip(lineas, tipos), 1):
        if t != "fm" or not l.strip() or l.strip() in ("---", "...") or l.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", l)
        if m:
            k, v = m.group(1), m.group(2).strip()
            if not v.startswith(("\"", "'")):
                v = re.sub(r"\s+#.*$", "", v).strip()
            actual, donde[k] = k, i
            datos[k] = None if not v else (_flujo(v) if v.startswith("{") and v.endswith("}") else _escalar(v))
            continue
        m = re.match(r"^\s+([A-Za-z_][\w-]*)\s*:\s*(.*)$", l)
        if m and actual and (datos.get(actual) is None or isinstance(datos.get(actual), dict)):
            datos[actual] = datos.get(actual) or {}
            datos[actual][m.group(1)] = _escalar(m.group(2))
    return datos, donde


def front_matter(texto: str) -> dict:
    """Las claves de primer nivel del front matter (valores sueltos y objetos de un nivel); {} si no hay."""
    return _fm(texto)[0]


def borrador_draft(texto: str, nueva: bool = True) -> list:
    """`draft: true` en el front matter: en una pieza nueva, grave (aprobarla no publicaría nada); en una que ya está
    publicada, aviso (la retiraría)."""
    datos, donde = _fm(texto)
    if datos.get("draft") is not True:
        return []
    if nueva:
        return [_h("grave", "draft-true", donde.get("draft", 0), "El front matter dice «draft: true»: una pieza nueva así no se publica aunque se apruebe")]
    return [_h("aviso", "draft-true", donde.get("draft", 0), "El front matter dice «draft: true» en una pieza ya publicada: la retiraría")]


# ── enlaces ─────────────────────────────────────────────────────────────────────────────────────────────────────────
_ENLACE = re.compile(r"(!?)\[([^\]\n]*)\]\(([^)\n]*)\)")
_DEFINICION = re.compile(r"^[ \t]*\[([^\]\n^][^\]\n]*)\]:[ \t]+(\S+)")
_RELLENO = {"url", "link", "enlace", "todo", "xxx", "pendiente", "href", "#todo", "tbd"}
_ESQUEMA_ROTO = re.compile(r"^(?:https?:/(?!/)|https?//|https?:///|htp|hhtps?:|ttps?:|https?:\\)", re.I)


def _destino(crudo: str) -> str:
    d = crudo.strip()
    if d.startswith("<") and ">" in d:
        return d[1:d.index(">")]
    return re.sub(r"\s+(\"[^\"]*\"|'[^']*'|\([^)]*\))$", "", d)   # sin el título opcional


def _pega_de(destino: str) -> tuple | None:
    """(código, por qué) si el destino de un enlace está mal; None si vale."""
    d = destino.strip()
    if not d or d == "#":
        return "enlace-roto", "no lleva a ningún sitio (destino vacío)"
    if d.lower() in _RELLENO:
        return "enlace-roto", f"el destino es un hueco sin rellenar («{d}»)"
    if re.search(r"\s", d):
        return "enlace-roto", f"el destino tiene espacios («{_corto(d, 60)}»)"
    if _ESQUEMA_ROTO.match(d):
        return "enlace-roto", f"la dirección está mal escrita («{_corto(d, 60)}»)"
    if re.match(r"^https?://", d, re.I):
        host = re.sub(r"^https?://", "", d, flags=re.I).split("/")[0].split("?")[0].split("#")[0].split("@")[-1].split(":")[0]
        if "." not in host and host.lower() != "localhost":
            return "enlace-roto", f"la dirección no tiene dominio («{_corto(d, 60)}»)"
        return None
    if d.startswith(("/", "#")) or re.match(r"^(mailto|tel):", d, re.I):
        return None
    if re.match(r"^(www\.|[\w-]+(\.[\w-]+)*\.(com|es|org|net|dev|io|ai|eu|app)(/|$))", d, re.I):
        return "enlace-relativo", f"falta «https://» («{_corto(d, 60)}»): así se toma por una ruta de la propia web"
    return "enlace-relativo", f"es relativo («{_corto(d, 60)}»): pon la ruta desde la raíz (/…) o la dirección entera"


def enlaces(texto: str) -> list:
    """Enlaces relativos o con el formato roto (destino vacío o de relleno, con espacios, dirección mal escrita,
    paréntesis sin cerrar, espacio entre «]» y «(», referencia sin definir). Las imágenes no se miran (en MDX las
    rutas relativas de imagen son normales). Todo son avisos."""
    lineas = _prosa(texto, sin_codigo_en_linea=True)
    definidas = {m.group(1).strip().casefold() for l in lineas for m in [_DEFINICION.match(l)] if m}
    out = []
    for i, l in enumerate(lineas, 1):
        if not l.strip():
            continue
        d = _DEFINICION.match(l)
        if d:
            pega = _pega_de(d.group(2).strip("<>"))
            if pega:
                out.append(_h("aviso", pega[0], i, f"La referencia [{d.group(1)}] {pega[1]}"))
            continue
        resto = l
        for m in _ENLACE.finditer(l):
            resto = resto.replace(m.group(0), " " * len(m.group(0)), 1)
            if m.group(1):
                continue
            pega = _pega_de(_destino(m.group(3)))
            if pega:
                out.append(_h("aviso", pega[0], i, f"El enlace «{_corto(m.group(2), 50)}» {pega[1]}"))
        m = re.search(r"\[([^\]\n]+)\]\((?:<?https?://|/)[^)\n]*$", resto)
        if m:
            out.append(_h("aviso", "enlace-roto", i, f"El enlace «{_corto(m.group(1), 50)}» no cierra el paréntesis"))
        m = re.search(r"\[([^\]\n]+)\][ \t]+\(https?://[^)\s]+\)", resto)
        if m:
            out.append(_h("aviso", "enlace-roto", i, f"Entre «[{_corto(m.group(1), 50)}]» y su dirección sobra un espacio: no es un enlace"))
        for m in re.finditer(r"(?<![\w\]])\[([^\]\n]+)\]\[([^\]\n]*)\]", resto):   # «matriz[i][j]» no es un enlace
            ref = (m.group(2) or m.group(1)).strip().casefold()
            if ref not in definidas and not ref.startswith("^"):
                out.append(_h("aviso", "enlace-roto", i, f"El enlace «{_corto(m.group(1), 50)}» usa la referencia [{m.group(2) or m.group(1)}], que no está definida"))
    return out


def _normal(url: str) -> str:
    u = url.strip().rstrip(".,;:").split("#")[0].rstrip("/")
    m = re.match(r"^(https?://[^/]+)(.*)$", u, re.I)
    return (m.group(1).lower() + m.group(2)) if m else u


def fuente_unica(texto: str, dominio: str = "") -> list:
    """Enlaces repetidos como única fuente: hay dos o más enlaces externos y todos van a la misma dirección. Los de la
    propia web (`dominio`) no cuentan como fuente. Aviso, en la línea de la primera repetición."""
    propio = re.sub(r"^www\.", "", (dominio or "").lower())
    vistos = []
    for i, l in enumerate(_prosa(texto, sin_codigo_en_linea=True), 1):
        for m in re.finditer(r"https?://[^\s)>\]\"']+", l, re.I):
            u = _normal(m.group(0))
            host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", u, flags=re.I).split("/")[0].split(":")[0])
            if propio and (host == propio or host.endswith("." + propio)):
                continue
            vistos.append((i, u))
    if len(vistos) >= 2 and len({u for _, u in vistos}) == 1:
        return [_h("aviso", "fuente-unica", vistos[1][0], f"Los {len(vistos)} enlaces externos van a la misma dirección "
                   f"({_corto(vistos[0][1], 80)}): todo el texto se apoya en una sola fuente")]
    return []


# ── frases de máquina (español) ─────────────────────────────────────────────────────────────────────────────────────
# Lista corta y conservadora: solo giros que casi nadie escribe a mano en un texto técnico. No entran los conectores
# normales (además, por otro lado), ni las rayas ni las comillas, que en español son de uso corriente.
FRASES_MAQUINA = [
    (r"\ben el (?:vertiginoso|cambiante|dinámico|competitivo|fascinante) (?:mundo|panorama|ecosistema|entorno)\b", "entrada de relleno"),
    (r"\ben (?:la era digital|el mundo actual|el panorama actual|un mundo cada vez más|constante evolución)\b", "entrada de relleno"),
    (r"\b(?:sumérgete|sumerjámonos|sumergirnos|adentrémonos|adentrarnos) en\b", "muletilla de asistente"),
    (r"\ben est[ea] (?:artículo|guía|entrada|tutorial),? (?:exploraremos|vamos a explorar|nos adentraremos|desglosaremos)\b", "muletilla de asistente"),
    (r"\bespero que (?:esto|este artículo|esta guía|te) (?:te )?(?:ayude|sea útil|sea de ayuda|haya sido útil|haya ayudado|sirva)\b", "muletilla de asistente"),
    (r"\bcomo hemos visto\b|\ben conclusión\b|\ba modo de conclusión\b", "cierre de fórmula"),
    (r"\bes importante (?:destacar|señalar|mencionar|recalcar) que\b|\bcabe (?:destacar|señalar|mencionar|resaltar) que\b|\bvale la pena (?:destacar|mencionar|señalar) que\b", "aviso de que viene algo, sin decirlo"),
    (r"\bno (?:es|se trata) (?:solo|sólo|solamente|únicamente|simplemente) [^.\n]{1,80}?,? sino\b", "contraste «no solo X, sino Y»"),
    (r"\b(?:juega|desempeña|cumple) un papel (?:crucial|fundamental|clave|vital|esencial)\b", "frase hecha"),
    (r"\bes un testimonio de\b|\bun (?:rico )?tapiz de\b|\bpiedra angular\b", "frase hecha"),
    (r"\brevolucionari[oa]s?\b|\bde (?:vanguardia|última generación|clase mundial)\b|\bsin fisuras\b|\bcambia(?:r|n)? las reglas del juego\b", "adjetivo de folleto: pon el dato o el mecanismo"),
    (r"\b(?:desbloquea|desbloquear|aprovecha|aprovechar|libera|liberar) (?:todo )?(?:el|su|tu) (?:máximo |verdadero )?potencial\b|\bal siguiente nivel\b", "adjetivo de folleto: pon el dato o el mecanismo"),
    (r"\blos expertos (?:creen|coinciden|afirman|dicen|señalan|recomiendan)\b|\b(?:los|diversos|varios|numerosos|muchos) estudios (?:demuestran|muestran|indican|sugieren|señalan)\b|\bse dice que\b", "atribución sin nombre: di quién o enlaza"),
    (r"\bdesde (?:startups|pequeñas empresas|pymes) hasta (?:grandes )?(?:empresas|corporaciones|multinacionales)\b", "rango de relleno"),
]


def _patrones(extra) -> list:
    pats = []
    for p, que in FRASES_MAQUINA:
        pats.append((re.compile(p, re.I), que))
    for x in extra or []:
        if not isinstance(x, str) or not x.strip():
            continue
        try:
            if x.startswith("re:"):
                pats.append((re.compile(x[3:].strip(), re.I), "frase marcada por la web"))
            else:
                pats.append((re.compile(r"(?<![^\W_])" + r"\s+".join(re.escape(t) for t in x.split()) + r"(?![^\W_])", re.I),
                             "frase marcada por la web"))
        except re.error:
            continue
    return pats


def frases_maquina(texto: str, extra=()) -> list:
    """Giros que delatan a un modelo, en el cuerpo (sin código ni front matter). `extra`: frases de la web. Siempre
    avisos: 0 aciertos es necesario, no suficiente; no es una nota ni un motivo para devolver el texto."""
    pats = _patrones(extra)
    out = []
    for i, l in enumerate(_prosa(texto, sin_codigo_en_linea=True), 1):
        if not l.strip():
            continue
        for rx, que in pats:
            m = rx.search(l)
            if m and m.group(0).strip():
                out.append(_h("aviso", "frase-maquina", i, f"«{_corto(m.group(0), 70)}»: {que}"))
    return out


# ── cifras sin fuente cerca ─────────────────────────────────────────────────────────────────────────────────────────
_N = r"\d+(?:[.,]\d+)*"
_CUENTA = (r"usuarios|clientes|descargas|empresas|desarrolladores|personas|visitas|visitantes|instalaciones|estrellas|"
           r"encuestados|servidores|suscriptores|alumnos|lectores")
_CIFRA = re.compile(
    rf"(?<![\w.,/-])(?:[€$£]\s?{_N}(?:\s(?:mil millones|millones|millón|mil|miles|billones)\b)?"
    rf"|{_N}(?:\s?%|\s?por\s+ciento\b|\s?[€$£]|\s(?:euros?|dólares|dolares|libras|usd|eur)\b"
    rf"|\s(?:mil millones|millones|millón|mil|miles|billones)\b(?:\s+de\s+\w+)?"
    rf"|\s?[x×](?![\w])|\s+veces\s+(?:más|menos|mayor|menor|superior|inferior)\b"
    rf"|\s+(?:de\s+)?(?:{_CUENTA})\b))", re.I)
_FUENTE = re.compile(r"\]\(\s*<?[^)\s]|https?://|\[\^[^\]\n]+\]|\[\d{1,3}\]|\]\[[^\]\n]*\]|<cite\b|\bseg[uú]n\b|\bfuentes?:|"
                     r"\bde acuerdo con\b|\bdatos de\b", re.I)


def cifras_sin_fuente(texto: str, hechos: list | None = None) -> list:
    """Cifras con unidad (porcentaje, dinero, miles o millones, «N veces más», «10x», recuentos de usuarios, descargas…)
    sin un enlace ni una cita a 200 caracteres o menos, antes o después. Aviso, uno por línea. No mira el código (ni en
    bloque ni en línea) ni el front matter. Las cifras que son un hecho canónico de la web («10 €») tienen su fuente
    en hechos.json y no se avisan. No entran las medidas de un tutorial (segundos, MB, versiones, puertos)."""
    lineas = _prosa(texto, sin_codigo_en_linea=True)
    junto = "\n".join(lineas)
    canon = [re.sub(r"\s+", "", str(h.get("valor", ""))).casefold() for h in hechos or []]
    por_linea = {}
    for m in _CIFRA.finditer(junto):
        cifra = " ".join(m.group(0).split())
        if any(re.sub(r"\s+", "", cifra).casefold() in v for v in canon if v):
            continue
        if _FUENTE.search(junto[max(0, m.start() - DISTANCIA_FUENTE):m.end() + DISTANCIA_FUENTE]):
            continue
        por_linea.setdefault(junto.count("\n", 0, m.start()) + 1, []).append(cifra)
    return [_h("aviso", "cifra-sin-fuente", i, f"{'Cifra' if len(c) == 1 else 'Cifras'} sin enlace ni cita a menos de "
               f"{DISTANCIA_FUENTE} caracteres: {', '.join(dict.fromkeys(c))}. En: «{_corto(lineas[i - 1])}»")
            for i, c in sorted(por_linea.items())]


# ── hechos canónicos ────────────────────────────────────────────────────────────────────────────────────────────────
def hechos_viejos(texto: str, hechos: list, ruta="") -> list:
    """Valores viejos de los hechos canónicos en el borrador (hseo_hechos.buscar_viejos), sin mirar los bloques de
    código; el front matter sí (título y descripción). `ruta`: ruta o URL (o varias) de la pieza, para su `salvo`."""
    lineas, tipos = capas(texto)
    limpio = "\n".join("" if t == "codigo" else l for l, t in zip(lineas, tipos))
    return [_h(x["gravedad"], x["codigo"], x["linea"], x["detalle"]) for x in H.buscar_viejos(limpio, hechos or [], ruta)]


# ── demostración alojada ────────────────────────────────────────────────────────────────────────────────────────────
def demostracion(front: dict | None, ficha: dict | None, exigida: bool, linea: int = 0) -> list:
    """Si la web lo exige, la pieza trae `demo: {repo, ruta, commit}` en la ficha o en el front matter. Solo mira que
    esté y su forma (no llama a GitHub): repo «dueño/nombre» o su dirección https, ruta dentro del repo y commit de 7 a
    40 cifras hexadecimales. Grave si falta o está mal. Sin la regla, nada."""
    if not exigida:
        return []
    demo = (ficha or {}).get("demo") if isinstance(ficha, dict) and (ficha or {}).get("demo") else (front or {}).get("demo")
    if not demo:
        return [_h("grave", "demo-falta", linea, "Esta web pide una demostración alojada y la pieza no trae "
                   "«demo: {repo, ruta, commit}» (ni en la ficha ni en el front matter)")]
    if not isinstance(demo, dict):
        return [_h("grave", "demo-forma", linea, "«demo» tiene que ser un objeto {repo, ruta, commit}")]
    mal = []
    repo, ruta_, commit = (str(demo.get(k) or "").strip() for k in ("repo", "ruta", "commit"))
    if not (re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or re.fullmatch(r"https://[\w.-]+\.[a-z]{2,}/[\w.-]+/[\w.-]+?(?:\.git)?/?", repo, re.I)):
        mal.append("repo (dueño/nombre o su dirección https)")
    if not ruta_ or ruta_.startswith(("http://", "https://", "/")) or ".." in ruta_.split("/"):
        mal.append("ruta (carpeta o fichero dentro del repo)")
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit, re.I):
        mal.append("commit (de 7 a 40 cifras hexadecimales)")
    if mal:
        return [_h("grave", "demo-forma", linea, "La demostración está incompleta o mal escrita: " + "; ".join(mal))]
    return []


# ── todo junto ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _es_nueva(ficha: dict | None) -> bool:
    """Sin ficha o sin dato, se trata como nueva (lo prudente: una pieza nueva con draft no se publica)."""
    if not isinstance(ficha, dict):
        return True
    if isinstance(ficha.get("nueva"), bool):
        return ficha["nueva"]
    return str(ficha.get("tipo") or "nuevo").lower() in ("nuevo", "nueva", "articulo", "pagina-nueva")


def revisar_texto(texto: str, cfg: dict | None = None, hechos: list | None = None, ficha: dict | None = None,
                  ruta="") -> dict:
    """Todas las comprobaciones sobre el texto de un borrador. Devuelve {palabras, hallazgos}, los hallazgos por línea
    (lo del documento entero, con línea 0, delante). `ruta`: cómo se conoce la pieza (ruta o URL, o varias)."""
    cfg, ficha = cfg or {}, ficha if isinstance(ficha, dict) else {}
    pub = (cfg.get("capacidades") or {}).get("publicacion") or {}
    front, donde = _fm(texto)
    n = contar(texto)
    limites = dict(pub.get("limites") or {}) if isinstance(pub.get("limites"), dict) else {}
    if ficha.get("palabras_max"):
        limites.pop("palabras_max", None)
        limites["palabras"] = ficha["palabras_max"]
    if ficha.get("margen") is not None:
        limites["margen"] = ficha["margen"]
    rutas = [str(r) for r in ([ruta] if isinstance(ruta, (str, Path)) else list(ruta or [])) if str(r)]
    rutas += [str(x) for x in (ficha.get("url"), ficha.get("ruta"), front.get("url"), front.get("canonical")) if x]
    hall = tope(n, limites, _linea_del_tope(texto, limite(limites)[0]) if limite(limites)[0] else 0)
    hall += borrador_draft(texto, _es_nueva(ficha))
    hall += demostracion(front, ficha, bool(pub.get("demostracion")), donde.get("demo", 0))
    hall += hechos_viejos(texto, hechos or [], rutas)
    hall += enlaces(texto)
    hall += fuente_unica(texto, str(cfg.get("dominio") or ""))
    hall += cifras_sin_fuente(texto, hechos)
    hall += frases_maquina(texto, pub.get("frases_maquina") if isinstance(pub.get("frases_maquina"), list) else ())
    hall.sort(key=lambda x: (x["linea"], x["gravedad"] != "grave", x["codigo"]))
    return {"palabras": n, "hallazgos": hall}


def revisar(ruta_borrador, cfg: dict | None = None, hechos: list | None = None, ficha: dict | None = None) -> dict:
    """Lo mismo, leyendo el fichero. Un borrador que no existe o no se lee es un hallazgo grave, no una excepción."""
    f = Path(ruta_borrador)
    try:
        texto = f.read_text(errors="replace")
    except OSError as e:
        return {"palabras": 0, "hallazgos": [_h("grave", "sin-borrador", 0, f"No se puede leer el borrador {f}: {e.strerror or e}")]}
    return revisar_texto(texto, cfg, hechos, ficha, str(f))


def texto_informe(r: dict, nombre: str = "") -> str:
    graves = sum(1 for x in r["hallazgos"] if x["gravedad"] == "grave")
    l = [f"{nombre + ': ' if nombre else ''}{r['palabras']} palabras · {graves} grave(s) · {len(r['hallazgos']) - graves} aviso(s)"]
    for x in r["hallazgos"]:
        donde = f"L{x['linea']}" if x["linea"] else "doc"
        l.append(f"{'⛔' if x['gravedad'] == 'grave' else '⚠️'} {donde:>5} [{x['codigo']}] {x['detalle']}")
    return "\n".join(l)


def main(argv=None) -> int:
    """Devuelve 0 sin graves, 1 con alguno y 2 si la orden está mal."""
    import argparse
    ap = argparse.ArgumentParser(prog="hseo texto", description="Comprobaciones sin modelo de un borrador")
    sub = ap.add_subparsers(dest="accion", required=True)
    x = sub.add_parser("revisar"); x.add_argument("fichero"); x.add_argument("--web", default="")
    x.add_argument("--ficha", default=""); x.add_argument("--json", action="store_true")
    sub.add_parser("contar").add_argument("fichero")
    a = ap.parse_args(argv)
    f = Path(a.fichero)
    if not f.is_file():
        print(f"⛔ No existe el fichero {f}", file=sys.stderr)
        return 2
    if a.accion == "contar":
        print(contar(f.read_text(errors="replace")))
        return 0
    cfg, hechos = {}, []
    try:
        if a.web:
            cfg = _cargar("hseo_clientes").leer(a.web)
            hechos = H.leer(a.web)
    except H.Rechazo as e:
        print(f"⛔ {e}", file=sys.stderr)
        return 2
    ficha_f = Path(a.ficha) if a.ficha else f.parent / "ficha.json"   # la ficha del encargo vive junto al borrador
    ficha = None
    if ficha_f.is_file():
        try:
            ficha = json.loads(ficha_f.read_text())
        except ValueError:
            print(f"⚠️ {ficha_f} no se puede leer como JSON: se revisa sin ficha", file=sys.stderr)
    elif a.ficha:
        print(f"⛔ No existe la ficha {ficha_f}", file=sys.stderr)
        return 2
    r = revisar(f, cfg, hechos, ficha)
    print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else texto_informe(r, f.name))
    return 1 if any(x["gravedad"] == "grave" for x in r["hallazgos"]) else 0


if __name__ == "__main__":
    sys.exit(main())
