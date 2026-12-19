"""Promotor - robot diario de videos para el Instagram de JR Web Studio (@jr_webstudio).

Cada día:
  1. Elige un tipo de negocio (barbería, restaurante, taller...) y el idioma (un día español, otro inglés).
  2. Gemini (gratis) escribe el guion; si falla, usa un guion de reserva.
  3. promotor/video.py hace el video futurista con voz (español latino o inglés).
  4. Revisa la pronunciación: transcribe la voz y la compara con el guion.
  5. Lo programa en Buffer (cuenta de JR Web Studio, clave BUFFER_API_KEY_JR) o lo deja de prueba.
No usa Claude.

Prueba A/B: días alternos con dos estilos de gancho; mide las vistas en Buffer y se queda con el ganador.

Variables: GEMINI_API_KEY, BUFFER_API_KEY_JR, NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY,
PUBLICAR (no / borrador / si; default no), IDIOMA (auto / es / en), HORA (auto = horario inteligente; o 12:15 / ahora).
"""
import datetime as dt
import difflib
import json
import os
import random
import re
import subprocess
import statistics
import sys
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
ESTADO = RAIZ / "estado" / "promotor.json"
SALIDA = RAIZ / "salida"
NY = ZoneInfo("America/New_York")
CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()
PUBLICAR = os.environ.get("PUBLICAR", "no").strip().lower()
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")

CIAN, VIOLETA, ROSA, VERDE, NARANJA, AZUL = ([0.13, 0.83, 0.93], [0.66, 0.33, 0.97], [0.93, 0.28, 0.60],
                                             [0.20, 0.90, 0.55], [1.0, 0.55, 0.15], [0.25, 0.45, 1.0])
# Negocios de ejemplo (ficticios). es/en: (tipo, nombre, hero, sub, botón, servicios, horario)
NICHOS = [
    {"id": "general", "color": CIAN, "color2": VIOLETA,
     "es": ("negocio", "Tu Negocio", "Tu negocio, abierto 24/7 en internet", "Clientes nuevos te encuentran cada día", "Contáctanos",
            ["Página moderna", "Reservas y pedidos", "Botón de WhatsApp"]),
     "en": ("business", "Your Business", "Your business, open 24/7 online", "New customers find you every day", "Contact us",
            ["Modern website", "Bookings & orders", "WhatsApp button"])},
    {"id": "barberia", "color": CIAN, "color2": VIOLETA,
     "es": ("barbería", "Barbería Nova", "Tu mejor corte, sin esperar", "Reserva en segundos desde tu celular", "Reservar cita",
            ["Corte clásico", "Fade y barba", "Diseños"]),
     "en": ("barbershop", "Nova Barbers", "Your best cut, no waiting", "Book in seconds from your phone", "Book now",
            ["Classic cut", "Fade & beard", "Designs"])},
    {"id": "unas", "color": ROSA, "color2": VIOLETA,
     "es": ("salón de uñas", "Glow Nails", "Uñas que roban miradas", "Reserva tu próximo set en segundos", "Reservar",
            ["Manicure en gel", "Acrílicas", "Nail art"]),
     "en": ("nail salon", "Glow Nails", "Nails that turn heads", "Book your next set in seconds", "Book now",
            ["Gel manicure", "Acrylic sets", "Nail art"])},
    {"id": "restaurante", "color": NARANJA, "color2": ROSA,
     "es": ("restaurante", "Sabor Urbano", "El sabor del barrio, a un clic", "Mira el menú y pide para llevar", "Ver menú",
            ["Platos del día", "Para llevar", "Catering"]),
     "en": ("restaurant", "Urban Flavor", "Neighborhood flavor, one click away", "See the menu and order pickup", "See menu",
            ["Daily specials", "Pickup orders", "Catering"])},
    {"id": "taller", "color": AZUL, "color2": CIAN,
     "es": ("taller mecánico", "Turbo Garage", "Tu carro en manos expertas", "Pide tu cita y tu presupuesto en línea", "Pedir cita",
            ["Cambio de aceite", "Frenos", "Diagnóstico"]),
     "en": ("auto repair shop", "Turbo Garage", "Your car in expert hands", "Book a visit and get a quote online", "Book service",
            ["Oil change", "Brakes", "Diagnostics"])},
    {"id": "limpieza", "color": VERDE, "color2": CIAN,
     "es": ("empresa de limpieza", "Brillo Clean", "Tu casa brillando, sin estrés", "Pide tu presupuesto en un minuto", "Pedir precio",
            ["Casas", "Oficinas", "Mudanzas"]),
     "en": ("cleaning company", "Sparkle Clean", "A spotless home, zero stress", "Get a quote in one minute", "Get a quote",
            ["Homes", "Offices", "Move-outs"])},
    {"id": "panaderia", "color": NARANJA, "color2": VIOLETA,
     "es": ("panadería", "Pan del Barrio", "Pan fresco todos los días", "Encarga tu pastel en línea", "Encargar",
            ["Pan fresco", "Pasteles", "Desayunos"]),
     "en": ("bakery", "Corner Bakery", "Fresh bread every morning", "Order your cake online", "Order now",
            ["Fresh bread", "Custom cakes", "Breakfast"])},
    {"id": "salon", "color": VIOLETA, "color2": ROSA,
     "es": ("salón de belleza", "Luxe Hair Studio", "Tu nuevo look empieza aquí", "Elige servicio, día y hora", "Reservar",
            ["Color", "Cortes", "Peinados"]),
     "en": ("hair salon", "Luxe Hair Studio", "Your new look starts here", "Pick a service, day and time", "Book now",
            ["Color", "Haircuts", "Styling"])},
    {"id": "plomero", "color": AZUL, "color2": VERDE,
     "es": ("plomería", "AquaPro", "Plomeros cuando los necesitas", "Llámanos o pide tu cita en línea", "Pedir servicio",
            ["Fugas", "Calentadores", "Destapes"]),
     "en": ("plumbing business", "AquaPro Plumbing", "Plumbers when you need them", "Call or book online", "Request service",
            ["Leaks", "Water heaters", "Drains"])},
]
HORARIOS = {"es": "9:00 AM – 7:00 PM", "en": "9:00 AM – 7:00 PM"}


def log(*a):
    print(*a, flush=True)


def avisar(titulo, msg, link=None):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    log(f"AVISO: {titulo} · {msg}")
    if not tema:
        return
    h = {"Title": titulo.encode("latin-1", "ignore").decode("latin-1"), "Tags": "movie_camera"}
    if link:
        h["Click"] = link
        h["Actions"] = f"view, Ver el video, {link}"
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + tema, data=msg.encode(), headers=h), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def leer_estado():
    try:
        return json.loads(ESTADO.read_text())
    except Exception:
        return {"hechos": [], "ultimo_idioma": "en"}


# ---------------------------------------------------------------- guion
def gemini(prompt):
    if not CLAVE:
        return None
    modelos = []
    try:
        t = urllib.request.urlopen(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={CLAVE}", timeout=30).read()
        modelos = sorted([m["name"].replace("models/", "") for m in json.loads(t).get("models", [])
                          if "flash" in m["name"] and "generateContent" in m.get("supportedGenerationMethods", [])
                          and not any(x in m["name"] for x in ("image", "tts", "audio", "live"))],
                         key=lambda n: ("lite" in n, "preview" in n or "exp" in n, [-int(x) for x in re.findall(r"\d+", n)][:2]))
    except Exception as e:  # noqa
        log("modelos:", e)
    for m in (modelos + ["gemini-flash-latest"])[:4]:
        try:
            cuerpo = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                                 "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}).encode()
            r = urllib.request.urlopen(urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={CLAVE}",
                data=cuerpo, headers={"Content-Type": "application/json"}), timeout=120)
            j = json.loads(r.read())
            return "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
        except Exception as e:  # noqa
            log(f"gemini {m}:", str(e)[:150])
    return None


ESTILOS = {
    "es": "español latino neutro, cercano y con energía, como un creador de contenido de Nueva York",
    "en": "natural American English, friendly and energetic, like a friendly local creator",
}


def tendencias_hoy(clave):
    """Ideas de hoy del bot Tendencias (estado/tendencias.json); vacío si no hay o son viejas (más de 1 día)."""
    try:
        from datetime import datetime, timezone
        j = json.loads((RAIZ / "estado" / "tendencias.json").read_text(encoding="utf-8"))
        edad = (datetime.now(timezone.utc).date() - datetime.strptime(j.get("fecha", ""), "%Y-%m-%d").date()).days
        return [str(x)[:220] for x in (j.get(clave) or [])[:4]] if 0 <= edad <= 1 else []
    except Exception:
        return []


def sugerencias_virales(clave):
    """Consejos de la semana del Copiador de virales y tendencias del día; vacío si no hay."""
    try:
        v = json.loads((RAIZ / "estado" / "virales.json").read_text(encoding="utf-8")).get(clave) or []
    except Exception:
        v = []
    v = [str(x)[:220] for x in v[:5]]
    t = tendencias_hoy(clave)
    r = ("\nTENDENCIAS DE ESTA SEMANA (úsalas solo si encajan con las reglas de arriba): " + " | ".join(v)) if v else ""
    if t:
        r += "\nTENDENCIAS DE HOY (úsalas solo si encajan de verdad, sin romper las reglas): " + " | ".join(t)
    return r


# ---------------------------------------------------------------- prueba A/B de ganchos
GANCHOS_AB = {
    "A": "pregunta directa al dueño del negocio (ej. '¿Tu barbería todavía no tiene web?')",
    "B": "afirmación fuerte o situación que duele, SIN pregunta (ej. 'Tu competencia ya aparece en Google')",
}
MIN_AB = 4  # videos medidos de cada versión antes de declarar ganadora


def stats_ab(hechos):
    """Promedio de vistas por versión del gancho (solo videos ya medidos)."""
    r = {}
    for v in GANCHOS_AB:
        x = [h["vistas"] for h in hechos if h.get("ab") == v and isinstance(h.get("vistas"), (int, float))]
        r[v] = {"videos": len(x), "vistas": round(sum(x) / len(x), 1) if x else 0}
    return r


HORAS_PRUEBA = [9, 11, 12, 14, 17, 19, 20]  # horas (New York) que prueba el horario inteligente
HORA_BASE = 12


def stats_horas(hechos):
    """Mediana de vistas por hora de publicación (solo horas con 2 o más videos medidos)."""
    por = {}
    for h in hechos:
        if isinstance(h.get("vistas"), (int, float)) and isinstance(h.get("hora"), int):
            por.setdefault(h["hora"], []).append(h["vistas"])
    return {str(k): {"videos": len(v), "vistas": int(statistics.median(v))} for k, v in sorted(por.items()) if len(v) >= 2}


def elegir_hora(est):
    """Horario inteligente: usa la hora con más vistas; 1 de cada 4 veces prueba otra para seguir aprendiendo."""
    st = stats_horas(est["hechos"])
    est["horas"] = st
    if len(st) >= 3 and random.random() < 0.75:
        return int(max(st, key=lambda k: st[k]["vistas"]))
    if st and len(st) < 3 or random.random() < 0.25:
        return random.choice([h for h in HORAS_PRUEBA if str(h) not in st] or HORAS_PRUEBA)
    return int(max(st, key=lambda k: st[k]["vistas"])) if st else HORA_BASE


def elegir_ab(est):
    """Días alternos A/B; cuando las dos tienen MIN_AB medidos, gana la de más vistas (3 de cada 4 días)."""
    hechos = est["hechos"]
    st = stats_ab(hechos)
    est["ab"] = st
    if all(st[v]["videos"] >= MIN_AB for v in st) and random.random() < 0.75:
        return max(st, key=lambda v: st[v]["vistas"])
    usados = {v: sum(1 for h in hechos if h.get("ab") == v) for v in GANCHOS_AB}
    ultimo = next((h.get("ab") for h in reversed(hechos) if h.get("ab")), None)
    return "B" if ultimo == "A" else "A" if ultimo == "B" else min(usados, key=usados.get)


def medir_ab(est):
    """Lee de Buffer (cuenta de JR) las vistas de los videos publicados hace más de 36 h."""
    pend = [h for h in est["hechos"] if h.get("post_id") and h.get("vistas") is None and h.get("fecha")]
    hoy = dt.datetime.now(NY).date()
    pend = [h for h in pend if (hoy - dt.date.fromisoformat(h["fecha"])).days >= 2]
    if not pend or not os.environ.get("BUFFER_API_KEY_JR"):
        return
    try:
        canal = canal_instagram()
        org = gql("query { account { organizations { id } } }")["account"]["organizations"]
        vistas = {}
        for o in org:
            q = ("query { posts(first: 50, input: {organizationId: " + json.dumps(o["id"]) + ", filter: {status: [sent], channelIds: "
                 + json.dumps([canal["id"]] if canal else []) + "}}) { edges { node { id metrics { type name value } } } } }")
            for e in gql(q)["posts"]["edges"]:
                for m in e["node"].get("metrics") or []:
                    if (m.get("type") or "").lower() in ("views", "impressions", "reach") or (m.get("name") or "").lower() in ("views", "impressions", "reach"):
                        vistas[e["node"]["id"]] = max(vistas.get(e["node"]["id"], 0), float(m.get("value") or 0))
        for h in pend:
            if h["post_id"] in vistas:
                h["vistas"] = vistas[h["post_id"]]
    except Exception as e:  # noqa
        log("medir A/B:", str(e)[:200])
    est["ab"] = stats_ab(est["hechos"])
    est["horas"] = stats_horas(est["hechos"])


def guion_gemini(nicho, lang, hechos, ab="A"):
    tipo = nicho[lang][0]
    usados = "; ".join(h.get("gancho", "") for h in hechos[-15:])
    p = f"""Escribe el guion de un reel de Instagram de 28-35 segundos para JR Web Studio, un negocio que
hace páginas web modernas para negocios locales (NO digas dónde está ubicado ni menciones New Jersey). Este video le habla a dueños de un/una {tipo}.
Idioma: SOLO {'español' if lang == 'es' else 'inglés'} ({ESTILOS[lang]}). No mezcles idiomas.
Estructura FIJA de 6 escenas, en este orden de "tipo": gancho, antes, construye, telefono, lista, cta.
- gancho: frase que pare el scroll (máx 8 palabras en pantalla). ESTILO DEL GANCHO (prueba A/B, versión {ab}): {GANCHOS_AB[ab]}. Distinto a estos ganchos ya usados: {usados or 'ninguno'}.
- antes: cómo lo ven hoy sin web (sin fotos, sin horario, sin reservas) y que el cliente se va con la competencia.
- construye: la diferencia con una web moderna hecha a su medida.
- telefono: el cliente reserva/pide desde el celular a cualquier hora.
- lista: exactamente 4 "items" cortos (máx 4 palabras cada uno) de lo que incluye.
- cta: "Somos JR Web Studio" + que escriban por mensaje directo (DM) para un ejemplo gratis. "pantalla" vacío.
Reglas: "pantalla" máx 7 palabras; marca 1 palabra clave con *asteriscos*. "voz" de 10 a 20 palabras, frases cortas
y fáciles de pronunciar, sin emojis, sin símbolos raros. NO inventes precios, porcentajes, estadísticas ni promesas
garantizadas. NO menciones otras marcas fuera de Google, Instagram y WhatsApp.
Además: "caption" (2-3 frases + llamado a escribir por DM, en el mismo idioma) y "hashtags" (8 hashtags de negocios y diseño web, sin ubicaciones).
Responde SOLO JSON: {{"escenas": [{{"tipo": "...", "pantalla": "...", "voz": "...", "items": [...]}}], "caption": "...", "hashtags": "..."}}"""
    t = gemini(p + sugerencias_virales("promotor"))
    try:
        j = json.loads(t[t.find("{"):t.rfind("}") + 1])
    except Exception:
        return None
    tipos = [e.get("tipo") for e in j.get("escenas", [])]
    if tipos != ["gancho", "antes", "construye", "telefono", "lista", "cta"]:
        log("guion de Gemini con estructura rara:", tipos)
        return None
    for e in j["escenas"]:
        e["voz"] = re.sub(r"[^\w\s¿?¡!.,'’:;@/-]", "", e.get("voz", ""), flags=re.U).strip()
        if not (5 <= len(e["voz"].split()) <= 26):
            log("voz demasiado corta o larga:", e["voz"])
            return None
    if len(j["escenas"][4].get("items", [])) < 3:
        return None
    j["escenas"][5]["pantalla"] = ""
    return j


def guion_reserva(nicho, lang):
    tipo = nicho[lang][0]
    if lang == "es":
        return {"escenas": [
            {"tipo": "gancho", "pantalla": f"¿Tu {tipo} *todavía* no tiene web?", "voz": f"¿Tu {tipo} todavía no tiene página web? Mira esto."},
            {"tipo": "antes", "pantalla": "Así te ven *hoy*", "voz": "Así te encuentran hoy en Google: sin fotos, sin horario y sin forma de reservar. Y ese cliente se va con la competencia."},
            {"tipo": "construye", "pantalla": "Así te pueden ver *mañana*", "voz": "Ahora mira la diferencia. Una web moderna, rápida y con tu estilo, hecha a la medida de tu negocio."},
            {"tipo": "telefono", "pantalla": "Clientes *24/7* desde el celular", "voz": "Tus clientes te encuentran y reservan a cualquier hora, desde el celular, mientras tú sigues trabajando."},
            {"tipo": "lista", "pantalla": "Todo *incluido*", "items": ["Diseño a tu medida", "Apareces en Google", "Botón de WhatsApp", "Reservas en línea"], "voz": "Diseño a tu medida, apareces en Google, botón de WhatsApp y reservas en línea. Todo listo para ti."},
            {"tipo": "cta", "pantalla": "", "voz": "Somos JR Web Studio. Escríbenos por mensaje directo y te hacemos un ejemplo gratis."}],
            "caption": f"¿Tu {tipo} ya tiene página web? Te hacemos un ejemplo gratis, sin compromiso. Escríbenos por DM 📩",
            "hashtags": "#negocioslocales #paginaweb #emprendedores #pequeñosnegocios #diseñoweb #marketingdigital #negocios #jrwebstudio"}
    return {"escenas": [
        {"tipo": "gancho", "pantalla": f"Your {tipo} *still* has no website?", "voz": f"Your {tipo} still doesn't have a website? Watch this."},
        {"tipo": "antes", "pantalla": "How people see you *today*", "voz": "This is what customers find on Google right now. No photos, no hours, no way to book. So they go somewhere else."},
        {"tipo": "construye", "pantalla": "How they could see you *tomorrow*", "voz": "Now look at the difference. A fast, modern website, built around your style and your business."},
        {"tipo": "telefono", "pantalla": "Customers *24/7* from any phone", "voz": "Customers find you and book any time, right from their phone, while you keep working."},
        {"tipo": "lista", "pantalla": "All *included*", "items": ["Custom design", "Show up on Google", "WhatsApp button", "Online booking"], "voz": "Custom design, show up on Google, a WhatsApp button, and online booking. Everything ready for you."},
        {"tipo": "cta", "pantalla": "", "voz": "We're JR Web Studio. Send us a DM and we'll build you a free sample."}],
        "caption": f"Does your {tipo} have a website yet? We'll build you a free sample, no strings attached. DM us 📩",
        "hashtags": "#smallbusiness #webdesign #website #localbusiness #shoplocal #businessowner #websitedesign #jrwebstudio"}


# ---------------------------------------------------------------- revisar la voz
def revisar_voz(video, g, lang):
    """Transcribe el audio y lo compara con el guion. Devuelve (parecido 0-1, texto oído) o (None, motivo)."""
    try:
        from faster_whisper import WhisperModel
    except Exception:
        return None, "no está faster-whisper"
    try:
        import soundfile as sf
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-ac", "1", "-ar", "16000", "/tmp/promo_voz.wav"], check=True)
        audio, _ = sf.read("/tmp/promo_voz.wav", dtype="float32")
        m = WhisperModel(os.environ.get("WHISPER", "small"), device="cpu", compute_type="int8")
        segs, _ = m.transcribe(audio, language=lang, vad_filter=True)
        oido = " ".join(s.text for s in segs)
    except Exception as e:  # noqa
        return None, f"error al revisar: {type(e).__name__} {str(e)[:120]}"
    norm = lambda s: re.sub(r"[^\w\s]", " ", s.lower()).split()
    esperado = " ".join(e["voz"] for e in g["escenas"])
    parecido = difflib.SequenceMatcher(None, norm(esperado), norm(oido)).ratio()
    return parecido, oido


# ---------------------------------------------------------------- publicar
def gql(query, variables=None):
    req = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": query, "variables": variables or {}}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "promotor/1.0",
                                          "Authorization": f"Bearer {os.environ['BUFFER_API_KEY_JR']}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    if d.get("errors"):
        raise RuntimeError(json.dumps(d["errors"])[:500])
    return d["data"]


def canal_instagram():
    for o in gql("query { account { organizations { id } } }")["account"]["organizations"]:
        for c in gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service } }", {"o": o["id"]})["channels"]:
            if c["service"] == "instagram":
                return c
    return None


def subir_publico(path, tag):
    subprocess.run(["gh", "release", "create", tag, "--repo", REPO, "--title", tag, "--notes", "Video del Promotor (JR Web Studio)"],
                   capture_output=True, text=True)
    r = subprocess.run(["gh", "release", "upload", tag, str(path), "--repo", REPO, "--clobber"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("no pude subir el video: " + r.stderr[:300])
    return f"https://github.com/{REPO}/releases/download/{tag}/{Path(path).name}"


def programar(url, g, cuando, borrador):
    canal = canal_instagram()
    if not canal:
        raise RuntimeError("no hay Instagram conectado en el Buffer de JR Web Studio")
    inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"video": {"url": url}}], "text": f"{g['caption']}\n\n{g['hashtags']}"[:2100],
           "metadata": {"instagram": {"type": "reel", "shouldShareToFeed": True}}}
    if borrador:
        inp["saveToDraft"] = True
    res = gql("""mutation($input: CreatePostInput!) { createPost(input: $input) { __typename
      ... on PostActionSuccess { post { id dueAt } } ... on MutationError { message } } }""", {"input": inp})["createPost"]
    if res.get("__typename") != "PostActionSuccess":
        raise RuntimeError(res.get("message") or str(res))
    return canal["name"], (res.get("post") or {}).get("id")


def main():
    est = leer_estado()
    hoy = dt.datetime.now(NY)
    lang = os.environ.get("IDIOMA", "auto").strip().lower()
    if lang not in ("es", "en"):
        lang = "es" if est.get("ultimo_idioma") == "en" else "en"
    pedido = os.environ.get("NICHO", "").strip().lower()
    recientes = [h.get("nicho") for h in est["hechos"][-5:]]
    opciones = [n for n in NICHOS if n["id"] not in recientes] or NICHOS
    # el tema general (cualquier negocio) sale más seguido: es el más común
    if "general" not in recientes[-2:]:
        opciones = opciones + [NICHOS[0]] * 2
    nicho = next((n for n in NICHOS if n["id"] == pedido), None) or random.Random(hoy.toordinal()).choice(opciones)
    reusar = os.environ.get("REUSAR", "").strip().lower() in ("si", "sí")
    viejo = sorted(SALIDA.glob("*.mp4")) if reusar else []
    if reusar and viejo and (SALIDA / "guion.json").exists():
        # Publicar el video de prueba que Jeff ya vio (no se hace uno nuevo)
        g = json.loads((SALIDA / "guion.json").read_text())
        lang = g.get("idioma", lang)
        nicho = next((n for n in NICHOS if n[lang][1] == g["negocio"]["nombre"]), nicho)
    else:
        reusar = False
        medir_ab(est)
        ab = elegir_ab(est)
        log(f"Prueba A/B del gancho: hoy versión {ab} · marcador {est.get('ab')}")
        g = guion_gemini(nicho, lang, est["hechos"], ab)
        if g:
            g["ab"] = ab
        else:  # guion de reserva: no cuenta para la prueba
            g = guion_reserva(nicho, lang)
    tipo, nombre, hero, sub, boton, servicios = nicho[lang]
    g["idioma"] = lang
    g["negocio"] = {"nombre": nombre, "dominio": re.sub(r"[^a-z]", "", nombre.lower()) + ".com", "color": nicho["color"],
                    "color2": nicho["color2"], "hero": hero, "sub": sub, "boton": boton, "servicios": servicios,
                    "horario": HORARIOS[lang]}
    SALIDA.mkdir(exist_ok=True)
    if reusar:
        video = viejo[0]
    else:
        (SALIDA / "guion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1))
        video = SALIDA / f"jrwebstudio-{nicho['id']}-{lang}-{hoy:%Y%m%d}.mp4"
        subprocess.run([sys.executable, str(RAIZ / "promotor" / "video.py"), str(SALIDA / "guion.json"), str(video)], check=True)

    parecido, oido = revisar_voz(video, g, lang)
    nota_voz = f"voz entendida al {parecido:.0%}" if parecido is not None else f"voz sin revisar ({oido})"
    log(nota_voz, "| oído:", (oido or "")[:600])
    (SALIDA / "textos.txt").write_text(f"{g['caption']}\n\n{g['hashtags']}\n\nRevisión de voz: {nota_voz}\nLo que se oye: {oido}\n")
    if parecido is not None and parecido < 0.80:
        avisar("Promotor: la voz no quedó clara", f"Hoy no publiqué: {nota_voz}. Revisa el video de prueba en GitHub.")
        modo = "no"
    else:
        modo = PUBLICAR

    link, post_id, hora_pub = None, None, None
    if modo in ("si", "borrador") and os.environ.get("BUFFER_API_KEY_JR"):
        hora = os.environ.get("HORA", "").strip().lower() or "auto"
        if hora in ("auto", "12:15"):  # 12:15 es lo que manda el workflow por costumbre: cuenta como automático
            hora = f"{elegir_hora(est)}:15"
            log("Horario inteligente: hoy publico a las", hora, "· marcador", est.get("horas"))
        if hora == "ahora":
            cuando = hoy + dt.timedelta(minutes=12)  # lo antes posible (Buffer pide unos minutos de margen)
        else:
            hh, mm = (int(x) for x in hora.split(":"))
            cuando = hoy.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if cuando < hoy + dt.timedelta(minutes=20):
                cuando += dt.timedelta(days=1)
        hora_pub = cuando.astimezone(NY).hour
        url = subir_publico(video, f"promotor-{hoy:%Y%m%d-%H%M}")
        canal, post_id = programar(url, g, cuando, modo == "borrador")
        link = url
        avisar("Promotor: video de JR Web Studio listo",
               f"{'Programado' if modo == 'si' else 'Borrador'} en Instagram {canal} para {cuando:%a %I:%M %p}. "
               f"Tema: {tipo} ({'español' if lang == 'es' else 'inglés'}), {nota_voz}.", url)
    else:
        avisar("Promotor: video de prueba listo",
               f"No se publicó (modo {modo}). Tema: {tipo} ({'español' if lang == 'es' else 'inglés'}), {nota_voz}.")
    est["hechos"].append({"fecha": f"{hoy:%Y-%m-%d}", "nicho": nicho["id"], "idioma": lang, "modo": modo,
                          "gancho": g["escenas"][0]["pantalla"], "voz": parecido, "video": link,
                          "ab": g.get("ab"), "hora": hora_pub if modo == "si" else None, "post_id": post_id if modo == "si" else None, "vistas": None})
    est["hechos"] = est["hechos"][-90:]
    est["ultimo_idioma"] = lang
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
