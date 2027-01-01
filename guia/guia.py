"""Vendedor de la guía - 1 reel vertical al día para promocionar la guía "cómo creé mis bots con IA sin saber programar".

Cada día:
  1. Elige un tema (problemas cotidianos de trabajo manual que un bot sencillo puede aliviar) que no se haya usado.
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

# Situaciones comunes de trabajo manual que un bot sencillo puede aliviar (sin cifras ni casos inventados)
TEMAS = {
    "excel_repetitivo": "Perder horas copiando datos de Excel a WhatsApp o correos cada mañana de forma manual y aburrida",
    "facturas_manuales": "Archivar, revisar y ordenar recibos, facturas o comprobantes uno por uno en carpetas desordenadas",
    "mensajes_clientes": "Contestar a mano siempre las mismas preguntas repetitivas de clientes a cualquier hora del día",
    "reportes_semanales": "Armar reportes de ventas o métricas de trabajo cada viernes perdiendo toda la tarde",
    "buscar_precios": "Revisar páginas web una por una buscando precios, stock o noticias sin automatizar nada",
    "recordatorios_olvidados": "Olvidar avisar a clientes o pendientes importantes por no tener un aviso automático configurado",
    "archivos_desordenados": "Pasar horas buscando archivos, PDFs o fotos perdidas en el computador sin orden",
    "capturas_manuales": "Tomar recortes y capturas de pantalla manualmente para armar resúmenes o reportes lentos",
    "correos_repetitivos": "Redactar correos similares una y otra vez a distintos clientes o proveedores por falta de un bot",
    "datos_sueltos": "Copiar notas de papel o servilletas a un sistema digital o planilla de forma manual",
    "copiar_chats": "Pasar información importante de chats o grupos de trabajo a una planilla a mano cada día",
    "tareas_nocturnas": "Quedarse hasta tarde haciendo tareas manuales que un script simple podría hacer en segundos",
    "seguimiento_clientes": "Llevar el seguimiento de prospectos en la memoria o en papeles que siempre se pierden",
    "publicar_redes": "Subir contenido o imágenes a redes sociales uno por uno y a mano todos los días sin descanso",
    "descargar_adjuntos": "Guardar adjuntos del correo uno por uno en carpetas del computador de forma repetitiva",
    "ordenar_carpetas": "Clasificar archivos y documentos descargados que se acumulan en el escritorio sin control",
    "revisar_stock": "Revisar inventarios o existencias de productos de forma visual y manual hora tras hora",
    "copiar_pedidos": "Pasar pedidos de mensajes de texto o WhatsApp a un registro de ventas a mano",
    "formato_documentos": "Cambiar el formato de decenas de textos o PDFs uno por uno con paciencia infinita",
    "verificar_links": "Probar enlaces o páginas web manualmente para ver si funcionan o se caen",
    "transcribir_notas": "Pasar audios o notas de voz a texto a mano por no usar una herramienta automática",
    "respaldos_manuales": "Copiar carpetas importantes a un disco externo a mano cada semana con miedo a perder todo",
}
# Variantes de casos prácticos y llamadas a la acción enfocadas en resolver problemas cotidianos con bots sencillos
VARIANTE_COPY = {
    "A": {
        "titulo": "Cómo hacer que un *bot sencillo* responda mensajes y organice tu día sin programar",
        "cta": "Comenta *BOT* y te envío la guía para automatizar tu negocio sin programar",
    },
    "B": {
        "titulo": "Resuelve tareas repetitivas en minutos usando un *bot automático* sin código",
        "cta": "Comenta *BOT* para recibir la guía y automatizar tu negocio hoy",
    },
    "C": {
        "titulo": "Caso real: un bot que ordena archivos y avisa pendientes en *piloto automático*",
        "cta": "Comenta *BOT* y aprende a crear tu propio bot paso a paso",
    },
    "D": {
        "titulo": "Cómo crear un bot útil para tu trabajo *sin saber programar* ni una línea",
        "cta": "Comenta *BOT* para descubrir cómo armar bots sencillos con IA",
    },
    "E": {
        "titulo": "Pon a trabajar un *asistente digital* en tus tareas diarias 24/7 sin código",
        "cta": "Comenta *BOT* y te paso la guía gratis para armar tu bot en una tarde",
    },
    "F": {
        "titulo": "Ahorra horas de trabajo manual creando un *bot sencillo* con IA",
        "cta": "Comenta *BOT* para recibir la guía y automatizar tus tareas de inmediato",
    },
}
GANCHOS = {
    "caso_cliente": "un caso práctico de bot que organiza pendientes y responde mensajes 24/7 sin programar (ej. 'Creé un bot sencillo que organiza mis *tareas diarias*')",
    "monetizar_servicio": "cómo crear bots sencillos para resolver problemas de trabajo sin saber programar (ej. 'Cómo crear un bot útil para tu negocio *sin escribir código*')",
    "ahorro_horas": "el valor de automatizar tareas repetitivas para recuperar tiempo libre (ej. 'Automaticé este proceso aburrido y recuperé *horas a la semana*')",
    "ventas_auto": "un caso práctico de bot que procesa información y avisos al instante (ej. 'Cómo organizar tu información en piloto automático *sin tocar el teclado*')",
    "pregunta": "una pregunta directa sobre el costo de hacer todo el trabajo manual en el día (ej. '¿Cuánto tiempo pierdes haciendo tareas repetitivas a mano en vez de *usar un bot*?')",
    "afirmacion": "una afirmación contundente sobre tener bots sencillos trabajando sin saber programar (ej. 'Un bot básico con IA puede hacer el trabajo tedioso *por ti*')",
    "historia": "el inicio de una historia real sobre automatizar un flujo diario sin código (ej. 'Así creé un bot que resuelve mis *tareas repetitivas* sin saber programar')",
    "secreto": "un secreto práctico para automatizar procesos y liberar tiempo en el trabajo (ej. 'El método sin código para que un bot *haga tus tareas*')",
    "reto": "un reto directo para dejar de hacer tareas manuales y crear un bot hoy (ej. 'Te reto a automatizar tus pendientes de hoy *sin programar*')",
    "dolor": "el dolor de pasar horas haciendo tareas repetitivas y manuales (ej. '¿Cuántas horas pierdes cada semana haciendo tareas *manuales y aburridas*?')",
    "revelacion": "demostrar que no se necesita ser programador para construir bots sencillos (ej. 'No necesitas programar para que un *bot resuelva* tus pendientes')",
    "prueba": "mostrar cómo mis propios bots operan y ayudan en el día a día (ej. 'Este asistente lo armé con IA y *funciona solo*')",
    "incredulidad": "romper el mito de que automatizar con IA es solo para expertos (ej. 'El mito de que necesitas saber código para *crear un bot útil*')",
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
    # Rota los ganchos evitando repetir los últimos 3 y favorece los de mejor rendimiento
    hechos = est["hechos"]
    recientes = [h.get("gancho") for h in hechos[-3:] if h.get("gancho")]
    usados = {g: sum(1 for h in hechos if h.get("gancho") == g) for g in GANCHOS}
    pocos = [g for g in GANCHOS if usados[g] < MIN_MEDIDOS and g not in recientes]
    if pocos:
        return min(pocos, key=lambda g: usados[g])
    por = {}
    for h in hechos:
        if h.get("gancho") in GANCHOS and isinstance(h.get("vistas"), (int, float)):
            por.setdefault(h["gancho"], []).append(h["vistas"])
    med = {g: statistics.median(v) for g, v in por.items() if len(v) >= MIN_MEDIDOS and g not in recientes}
    if med and random.random() < 0.75:
        return max(med, key=med.get)
    libres = [g for g in GANCHOS if g not in recientes] or list(GANCHOS)
    return random.choice(libres)


def elegir_variante(est):
    """Elige una variante de copy y CTA orientada a monetización y automatización."""
    hechos = est.get("hechos", [])
    usadas = [h.get("variante") for h in hechos[-3:] if h.get("variante")]
    opciones = [v for v in VARIANTE_COPY.values() if v["titulo"] not in usadas] or list(VARIANTE_COPY.values())
    # Si hay métricas de vistas por variante, favorece las de mejor rendimiento
    vistas = {}
    for h in hechos:
        v_tit = h.get("variante")
        if v_tit and isinstance(h.get("vistas"), (int, float)):
            vistas.setdefault(v_tit, []).append(h["vistas"])
    med = {v["titulo"]: statistics.median(vistas[v["titulo"]]) for v in opciones if len(vistas.get(v["titulo"], [])) >= 2}
    if med and random.random() < 0.7:
        mejor_tit = max(med, key=med.get)
        for v in opciones:
            if v["titulo"] == mejor_tit:
                return v
    return random.choice(opciones)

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
        hoy = f"{dt.datetime.now(NY):%Y-%m-%d}"
        enviados = {post["id"]: post for post in lentes._posts_enviados(canal) if post.get("id")}
        for h in est["hechos"]:
            post_id = h.get("id")
            if not post_id:
                if h.get("fecha") and h["fecha"] < hoy and h.get("modo") in ("si", "borrador"):
                    h["publico"] = False
                continue
            if post_id in enviados:
                post = enviados[post_id]
                h["vistas"] = int(lentes._metrica(post, "views", "impressions", "reach"))
                h["publico"] = True
                enlace_post = post.get("externalLink") or post.get("postUrl") or post.get("link")
                if enlace_post:
                    h["enlace"] = enlace_post
            elif h.get("fecha") and h["fecha"] < hoy and h.get("modo") in ("si", "borrador"):
                # Al día siguiente, si no aparece en los posts enviados de Buffer, queda registrado como no público
                h["publico"] = False
        log("   medidos:", sum(1 for h in est["hechos"] if isinstance(h.get("vistas"), (int, float))))
    except Exception as e:  # noqa
        log("   no pude medir:", str(e)[:200])


# ---------------------------------------------------------------- guion
def limpio_ok(g):
    texto = " ".join([g.get("gancho", "")] + g.get("frases", []) + [g.get("caption", "")])
    return not PROHIBIDO.search(texto)


def guion(tema, gancho, est, variante=None):
    previos = " | ".join(h.get("gancho_texto", "") for h in est["hechos"][-12:] if h.get("gancho_texto"))
    # Petición a Gemini orientada a captar público no técnico que busca automatizar tareas y negocios
    enfoque_copy = variante.get("titulo") if variante else "automatización de negocio sin programar"
    p = ("Eres creador de contenido para TikTok experto en conversión. Haz el guion de UN reel de 20-25 segundos, solo texto grande en pantalla, "
         "para promocionar la guía \"cómo creé mis bots con IA sin saber programar\", dirigida a **emprendedores que buscan monetizar sus negocios con IA sin saber programar**. Habla en primera persona de Jeff, en español latino, claro y convincente.\n"
         f"TEMA de hoy: {TEMAS[tema]}.\nGANCHO: empieza con {GANCHOS[gancho]}.\n"
         f"ENFOQUE PRÁCTICO: {enfoque_copy}.\n"
         'Devuelve SOLO JSON: {"gancho":"frase gancho de alto impacto (máx 10 palabras, resalta 1-2 palabras clave con *asteriscos*)", "resultado":"frase corta que muestra el resultado final (ej. \'Excel organizado\', \'Facturas archivadas\')",'
         '"frases":["3 a 5 frases cortas (máx 12 palabras cada una) que muestran lo accesible de automatizar procesos de negocio con IA sin programar"],'
         f'"cierre":"llamado a la acción claro y persuasivo para comentar {GUION_FIJO.upper()} y recibir la guía para automatizar con IA",'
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
                # Mantener el gancho dinámico con neón; si falta, usar el título de la variante
                if not g.get("gancho") and variante and variante.get("titulo"):
                    g["gancho"] = variante["titulo"]
                # Aplicar la llamada a la acción probada de la variante
                if variante and variante.get("cta"):
                    g["cierre"] = variante["cta"]
                return g
            log("guion descartado (corto o con promesas de dinero)")
        except Exception as e:  # noqa
            log("gemini:", str(e)[:150])
    # Guion de respaldo enfocado en automatización de negocio para emprendedores
    fallback_gancho = (variante and variante.get("titulo")) or "Cómo crear tu primer *bot de negocio* con IA"
    fallback_cierre = (variante and variante.get("cta")) or "Comenta *BOT* para recibir la guía y monetizar tu tiempo con IA"
    return {"gancho": fallback_gancho,
            "frases": ["Crea bots que trabajan por ti sin escribir código", "Automatiza tu negocio hablando con la IA", "Cero programación y listo para tus proyectos"],
            "cierre": fallback_cierre,
            "caption": f"Aprende a automatizar tu negocio sin saber programar. {GUION_FIJO} y te envío la guía para ahorrar tiempo con IA.",
            "hashtags": ["automatizacion", "negociosonline", "nocode", "sinprogramar", "emprendimiento", "inteligenciaartificial", "negociosdigitales", "creaciondecontenido", "negocios", "negociosonline"]}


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
    # Primeros 2 segundos mostrando el resultado de la automatización para retener atención
    escenas = [(g.get("resultado") or "Resultado", 2.0, True)] + [(g["gancho"], 2.5, True)] + [(f, 3.6, False) for f in g["frases"]] + [(g.get("cierre") or "Comenta *BOT*", 4.2, True)]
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
        cap = f"{cap}\nComenta {GUION_FIJO} para enviarte la guía gratis y aprender a automatizar tu negocio sin programar.".strip()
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
            post_id, url_video = publicar_en_buffer(video, g, cuando, MODO == "borrador")
            hecho["id"] = post_id
            hecho["enlace"] = url_video
            limpiar_releases()
            P.avisar("Vendedor de la guía: video listo", f"{g['gancho'].replace('*', '')} · sale {cuando:%I:%M %p} en TikTok"
                     f"{' (borrador)' if MODO == 'borrador' else ''}.", url_video)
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
