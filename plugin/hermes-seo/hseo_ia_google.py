"""La IA de Google medida por Google, sin modelo: el informe «Funciones de IA generativa» de Search Console (AI Overviews
y AI Mode) da clics, impresiones y CTR desde el 1-12-2026, pero la API no lo expone (no hay `type` para IA y
`searchAppearance` no la distingue). Así que se importa la exportación del panel: la persona la descarga una vez al mes
y se la pasa a la coordinadora, que la importa aquí. El parte la resume y recuerda cuándo toca la siguiente.

Cómo se exporta: Search Console → Rendimiento → IA generativa → «Últimos 28 días» → Exportar → Descargar CSV (un .zip).

  hseo_ia_google.py importar <web> <fichero.zip|.csv>… [--desde AAAA-MM-DD --hasta AAAA-MM-DD]
                                         → datos/ia-google/<desde>_<hasta>.json (las fechas salen del CSV de días)
  hseo_ia_google.py resumen <web>        → JSON con el último periodo, la búsqueda normal en ese periodo, el anterior
                                           importado y las páginas que la IA enseña pero casi no reciben clics
"""
from __future__ import annotations

import csv
import importlib.util
import io
import json
import re
import sys
import unicodedata
import zipfile
from datetime import date, datetime, timezone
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

CADA_DIAS = 35          # con el último periodo más viejo que esto (o sin ninguno), el parte pide la exportación del mes
MIN_IMP_SIN_CLIC = 100  # una página que la IA enseña tanto y casi no recibe clics merece mirarse
MAX_CTR_SIN_CLIC = 0.5  # % de clic por debajo del cual «casi no recibe clics»
COMO = ("Search Console → Rendimiento → IA generativa → «Últimos 28 días» → Exportar → Descargar CSV; "
        "mándame el .zip por Telegram")

# primera columna del CSV → qué tabla es (español e inglés; sin tildes y en minúsculas)
_TABLAS = (("dias", ("fecha", "date", "dia", "day")), ("paginas", ("pagina", "page")), ("paises", ("pais", "countr")),
           ("dispositivos", ("dispositivo", "device")), ("consultas", ("consulta", "quer")))


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", str(t).strip().lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _entero(v) -> int:
    """«1.254», «1,254», «1 254» o «1254» → 1254 (clics e impresiones siempre son enteros)."""
    d = re.sub(r"\D", "", str(v or ""))
    return int(d) if d else 0


def _fecha(v: str) -> str | None:
    v = str(v or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return v
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", v)   # 29/11/2026 (formato español)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


def _ficheros(rutas: list) -> list:
    """[(nombre, texto)] de cada CSV, venga suelto o dentro de un .zip."""
    out = []
    for r in rutas:
        p = Path(r).expanduser()
        if not p.is_file():
            raise Rechazo(f"No encuentro el fichero {p}")
        if zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.lower().endswith(".csv"):
                        out.append((n, z.read(n).decode("utf-8-sig", errors="replace")))
        else:
            out.append((p.name, p.read_text(encoding="utf-8-sig", errors="replace")))
    if not out:
        raise Rechazo("No hay ningún CSV: la exportación de Search Console es un .zip con varios CSV")
    return out


def _tabla(texto: str):
    filas = [f for f in csv.reader(io.StringIO(texto)) if any(x.strip() for x in f)]
    if len(filas) < 2:
        return None, []
    cab = [_norm(x) for x in filas[0]]
    tipo = next((t for t, claves in _TABLAS if any(cab[0].startswith(k) or k in cab[0] for k in claves)), None)
    ic = next((i for i, x in enumerate(cab) if x.startswith(("clic", "click"))), None)
    ii = next((i for i, x in enumerate(cab) if x.startswith(("impres",))), None)
    if tipo is None or ic is None or ii is None:
        return None, []   # Filtros.csv, gráficos y demás: no son tablas de cifras
    datos = []
    for f in filas[1:]:
        if len(f) <= max(ic, ii):
            continue
        datos.append({"clave": f[0].strip(), "clics": _entero(f[ic]), "impresiones": _entero(f[ii])})
    return tipo, datos


def _ctr(c: int, i: int) -> float:
    return round(c / i * 100, 2) if i else 0.0


def _carpeta(slug: str) -> Path:
    return C.carpeta(slug) / "datos" / "ia-google"


def importar(slug: str, rutas: list, desde: str | None = None, hasta: str | None = None) -> dict:
    C.leer(slug)   # Rechazo si la web no existe
    tablas: dict = {}
    for _nombre, texto in _ficheros(rutas):
        tipo, datos = _tabla(texto)
        if tipo and datos and tipo not in tablas:
            tablas[tipo] = datos
    if not tablas:
        raise Rechazo("Los CSV no traen clics ni impresiones: ¿es la exportación del informe de IA generativa?")
    dias = []
    for d in tablas.get("dias") or []:
        f = _fecha(d["clave"])
        if f:
            dias.append({"fecha": f, "clics": d["clics"], "impresiones": d["impresiones"]})
    dias.sort(key=lambda x: x["fecha"])
    desde = desde or (dias[0]["fecha"] if dias else None)
    hasta = hasta or (dias[-1]["fecha"] if dias else None)
    if not (desde and hasta):
        raise Rechazo("Sin el CSV de días no sé qué periodo es: añade --desde AAAA-MM-DD --hasta AAAA-MM-DD")
    if desde > hasta:
        raise Rechazo(f"Periodo al revés: {desde} > {hasta}")
    base = dias or tablas.get("paginas") or tablas.get("paises") or tablas.get("dispositivos") or []
    tc, ti = sum(x["clics"] for x in base), sum(x["impresiones"] for x in base)

    def lista(t):
        return sorted(({"clave": x["clave"], "clics": x["clics"], "impresiones": x["impresiones"],
                        "ctr": _ctr(x["clics"], x["impresiones"])} for x in tablas.get(t) or []),
                      key=lambda x: (-x["impresiones"], -x["clics"]))

    r = {"fuente": "Search Console · funciones de IA generativa (AI Overviews y AI Mode)",
         "importado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "desde": desde, "hasta": hasta,
         "dias_periodo": (date.fromisoformat(hasta) - date.fromisoformat(desde)).days + 1,
         "totales": {"clics": tc, "impresiones": ti, "ctr": _ctr(tc, ti)},
         "dias": dias, "paginas": lista("paginas"), "paises": lista("paises"), "dispositivos": lista("dispositivos"),
         "consultas": lista("consultas")}
    B.escribir(_carpeta(slug) / f"{desde}_{hasta}.json", r)
    return r


def _periodos(slug: str) -> list:
    out = []
    for f in sorted(_carpeta(slug).glob("*_*.json")) if _carpeta(slug).is_dir() else []:
        d = B.leer(f)
        if isinstance(d, dict) and d.get("hasta"):
            out.append(d)
    return sorted(out, key=lambda d: (d["hasta"], d["desde"]))


def _busqueda(slug: str, desde: str, hasta: str) -> dict | None:
    """La búsqueda de Google entera en el mismo periodo (de la recogida diaria), si está completa."""
    try:
        D = _cargar("hseo_datos")
        con = D._db(slug)
        s = D._suma(con, desde, hasta)
    except Exception:   # noqa: BLE001 — sin metricas.db no hay comparación, el resumen sale igual
        return None
    dias = (date.fromisoformat(hasta) - date.fromisoformat(desde)).days + 1
    return s if s.get("dias", 0) >= 0.9 * dias else None


def toca(slug: str, hoy: date | None = None) -> str:
    """Texto del recordatorio si toca exportar (web con Search Console y sin periodo reciente); «» si no."""
    try:
        cfg = C.leer(slug)
    except Rechazo:
        return ""
    if "gsc" not in C.capacidades(cfg):
        return ""
    hoy = hoy or date.today()
    p = _periodos(slug)
    if p and (hoy - date.fromisoformat(p[-1]["hasta"])).days <= CADA_DIAS:
        return ""
    ultimo = f" (el último llega al {p[-1]['hasta']})" if p else ""
    return f"el informe de IA de Google de este mes{ultimo}: {COMO}"


def resumen(slug: str) -> dict:
    p = _periodos(slug)
    if not p:
        return {"hay_datos": False, "toca": toca(slug)}
    u = p[-1]
    t = u["totales"]
    prev = next((x for x in reversed(p[:-1]) if x["hasta"] < u["desde"] and x.get("dias_periodo") == u.get("dias_periodo")), None)
    sin_clic = [x for x in u.get("paginas") or []
                if x["impresiones"] >= MIN_IMP_SIN_CLIC and x["ctr"] < MAX_CTR_SIN_CLIC][:5]
    r = {"hay_datos": True, "desde": u["desde"], "hasta": u["hasta"], "dias": u.get("dias_periodo"), "totales": t,
         "busqueda": _busqueda(slug, u["desde"], u["hasta"]),
         "anterior": {"desde": prev["desde"], "hasta": prev["hasta"], "totales": prev["totales"]} if prev else None,
         "paginas": (u.get("paginas") or [])[:5], "se_ve_sin_clic": sin_clic, "toca": toca(slug)}
    return r


def linea(r: dict) -> str:
    """Una línea para el parte (vacía si no hay datos)."""
    if not r.get("hay_datos"):
        return ""
    t = r["totales"]
    s = (f"🤖 IA de Google (Search Console, del {r['desde']} al {r['hasta']}): {t['clics']} clics · "
         f"{t['impresiones']} impresiones · {str(t['ctr']).replace('.', ',')} % de clic")
    b = r.get("busqueda")
    if b and b.get("clics"):
        s += f" — de {b['clics']} clics de Google en esos días"
    a = r.get("anterior")
    if a:
        s += f" (periodo anterior: {a['totales']['clics']} clics, {a['totales']['impresiones']} impresiones)"
    if r.get("se_ve_sin_clic"):
        x = r["se_ve_sin_clic"][0]
        ruta = "/" + x["clave"].split("://", 1)[-1].split("/", 1)[-1] if "://" in x["clave"] else x["clave"]
        s += f". La IA enseña mucho {ruta} ({x['impresiones']} impresiones) y casi nadie hace clic"
    return s


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)

    def opcion(n):
        if n in a:
            i = a.index(n)
            v = a[i + 1] if i + 1 < len(a) else None
            del a[i:i + 2]
            return v
        return None
    try:
        desde, hasta = opcion("--desde"), opcion("--hasta")
        if a[:1] == ["importar"] and len(a) >= 3:
            r = importar(a[1], a[2:], desde, hasta)
            print(json.dumps({k: r[k] for k in ("desde", "hasta", "totales")} | {"paginas": len(r["paginas"])}, ensure_ascii=False))
            return 0
        if a[:1] == ["resumen"] and len(a) == 2:
            print(json.dumps(resumen(a[1]), ensure_ascii=False, indent=1))
            return 0
    except Rechazo as e:
        print(str(e), file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
