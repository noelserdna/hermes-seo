"""Hechos canónicos de cada web: las cifras y datos que no pueden bailar (lecciones, precios, garantía, oyentes…).

Un solo sitio y un solo formato, HERMES_SEO_HOME/clientes/<web>/hechos.json, que es una LISTA de:

  {"id": "oyentes", "nombre": "Oyentes por guía", "valor": "10 oyentes",
   "patron": "(\\d+) (?:oyentes|listeners)",                      (opcional)
   "valores_viejos": [{"valor": "hasta 20", "hasta": "2026-11-23"}],
   "fuente": "https://hearmytour.com/pricing", "fecha": "2026-11-23",
   "salvo": ["/blog/historia-de-la-app"]}

  · `valor`           lo que vale hoy, tal como se escribe.
  · `valores_viejos`  lo que valió antes (o formas erróneas conocidas). Encontrarlos en un texto es un hallazgo GRAVE:
                      los escribió una persona a propósito. Se admiten también como textos sueltos (sin fecha).
  · `patron`          expresión regular que reconoce el dato escrito de otra forma; si tiene un grupo, el grupo es el
                      valor («(\\d+) oyentes» → «20»). Un acierto con un valor distinto del vigente es solo un AVISO:
                      el patrón puede casar con otra cosa («17 lecciones» del nivel básico frente a las 33 del curso).
                      Los valores que se dan por buenos son los que el propio patrón saca de `valor`.
  · `fuente`, `fecha` de dónde sale el valor vigente y desde cuándo vale.
  · `salvo`           rutas o URL donde el valor viejo es legítimo (un artículo histórico): ahí no se avisa. Vale un
                      trozo de la ruta o un comodín («/blog/2025-*»).

Fichero ausente = lista vacía, nunca error. La página de wiki «hechos» se GENERA desde este fichero (no al revés: el
Markdown escrito por modelos no se analiza bien por código); auditoría y visibilidad en IA solo leen.

  hseo_hechos.py listar <web> [--json]
  hseo_hechos.py poner <web> <id> "<nombre>" "<valor>" --fuente <url o texto> [--patron <regex>] [--viejo <valor>]…
                                                        [--salvo <ruta>]…
      crea o actualiza; al cambiar el valor, el anterior pasa a valores_viejos con su fecha
  hseo_hechos.py quitar <web> <id>

Para otros módulos (funciones puras, sin red ni modelo):
  leer(slug) · leer_fichero(ruta) · validar(lista) · compacto(hechos) · buscar_viejos(texto, hechos, ruta="")
"""
from __future__ import annotations

import fnmatch
import importlib.util
import json
import re
import sys
import time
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

FICHERO = "hechos.json"
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_PATRON = 300
MIN_VIEJO = 3      # un valor viejo de 1-2 caracteres («6») casaría con media web: se pide escribirlo con su nombre
CAMPOS = ("id", "nombre", "valor", "patron", "valores_viejos", "fuente", "fecha", "salvo")


def _hoy() -> str:
    return time.strftime("%Y-%m-%d")


def ruta(slug: str) -> Path:
    return C.carpeta(slug) / FICHERO


def _limpio(x) -> str:
    return " ".join(str(x if x is not None else "").split())


def _viejo(v) -> dict | None:
    """Un valor viejo en su forma única {valor, hasta}; se admite el texto suelto."""
    if isinstance(v, dict):
        valor, hasta = _limpio(v.get("valor")), _limpio(v.get("hasta"))
    else:
        valor, hasta = _limpio(v), ""
    return {"valor": valor, "hasta": hasta} if valor else None


def normalizar(h: dict) -> dict:
    """El hecho con todos sus campos y en su forma única (no valida: eso es validar())."""
    n = {"id": _limpio(h.get("id")), "nombre": _limpio(h.get("nombre")), "valor": _limpio(h.get("valor"))}
    if _limpio(h.get("patron")):
        n["patron"] = str(h["patron"]).strip()
    viejos, vistos = [], set()
    for v in h.get("valores_viejos") or []:
        v = _viejo(v)
        if v and v["valor"].casefold() not in vistos:
            vistos.add(v["valor"].casefold())
            viejos.append(v)
    n["valores_viejos"] = viejos
    n["fuente"], n["fecha"] = _limpio(h.get("fuente")), _limpio(h.get("fecha"))
    n["salvo"] = [s for s in dict.fromkeys(_limpio(s) for s in (h.get("salvo") or [])) if s]
    return n


def _errores_de(h, i: int) -> list:
    if not isinstance(h, dict):
        return [f"hecho {i}: tiene que ser un objeto con id, nombre, valor y fuente"]
    quien = f"hecho «{h.get('id') or i}»"
    e = []
    if not ID.match(str(h.get("id") or "")):
        e.append(f"{quien}: el id va en minúsculas, con letras, números y guiones (hasta 40)")
    for k in ("nombre", "valor", "fuente"):
        if not _limpio(h.get(k)):
            e.append(f"{quien}: falta «{k}»" + (" (todo hecho lleva de dónde sale)" if k == "fuente" else ""))
    if h.get("fecha") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(h["fecha"])):
        e.append(f"{quien}: la fecha va como AAAA-MM-DD")
    p = h.get("patron")
    if p:
        if not isinstance(p, str) or len(p) > MAX_PATRON:
            e.append(f"{quien}: el patrón es una expresión regular de hasta {MAX_PATRON} caracteres")
        else:
            try:
                rx = re.compile(p, re.I)
                if rx.search(""):
                    e.append(f"{quien}: el patrón casa con el texto vacío")
            except re.error as x:
                e.append(f"{quien}: el patrón no es una expresión regular válida ({x})")
    for k in ("valores_viejos", "salvo"):
        if not isinstance(h.get(k, []), list):
            e.append(f"{quien}: «{k}» es una lista")
    if isinstance(h.get("valores_viejos", []), list):
        for v in h.get("valores_viejos") or []:
            v = _viejo(v)
            if not v:
                e.append(f"{quien}: hay un valor viejo vacío")
            elif len(v["valor"]) < MIN_VIEJO:
                e.append(f"{quien}: el valor viejo «{v['valor']}» es demasiado corto: escríbelo con su nombre "
                         f"(«{v['valor']} lecciones») o usa un patrón")
            elif v["valor"].casefold() == _limpio(h.get("valor")).casefold():
                e.append(f"{quien}: «{v['valor']}» es el valor vigente y también figura como viejo")
    return e


def validar(hechos) -> list:
    """Errores en castellano; vacía si la lista es coherente."""
    if not isinstance(hechos, list):
        return ["hechos.json tiene que ser una lista de hechos"]
    e, ids = [], set()
    for i, h in enumerate(hechos, 1):
        e += _errores_de(h, i)
        if isinstance(h, dict) and h.get("id"):
            if h["id"] in ids:
                e.append(f"hecho «{h['id']}»: id repetido")
            ids.add(h["id"])
    return e


def leer_fichero(f, estricto: bool = False) -> list:
    """Los hechos de un fichero, normalizados. Sin fichero: []. Con `estricto`, un fichero que no se lee o un hecho mal
    formado lanzan Rechazo; sin él (lo que usan las etapas y las comprobaciones) se ignora lo que no valga."""
    f = Path(f)
    if not f.exists():
        return []
    try:
        datos = json.loads(f.read_text())
    except (OSError, ValueError) as x:
        if estricto:
            raise Rechazo(f"{f.name} no se puede leer como JSON ({x}): arréglalo a mano antes de cambiarlo") from None
        return []
    errores = validar(datos)
    if errores and estricto:
        raise Rechazo(f"{f.name} no es válido:\n- " + "\n- ".join(errores))
    if not isinstance(datos, list):
        return []
    buenos, ids = [], set()
    for i, h in enumerate(datos, 1):
        if isinstance(h, dict) and not _errores_de(h, i) and h["id"] not in ids:
            ids.add(h["id"])
            buenos.append(normalizar(h))
    return buenos


def leer(slug: str, estricto: bool = False) -> list:
    return leer_fichero(ruta(slug), estricto)


def errores(slug: str) -> list:
    """Lo que está mal en el fichero de la web (para enseñarlo al listar); [] si no existe o está bien."""
    f = ruta(slug)
    if not f.exists():
        return []
    try:
        return validar(json.loads(f.read_text()))
    except (OSError, ValueError) as x:
        return [f"{FICHERO} no se puede leer como JSON ({x})"]


def _regenerar_wiki(slug: str) -> None:
    try:   # la página «hechos» de la memoria sigue al fichero; la memoria nunca frena
        _cargar("hseo_wiki").regenerar_hechos(slug)
    except Exception:   # noqa: BLE001
        pass


def poner(slug: str, id_: str, nombre: str, valor: str, fuente: str, patron: str | None = None,
          viejos=(), salvo=(), quien: str = "") -> dict:
    """Crea el hecho o lo actualiza. Al cambiar el valor, el anterior pasa a valores_viejos con la fecha de hoy.
    `patron`: None lo deja como estaba; "" lo quita. `viejos` y `salvo` se SUMAN a los que ya tuviera.
    Devuelve {"hecho", "accion": "creado"|"actualizado"|"sin-cambios", "anterior": valor que deja de valer o ""}."""
    C.leer(slug)   # la web existe
    with B.cerrojo("hechos"):
        lista = leer(slug, estricto=True)
        previo = next((h for h in lista if h["id"] == _limpio(id_)), None)
        nuevo = normalizar({**(previo or {}), "id": id_, "nombre": nombre, "valor": valor, "fuente": fuente})
        if patron is not None:
            nuevo.pop("patron", None)
            if patron.strip():
                nuevo["patron"] = patron.strip()
        anterior = ""
        if previo and previo["valor"].casefold() != nuevo["valor"].casefold():
            anterior = previo["valor"]
            nuevo["valores_viejos"].append({"valor": anterior, "hasta": _hoy()})
        nuevo["valores_viejos"] += [{"valor": _limpio(v), "hasta": ""} for v in viejos]
        nuevo["salvo"] += list(salvo)
        nuevo = normalizar(nuevo)
        # lo que vuelve a valer deja de ser viejo
        nuevo["valores_viejos"] = [v for v in nuevo["valores_viejos"] if v["valor"].casefold() != nuevo["valor"].casefold()]
        if not previo or anterior or not nuevo["fecha"]:
            nuevo["fecha"] = _hoy()
        fallos = _errores_de(nuevo, 0)
        if fallos:
            raise Rechazo("El hecho no es válido:\n- " + "\n- ".join(fallos))
        accion = "creado" if not previo else ("sin-cambios" if previo == nuevo else "actualizado")
        if accion != "sin-cambios":
            B.escribir(ruta(slug), [nuevo if h["id"] == nuevo["id"] else h for h in lista] if previo else lista + [nuevo])
            B.anotar(C.carpeta(slug) / "config.jsonl", {"ts": B.ahora(), "quien": quien, "accion": "hecho", "id": nuevo["id"],
                                                        "antes": previo, "despues": nuevo})
    _regenerar_wiki(slug)
    return {"hecho": nuevo, "accion": accion, "anterior": anterior}


def quitar(slug: str, id_: str, quien: str = "") -> dict:
    C.leer(slug)
    with B.cerrojo("hechos"):
        lista = leer(slug, estricto=True)
        previo = next((h for h in lista if h["id"] == _limpio(id_)), None)
        if not previo:
            raise Rechazo(f"{slug} no tiene el hecho «{id_}». Tiene: {', '.join(h['id'] for h in lista) or 'ninguno'}")
        B.escribir(ruta(slug), [h for h in lista if h["id"] != previo["id"]])
        B.anotar(C.carpeta(slug) / "config.jsonl", {"ts": B.ahora(), "quien": quien, "accion": "hecho-quitar",
                                                    "id": previo["id"], "antes": previo})
    _regenerar_wiki(slug)
    return previo


# ── vistas ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def compacto(hechos: list) -> list:
    """Lo que necesita quien escribe o revisa: [{id, nombre, valor, fuente}]."""
    return [{k: h.get(k, "") for k in ("id", "nombre", "valor", "fuente")} for h in hechos or []]


def lineas_compactas(hechos: list) -> list:
    return [f"- {h['nombre']} (`{h['id']}`): **{h['valor']}** — fuente: {h['fuente']}" for h in compacto(hechos)]


def texto_wiki(hechos: list) -> str:
    """El cuerpo de la página de wiki «hechos» (la escribe hseo_wiki.regenerar_hechos)."""
    if not hechos:
        return "Aún no hay hechos canónicos."
    l = ["Los datos de la web que no pueden bailar. **Si un texto dice otra cosa, manda esta página.** "
         f"Sale de `{FICHERO}`: se cambia con `hseo hechos <web> poner …`, no aquí.", ""]
    for h in hechos:
        l.append(f"- **{h['nombre']}** (`{h['id']}`): {h['valor']} _(fuente: {h['fuente']} · {h.get('fecha') or 's. f.'})_")
        for v in h.get("valores_viejos") or []:
            l.append(f"  - ya no vale: ~~{v['valor']}~~" + (f" (hasta {v['hasta']})" if v.get("hasta") else ""))
        if h.get("patron"):
            l.append(f"  - se reconoce con: `{h['patron']}`")
        if h.get("salvo"):
            l.append(f"  - el valor viejo es legítimo en: {', '.join(h['salvo'])}")
    return "\n".join(l)


def texto_lista(slug: str) -> str:
    hechos = leer(slug)
    l = []
    for h in hechos:
        l.append(f"{h['id']:20} {h['nombre']}: {h['valor']}  (fuente: {h['fuente']} · {h.get('fecha') or 's. f.'})")
        if h.get("valores_viejos"):
            l.append(" " * 21 + "ya no vale: " + "; ".join(v["valor"] + (f" (hasta {v['hasta']})" if v.get("hasta") else "")
                                                           for v in h["valores_viejos"]))
        if h.get("patron"):
            l.append(" " * 21 + f"patrón: {h['patron']}")
        if h.get("salvo"):
            l.append(" " * 21 + "salvo en: " + ", ".join(h["salvo"]))
    for e in errores(slug):
        l.append(f"⚠️ {e}")
    return "\n".join(l) or f"{slug} aún no tiene hechos canónicos (hseo hechos {slug} poner <id> \"<nombre>\" \"<valor>\" --fuente …)"


# ── búsqueda en un texto (pura) ─────────────────────────────────────────────────────────────────────────────────────
def _literal(valor: str) -> re.Pattern:
    """El valor tal cual, sin distinguir mayúsculas, con cualquier espacio entre palabras y sin pegarse a otra palabra
    o cifra («hasta 20» no casa en «hasta 200»)."""
    cuerpo = r"\s+".join(re.escape(p) for p in valor.split())
    return re.compile(r"(?<![^\W_])" + cuerpo + r"(?![^\W_])", re.I)


def _excluido(h: dict, rutas: list) -> bool:
    for s in h.get("salvo") or []:
        s = s.rstrip("/") or "/"
        for r in rutas:
            r = str(r)
            if not r:
                continue
            if any(c in s for c in "*?["):
                if fnmatch.fnmatch(r.rstrip("/"), s) or fnmatch.fnmatch(r.rstrip("/"), f"*{s}"):
                    return True
            elif re.search(re.escape(s) + r"(?![\w-])", r):   # «/blog/x» no excluye «/blog/x-otro»
                return True
    return False


def _valor_de(m: re.Match) -> str:
    grupos = [g for g in m.groups() if g]
    return _limpio(grupos[0] if grupos else m.group(0)).casefold()


def _linea(texto: str, pos: int) -> int:
    return texto.count("\n", 0, pos) + 1


def _frase(texto: str, ini: int, fin: int) -> str:
    a = max(texto.rfind("\n", 0, ini) + 1, ini - 60)
    b = texto.find("\n", fin)
    b = min(len(texto) if b < 0 else b, fin + 60)
    return _limpio(texto[a:b])


def buscar_viejos(texto: str, hechos: list, ruta="") -> list:
    """Dónde usa un texto un valor que ya no vale. Devuelve hallazgos {gravedad, codigo, linea, detalle, hecho, encontrado}
    ordenados por línea (la línea, contada desde 1 sobre el texto que se recibe):

      · un valor de `valores_viejos`, literal → gravedad «grave», código «hecho-viejo»;
      · un acierto del `patron` con un valor distinto del vigente → «aviso», código «hecho-distinto» (salvo que ya lo
        cubra un literal en el mismo sitio).

    `ruta`: ruta, URL o lista de ellas con las que se conoce la pieza; si alguna casa con el `salvo` de un hecho, ese
    hecho no se mira. No sabe de Markdown: quien no quiera mirar el código, que lo quite antes (hseo_texto lo hace)."""
    rutas = [ruta] if isinstance(ruta, (str, Path)) else list(ruta or [])
    out = []
    for h in hechos or []:
        if _excluido(h, rutas):
            continue
        cubierto = []
        viejos = [v["valor"] if isinstance(v, dict) else str(v) for v in h.get("valores_viejos") or []]
        for valor in sorted(viejos, key=len, reverse=True):   # el más largo primero: «hasta 20 oyentes» tapa a «hasta 20»
            if len(valor) < MIN_VIEJO:
                continue
            for m in _literal(valor).finditer(texto):
                if any(a < m.end() and m.start() < b for a, b in cubierto):
                    continue
                cubierto.append((m.start(), m.end()))
                out.append({"gravedad": "grave", "codigo": "hecho-viejo", "linea": _linea(texto, m.start()),
                            "hecho": h["id"], "encontrado": _limpio(m.group(0)),
                            "detalle": f"«{_limpio(m.group(0))}» ya no vale para «{h['nombre']}»: hoy es «{h['valor']}» "
                                       f"(fuente: {h['fuente']}). En: «{_frase(texto, m.start(), m.end())}»"})
        if not h.get("patron"):
            continue
        try:
            rx = re.compile(h["patron"], re.I)
        except re.error:
            continue
        buenos = {_valor_de(m) for m in rx.finditer(h["valor"])} or {_limpio(h["valor"]).casefold()}
        for m in rx.finditer(texto):
            if _valor_de(m) in buenos or any(a < m.end() and m.start() < b for a, b in cubierto):
                continue
            out.append({"gravedad": "aviso", "codigo": "hecho-distinto", "linea": _linea(texto, m.start()),
                        "hecho": h["id"], "encontrado": _limpio(m.group(0)),
                        "detalle": f"«{_limpio(m.group(0))}» no coincide con «{h['nombre']}», que hoy es «{h['valor']}» "
                                   f"(fuente: {h['fuente']}): comprueba que habla de otra cosa. "
                                   f"En: «{_frase(texto, m.start(), m.end())}»"})
    return sorted(out, key=lambda x: (x["linea"], x["codigo"]))


# ── CLI ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, quien: str = "") -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="hseo hechos", description="Hechos canónicos de una web")
    sub = ap.add_subparsers(dest="accion", required=True)
    x = sub.add_parser("listar"); x.add_argument("web"); x.add_argument("--json", action="store_true")
    x = sub.add_parser("poner"); x.add_argument("web"); x.add_argument("id"); x.add_argument("nombre"); x.add_argument("valor")
    x.add_argument("--fuente", required=True); x.add_argument("--patron", default=None)
    x.add_argument("--viejo", action="append", default=[]); x.add_argument("--salvo", action="append", default=[])
    x = sub.add_parser("quitar"); x.add_argument("web"); x.add_argument("id")
    a = ap.parse_args(argv)
    try:
        if a.accion == "listar":
            C.leer(a.web)
            print(json.dumps(leer(a.web), ensure_ascii=False, indent=1) if a.json else texto_lista(a.web))
        elif a.accion == "poner":
            r = poner(a.web, a.id, a.nombre, a.valor, a.fuente, a.patron, a.viejo, a.salvo, quien)
            h = r["hecho"]
            if r["accion"] == "sin-cambios":
                print(f"📌 {h['id']}: ya estaba así ({h['valor']})")
            else:
                print(f"📌 {h['id']} {r['accion']}: {h['nombre']} = {h['valor']}"
                      + (f" (antes «{r['anterior']}», que pasa a valores viejos)" if r["anterior"] else ""))
        else:
            h = quitar(a.web, a.id, quien)
            print(f"📌 {h['id']} quitado ({h['nombre']}: {h['valor']})")
    except Rechazo as e:
        print(f"⛔ {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
