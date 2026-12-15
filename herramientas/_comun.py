"""Piezas comunes de las herramientas de datos de hermes-seo.

Cada herramienta recibe --cliente <slug>, lee su cliente.json y sus claves con el plugin (plugin/hermes-seo/) y deja
sus datos en HERMES_SEO_HOME/clientes/<slug>/datos/<fuente>/. Las claves nunca se imprimen: cualquier texto de error
pasa por tapar() antes de salir.

Códigos de salida comunes: 2 = falta configuración o argumento, 3 = falta una clave (o el acceso ha caducado).
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

ARNES = Path(__file__).resolve().parent.parent
PLUGIN = ARNES / "plugin" / "hermes-seo"
UA = "hermes-seo/0.1 (+https://github.com/noelserdna/hermes-seo)"


def cargar(nombre: str):
    """Módulos del plugin sin paquete instalable, igual que hseo_clientes._cargar."""
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, PLUGIN / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


C = cargar("hseo_clientes")
B = cargar("hseo_base")

_CLAVES_VISTAS: list = []


def parser(descripcion: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=descripcion, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cliente", required=True, help="nombre corto (slug) del cliente")
    return ap


def fallar(mensaje: str, codigo: int = 2, prefijo: str = "") -> None:
    print(tapar(f"{prefijo}{mensaje}"), file=sys.stderr)
    if prefijo:   # las herramientas con «última línea» la dan también por la salida estándar
        print(tapar(f"{prefijo}{mensaje}"))
    sys.exit(codigo)


def cliente(slug: str) -> dict:
    try:
        return C.leer(slug)
    except B.Rechazo as e:
        fallar(str(e), 2)


def clave(slug: str, nombre: str, prefijo: str = "") -> str:
    """Una clave de secretos.env (del cliente o global). Si falta, sale con código 3 sin mostrar nada de ella."""
    valor = C.secretos(slug).get(nombre, "")
    if not valor:
        fallar(f"falta {nombre} en {C.carpeta(slug) / 'secretos.env'} (o en {B.home() / 'secretos.env'})", 3, prefijo)
    _CLAVES_VISTAS.append(valor)
    return valor


def tapar(texto: str) -> str:
    """Quita de un texto cualquier clave leída (por si un error de red repite la URL o una cabecera)."""
    for v in _CLAVES_VISTAS:
        if v and len(v) >= 4:
            texto = texto.replace(v, "***")
    return texto


def datos(slug: str, fuente: str) -> Path:
    d = C.carpeta(slug) / "datos" / fuente
    d.mkdir(parents=True, exist_ok=True)
    return d


def hoy() -> str:
    return dt.date.today().isoformat()


def modelos_ia(cfg: dict, motor: str, defecto: str) -> list:
    """Modelos con los que se pregunta a un motor de IA: cliente.json → ia.modelos.<motor> (el primero es el
    principal), o solo el de la herramienta. Sirve para comparar lo que ve quien paga con lo que ve quien usa la
    versión gratuita o un modelo pequeño."""
    m = ((cfg.get("ia") or {}).get("modelos") or {}).get(motor) if isinstance(cfg.get("ia"), dict) else None
    return [str(x) for x in m] if isinstance(m, list) and m else [defecto]


def salida_ia(slug: str, cfg: dict, motor: str, modelo: str, defecto: str) -> Path:
    """datos/ia/<motor>-<fecha>.json con el modelo principal; con otro, <motor>-<modelo>-<fecha>.json."""
    principal = modelos_ia(cfg, motor, defecto)[0]
    etiqueta = "" if modelo == principal else "-" + re.sub(r"[^a-z0-9.]+", "-", modelo.lower()).strip("-")
    return datos(slug, "ia") / f"{motor}{etiqueta}-{hoy()}.json"


def url_base(variable: str, defecto: str) -> str:
    """URL base de una API; las pruebas la cambian por la de un servidor local falso."""
    return (os.environ.get(variable) or defecto).rstrip("/")


def pausa(segundos: float) -> None:
    """Pausas de cortesía con las API (límites de peticiones); HSEO_SIN_PAUSAS=1 las quita en las pruebas."""
    if os.environ.get("HSEO_SIN_PAUSAS") != "1":
        time.sleep(segundos)


def mercado_principal(cfg: dict) -> tuple:
    """(país en mayúsculas, idioma) del primer mercado del cliente: lo que usan Brave y ChatGPT."""
    m = (cfg.get("mercados") or [{}])[0]
    return str(m.get("pais") or "ES").upper(), str(cfg.get("idioma") or "es")


def es_nuestro(netloc: str, dominio: str) -> bool:
    n = netloc.lower().split(":")[0]
    d = dominio.lower()
    return n == d or n.endswith("." + d)


def leer_preguntas(archivo: Path) -> list:
    """Solo los textos, en el orden del archivo (forma antigua). Las herramientas de IA usan preguntas_con_id."""
    if not archivo.exists():
        fallar(f"no encuentro el archivo de preguntas {archivo} (una por línea, numeradas «1. …»; o usa --preguntas)", 2)
    return [m.group(1).strip() for m in re.finditer(r"^\d+\.\s+(.+)$", archivo.read_text(), re.M)]


def preguntas_con_id(archivo: Path, numerar: bool = False, prefijo: str = "") -> list:
    """[{id, texto, etiquetas}]: el número escrito delante de cada pregunta es su id (no su posición), así que añadir
    o quitar una no mueve las demás. Con numerar=True (el archivo de la web, no uno pasado con --preguntas), las que
    estén escritas sin número reciben el suyo ahí mismo, una vez. Un id repetido para la herramienta (código 2)."""
    if not archivo.exists():
        fallar(f"no encuentro el archivo de preguntas {archivo} (una por línea, numeradas «1. …»; o usa --preguntas)", 2)
    IA = cargar("hseo_ia")
    try:
        if numerar and (n := IA.numerar(archivo)):
            print(f"preguntas sin número que han recibido el suyo en {archivo}: {n}", file=sys.stderr)
        return IA.leer_preguntas(archivo)
    except B.Rechazo as e:
        fallar(str(e), 2, prefijo)


def filas_previas(salida: Path, clave_filas: str = "filas") -> dict:
    """Para --reanudar: las filas buenas de una salida anterior, por (id, repetición); las de antes de los ids, por
    (texto de la pregunta, repetición), que es lo único que las identifica sin duda."""
    previas = {}
    try:
        filas = json.loads(salida.read_text()).get(clave_filas, [])
    except (OSError, ValueError):
        return previas
    for f in filas:
        if isinstance(f, dict) and "error" not in f and str(f.get("respuesta", "")).strip():
            previas[(f["id"] if "id" in f else str(f.get("pregunta")), f.get("repeticion"))] = f
    return previas


def fila_previa(previas: dict, pregunta: dict, n: int, rep: int):
    """La fila ya respondida de esa pregunta y repetición (con su id y su posición de ahora), o None."""
    f = previas.get((pregunta["id"], rep)) or previas.get((pregunta["texto"], rep))
    return {**f, "n": n, "id": pregunta["id"]} if f else None


# ── servidor MCP de Search Console (lo comparten guardar-gsc y la indexación URL a URL del plugin) ──────────────────────
class AccesoCaido(Exception):
    """No hay token del servidor MCP o ha caducado y no se pudo renovar: el mensaje dice a la persona qué hacer."""


def token_mcp(perfil: str, nombre: str) -> str:
    """El token OAuth del servidor MCP `nombre` que guarda el perfil de Hermes `perfil`. Si va a caducar, lo renueva
    Hermes con `hermes -p <perfil> mcp test <nombre>`. Nunca se imprime. Sin token o caducado: AccesoCaido."""
    import subprocess
    base = Path.home() / ".hermes"
    carpeta = base if perfil == "default" else base / "profiles" / perfil
    archivo = carpeta / "mcp-tokens" / f"{nombre}.json"
    if not archivo.exists():
        raise AccesoCaido(f"no hay token de Search Console en {archivo}: conecta con «hermes -p {perfil} mcp login {nombre}»")
    d = json.loads(archivo.read_text())
    if d.get("expires_at", 0) < time.time() + 300:
        for intento in (1, 2):   # 15-11: la renovación falló una vez a las 06:00 y horas después funcionó sola
            try:
                subprocess.run(["hermes", "-p", perfil, "mcp", "test", nombre], capture_output=True, timeout=180)
            except (OSError, subprocess.SubprocessError):
                pass
            d = json.loads(archivo.read_text())
            if d.get("expires_at", 0) >= time.time() + 60 or intento == 2:
                break
            time.sleep(int(os.environ.get("HSEO_GSC_ESPERA", "20")))
        if d.get("expires_at", 0) < time.time() + 60:
            raise AccesoCaido(f"el acceso a Search Console ha caducado: hay que reconectar (hermes -p {perfil} mcp login {nombre})")
    if not d.get("access_token"):
        raise AccesoCaido(f"el token de {archivo} no tiene access_token")
    _CLAVES_VISTAS.append(d["access_token"])
    return d["access_token"]


class ClienteMCP:
    """Cliente JSON-RPC mínimo (MCP Streamable HTTP) con token Bearer. `sitio` es la propiedad de Search Console."""

    def __init__(self, url, sitio, token, renovar=None):
        """`renovar()` devuelve el token vigente: con un 401 se vuelve a leer UNA vez por llamada y se repite (otro
        proceso pudo renovarlo a mitad de un lote y el anterior deja de valer; pasó el 15-12-2026)."""
        self.url, self.sitio, self.token, self.sesion, self.n = url, sitio, token, None, 0
        self.renovar = renovar

    def rpc(self, metodo, params=None, notificacion=False):
        import urllib.error
        try:
            return self._rpc(metodo, params, notificacion)
        except urllib.error.HTTPError as e:
            if e.code != 401 or not self.renovar:
                raise
            nuevo = self.renovar()
            if not nuevo or nuevo == self.token:
                raise
            self.token, self.sesion = nuevo, None
            if metodo != "initialize":   # la sesión era del token viejo: se abre otra antes de repetir
                self._rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                         "clientInfo": {"name": "hermes-seo", "version": "0.1"}})
                self._rpc("notifications/initialized", None, True)
            return self._rpc(metodo, params, notificacion)

    def _rpc(self, metodo, params=None, notificacion=False):
        import urllib.request
        cab = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-11-25",
               "User-Agent": UA}
        if self.sesion:
            cab["Mcp-Session-Id"] = self.sesion
        cuerpo = {"jsonrpc": "2.0", "method": metodo, "params": params or {}}
        if not notificacion:
            self.n += 1
            cuerpo["id"] = self.n
        r = urllib.request.urlopen(urllib.request.Request(self.url, json.dumps(cuerpo).encode(), cab), timeout=120)
        self.sesion = r.headers.get("Mcp-Session-Id") or self.sesion
        texto = r.read().decode()
        if notificacion or not texto.strip():
            return None
        datos = json.loads(texto) if texto.lstrip().startswith("{") else next(
            json.loads(l[5:]) for l in texto.splitlines() if l.startswith("data:"))
        if "error" in datos:
            raise RuntimeError(datos["error"].get("message"))
        return datos["result"]

    def iniciar(self, nombre_cliente: str):
        self.rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                "clientInfo": {"name": nombre_cliente, "version": "0.1"}})
        self.rpc("notifications/initialized", notificacion=True)
        return self

    def herramienta(self, nombre: str, argumentos: dict) -> dict:
        """Llama a una tool y devuelve su contenido estructurado (o el JSON de su texto). Un error de la tool: RuntimeError."""
        r = self.rpc("tools/call", {"name": nombre, "arguments": argumentos}) or {}
        texto = ((r.get("content") or [{}])[0] or {}).get("text") or ""
        if r.get("isError"):
            raise RuntimeError(texto[:300] or f"{nombre} devolvió un error")
        if isinstance(r.get("structuredContent"), dict):
            return r["structuredContent"]
        try:
            d = json.loads(texto)
        except ValueError:
            d = None
        if not isinstance(d, dict):
            raise RuntimeError(f"{nombre} no devolvió datos: {texto[:200]}")
        return d
