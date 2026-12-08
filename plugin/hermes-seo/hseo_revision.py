"""Revisión mecánica del encargado en cada puerta (sin IA). Copiado y adaptado de hermes-sdd (hsdd_revision.py).

Sale arriba del texto de la puerta como «🧭 Encargado: N aviso(s)». No bloquea a la persona, pero **un aviso grave
impide aprobar la puerta**: solo se puede pedir cambios o descartar.

  hseo_revision.py revisar <web> <encargo> <tipo>

Cada aviso: {grave: bool, codigo, texto}. Cada regla nueva se calibra antes contra encargos reales: un aviso grave
falso bloquea una publicación buena.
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


B = _cargar("hseo_base")
C = _cargar("hseo_clientes")
E = _cargar("hseo_encargos")


def _veredicto(f: Path) -> str:
    """APROBADO | CAMBIOS | "" según la última línea «VEREDICTO: …» del fichero."""
    try:
        m = re.findall(r"VEREDICTO:\s*\**\s*(APROBADO|CAMBIOS)", f.read_text(errors="replace"), re.I)
    except OSError:
        return ""
    return m[-1].upper() if m else ""


def _aviso(lista: list, grave: bool, codigo: str, texto: str) -> None:
    lista.append({"grave": grave, "codigo": codigo, "texto": texto})


def _publicar(slug: str, d: Path, avisos: list) -> None:
    pub = B.leer(d / "publicacion.json")
    if not isinstance(pub, dict):
        _aviso(avisos, True, "sin-publicacion", "No hay una publicación preparada válida (publicacion.json)")
        return
    if pub.get("tipo") not in ("nuevo", "actualizacion", "cambio-tecnico"):
        _aviso(avisos, True, "publicacion-sin-tipo", "publicacion.json no dice qué se publica (tipo nuevo, actualizacion o cambio-tecnico)")
    conf = (C.leer(slug).get("capacidades") or {}).get("publicacion") or {}
    if conf.get("adaptador") == "repo-pr" and conf.get("desplegar") and not (pub.get("pr") or pub.get("pr_url")) \
            and pub.get("contenido") is None:
        _aviso(avisos, True, "sin-pr", "La web publica por PR y la publicación no trae ni el PR ni el contenido")
    if str(pub.get("error") or "").strip():   # la preparación no terminó: no hay nada listo que publicar
        _aviso(avisos, True, "preparacion-error", "La preparación no se completó: " + str(pub["error"]).strip()[:220])
    comp = _veredicto(d / "comprobacion.md") if (d / "comprobacion.md").exists() else ""
    if comp == "CAMBIOS":
        _aviso(avisos, True, "comprobacion-cambios", "Faltan por aplicar cambios obligatorios de la verificación (ver la comprobación final)")
    for f, quien in (("verificacion.md", "La verificación de datos"), ("lectura.md", "La revisión de lectura")):
        if (d / f).exists():
            v = _veredicto(d / f)
            if v == "CAMBIOS" and comp == "APROBADO":   # comprobado después: los cambios pedidos están en todas las versiones
                _aviso(avisos, False, f"{f[:-3]}-aplicados", f"{quien} pidió cambios: comprobado que están aplicados en todas las versiones")
            elif v == "CAMBIOS":
                _aviso(avisos, f == "verificacion.md", f"{f[:-3]}-cambios", f"{quien} pidió cambios")
            elif not v:
                _aviso(avisos, f == "verificacion.md", f"{f[:-3]}-sin-veredicto", f"{quien} no dejó veredicto")
        elif f == "verificacion.md":
            _aviso(avisos, True, "sin-verificar", "Nadie verificó los datos")
    if pub.get("tipo") == "cambio-tecnico":
        _tecnico(pub, avisos)
        return
    contenido = d / str(pub.get("contenido") or "borrador.md")
    texto = contenido.read_text(errors="replace") if contenido.exists() else ""
    meta = {}
    m = re.match(r"^---\s*\n(.*?)\n---", texto, re.S)
    if m:
        for linea in m.group(1).splitlines():
            if ":" in linea:
                k, v = linea.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
    cuerpo = texto[m.end():] if m else texto
    if len(cuerpo.split()) < 150:
        _aviso(avisos, True, "contenido-corto", f"El contenido tiene {len(cuerpo.split())} palabras")
    titulo = pub.get("titulo") or meta.get("titulo") or ""
    if not titulo:
        _aviso(avisos, True, "sin-titulo", "No tiene título")
    elif not 30 <= len(re.sub(r"==|\*\*", "", titulo)) <= 60:   # las marcas de resaltado (==…==) no se ven en el título
        n = len(re.sub(r"==|\*\*", "", titulo))
        _aviso(avisos, False, "titulo-largo", f"El título tiene {n} caracteres (mejor entre 30 y 60)")
    desc = pub.get("meta_descripcion") or meta.get("meta_descripcion") or ""
    if not desc:
        _aviso(avisos, False, "sin-meta", "No tiene meta descripción")
    elif len(desc) > 165:
        _aviso(avisos, False, "meta-larga", f"La meta descripción tiene {len(desc)} caracteres (Google corta hacia 160)")
    if not pub.get("hipotesis"):
        _aviso(avisos, False, "sin-hipotesis", "No dice qué se espera conseguir (sin hipótesis no habrá veredicto)")
    P = _cargar("hseo_publicacion")
    if pub.get("tipo") == "nuevo" and P.conf_portada(C.leer(slug)) and not P.portada_de(d):
        # las webs con portada de marca no publican una pieza nueva sin ella; la imagen la pone una persona
        escena = "la escena está en portada.md" if (d / "portada.md").exists() else "y la preparación no dejó portada.md con la escena"
        _aviso(avisos, True, "portada-falta", f"Portada: falta ({escena}). Se pone con: hseo portada {slug} {d.name} <imagen>")
    if len(re.findall(r"^#\s", cuerpo, re.M)) > 1:
        _aviso(avisos, False, "varios-h1", "Tiene más de un título principal (#)")
    # canibalización: otra URL ya publicada para la misma búsqueda principal
    busqueda = (pub.get("busqueda_principal") or meta.get("busqueda_principal") or "").strip().lower()
    url = (pub.get("url") or meta.get("url") or "").rstrip("/")
    if busqueda:
        try:
            for linea in (C.carpeta(slug) / "cambios.jsonl").read_text().splitlines():
                r = json.loads(linea)
                otro = (r.get("url") or "").rstrip("/")
                if otro and otro != url and busqueda in json.dumps(r, ensure_ascii=False).lower():
                    _aviso(avisos, False, "canibalizacion", f"«{busqueda}» ya se trabajó en {otro}")
                    break
        except OSError:
            pass


def _tecnico(pub: dict, avisos: list) -> None:
    cambios = pub.get("cambios") or []
    if not cambios:
        _aviso(avisos, True, "sin-cambios", "No dice qué cambiar")
    if not pub.get("hipotesis"):
        _aviso(avisos, True, "sin-hipotesis", "Un cambio técnico sin hipótesis medible no se aprueba solo")
    if not pub.get("como_deshacer"):
        _aviso(avisos, False, "sin-deshacer", "No dice cómo deshacerlo")
    for c in cambios:
        if c.get("accion") == "redireccion" and str(c.get("antes", "")).rstrip("/") == str(c.get("despues", "")).rstrip("/"):
            _aviso(avisos, True, "redireccion-bucle", f"La redirección de {c.get('antes')} apunta a sí misma")
        if c.get("accion") in ("eliminar", "noindex"):
            _aviso(avisos, True, "quita-paginas", f"Quita o desindexa {c.get('url')}: lo decide una persona")


# ── fecha sin cambio de contenido ───────────────────────────────────────────────────────────────────────────────────
# Google (24-11-2026, «Attribution and factuality in Search generative AI features»): «Avoid changing a page's date
# unless the content has substantially changed». Con un worktree (webs que publican por PR) se mira el diff: si toca la
# fecha visible de una página y su texto apenas cambia, aviso. No es grave: un cambio solo de título o meta que pone la
# fecha de hoy lo pedían hasta ahora algunas webs, y un grave falso bloquearía una publicación buena.
CAMPOS_FECHA = ("updatedDate", "updated", "dateModified", "modified", "lastmod", "date", "publishDate",
                "fecha", "fecha_actualizacion", "actualizado")
_LINEA_FECHA = re.compile(r"^\s*[\"']?(" + "|".join(CAMPOS_FECHA) + r")[\"']?\s*:", re.I)
UMBRAL_SUSTANCIAL = 0.15
EXT_CONTENIDO = (".md", ".mdx", ".markdown", ".mdoc")


def _git(wt: Path, *args: str) -> str:
    import subprocess
    r = subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True, timeout=60)
    return r.stdout if r.returncode == 0 else ""


def cambio_fecha(diff: str, nuevo: str) -> dict | None:
    """De un diff unificado de UN fichero y su versión nueva: {campo, cambio} si la fecha cambia, con la parte del
    cuerpo (sin frontmatter) cambiada, de 0 a 1; None si no toca la fecha."""
    quitadas, puestas, campos = [], [], set()
    for l in diff.splitlines():
        if l.startswith(("+++", "---", "@@")):
            continue
        if l[:1] in "+-":
            m = _LINEA_FECHA.match(l[1:])
            if m:
                campos.add(m.group(1))
            else:
                (puestas if l[0] == "+" else quitadas).append(l[1:])
    if not campos:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---", nuevo, re.S)
    cuerpo = [x for x in (nuevo[m.end():] if m else nuevo).splitlines() if x.strip()]
    cambiadas = max(len([x for x in puestas if x.strip()]), len([x for x in quitadas if x.strip()]))
    return {"campo": sorted(campos)[0], "cambio": round(min(1.0, cambiadas / max(1, len(cuerpo))), 3)}


def _fechas(slug: str, eid: str, avisos: list) -> None:
    try:
        repo, wt = _cargar("hseo_publicacion")._worktree(slug, eid)
    except Exception:   # noqa: BLE001 — sin configuración de repo no hay nada que mirar
        return
    if not wt or not Path(wt).exists():
        return
    base = ((C.leer(slug).get("capacidades") or {}).get("publicacion") or {}).get("rama", "main")
    desde = (_git(Path(wt), "merge-base", "HEAD", f"origin/{base}") or _git(Path(wt), "merge-base", "HEAD", base)).strip()
    if not desde:
        return
    for f in _git(Path(wt), "diff", "--name-only", "--diff-filter=M", desde, "HEAD").split():
        if not f.endswith(EXT_CONTENIDO):
            continue
        r = cambio_fecha(_git(Path(wt), "diff", "-U0", desde, "HEAD", "--", f), _git(Path(wt), "show", f"HEAD:{f}"))
        if r and r["cambio"] < UMBRAL_SUSTANCIAL:
            que = "sin cambiar el texto" if r["cambio"] == 0 else f"con solo un {round(r['cambio'] * 100)} % del texto cambiado"
            _aviso(avisos, False, "fecha-sin-cambio",
                   f"{f}: cambia la fecha ({r['campo']}) {que}. Google pide no cambiar la fecha de una página si el "
                   "contenido no cambió de forma sustancial: quítalo salvo que el cambio lo merezca")


def _decision(slug: str, d: Path, enc: dict, avisos: list) -> None:
    """Puerta de decisión: si una etapa que revisa (la que tiene `si_cambios`) acabó pidiendo cambios y ya gastó su
    vuelta automática, lo que se enseña no está listo: no se aprueba; se piden cambios o se descarta."""
    try:
        etapas = _cargar("hseo_pipelines").cargar(enc.get("pipeline") or "", slug).get("etapas") or []
    except Exception:
        return
    for e in etapas:
        f = d / str(e.get("salida") or "")
        if e.get("si_cambios") and e.get("salida") and f.exists() and _veredicto(f) == "CAMBIOS":
            _aviso(avisos, True, f"{e.get('id')}-cambios",
                   f"La revisión ({e['salida']}) sigue pidiendo cambios obligatorios: pide cambios con ellos, no está para aprobar")


def revisar(slug: str, eid: str | None, tipo: str) -> dict:
    avisos: list = []
    if eid:
        d = E.carpeta(slug, eid)
        if tipo in ("publicar", "cambio-tecnico"):
            _publicar(slug, d, avisos)
            _fechas(slug, eid, avisos)
        enc = E.leer(slug, eid)
        if tipo == "decision":
            _decision(slug, d, enc, avisos)
        if enc.get("saltadas"):
            _aviso(avisos, False, "etapas-saltadas",
                   "Se saltaron etapas por falta de configuración: " + ", ".join(s["id"] for s in enc["saltadas"]))
    return {"avisos": avisos, "graves": sum(1 for a in avisos if a["grave"])}


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) != 4 or a[0] != "revisar":
        print("uso: hseo_revision.py revisar <web> <encargo> <tipo>", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(revisar(a[1], a[2], a[3]), ensure_ascii=False, indent=2))
