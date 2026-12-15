"""Ejecuta UNA etapa de un encargo (lo llama etapa.sh desde la tarjeta del kanban). Como etapa.sh de hermes-sdd:
elige ejecutor y modelo, monta el encargo para el agente, lo lanza, comprueba que dejó su salida, lo apunta y, si es la
última etapa, abre la puerta de la pipeline.

  hseo_etapa.py <slug> <encargo> <etapa>

Última línea de stdout: JSON {outcome: done|failed|scheduled|busy, reason, resumen, puerta, run, cost_usd, minutes}.
La estación solo traduce `outcome` a una acción del kanban.

Convergencia de una pieza (fin): la etapa que verifica el texto (la que tiene `si_cambios` hacia donde se escribe) es
el ÚNICO punto donde se decide si se reescribe. Mira a la vez su veredicto, lo obligatorio de la revisión de lectura
(que va antes), el tope de palabras de la ficha (contado por código) y lo que el redactor dejó pendiente. Si hay algo:
UNA reescritura con las rutas de los informes enteros; si ya se gastó (E.TOPE_REDACCIONES), no se abre una puerta de
publicar sin nada que publicar: se abre la puerta «no-converge» y decide una persona.

Lo que el motor lee de los informes (y nada más; no analiza sus tablas):
  primeras líneas de verificacion.md y lectura.md   «OBLIGATORIOS: N»
  última línea de ambos                              «VEREDICTO: APROBADO|CAMBIOS»
  primeras líneas de cambios-aplicados.md (redactor) «PENDIENTES: N»
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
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
PL = _cargar("hseo_pipelines")
E = _cargar("hseo_encargos")
M = _cargar("hseo_modelos")


def contexto(slug: str, etapa: str | None = None) -> str:
    """Lo que todo agente sabe del cliente (el plugin lo pone también en el prompt de los perfiles)."""
    cfg = C.leer(slug)
    neg = cfg.get("negocio") or {}
    pol = cfg.get("politicas") or {}
    wiki = C.carpeta(slug) / "wiki"
    l = [f"# Cliente: {cfg['nombre']} ({cfg['url']})", "",
         f"- Nombre corto (para las herramientas: --cliente): {slug}",
         f"- Herramientas de datos: {PL.raiz() / 'herramientas'} (cada una con --cliente {slug}; `--help` para el uso)",
         f"- Idioma: {cfg['idioma']} · mercados: {', '.join(m['pais'] for m in cfg['mercados'])} · zona: {cfg['zona_horaria']}",
         f"- Idioma de los informes (lo que lee la persona: informes, notas, propuestas): {cfg.get('idioma_informes') or 'es'}",
         f"- Estado de la web: {cfg['estado_web']} · publica con: {cfg['capacidades']['publicacion'].get('adaptador')}",
         f"- Capacidades: {', '.join(sorted(C.capacidades(cfg)))}"]
    if neg.get("publico"):
        l.append(f"- Público: {neg['publico']}")
    if neg.get("voz"):
        l.append(f"- Voz: {neg['voz']}")
    if neg.get("objetivo"):
        l.append(f"- Objetivo: {neg['objetivo']}")
    if neg.get("conversion"):
        l.append(f"- Qué cuenta como conversión: {neg['conversion']}")
    if neg.get("producto"):
        l.append(f"- Datos del producto confirmados por el dueño (mandan sobre lo que diga la web): {neg['producto']}")
    if len(cfg.get("idiomas") or []) > 1:
        l.append(f"- Idiomas de la web: {', '.join(cfg['idiomas'])} (cada pieza nueva, en todos: la principal en {cfg['idioma']})")
    reglas = (cfg["capacidades"].get("publicacion") or {}).get("reglas")
    if reglas:
        l.append(f"- Reglas de formato de la web (obligatorias): {reglas}")
    guias = (cfg["capacidades"].get("publicacion") or {}).get("guias")
    if guias:
        l.append(f"- Guías de la web (léelas antes de escribir o revisar; mandan sobre las reglas genéricas): {', '.join(guias)}")
    portada = (cfg["capacidades"].get("publicacion") or {}).get("portada")
    if isinstance(portada, dict):
        l.append("- Portada de cada pieza nueva (obligatoria; la imagen NO la haces tú, la pone una persona): al preparar "
                 f"la publicación deja `portada.md`. Estilo de la marca: {portada.get('estilo') or 'el de las portadas ya publicadas'}")
    video = cfg["capacidades"].get("video")
    if isinstance(video, dict):
        l.append(f"- Vídeo (para los guiones de vídeo; manda sobre las reglas genéricas): {video.get('estilo')}"
                 + "".join(f" · {n}: {video[k]}" for k, n in (("duracion", "duración"), ("pantalla", "qué se ve en pantalla"),
                                                              ("marca", "marca")) if video.get(k))
                 + (f" · guías: {', '.join(video['guias'])}" if video.get("guias") else ""))
    if cfg.get("competidores"):
        l.append(f"- Competidores: {', '.join(cfg['competidores'])}")
    motores = (cfg.get("ia") or {}).get("motores")
    if motores:
        l.append(f"- Motores para la visibilidad en IA: {', '.join(motores)} (solo estos)")
    modelos = (cfg.get("ia") or {}).get("modelos")
    if modelos:
        l.append("- Modelos para la visibilidad en IA (el primero, el principal; lanza cada motor con cada uno, --modelo): "
                 + "; ".join(f"{m}: {', '.join(v)}" for m, v in modelos.items()))
    if pol.get("congelado_hasta"):
        l.append(f"- Sin piezas nuevas hasta {pol['congelado_hasta']}")
    l += ["", f"Memoria del cliente (wiki): {wiki} (empieza por index.md; enlaza, no copies).",
          f"Datos: {C.carpeta(slug) / 'datos'}"]
    if etapa:
        try:
            mem = _cargar("hseo_wiki").para_etapa(slug, etapa, _lee(slug, etapa))
        except Exception:   # noqa: BLE001
            mem = ""
        if mem:
            l += ["", "## Memoria que te toca (de la wiki de la web; la escribe el sistema)", mem]
    lecciones = _lecciones(slug, etapa)
    if lecciones:
        l += ["", "## Lecciones de otros proyectos (confirmadas por una persona)", *[f"- {x}" for x in lecciones]]
    return "\n".join(l) + "\n"


def _lee(slug: str, etapa: str) -> list | None:
    """Páginas de memoria que declara la etapa («lee»), si las declara en alguna pipeline de la web."""
    try:
        for p in PL.listar(slug).values():
            for s in p.get("etapas") or []:
                if s.get("id") == etapa and s.get("lee"):
                    return s["lee"]
    except Exception:   # noqa: BLE001
        pass
    return None


def _lecciones(slug: str, etapa: str | None) -> list:
    """Lecciones confirmadas de otras webs: las de la etapa (y se anota el uso) o, sin etapa, todas sin anotar."""
    try:
        return _cargar("hseo_lecciones").para_cliente(slug, etapa, anotar=etapa is not None)
    except Exception:
        return []


PROMPT = """Harness mode (hermes-seo). You are doing ONE stage of a pipeline for a website client.
Stage: {etapa} — {titulo}
Skill to follow: {skill}{ruta_skill}
Working folder: {dir} (work only here; read brief.md and contexto-cliente.md first)
Earlier stages left: {previas}
Write your result to: {salida}
Write for people in the client's language ({idioma}).
Do NOT publish, deploy, send messages or change the client's configuration: publishing and other irreversible steps
are decided by a person at a gate after this pipeline. If something blocks you, write why in {salida} and stop.
End your reply with ONE short line summarising the result."""


def preparar(slug: str, d: Path, nombre: str) -> None:
    """Deja datos-<nombre>.json en el encargo: cifras calculadas por código para que la etapa no las invente."""
    if nombre == "resumen":
        datos = _cargar("hseo_datos").resumen(slug, 28)
    elif nombre == "citas":
        datos = _cargar("hseo_autoridad").citas(slug)
    elif nombre == "voz-textos":   # del guion aprobado: voz/toma-NN.txt y voz/indice.json (sin modelo)
        V = _cargar("hseo_video")
        V.textos(slug, d.name)
        if V.conf_voz(C.leer(slug)):   # con la voz conectada, los audios salen aquí; si no, los pone quien graba
            V.audios(slug, d.name)
        return
    elif nombre == "vigencia":   # escribe él mismo datos-vigencia.json (texto de hoy de la pieza y suministro)
        _cargar("hseo_vigencia").preparar(slug, d)
        return
    else:
        return
    (d / f"datos-{nombre}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1))

def ejecutar(slug: str, eid: str, etapa: str) -> dict:
    enc = E.leer(slug, eid)
    d = E.carpeta(slug, eid)
    cfg = C.leer(slug)
    if (cfg.get("politicas") or {}).get("pausado") or (B.home() / "pausa").exists():
        return {"outcome": "scheduled", "reason": "en pausa", "reset_at": int(time.time()) + 3600}
    cuota = B.leer(B.home() / "cuota.json", {}) or {}
    if float(cuota.get("reset_at") or 0) > time.time():
        return {"outcome": "scheduled", "reason": "cuota de Claude agotada", "reset_at": cuota["reset_at"]}
    p = PL.cargar(enc["pipeline"], slug)
    s = next((x for x in p["etapas"] if x["id"] == etapa), None)
    if not s or etapa not in [x["id"] for x in enc["etapas"]]:
        return {"outcome": "failed", "reason": f"la etapa {etapa} no es de este encargo"}
    orden = [x["id"] for x in enc["etapas"]]
    salidas = {x["id"]: x.get("salida") for x in p["etapas"]}
    previas = [f"{salidas[i]} ({i})" for i in orden[:orden.index(etapa)] if salidas.get(i) and (d / salidas[i]).exists()]
    previas += [f"{h} (from {enc['origen']})" for h in enc.get("heredados") or [] if (d / h).exists()]
    salida = s.get("salida") or f"{etapa}.md"
    (d / "contexto-cliente.md").write_text(contexto(slug, etapa))
    for nombre in s.get("prepara") or []:
        preparar(slug, d, nombre)
    ejecutor = (cfg.get("ejecutores") or {}).get(etapa) or s.get("ejecutor", "hermes")
    arnes = PL.raiz()
    propia = C.carpeta(slug) / "extensiones" / "skills" / s["skill"] / "SKILL.md"   # las de la web mandan
    skill_md = propia if propia.exists() else arnes / "skills" / s["skill"] / "SKILL.md"
    if ejecutor == "claude" and not skill_md.exists():
        return {"outcome": "failed", "reason": f"no encuentro la skill {s['skill']} (ni en la web ni en el plugin)"}
    titulo = next(x["titulo"] for x in enc["etapas"] if x["id"] == etapa)
    prompt = PROMPT.format(etapa=etapa, titulo=titulo, skill=s["skill"], dir=d, salida=salida, idioma=cfg["idioma"],
                           previas=", ".join(previas) or "nothing (first stage)",
                           ruta_skill=f" (read {skill_md})" if ejecutor == "claude" else "")
    prompt += _ficha_en_prompt(slug, eid, d, p, s, cfg)
    feedback = d / ".estado" / f"feedback-{etapa}.txt"
    if feedback.exists():
        prompt += "\n\nWhat the person asked to change last time (apply it):\n" + feedback.read_text()[:4000]
    fb_verif = d / ".estado" / f"feedback-verificacion-{etapa}.txt"
    if fb_verif.exists():   # entero: trae las rutas de los informes, no un recorte de su texto
        prompt += ("\n\nThe reviews (fact-check and reading review) of your previous version asked for changes. This is "
                   "the single rewrite: read IN FULL the reports listed below and apply EVERY mandatory change "
                   "(and keep what was right):\n" + fb_verif.read_text())
    nota = d / ".estado" / f"nota-{etapa}.txt"
    if nota.exists():   # p. ej. a la segunda verificación: dónde está su informe anterior y qué cambió
        prompt += "\n\nNote for this round (read it first):\n" + nota.read_text()
    modelo = M.para(etapa, ejecutor, slug, s["perfil"])
    antes = (d / salida).stat().st_mtime if (d / salida).exists() else 0
    env = {**os.environ, "HERMES_SEO_HOME": str(B.home())}
    if ejecutor == "claude":   # Claude Code con la sesión de la cuenta (si el sistema la guarda en los secretos)
        sec = C.secretos(slug)
        if sec.get("CLAUDE_CODE_OAUTH_TOKEN"):
            env["CLAUDE_CODE_OAUTH_TOKEN"] = sec["CLAUDE_CODE_OAUTH_TOKEN"]
        extra = (cfg.get("ejecutor_claude") or {})
        if extra.get("herramientas_extra"):   # p. ej. git, gh o el build de la web, si una etapa propia los necesita
            env["HSEO_CLAUDE_TOOLS_EXTRA"] = str(extra["herramientas_extra"])
        if extra.get("directorios"):   # carpetas fuera del encargo en las que puede trabajar (el repo, sus worktrees)
            env["HSEO_CLAUDE_DIRS"] = ":".join(os.path.expanduser(str(x)) for x in extra["directorios"])
        for k in extra.get("secretos", []):   # claves del cliente que esa etapa necesita (p. ej. GH_TOKEN)
            if sec.get(k):
                env["HSEO_PASAR_" + k] = sec[k]
    ejecutores = Path(os.environ.get("HSEO_EJECUTORES") or arnes / "executors")   # las pruebas ponen los suyos
    if not (ejecutores / f"{ejecutor}.sh").exists():
        return {"outcome": "failed", "reason": f"no existe el ejecutor «{ejecutor}»"}
    cmd = ["bash", str(ejecutores / f"{ejecutor}.sh"), str(d), f"{etapa}", prompt, modelo, s["perfil"], s["skill"]]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    try:
        res = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    except ValueError:
        res = {"outcome": "failed", "reason": f"el ejecutor no devolvió JSON: {r.stdout[-200:]} {r.stderr[-200:]}"}
    if not isinstance(res, dict) or res.get("outcome") not in ("done", "failed", "scheduled", "busy"):
        # el ejecutor murió sin decir nada (lo mataron, se cortó): sin esto la tarjeta se bloqueaba y nadie reintentaba
        res = {"outcome": "failed", "reason": f"el ejecutor acabó sin resultado (código {r.returncode}): "
                                              f"{(r.stdout[-150:] + ' ' + r.stderr[-150:]).strip() or 'sin salida'}"}
    if res.get("outcome") == "done":
        rehecha = any((d / ".estado" / n).exists() for n in (f"feedback-{etapa}.txt", f"feedback-verificacion-{etapa}.txt",
                                                             f"nota-{etapa}.txt"))
        if not (d / salida).exists() or (d / salida).stat().st_size == 0:
            res = {**res, "outcome": "failed", "reason": f"la etapa terminó sin dejar {salida}"}
        elif (d / salida).stat().st_mtime <= antes and not rehecha:
            res = {**res, "outcome": "failed", "reason": f"la etapa terminó sin dejar {salida}"}
        elif (d / salida).stat().st_mtime <= antes:   # al rehacer, puede que lo pedido ya estuviera: lo confirman las siguientes
            res = {**res, "resumen": (res.get("resumen") or "") + f" (sin cambios en {salida}: lo pedido ya estaba)"}
    return {**res, "salida": salida, "ejecutor": ejecutor, "modelo": modelo}


# ── la ficha de la pieza y el tope de palabras ──────────────────────────────────────────────────────────────────────
def _limites_web(cfg: dict) -> dict | None:
    """capacidades.publicacion.limites de la web: {palabras, margen}. Sin la clave, None (no hay tope)."""
    lim = ((cfg.get("capacidades") or {}).get("publicacion") or {}).get("limites")
    return E.tope_y_maximo(lim.get("palabras"), lim.get("margen")) if isinstance(lim, dict) else None


def _salida_de(p: dict, etapa: str) -> str:
    s = next((x for x in p.get("etapas", []) if x.get("id") == etapa), {})
    return s.get("salida") or f"{etapa}.md"


def _cuenta(slug: str, eid: str, d: Path, p: dict) -> tuple:
    """(tope de la pieza o None, palabras del borrador o None), contadas por código."""
    lim = E.limites(slug, eid)
    borr = d / _salida_de(p, PL.escritura(p)) if PL.escritura(p) else None
    if not lim or not borr or borr.suffix != ".md" or not borr.exists():
        return lim, None
    return lim, E.palabras(borr.read_text(errors="replace"))


def _ficha_en_prompt(slug: str, eid: str, d: Path, p: dict, s: dict, cfg: dict) -> str:
    """Lo que la etapa tiene que saber de la ficha. Sin ficha (encargos anteriores) no se añade nada."""
    if s.get("ficha"):
        lim = _limites_web(cfg)
        return (f"\nAlso leave the piece card: {d / E.FICHA} (see the skill: reader, what is explained, what is only "
                "linked, format). " + (f"Word limit of this website: {lim['palabras']} (hard limit {lim['margen']}); "
                                       "the system writes it into the card, do not choose it."
                                       if lim else "This website has no word limit: do not invent one."))
    if not (d / E.FICHA).exists():
        return ""
    t = (f"\nPiece card: {d / E.FICHA} — read it first; it binds every stage (reader, what the piece explains, what it "
         "only links to, format, word limit and what a person has decided).")
    lim, n = _cuenta(slug, eid, d, p)
    if lim:
        t += f" Word limit: {lim['palabras']} (hard limit {lim['margen']}; exceeding it is a mandatory change)."
        if n is not None:
            t += (f" The draft has {n} words now, counted by code (no front matter, no code blocks): "
                  f"{max(lim['margen'] - n, 0)} left.")
    return t


def _cerrar_ficha(slug: str, d: Path) -> None:
    """Tras la etapa que deja la ficha: el tope lo pone el CÓDIGO desde la configuración de la web (no el modelo). Si
    la etapa no dejó ficha y la web tiene tope, se crea la mínima; sin tope y sin ficha, no se crea nada."""
    lim = _limites_web(C.leer(slug))
    fi = B.leer(d / E.FICHA)
    if not isinstance(fi, dict):
        if not lim:
            return
        fi = {"origen": "la puso el sistema: la investigación no dejó una ficha válida"}
    for k in ("palabras_max", "margen"):
        fi.pop(k, None)
    if lim:
        fi.update(palabras_max=lim["palabras"], margen=lim["margen"])
    B.escribir(d / E.FICHA, fi)


# ── lo que el motor lee de los informes (la primera línea de resultado) ──────────────────────────────────────────────
def _cifra(f: Path, clave: str) -> int | None:
    """«CLAVE: N» en las primeras líneas con texto de un informe (None si no lo dice o no existe)."""
    try:
        cabeza = [l for l in f.read_text(errors="replace").splitlines() if l.strip()][:6]
    except OSError:
        return None
    m = re.search(rf"\b{clave}\s*:\s*\**\s*(\d+)", "\n".join(cabeza), re.I)
    return int(m.group(1)) if m else None


def _obligatorios(f: Path) -> tuple:
    """(cuántos cambios obligatorios pide el informe, si lo dice él). Sin la línea «OBLIGATORIOS: N», manda el
    veredicto: CAMBIOS cuenta como que los hay (no se sabe cuántos)."""
    n = _cifra(f, "OBLIGATORIOS")
    if n is not None:
        return n, True
    return (1 if _cargar("hseo_revision")._veredicto(f) == "CAMBIOS" else 0), False


def _lectura_previa(p: dict, enc: dict, etapa: str) -> dict | None:
    """La etapa de revisión de lectura (salida lectura.md) si en ESTE encargo corre antes de `etapa`. Manda el orden
    con el que se lanzó el encargo, no el de la pipeline de hoy: en uno anterior al cambio de orden la lectura va
    después de verificar, y su informe de una ronda pasada no debe contar en la verificación de la siguiente."""
    orden = [x["id"] for x in enc["etapas"]]
    lec = next((x for x in p["etapas"] if x.get("salida") == PL.LECTURA and x["id"] in orden), None)
    return lec if lec and etapa in orden and orden.index(lec["id"]) < orden.index(etapa) else None


CHEQUEO_OBLIGA = ("hecho-viejo", "demo-falta", "demo-forma")   # lo demás del chequeo sin modelo solo informa


def _chequeo(slug: str, eid: str, d: Path, p: dict) -> list:
    """Chequeo del borrador sin modelo (hseo_texto): deja chequeo.json entero para quien revise y devuelve como
    motivo de reescritura solo lo que no admite opinión: una cifra de la web ya retirada (hechos.json) o la
    demostración que la web exige y falta. Si algo falla aquí, no frena la pieza."""
    try:
        borr = d / _salida_de(p, PL.escritura(p)) if PL.escritura(p) else None
        if not borr or borr.suffix != ".md" or not borr.exists():
            return []
        r = _cargar("hseo_texto").revisar(borr, C.leer(slug), _cargar("hseo_hechos").leer(slug), E.ficha(slug, eid) or None)
        B.escribir(d / "chequeo.json", r)
        graves = [h for h in r.get("hallazgos", []) if h.get("gravedad") == "grave" and h.get("codigo") in CHEQUEO_OBLIGA]
        if not graves:
            return []
        return [{"codigo": "chequeo", "informe": "chequeo.json", "obligatorios": len(graves),
                 "texto": "El chequeo sin modelo (chequeo.json) encuentra: "
                          + "; ".join(f"línea {h.get('linea')}: {h.get('detalle')}" for h in graves[:5])}]
    except Exception:   # noqa: BLE001
        return []


def _motivos(slug: str, enc: dict, p: dict, s: dict, d: Path, etapa: str) -> list:
    """Cambios obligatorios que siguen abiertos al acabar la etapa que verifica el texto. Cada uno: {codigo, texto}."""
    f = d / (s.get("salida") or f"{etapa}.md")
    out = []
    if _cargar("hseo_revision")._veredicto(f) == "CAMBIOS":
        n, dicho = _obligatorios(f)
        out.append({"codigo": "verificacion", "informe": f.name, "obligatorios": n if dicho else None,
                    "texto": f"La verificación de datos ({f.name}) pide cambios"
                             + (f": {n} obligatorio{'s' if n != 1 else ''}" if dicho else "")})
    lec = _lectura_previa(p, enc, etapa)
    fl = d / PL.LECTURA
    if lec and fl.exists() and not enc.get("lectura_entregada") and E.ficha(slug, enc["id"]).get("lectura") != "sugerencias":
        n, dicho = _obligatorios(fl)
        if n:
            out.append({"codigo": "lectura", "informe": fl.name, "obligatorios": n if dicho else None,
                        "texto": f"La revisión de lectura ({fl.name}) pide " + (f"{n} cambio{'s' if n != 1 else ''} obligatorio{'s' if n != 1 else ''}" if dicho
                                                                                else "cambios (no dice cuántos son obligatorios)")})
    lim, n = _cuenta(slug, enc["id"], d, p)
    if lim and n is not None and n > lim["margen"]:
        out.append({"codigo": "palabras", "palabras": n, "tope": lim["palabras"], "margen": lim["margen"],
                    "texto": f"El borrador tiene {n} palabras y el tope es {lim['palabras']} (no se puede pasar de "
                             f"{lim['margen']}): contado por código, sobran {n - lim['margen']}"})
    out += _chequeo(slug, enc["id"], d, p)
    pend = _cifra(d / "cambios-aplicados.md", "PENDIENTES") or 0
    if pend:
        out.append({"codigo": "redactor", "pendientes": pend, "informe": "cambios-aplicados.md",
                    "texto": f"El redactor dejó {pend} cambio{'s' if pend != 1 else ''} obligatorio{'s' if pend != 1 else ''} "
                             "sin aplicar (cambios-aplicados.md dice por qué)"})
    return out


def _material(slug: str, enc: dict, p: dict, s: dict, d: Path, etapa: str) -> dict:
    """Guarda numerados el informe de esta etapa, el de la verificación y el borrador de esta ronda, y devuelve lo que
    una reescritura necesita: las RUTAS de los informes enteros (nunca su texto recortado), la nota para la segunda
    verificación y las etapas que no se repiten."""
    esc = PL.escritura(p)
    f = d / (s.get("salida") or f"{etapa}.md")
    copia = E.copia_numerada(f)
    ver = next((x for x in p["etapas"] if x.get("si_cambios") == esc), None)
    copia_v = copia if ver is None or ver["id"] == etapa else E.copia_numerada(d / _salida_de(p, ver["id"]))
    borr = d / _salida_de(p, esc)
    copia_b = E.copia_numerada(borr) if borr.suffix == ".md" else None
    E.copia_numerada(d / "cambios-aplicados.md", mover=True)   # el de la ronda anterior no vale para la siguiente
    lec = _lectura_previa(p, enc, etapa)
    hay_lectura = bool(lec) and (d / PL.LECTURA).exists()
    informes = []
    if copia_v:
        informes.append(f"- Verificación de datos: {copia_v}")
    if hay_lectura:
        informes.append(f"- Revisión de lectura: {d / PL.LECTURA} (lo obligatorio, siempre; sus sugerencias, solo si caben)")
    if (d / E.FICHA).exists():
        informes.append(f"- Ficha de la pieza: {d / E.FICHA} (lector, qué se explica, qué solo se enlaza, decisiones)")
    notas = {}
    if ver and copia_v:
        notas[ver["id"]] = (
            f"Segunda pasada sobre un texto que ya revisaste. Tu informe anterior: {copia_v}."
            + (f" El borrador de entonces: {copia_b}." if copia_b else "")
            + f" Lo que el redactor dice que cambió: {d / 'cambios-aplicados.md'} (si existe).\n"
            "Comprueba solo dos cosas: que cada cambio obligatorio de tu informe anterior está aplicado, y las frases "
            "nuevas o cambiadas (compáralas con el borrador anterior). Lo que ya diste por bueno y no ha cambiado no se "
            "reabre, salvo un error de hecho grave: márcalo como NUEVO-GRAVE.")
    lim, n = _cuenta(slug, enc["id"], d, p)
    nl = _obligatorios(d / PL.LECTURA) if hay_lectura else (0, False)
    return {"copia": str(copia or ""), "informes": informes, "notas": notas, "saltar": [lec["id"]] if hay_lectura else [],
            "lectura": hay_lectura, "lectura_pide": {"obligatorios": nl[0], "dicho": nl[1]}, "limites": lim, "palabras": n}


def _aviso_reescritura(d: Path, mat: dict, motivos: list, bloqueo: str = "") -> str:
    """Lo que recibe quien reescribe: qué leer (rutas), el tope y cómo decir lo que no pudo aplicar."""
    l = []
    if bloqueo:
        l += ["La preparación no pudo llevar el texto a la web y pide rehacerlo. Lo que dejó dicho: " + bloqueo, ""]
    l += ["Reescritura única. Lee ENTEROS estos informes (aquí no va ningún resumen de ellos) y aplica en una sola "
          "pasada todos sus cambios obligatorios, conservando lo que estaba bien:", *mat["informes"], "",
          "Por qué se reescribe:", *[f"- {m['texto']}" for m in motivos]]
    lim, n = mat["limites"], mat["palabras"]
    if lim:
        l += ["", f"Tope de palabras: {lim['palabras']} (no se puede pasar de {lim['margen']})."
              + (f" El borrador tiene ahora {n}, contadas por código (sin el bloque inicial ni los bloques de código)." if n is not None else "")
              + " Pasar del tope es un cambio obligatorio: si algo no cabe, recorta otra cosa o déjalo pendiente y dilo."]
    l += ["", "Si los dos informes chocan, manda la verificación. Lo nuevo que escribas volverá a verificarse.",
          f"Al terminar deja {d / 'cambios-aplicados.md'}: primera línea «PENDIENTES: N» (cambios obligatorios que NO "
          "has podido aplicar; 0 si están todos) y debajo una línea por cada cambio pedido: aplicado o no, dónde y, si "
          "no, por qué."]
    return "\n".join(l)


def _apunta(slug: str, enc: dict, etapa: str, res: dict, t0: float, resultado: str) -> None:
    B.anotar(C.carpeta(slug) / "etapas.jsonl", {
        "ts": B.ahora(), "encargo": enc["id"], "pipeline": enc["pipeline"], "etapa": etapa,
        "tarjeta": (enc.get("tarjetas") or {}).get(etapa, ""), "resultado": resultado, "motivo": res.get("reason", ""),
        "ejecutor": res.get("ejecutor", ""), "modelo": res.get("modelo", ""),
        "minutos": round((time.time() - t0) / 60, 1), "coste_usd": res.get("cost_usd", 0), "puerta": res.get("puerta", "")})


def _bloqueo(d: Path) -> str:
    """Lo que dejó dicho la preparación si no pudo llevar el texto a la web («error»: «BLOQUEADO…» en publicacion.json)."""
    e = str((B.leer(d / "publicacion.json") or {}).get("error") or "").strip()
    return e if e.upper().startswith("BLOQUEADO") else ""


def fin(slug: str, eid: str, etapa: str, res: dict, t0: float) -> dict:
    enc = E.leer(slug, eid)
    ultima = enc["etapas"][-1]["id"] == etapa
    res.setdefault("resumen", "")
    pipeline = PL.cargar(enc["pipeline"], slug)
    s = next((x for x in pipeline["etapas"] if x["id"] == etapa), {})
    d = E.carpeta(slug, eid)
    if res.get("outcome") == "done" and s.get("ficha"):
        _cerrar_ficha(slug, d)
    if res.get("outcome") == "done" and s.get("salida") == PL.LECTURA and enc.get("lectura_entregada"):
        enc.pop("lectura_entregada", None)   # hay un informe de lectura nuevo: aún no lo ha recibido nadie
        E.guardar(slug, enc)
    if res.get("outcome") == "done" and s.get("si_cambios"):
        f = d / (s.get("salida") or f"{etapa}.md")
        esc = PL.escritura(pipeline)
        en_encargo = [x["id"] for x in enc["etapas"]]
        motivos, bloqueo = [], ""
        if s["si_cambios"] == esc:
            # la etapa que verifica el TEXTO: el único punto donde se decide reescribir, con todo a la vez
            motivos = _motivos(slug, enc, pipeline, s, d, etapa)
        else:
            # la comprobación de lo preparado. Si la preparación se declaró bloqueada (lo pendiente pide volver a
            # escribir: no puede añadir afirmaciones que nadie ha verificado), repetir «preparar» no arregla nada:
            # vuelve a donde se escribe, aunque la comprobación apruebe (solo mira los cambios de la verificación)
            bloqueo = _bloqueo(d)
            if bloqueo and esc in en_encargo:
                motivos = [{"codigo": "bloqueo", "texto": "La preparación no pudo llevar el texto a la web: " + bloqueo[:400]}]
        if motivos and E.puede_reescribir(enc):
            # UNA reescritura automática: el texto vuelve a donde se escribe con las rutas de los informes enteros, sin
            # pasar por la persona; las tarjetas siguientes no deben arrancar (la tarjeta se da por fallida y la rehace
            # el bucle). La revisión de lectura no se repite.
            mat = _material(slug, enc, pipeline, s, d, etapa)
            gastadas = E.reescrituras(enc)
            for k in ("vueltas_verificacion", "vueltas_bloqueo"):   # los dos contadores de antes ya van sumados
                enc.pop(k, None)
            enc.update(estado="en-vuelta", reescrituras=gastadas + 1,
                       vuelta_pendiente={"desde": esc, "texto": _aviso_reescritura(d, mat, motivos, bloqueo),
                                         "notas": mat["notas"], "saltar": mat["saltar"]})
            if mat["lectura"]:
                enc["lectura_entregada"] = True
            E.guardar(slug, enc)
            quien = "la preparación se declaró bloqueada" if bloqueo else "la verificación pidió cambios"
            if not bloqueo and not any(m["codigo"] == "verificacion" for m in motivos):
                quien = "quedan cambios obligatorios (" + ", ".join(m["codigo"] for m in motivos) + ")"
            res = {**res, "outcome": "failed", "reason": f"{quien}: vuelve a {esc} (una vez)", "vuelta": esc,
                   "motivos": [m["codigo"] for m in motivos]}
            _apunta(slug, enc, etapa, res, t0, "cambios")
            return res
        if motivos and (pipeline.get("puerta") or {}).get("tipo") == "publicar":
            # ya se reescribió y sigue sin cerrar: no se prepara ni se abre una puerta de publicar sin nada que
            # publicar. Decide una persona en la puerta «no-converge» (su decisión da una vuelta nueva)
            mat = _material(slug, enc, pipeline, s, d, etapa)
            enc.update(estado="en-puerta",
                       no_converge={"ts": B.ahora(), "etapa": etapa, "redacciones": 1 + E.reescrituras(enc),
                                    "motivos": motivos, "informes": mat["informes"], "notas": mat["notas"],
                                    "saltar": mat["saltar"], "limites": mat["limites"], "palabras": mat["palabras"],
                                    "lectura": mat["lectura_pide"]})
            if mat["lectura"]:   # la salida que elija la persona lleva el informe de lectura: no vuelve a contar
                enc["lectura_entregada"] = True
            E.guardar(slug, enc)
            res = {**res, "outcome": "failed", "no_converge": True, "motivos": [m["codigo"] for m in motivos],
                   "reason": f"no converge tras {1 + E.reescrituras(enc)} redacciones: lo decide una persona"}
            try:
                res["puerta"] = _cargar("hseo_puertas").abrir_no_converge(slug, eid)["id"]
                res["reason"] += f" (puerta {res['puerta']})"
            except Exception as x:   # sin puerta nadie se enteraría: queda parado y lo ve la vigilancia
                enc = E.leer(slug, eid)
                enc["estado"] = "parado"
                E.guardar(slug, enc)
                res["puerta_error"] = str(x)[:300]
            _apunta(slug, enc, etapa, res, t0, "no-converge")
            return res
        clave_vueltas = f"vueltas_{etapa}"   # la vuelta a «preparar» no es una reescritura: su propio contador, una vez
        if (not motivos and s["si_cambios"] != esc and _cargar("hseo_revision")._veredicto(f) == "CAMBIOS"
                and not int(enc.get(clave_vueltas) or 0)):
            copia = E.copia_numerada(f)
            destino = s["si_cambios"]
            enc.update(estado="en-vuelta", **{clave_vueltas: 1},
                       vuelta_pendiente={"desde": destino, "texto": "La comprobación final dice que faltan cambios por "
                                         f"aplicar. Léela ENTERA y aplica lo que falta, en todas las versiones: {copia}"})
            E.guardar(slug, enc)
            res = {**res, "outcome": "failed", "reason": f"la comprobación pidió cambios: vuelve a {destino} (una vez)",
                   "vuelta": destino}
            _apunta(slug, enc, etapa, res, t0, "cambios")
            return res
    if res.get("outcome") == "done" and ultima and isinstance(PL.cargar(enc["pipeline"], slug).get("memoria"), dict):
        _cargar("hseo_wiki").de_salida(slug, eid, PL.cargar(enc["pipeline"], slug)["memoria"])
    if res.get("outcome") == "done" and ultima and PL.cargar(enc["pipeline"], slug).get("al_terminar") == "vigencia":
        try:   # anota la revisión y, si hay recomendaciones, manda el correo (sin puerta: decide la autora)
            res["vigencia"] = _cargar("hseo_vigencia").al_terminar(slug, eid)
        except Exception as x:   # noqa: BLE001
            res["vigencia_error"] = str(x)[:300]
    if res.get("outcome") == "done" and ultima:
        # una puerta solo existe si aprobarla ejecuta algo; si no, es un informe: se guarda y sale en el parte
        decide = bool(enc.get("puerta")) and str((enc.get("puerta") or {}).get("al_aprobar", "nada")) != "nada"
        enc["estado"] = "en-puerta" if decide else "hecho"
        if enc.get("puerta") and not decide:
            enc["informe"] = True
        E.guardar(slug, enc)
        if decide:
            try:
                g = _cargar("hseo_puertas").abrir(slug, eid)
                res["puerta"] = g["id"]
            except Exception as x:   # la etapa hizo su trabajo: el fallo al abrir la puerta lo ve el vigía
                res["puerta_error"] = str(x)[:300]
    elif res.get("outcome") == "failed":
        enc["estado"] = "parado"
        E.guardar(slug, enc)
    B.anotar(C.carpeta(slug) / "etapas.jsonl", {
        "ts": B.ahora(), "encargo": eid, "pipeline": enc["pipeline"], "etapa": etapa,
        "tarjeta": (enc.get("tarjetas") or {}).get(etapa, ""), "resultado": res.get("outcome"),
        "motivo": res.get("reason", ""), "ejecutor": res.get("ejecutor", ""), "modelo": res.get("modelo", ""),
        "minutos": round((time.time() - t0) / 60, 1), "coste_usd": res.get("cost_usd", 0),
        "puerta": res.get("puerta", "")})
    return res


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 3:
        print(json.dumps({"outcome": "failed", "reason": "uso: hseo_etapa.py <slug> <encargo> <etapa>"}))
        return 0
    t0 = time.time()
    try:
        res = ejecutar(*argv)
    except B.Rechazo as e:
        res = {"outcome": "failed", "reason": str(e)}
    try:
        res = fin(*argv, res, t0)
    except B.Rechazo as e:
        res = {**res, "outcome": "failed", "reason": str(e)}
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
