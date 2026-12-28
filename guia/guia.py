"""Vendedor de la guía - 1 reel vertical al día para promocionar la guía "cómo creé mis bots con IA sin saber programar".

Cada día:
  1. Elige un tema (historias reales de los bots de Jeff: Cazaclips, el General, Trading Master, la Torre...) que no se haya usado.
  2. Gemini (gratis) escribe el guion: frase gancho + 3 a 5 frases cortas + cierre "comenta BOT".
  3. Dibuja el video: texto grande sobre fondo oscuro, frase por frase, con música suave hecha con código (sin voz).
  4. Según PUBLICAR: "no" = solo deja el video de prueba (no publica); "borrador" = borrador en Buffer; "si" = lo programa
     en el TikTok @themarketrecap0 en un horario que no choca con los videos de trading.
  5. Aprende: mide las vistas de sus videos en Buffer y prefiere los temas, ganchos y horas que mejor rinden.
Reglas: no inventa ganancias ni promesas de dinero, sin precios (la reserva es gratis), no muestra código, no escribe a nadie.
No usa Claude.

Variables: GEMINI_API_KEY, BUFFER_API_KEY (el del TikTok de trading), NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY,
PUBLICAR (no/borrador/si; por defecto no), HORA (opcional, ej. 16:37), TEMA (opcional, fuerza un tema).
"""
import datetime as dt
import json
import os
import random
import re
import statistics
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "promotor"))
sys.path.insert(0, str(RAIZ))
import diario as P  # noqa: E402  (Gemini y avisos del Promotor)
import video as V  # noqa: E402  (dibujo con cairo y música)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

ESTADO = RAIZ / "estado" / "guia.json"
SALIDA = RAIZ / "salida_guia"
NY = P.NY
MODO = os.environ.get("PUBLICAR", "no").strip().lower()
W, H, FPS = V.W, V.H, V.FPS
GUION_FIJO = "comenta BOT"

# Historias reales (sin código ni cifras inventadas) que se pueden contar
TEMAS = {
    "cazaclips": "Cazaclips: un bot que busca los mejores momentos de streamers de GTA 6, los corta y los publica solo todos los días",
    "general": "El General: un bot jefe que revisa a todos los demás bots, avisa al teléfono cuando algo falla y propone mejoras",
    "trading": "Trading Master: un robot de trading que opera en el computador de Jeff y cuyo resultado se muestra con transparencia, sin promesas",
    "torre": "La Torre: un panel de control hecho con IA donde Jeff ve todos sus bots y puede apagarlos con un botón de pánico",
    "frutinovela": "Frutinovela: una novela de frutas con personajes y capítulos que se crea sola con IA cada día",
    "vigilante": "El Vigilante: un bot que repara a otros bots cuando se caen, sin que Jeff tenga que tocar nada",
    "sin_codigo": "Cómo Jeff, sin saber programar, le pide las cosas a la IA en palabras normales y los bots aparecen",
    "gratis": "Cómo todos estos bots corren gratis en GitHub y con IAs gratuitas, sin pagar servidores",
    "frenos": "Las reglas de seguridad de los bots: nunca gastan dinero, nunca borran cuentas ni escriben a desconocidos sin permiso",
    "director": "El Director: un bot que hace solo videos de trading con 3D y los programa en TikTok cada día",
    "errores": "Lo que salió mal al principio (bots que se caían, videos feos) y cómo la IA ayudó a arreglarlo",
    "tiempo": "Cuánto tiempo al día le toma a Jeff manejar todos sus bots: casi nada, porque los bots trabajan solos",
    "delegar": "Dejar que la IA haga las tareas repetitivas del día a día mientras tú te enfocas en lo importante",
    "ideas": "Cómo pasar de una simple idea suelta en la cabeza a tener un bot funcionando en pocas horas hablando con la IA",
    "miedo": "Perderle el miedo a la tecnología: no necesitas estudiar años de programación para crear tus propias herramientas",
    "libertad": "Recuperar tu tiempo libre diseñando pequeños ayudantes digitales que trabajan por ti en piloto automático",
    "paso_a_paso": "El método exacto sin rodeos para construir tu primer bot conversando con la IA como si fuera un asistente",
    "ahorro_tiempo": "Cómo automatizar tareas aburridas de tu día a día usando asistentes de IA sin escribir una sola línea de código",
    "mentalidad_ia": "Dejar de ver la IA como un juguete y empezar a usarla como tu empleado virtual 24/7 que nunca duerme",
    "empleado_virtual": "Tener un asistente digital trabajando para ti las 24 horas del día sin quejas ni sueldos mensuales",
    "sin_experiencia": "Crear tu primer bot sencillo aunque nunca hayas visto una línea de código",
    "autonomia": "Cómo lograr que tus proyectos digitales avancen solos mientras tú duermes o viajas",
    "curiosidad_ia": "Lo que pasa cuando tratas a la IA como a un compañero de equipo en lugar de un simple buscador",
}
# Variante A/B para probar diferentes títulos y CTAs orientados a emprendedores
VARIANTE_COPY = {
    "A": {"titulo": "Cómo creé mis bots con IA sin saber programar", "cta": "Comenta *BOT* y recibe la guía para ahorrar tiempo con IA"},
    "B": {"titulo": "Casos reales de automatización con IA sin código", "cta": "Comenta *BOT* para ver cómo lo hice"},
    "C": {"titulo": "Automatiza tu negocio con IA sin escribir código", "cta": "Comenta *BOT* para la guía completa"},
}
GANCHOS = {
    "pregunta": "una pregunta directa orientada a automatización práctica (ej. '¿Y si un bot atendiera tareas de tu negocio mientras duermes?')",
    "afirmacion": "una afirmación contundente (ej. 'Creé 10 bots de automatización para mi negocio sin saber escribir código')",
    "historia": "el inicio de una mini historia real de automatización (ej. 'Un bot automatizado revisa mis proyectos cada 6 horas')",
    "secreto": "un secreto práctico sobre automatización no-code (ej. 'El método exacto para poner a la IA a trabajar en tu negocio')",
    "reto": "un reto directo al emprendedor (ej. 'Deja de hacer tareas manuales repetitivas y automatízalas conversando con IA')",
    "curiosidad": "un dato curioso de caso real (ej. 'Este bot publica clips y contenido todos los días de forma 100% automática')",
    "urgencia": "un llamado de oportunidad sobre automatización (ej. 'Cualquier emprendedor hoy puede construir sus propias herramientas con IA')",
    "dolor": "un dolor cotidiano de tiempo perdido (ej. '¿Pasas horas en tareas repetitivas que un bot de IA resolvería en segundos?')",
    "revelacion": "demostrar la simplicidad sin programar (ej. 'No necesitas contratar desarrolladores ni saber programar para automatizar')",
    "prueba": "mostrar un caso práctico de bot autónomo (ej. 'Tengo un bot que repara a otros bots si fallan, sin tocar nada')",
    "incredulidad": "romper el mito del desarrollo tradicional (ej. 'El gran mito de que requieres años de ingeniería para crear bots autónomos')",
}
HORAS_PRUEBA = [11, 14, 16, 19, 20, 22]  # horas (New York) que prueba el horario inteligente; los minutos son :37
HORA_BASE = 16
MIN_MEDIDOS = 3
PROHIBIDO = re.compile(r"(\$\s?\d|\d\s?(usd|dólares|dolares|euros|€)|ganar[ée]?s?\s+(dinero|miles)|hazte rico|"
                       r"millonario|ingresos pasivos|garantizad|sin riesgo|\d+\s?%\s?(de )?(ganancia|retorno))", re.I)


def log(*a):
    print(*a, flush=True)


def leer(p, vacio):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa
        return vacio


# ---------------------------------------------------------------- aprender
def elegir_tema(est):
    forzado = os.environ.get("TEMA", "").strip().lower()
    if forzado in TEMAS:
        return forzado
    hechos = est["hechos"]
    recientes = [h["tema"] for h in hechos[-6:]]
    libres = [t for t in TEMAS if t not in recientes] or list(TEMAS)
    nuevos = [t for t in libres if not any(h["tema"] == t for h in hechos)]
    if nuevos:
        return random.choice(nuevos)
    vistas = {}
    for h in hechos:
        if isinstance(h.get("vistas"), (int, float)):
            vistas.setdefault(h["tema"], []).append(h["vistas"])
    med = {t: statistics.median(v) for t, v in vistas.items() if t in libres}
    if len(med) >= 3 and random.random() < 0.7:
        return max(med, key=med.get)
    return random.choice(libres)


def elegir_gancho(est):
    hechos = est["hechos"]
    usados = {g: sum(1 for h in hechos if h.get("gancho") == g) for g in GANCHOS}
    pocos = [g for g in GANCHOS if usados[g] < MIN_MEDIDOS]
    if pocos:
        return min(pocos, key=lambda g: usados[g])
    por = {}
    for h in hechos:
        if h.get("gancho") in GANCHOS and isinstance(h.get("vistas"), (int, float)):
            por.setdefault(h["gancho"], []).append(h["vistas"])
    med = {g: statistics.median(v) for g, v in por.items() if len(v) >= MIN_MEDIDOS}
    if med and random.random() < 0.75:
        return max(med, key=med.get)
    return random.choice(list(GANCHOS))


def elegir_variante(est):
    """Elige una variante de copy (título y CTA) para el test A/B."""
    # Evitar repetir la misma variante consecutivamente
    hechos = est.get("hechos", [])
    usadas = [h.get("variante") for h in hechos[-3:]]
    opciones = [v for v in VARIANTE_COPY.values() if v["titulo"] not in usadas]
    if opciones:
        return random.choice(opciones)
    return random.choice(list(VARIANTE_COPY.values()))

def elegir_hora(est):
    por = {}
    for h in est["hechos"]:
        if h.get("hora") is not None and isinstance(h.get("vistas"), (int, float)):
            por.setdefault(int(h["hora"]), []).append(h["vistas"])
    med = {k: statistics.median(v) for k, v in por.items() if len(v) >= 2}
    if len(med) >= 3 and random.random() < 0.75:
        return max(med, key=med.get)
    sin = [x for x in HORAS_PRUEBA if x not in med]
    return random.choice(sin or HORAS_PRUEBA)


def medir(est):
    """Trae de Buffer las vistas de los videos ya publicados. Nunca debe impedir el video del día."""
    try:
        import publicar
        from trading import lentes
        canal = publicar.canal_trading()
        if not canal:
            return
        por_id = {h["id"]: h for h in est["hechos"] if h.get("id")}
        for n in lentes._posts_enviados(canal):
            h = por_id.get(n["id"])
            if h:
                h["vistas"] = int(lentes._metrica(n, "views", "impressions", "reach"))
        log("   medidos:", sum(1 for h in est["hechos"] if "vistas" in h))
    except Exception as e:  # noqa
        log("   no pude medir:", str(e)[:200])


# ---------------------------------------------------------------- guion
def limpio_ok(g):
    texto = " ".join([g.get("gancho", "")] + g.get("frases", []) + [g.get("caption", "")])
    return not PROHIBIDO.search(texto)


def guion(tema, gancho, est, variante=None):
    previos = " | ".join(h.get("gancho_texto", "") for h in est["hechos"][-12:] if h.get("gancho_texto"))
    # Petición a Gemini orientada a captar público no técnico que busca automatizar tareas y negocios
    p = ("Eres creador de contenido para TikTok experto en conversión. Haz el guion de UN reel de 20-25 segundos, solo texto grande en pantalla, "
         "para promocionar la guía \"cómo creé mis bots con IA sin saber programar\", dirigida a **emprendedores que buscan monetizar sus negocios con IA sin saber programar**. Habla en primera persona de Jeff, en español latino, claro y convincente.\n"
         f"TEMA de hoy: {TEMAS[tema]}.\nGANCHO: empieza con {GANCHOS[gancho]}.\n"
         'Devuelve SOLO JSON: {"gancho":"frase gancho de alto impacto (máx 10 palabras, resalta 1-2 palabras clave con *asteriscos*)",'
         '"frases":["3 a 5 frases cortas (máx 12 palabras cada una) que muestran lo accesible de automatizar procesos de negocio con IA sin programar"],'
         f'"cierre":"llamado a la acción claro y persuasivo para comentar {GUION_FIJO.upper()} y recibir la guía para ahorrar tiempo con IA",'
         f'"caption":"texto persuasivo del post (máx 200 caracteres) enfocado en automatización de negocio para emprendedores, incluyendo \'{GUION_FIJO}\'",'
         '"hashtags":["6 hashtags de alta búsqueda sin # sobre automatizacion, negociosonline, nocode, emprendimiento, bots, ia"]}\n'
         "REGLAS: historias reales y generales, sin mostrar código. NO inventes ganancias, cifras de dinero ni promesas de dinero. "
         "NO menciones precios (la reserva de la guía es gratis). Nada de consejos financieros. No repitas estos ganchos usados: "
         f"{previos or 'ninguno'}." + P.sugerencias_virales("guia"))
    for _ in range(3):
        try:
            g = json.loads(re.sub(r"^```(?:json)?|```$", "", (P.gemini(p) or "").strip()))
            if g.get("gancho") and len(g.get("frases", [])) >= 3 and limpio_ok(g):
                g["frases"] = [str(x) for x in g["frases"][:5]]
                # Sobrescribir con variante A/B si existe
                if variante and variante.get("titulo"):
                    g["gancho"] = variante["titulo"]
                if variante and variante.get("cta"):
                    g["cierre"] = variante["cta"]
                return g
            log("guion descartado (corto o con promesas de dinero)")
        except Exception as e:  # noqa
            log("gemini:", str(e)[:150])
    # Guion de respaldo enfocado en automatización de negocio para emprendedores
    return {"gancho": "Cómo crear tu primer bot de negocio con IA",
            "frases": ["Crea bots que trabajan por ti sin escribir código", "Automatiza tu negocio hablando con la IA", "Cero programación y listo para tus proyectos"],
            "cierre": "Comenta *BOT* para recibir la guía y ahorrar tiempo con IA",
            "caption": f"Aprende a automatizar tu negocio sin saber programar. {GUION_FIJO} y te envío la guía para ahorrar tiempo con IA.",
            "hashtags": ["automatizacion", "negociosonline", "sinprogramar", "nocode", "emprendimiento", "inteligenciaartificial"]}


# ---------------------------------------------------------------- video
def pantalla(texto, grande=False, color=None):
    """Capa BGRA con el texto centrado; *palabra* se pinta con degradado neón."""
    s, c = V.superficie(W, H)
    tam = 112 if grande else 88
    lineas = V.envolver(c, texto, W - 150, tam, V.TITULO)
    while len(lineas) > 6 and tam > 56:
        tam -= 8
        lineas = V.envolver(c, texto, W - 150, tam, V.TITULO)
    y = H / 2 - (len(lineas) - 1) * tam * 0.6 + tam * 0.3
    for ln in lineas:
        partes = re.split(r"(\*[^*]+\*)", ln)
        V.fuente(c, V.TITULO, tam)
        ancho = sum(c.text_extents(p.replace("*", ""))[4] for p in partes if p)
        x = (W - ancho) / 2
        for p in partes:
            if not p:
                continue
            p2 = p.replace("*", "")
            V.fuente(c, V.TITULO, tam)
            c.set_source(V.degradado(c, x, 0, x + c.text_extents(p2)[4], 0, [(0, V.CIAN, 1), (1, V.VIOLETA, 1)]) if p.startswith("*")
                         else V.cairo.SolidPattern(1, 1, 1, 1))
            c.move_to(x, y)
            c.show_text(p2)
            x += c.text_extents(p2)[4]
        y += tam * 1.25
    return V.a_np(s)


def marca():
    s, c = V.superficie(W, H)
    V.t(c, "CÓMO CREÉ MIS BOTS CON IA", W / 2, 150, 38, V.CIAN, 0.9, True, "c", V.TITULO)
    return V.a_np(s)


def sobre(fr, capa, alfa):
    """Pega una capa BGRA premultiplicada con transparencia alfa (0-1)."""
    a = capa[:, :, 3:4].astype("float32") / 255.0 * alfa
    fr[:] = (fr.astype("float32") * (1 - a) + capa[:, :, :3].astype("float32") * alfa).clip(0, 255).astype("uint8")


def hacer_video(g, salida):
    escenas = [(g["gancho"], 3.2, True)] + [(f, 3.6, False) for f in g["frases"]] + [(g.get("cierre") or "Comenta *BOT*", 4.2, True)]
    total = sum(d for _, d, _ in escenas)
    fondo = V.Fondo(5)
    vin = V.vineta()
    mk = marca()
    mus = V.musica(total + 0.2)
    sf.write("/tmp/guia_audio.wav", (mus / max(1.0, np.abs(mus).max() / 0.8)).astype("float32"), 24000)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", "/tmp/guia_audio.wav", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(salida)], stdin=subprocess.PIPE)
    tg = 0.0
    for txt, d, grande in escenas:
        capa = pantalla(txt, grande)
        for f in range(int(round(d * FPS))):
            tl = f / FPS
            fr = fondo.cuadro(tg)
            fr = cv2.multiply(fr, vin, scale=1 / 255)
            sobre(fr, mk, 1.0)
            entra = min(1.0, tl / 0.35)
            sale = min(1.0, (d - tl) / 0.25)
            sobre(fr, V.resplandor(capa, 18, 0.5), max(0.0, min(entra, sale)))
            ff.stdin.write(np.ascontiguousarray(fr).tobytes())
            tg += 1 / FPS
    ff.stdin.close()
    ff.wait()
    return total


# ---------------------------------------------------------------- publicar
def hora_post(hora):
    ahora = dt.datetime.now(NY)
    hh, mm = (os.environ.get("HORA") or f"{hora}:37").split(":")
    cuando = ahora.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    # no chocar con el video de trading (otro del mismo TikTok): separar al menos 90 minutos
    sale = leer(RAIZ / "estado" / "trading.json", {}).get("ultimo_video", {}).get("sale")
    try:
        t = dt.datetime.fromisoformat(sale)
        if abs((cuando - t).total_seconds()) < 5400:
            cuando += dt.timedelta(hours=2)
    except Exception:  # noqa
        pass
    return max(cuando, ahora + dt.timedelta(minutes=15))


def texto_post(g):
    # Etiquetas de búsqueda de alta intención para personas sin conocimientos técnicos
    tags = " ".join("#" + t.lstrip("#") for t in (g.get("hashtags") or [])[:8])
    cap = (g.get("caption") or "").strip()
    if GUION_FIJO.lower() not in cap.lower():
        cap = f"{cap}\nComenta {GUION_FIJO} para enviarte la guía y aprender a automatizar tus proyectos paso a paso.".strip()
    return re.sub(r"[<>]", "", f"{cap}\n\n{tags}")[:2000]


def publicar_en_buffer(video, g, cuando, borrador):
    import publicar
    canal = publicar.canal_trading()
    if not canal:
        raise RuntimeError("No encuentro el TikTok @themarketrecap0 en Buffer")
    tag = f"guia-{cuando:%Y%m%d-%H%M}"
    subprocess.run(["gh", "release", "create", tag, "--repo", os.environ["GITHUB_REPOSITORY"], "--title", tag,
                    "--notes", "Video de la guía para Buffer."], capture_output=True, text=True)
    publicar.RELEASE["tag"] = tag
    url = publicar.subir_publico(video)
    inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"video": {"url": url}}], "text": texto_post(g)}
    if borrador:
        inp["saveToDraft"] = True
    r = publicar.gql(publicar.CREAR, {"input": inp})["createPost"]
    if r.get("__typename") != "PostActionSuccess":
        raise RuntimeError(str(r.get("message") or r)[:300])
    return r["post"]["id"], url


def limpiar_releases(guardar=10):
    repo = os.environ.get("GITHUB_REPOSITORY")
    r = subprocess.run(["gh", "release", "list", "--repo", repo, "--limit", "100", "--json", "tagName,createdAt"], capture_output=True, text=True)
    try:
        rels = sorted((x for x in json.loads(r.stdout or "[]") if x["tagName"].startswith("guia-")), key=lambda x: x["createdAt"], reverse=True)
    except Exception:  # noqa
        return
    for x in rels[guardar:]:
        subprocess.run(["gh", "release", "delete", x["tagName"], "--repo", repo, "--yes", "--cleanup-tag"], capture_output=True)


def main():
    est = leer(ESTADO, {"hechos": []})
    est.setdefault("hechos", [])
    hoy = f"{dt.datetime.now(NY):%Y-%m-%d}"
    # Pausa pedida por Jeff (28 dic 2026): sin videos de "Comenta BOT" en TikTok hasta esa fecha; después vuelve solo
    if hoy < est.get("pausa_hasta", ""):
        log(f"En pausa hasta el {est['pausa_hasta']} (lo pidió Jeff).")
        return
    if MODO != "no" and est["hechos"] and est["hechos"][-1].get("fecha") == hoy and est["hechos"][-1].get("modo") in ("si", "borrador") \
            and not os.environ.get("TEMA"):
        log("Hoy ya se programó el video de la guía.")
        return
    if os.environ.get("BUFFER_API_KEY"):
        medir(est)
    tema, gancho, hora = elegir_tema(est), elegir_gancho(est), elegir_hora(est)
    variante = elegir_variante(est)
    log(f"Tema: {tema} · gancho: {gancho} · hora: {hora}:37 · variante: {variante['titulo'][:30]}...")
    g = guion(tema, gancho, est, variante)
    SALIDA.mkdir(exist_ok=True)
    (SALIDA / "guion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    video = SALIDA / f"guia-{hoy}.mp4"
    dur = hacer_video(g, video)
    if not video.exists() or video.stat().st_size < 150_000:
        P.avisar("Vendedor de la guía: falló", "El video no se generó bien.")
        sys.exit(1)
    (SALIDA / "textos.txt").write_text(f"{g['gancho']}\n\n{texto_post(g)}\n", encoding="utf-8")
    log(f"Video listo ({dur:.0f} s)")
    hecho = {"fecha": hoy, "tema": tema, "gancho": gancho, "gancho_texto": g["gancho"], "hora": hora, "modo": MODO, "variante": variante["titulo"]}
    if MODO in ("si", "borrador") and os.environ.get("BUFFER_API_KEY"):
        try:
            cuando = hora_post(hora)
            hecho["hora"] = cuando.hour
            hecho["id"], url = publicar_en_buffer(video, g, cuando, MODO == "borrador")
            limpiar_releases()
            P.avisar("Vendedor de la guía: video listo", f"{g['gancho'].replace('*', '')} · sale {cuando:%I:%M %p} en TikTok"
                     f"{' (borrador)' if MODO == 'borrador' else ''}.", url)
        except Exception as e:  # noqa
            P.avisar("Vendedor de la guía: no pude programar", str(e)[:200])
            hecho["error"] = str(e)[:200]
    else:
        P.avisar("Vendedor de la guía: video de prueba listo",
                 f"No se publicó (modo {MODO}). Míralo en los archivos de la corrida en GitHub: {g['gancho'].replace('*', '')}")
    est["hechos"] = (est["hechos"] + [hecho])[-120:]
    est["ultimo"] = hecho
    ESTADO.parent.mkdir(exist_ok=True)
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
