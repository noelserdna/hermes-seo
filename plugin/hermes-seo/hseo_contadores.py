"""Contadores base, sin modelo: cuántas veces mete la mano el operador y cuántos avisos recibe la persona. Es la línea
de partida del plan de mejoras: las intervenciones deben bajar y ningún aviso debe ser falso.

Un solo registro, HERMES_SEO_HOME/contadores.jsonl (solo crece):
  {"ts", "clase": "intervencion", "tipo": "forzar|decidir-local|reintentar", "cliente", "quien", "operador": bool, "detalle"}
  {"ts", "clase": "aviso", "tipo": "puerta|resultado|incidencia|parte|…", "cliente", "canal": "correo|telegram"}

Qué se apunta y dónde:
  intervención  decidir a mano una puerta (hseo_puertas.decidir_local; «forzar» si lleva --forzar) y reintentar una etapa
                con la orden (hseo reintentar). El reintento automático de la vigilancia no pasa por la orden: no cuenta.
                `operador` es falso si la orden la dio un agente de Hermes o un cron (HERMES_PROFILE, HSEO_QUIEN=cron).
  aviso         cada correo encolado para una persona (hseo_correo.encolar: puertas, resultados, incidencias, parte…)
                y los mensajes de Telegram que el sistema manda por su cuenta: la puerta, el resultado del despliegue
                y las incidencias de la vigilancia. (El parte por Telegram aún no se cuenta; por correo, sí.)

Apuntar nunca frena nada: cualquier fallo se ignora.

  hseo cuaderno contadores        el recuento por semana (últimas 8)
  hseo_contadores.py [semanas]
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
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
CLASES = ("intervencion", "aviso")


def _f() -> Path:
    return B.home() / "contadores.jsonl"


def es_operador() -> bool:
    """¿La orden la da una persona en la máquina? Un agente de Hermes lleva HERMES_PROFILE; un cron, HSEO_QUIEN=cron."""
    return not os.environ.get("HERMES_PROFILE") and os.environ.get("HSEO_QUIEN", "") not in ("cron", "vigilancia")


def apuntar(clase: str, tipo: str, cliente: str = "", **extra) -> None:
    if clase not in CLASES:
        return
    try:
        B.anotar(_f(), {"ts": B.ahora(), "clase": clase, "tipo": str(tipo), "cliente": cliente or "",
                        **{k: v for k, v in extra.items() if v not in (None, "")}})
    except Exception:   # noqa: BLE001 — contar nunca frena lo que se estaba haciendo
        pass


def intervencion(tipo: str, cliente: str = "", detalle: str = "", quien: str = "") -> None:
    apuntar("intervencion", tipo, cliente, detalle=str(detalle)[:200],
            quien=quien or os.environ.get("HSEO_QUIEN") or os.environ.get("HERMES_PROFILE") or os.environ.get("USER", ""),
            operador=es_operador())


def aviso(tipo: str, cliente: str = "", canal: str = "") -> None:
    apuntar("aviso", tipo, cliente, canal=canal)


def _semana(ts: str) -> str:
    """«2026-W50» (semana ISO) de una marca «2026-12-14T10:00:00Z»; «» si no se entiende."""
    try:
        y, w, _ = datetime.strptime(str(ts)[:10], "%Y-%m-%d").isocalendar()
        return f"{y}-W{w:02d}"
    except ValueError:
        return ""


def recuento(semanas: int = 8, hoy: datetime | None = None) -> list:
    """[{semana, intervenciones, del_operador, forzadas, avisos, por_tipo: {clase: {tipo: n}}, avisos_por_canal}] de las
    últimas `semanas` (la más reciente al final; las semanas sin nada salen a cero: un cero también es un dato)."""
    hoy = hoy or datetime.now(timezone.utc)
    orden = [_semana((hoy - timedelta(weeks=i)).strftime("%Y-%m-%d")) for i in range(max(1, semanas) - 1, -1, -1)]
    out = {s: {"semana": s, "intervenciones": 0, "del_operador": 0, "forzadas": 0, "avisos": 0,
               "por_tipo": {"intervencion": Counter(), "aviso": Counter()}, "avisos_por_canal": Counter()} for s in orden}
    try:
        lineas = _f().read_text(errors="replace").splitlines()
    except OSError:
        lineas = []
    for l in lineas:
        try:
            r = json.loads(l)
        except ValueError:
            continue
        s = out.get(_semana(r.get("ts", "")))
        if not s or r.get("clase") not in CLASES:
            continue
        s["por_tipo"][r["clase"]][r.get("tipo") or "?"] += 1
        if r["clase"] == "intervencion":
            s["intervenciones"] += 1
            s["del_operador"] += bool(r.get("operador"))
            s["forzadas"] += r.get("tipo") == "forzar"
        else:
            s["avisos"] += 1
            s["avisos_por_canal"][r.get("canal") or "?"] += 1
    return [{**s, "por_tipo": {k: dict(v) for k, v in s["por_tipo"].items()}, "avisos_por_canal": dict(s["avisos_por_canal"])}
            for s in out.values()]


def desde(epoch: float) -> dict:
    """Solo cifras (nunca textos) de lo apuntado desde `epoch`: para el cuaderno del método."""
    out = {"intervenciones": 0, "del_operador": 0, "forzadas": 0, "avisos": 0}
    try:
        lineas = _f().read_text(errors="replace").splitlines()
    except OSError:
        return out
    for l in lineas:
        try:
            r = json.loads(l)
            t = datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except (ValueError, KeyError, TypeError):
            continue
        if t < epoch:
            continue
        if r.get("clase") == "intervencion":
            out["intervenciones"] += 1
            out["del_operador"] += bool(r.get("operador"))
            out["forzadas"] += r.get("tipo") == "forzar"
        elif r.get("clase") == "aviso":
            out["avisos"] += 1
    return out


def texto(semanas: int = 8) -> str:
    def detalle(d: dict) -> str:
        return ", ".join(f"{k} {v}" for k, v in sorted(d.items())) or "—"
    l = ["Intervenciones del operador y avisos a la persona, por semana (sin modelo):"]
    for s in recuento(semanas):
        l.append(f"{s['semana']}: {s['intervenciones']} intervención(es) ({detalle(s['por_tipo']['intervencion'])}; "
                 f"{s['del_operador']} del operador) · {s['avisos']} aviso(s) ({detalle(s['por_tipo']['aviso'])})")
    return "\n".join(l)


if __name__ == "__main__":
    print(texto(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8))
