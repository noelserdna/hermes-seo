"""Tareas periódicas de cada web: qué pipelines se lanzan solas y cuándo, y la recogida diaria de datos.

Por defecto (en la zona horaria de la web), solo las que su configuración permite:
  datos               todos los días 06:00   recoge Search Console, Bing, analítica… (sin IA)
  parte               lunes 10:30            el parte semanal (sin IA): su salida es el mensaje
  vigilancia          cada 5 min             incidencias de la web (sin IA): un intento de arreglo; avisa solo si sigue
  radar               lunes 07:30
  metricas-semanales  lunes 08:00
  revision-mensual    día 1, 08:30
  autoridad           día 2, 10:00           dónde estar para ganar autoridad (abre una puerta con ≤4 gestiones)
  visibilidad-ia      día 1, 09:00           (mensual; tiene coste de APIs: desactivada salvo que la web la active)
  vigencia            (solo si la web la activa, p. ej. «0 7 * * *»)   una pieza al día contra fuentes de hoy; correo a
                                             la autora solo si hay que actualizar (hseo_vigencia.py)

cliente.json → crons: {"radar": "0 9 * * 3", "visibilidad-ia": "0 9 1 * *", "metricas-semanales": null}
  (un horario cron la activa o la cambia; null la desactiva; "auto" = el horario de la tabla, escalonado)

Escalonado: las tareas mensuales con modelo (revision-mensual, visibilidad-ia) caían el día 1 a la misma hora en todas
las webs, sobre una cuota de modelo que comparten. Con el horario de la tabla (o "auto"), cada web las hace un día
distinto: el de la tabla más su puesto en la lista de webs por orden alfabético (la primera, el día 1; la segunda, el
2…). Un horario escrito a mano en cliente.json se respeta tal cual: para escalonarlo, ponlo en "auto".

  hseo_crons.py plan <web>      → JSON [{nombre, horario, orden}]  (lo usa encargado.sh crons)
"""
from __future__ import annotations

import importlib.util
import json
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


B = _cargar("hseo_base")
C = _cargar("hseo_clientes")
PL = _cargar("hseo_pipelines")

DEFECTO = {"datos": "0 6 * * *", "web": "40 6 * * *", "indexacion": "20 6 * * *", "vigilancia": "*/5 * * * *", "parte": "30 10 * * 1", "radar": "30 7 * * 1", "metricas-semanales": "0 8 * * 1",
           "revision-mensual": "30 8 1 * *", "autoridad": "0 10 2 * *", "aterrizaje": "0 10 * * *"}
SOLO_SI_SE_ACTIVA = {"visibilidad-ia": "0 9 1 * *"}   # mensual (cada quince días es ruido); coste externo: la activa la persona
# vigencia: una pieza al día contra fuentes de hoy; solo con crons.vigencia (y la config «vigencia» de la web)


def _valido(horario) -> bool:
    return isinstance(horario, str) and len(horario.split()) == 5 and all(
        all(ch in "0123456789*/,-" for ch in campo) for campo in horario.split())


ESCALONADAS = ("revision-mensual", "visibilidad-ia")


def escalonar(nombre: str, horario: str, slug: str, webs: list | None = None) -> str:
    """El horario de la tabla, corrido tantos días como el puesto de la web entre todas (orden alfabético). Solo para
    las tareas de ESCALONADAS y solo si el día del mes es un número suelto; nunca pasa del día 28."""
    campos = horario.split()
    if nombre not in ESCALONADAS or len(campos) != 5 or not campos[2].isdigit():
        return horario
    webs = sorted(webs if webs is not None else C.listar())
    puesto = webs.index(slug) if slug in webs else 0
    campos[2] = str((int(campos[2]) - 1 + puesto) % 28 + 1)
    return " ".join(campos)


def plan(slug: str) -> list:
    cfg = C.leer(slug)
    propios = dict(cfg.get("crons") or {})
    for nombre, horario in list(propios.items()):
        if horario == "auto":   # el de la tabla, escalonado
            if nombre not in DEFECTO and nombre not in SOLO_SI_SE_ACTIVA:
                raise B.Rechazo(f"«auto» no vale para {nombre}: no tiene horario en la tabla (escribe uno de 5 campos)")
            propios[nombre] = escalonar(nombre, {**DEFECTO, **SOLO_SI_SE_ACTIVA}[nombre], slug)
    out = []
    for nombre in list(DEFECTO) + [n for n in propios if n not in DEFECTO]:
        horario = propios.get(nombre, escalonar(nombre, DEFECTO[nombre], slug) if nombre in DEFECTO else None)
        if horario is None and nombre in SOLO_SI_SE_ACTIVA:
            continue
        if not horario:
            continue
        if not _valido(horario):
            raise B.Rechazo(f"Horario no válido para {nombre}: «{horario}» (formato cron de 5 campos)")
        if not _cargar("hseo_aterrizaje").permitido(slug, nombre):   # web nueva: su paso del aterrizaje aún no está
            continue
        if nombre == "datos":
            nueva = _cargar("hseo_aterrizaje").estado(slug) is not None
            if nueva and not C.capacidades(cfg) & {"gsc", "bing", "analitica"}:   # web nueva sin ninguna fuente aún
                continue
            out.append({"nombre": "datos", "horario": horario, "orden": ["datos", "recoger", slug]})
            continue
        if nombre == "aterrizaje":   # solo mientras dure el alta: recuerda a la persona lo que le falta
            at = _cargar("hseo_aterrizaje").estado(slug)
            if at and not at.get("completo"):
                out.append({"nombre": "aterrizaje", "horario": horario, "orden": ["aterrizaje", "recordar", slug]})
            continue
        if nombre == "web":   # sin modelo: la foto diaria de la web publicada y su deriva; avisan las señales
            out.append({"nombre": "web", "horario": horario, "orden": ["web", "foto", slug, "--callado"]})
            continue
        if nombre == "indexacion":   # sin modelo: el lote del día en Search Console; avisan las señales, no el cron
            if "gsc" in C.capacidades(cfg):
                out.append({"nombre": "indexacion", "horario": horario, "orden": ["indexacion", slug, "revisar", "--callado"]})
            continue
        if nombre == "vigencia":   # no es «lanzar»: el código elige la pieza del día y lanza su revisión
            out.append({"nombre": "vigencia", "horario": horario, "orden": ["vigencia", "dia", slug]})
            continue
        if nombre in ("parte", "vigilancia"):
            # el cron es el único que genera y envía; sin la opción, la orden solo consulta
            out.append({"nombre": nombre, "horario": horario, "orden": [nombre, slug, "--enviar" if nombre == "parte" else "--ciclo"]})
            continue
        try:
            PL.plan(nombre, slug)   # ¿se puede lanzar con lo que tiene configurado?
        except B.Rechazo:
            continue
        out.append({"nombre": nombre, "horario": horario, "orden": ["lanzar", slug, nombre]})
    for nombre, horario in SOLO_SI_SE_ACTIVA.items():
        if propios.get(nombre) and nombre not in [x["nombre"] for x in out]:
            try:
                PL.plan(nombre, slug)
            except B.Rechazo:
                continue
            if not _valido(propios[nombre]):
                raise B.Rechazo(f"Horario no válido para {nombre}: «{propios[nombre]}»")
            out.append({"nombre": nombre, "horario": propios[nombre], "orden": ["lanzar", slug, nombre]})
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) != 2 or a[0] != "plan":
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    try:
        print(json.dumps(plan(a[1]), ensure_ascii=False))
    except B.Rechazo as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
