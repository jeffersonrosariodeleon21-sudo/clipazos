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
    {"id": "clinica_dental", "color": CIAN, "color2": VERDE,
     "es": ("clínica dental", "Sonrisa Sana", "Tu sonrisa en las mejores manos", "Reserva tu cita dental en segundos", "Reservar cita",
            ["Limpieza dental", "Blanqueamiento", "Ortodoncia"]),
     "en": ("dental clinic", "Bright Smile Dental", "Your smile in expert hands", "Book your dental visit in seconds", "Book appointment",
            ["Dental cleaning", "Whitening", "Orthodontics"])},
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
    {"id": "mudanzas", "color": NARANJA, "color2": AZUL,
     "es": ("empresa de mudanzas", "Nova Moving", "Mudanzas seguras y sin estrés", "Cotiza tu mudanza local en minutos", "Cotizar gratis",
            ["Mudanzas locales", "Embalaje pro", "Carga pesada"]),
     "en": ("moving company", "Nova Moving", "Safe, stress-free moving", "Get your local moving quote in minutes", "Free quote",
            ["Local moving", "Pro packing", "Heavy lifting"])},
    {"id": "remodelacion", "color": AZUL, "color2": NARANJA,
     "es": ("empresa de remodelación", "Apex Remodeling", "Transformamos tu hogar o negocio", "Pide tu estimado gratis en línea", "Pedir estimado",
            ["Cocinas y baños", "Pintura y pisos", "Remodelación total"]),
     "en": ("remodeling contractor", "Apex Remodeling", "Transforming homes and businesses", "Request your free estimate online", "Free estimate",
            ["Kitchen & bath", "Flooring & paint", "Full renovation"])},
]
HORARIOS = {"es": "9:00 AM – 7:00 PM", "en": "9:00 AM – 7:00 PM"}

# Caso real: la web que JR Web Studio le hizo a De Leon Document Solutions (Bloomfield, NJ). Jeff pidió (20 dic 2026)
# mostrarla como ejemplo y darle promoción al negocio en el mismo video. Sus precios NUNCA se dicen (los da ella).
CASO = {"id": "caso-deleon", "color": AZUL, "color2": CIAN, "real": True, "dominio": "deleondocumentsolutions.net",
        "lugar": "Bloomfield, NJ",
        "es": ("multiservicios", "De Leon Document Solutions", "Notaría, traducciones y taxes", "En Bloomfield, NJ · Hablamos español",
               "Escríbenos", ["Notary public", "Traducciones", "Taxes", "Envíos y FedEx"]),
        "en": ("multiservice", "De Leon Document Solutions", "Notary, translations & taxes", "Bloomfield, NJ · Se habla español",
               "Message us", ["Notary public", "Translations", "Tax prep", "Money transfers & FedEx"])}
CASO_CADA = int(os.environ.get("CASO_CADA", "7") or 7)  # 1 video de caso real cada tantos videos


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
    p = f"""Escribe el guion de un reel de Instagram de 28-35 segundos para JR Web Studio, una agencia que crea páginas web modernas, rápidas y optimizadas para negocios locales de New Jersey (puedes mencionar New Jersey o North Jersey). Este video le habla directamente a dueños de un/una {tipo} que pierden clientes por no tener una presencia online profesional.
Idioma: SOLO {'español' if lang == 'es' else 'inglés'} ({ESTILOS[lang]}). No mezcles idiomas.
Estructura FIJA de 6 escenas, en este orden exacto de "tipo": gancho, antes, construye, telefono, lista, cta.
- gancho: frase poderosa que detenga el scroll enfocada en el dolor de perder clientes (máx 8 palabras en pantalla). ESTILO DEL GANCHO (prueba A/B, versión {ab}): {GANCHOS_AB[ab]}. Distinto a estos ganchos ya usados: {usados or 'ninguno'}.
- antes: muestra cómo los clientes buscan en Google hoy, encuentran un negocio sin web, sin fotos ni horarios claros, y se van con la competencia directa.
- construye: presenta la solución de JR Web Studio, una página web moderna, elegante y diseñada exclusivamente para su tipo de negocio.
- telefono: muestra cómo sus clientes podrán cotizar, ver el menú o reservar citas de forma inmediata desde el celular a cualquier hora.
- lista: exactamente 4 "items" cortos y contundentes (máx 4 palabras cada uno) con beneficios clave (ej. Diseño exclusivo, Optimizado para Google, Botón de WhatsApp, Reservas directas).
- cta: llamado a la acción irresistible y directo para dueños de negocios locales: invítalos a pedir una auditoría gratuita de su ficha comercial y presencia en Google enviando un mensaje directo (DM) a JR Web Studio con la palabra AUDITORIA para descubrir qué corregir y captar más clientes. "pantalla" vacío.
Reglas: "pantalla" máx 7 palabras; marca 1 palabra clave con *asteriscos*. "voz" de 12 a 22 palabras, oraciones cortas, persuasivas y enfocadas en conversión, sin emojis, sin símbolos raros. NO inventes precios exactos ni porcentajes exagerados. NO menciones otras marcas fuera de Google, Instagram y WhatsApp.
Además: "caption" (copy persuasivo de 2-3 líneas destacando el impacto local + llamado urgente a enviar un DM con la palabra AUDITORIA para recibir su auditoría gratuita de ficha comercial, en el mismo idioma) y "hashtags" (8 hashtags profesionales de negocios y diseño web; puedes incluir #newjersey o #njbusiness).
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


def guion_caso(lang, hechos):
    """Video de caso real: muestra la web de De Leon Document Solutions y le da promoción al negocio."""
    n = CASO[lang]
    p = f"""Escribe el guion de un reel de Instagram de 28-35 segundos para JR Web Studio (agencia de páginas web para negocios de New Jersey).
Es un CASO REAL: JR Web Studio le hizo la página web a "{n[1]}" ({CASO['dominio']}), un negocio de multiservicios en {CASO['lugar']}
(notary public, traducciones, preparación de taxes, envíos de dinero y FedEx; se habla español). El video hace DOS cosas a la vez:
1) le da promoción a {n[1]}: invita a la gente de Bloomfield y alrededores a usar sus servicios y visitar su web;
2) muestra que JR Web Studio hace webs así para cualquier negocio.
Idioma: SOLO {'español' if lang == 'es' else 'inglés'} ({ESTILOS[lang]}). No mezcles idiomas.
Estructura FIJA de 6 escenas, en este orden exacto de "tipo": gancho, antes, construye, telefono, lista, cta.
- gancho: presenta el caso real con orgullo (máx 8 palabras en pantalla), ej. "Esta web la hicimos para un negocio real".
- antes: antes el negocio no tenía página web propia (sin hablar mal del negocio).
- construye: JR Web Studio le creó su web moderna: {CASO['dominio']}.
- telefono: sus clientes ven los servicios y le escriben por WhatsApp desde el celular.
- lista: exactamente 4 "items" con SUS servicios (máx 4 palabras cada uno): notary public, traducciones, taxes, envíos/FedEx.
- cta: primero la promoción del negocio ("¿Necesitas notario, taxes o traducciones en Bloomfield? Visita {n[1]}."), luego
  invitación directa a pedir su auditoría gratuita de ficha comercial y presencia online escribiendo por DM a JR Web Studio. "pantalla" vacío.
Reglas: NUNCA digas precios del negocio ni inventes reseñas, números o premios. "pantalla" máx 7 palabras; marca 1 palabra clave con
*asteriscos*. "voz" de 12 a 24 palabras, oraciones cortas, sin emojis ni símbolos raros.
Además: "caption" (2-3 líneas: promoción de {n[1]} con su web {CASO['dominio']} y su Instagram @deleondocumentsolutions, y luego
la invitación urgente a pedir su auditoría gratuita de ficha comercial a JR Web Studio enviando un DM) y "hashtags" (8, incluye #bloomfieldnj y #newjersey).
Responde SOLO JSON: {{"escenas": [{{"tipo": "...", "pantalla": "...", "voz": "...", "items": [...]}}], "caption": "...", "hashtags": "..."}}"""
    t = gemini(p)
    try:
        j = json.loads(t[t.find("{"):t.rfind("}") + 1])
        if [e.get("tipo") for e in j["escenas"]] == ["gancho", "antes", "construye", "telefono", "lista", "cta"] \
                and len(j["escenas"][4].get("items", [])) >= 3 and not re.search(r"\$\s?\d", json.dumps(j)):
            for e in j["escenas"]:
                e["voz"] = re.sub(r"[^\w\s¿?¡!.,'’:;@/-]", "", e.get("voz", ""), flags=re.U).strip()
            if all(5 <= len(e["voz"].split()) <= 28 for e in j["escenas"]):
                j["escenas"][5]["pantalla"] = ""
                return j
    except Exception:  # noqa
        pass
    log("guion del caso real: uso el de reserva")
    if lang == "es":
        return {"escenas": [
            {"tipo": "gancho", "pantalla": "Esta web es de un negocio *real*", "voz": "Esta página web la hicimos para un negocio real de Bloomfield, New Jersey."},
            {"tipo": "antes", "pantalla": "Antes: *sin* página web", "voz": "Antes, sus clientes solo podían encontrarlos por recomendación o en redes sociales."},
            {"tipo": "construye", "pantalla": "Ahora tienen su *web*", "voz": "JR Web Studio le creó su página moderna: de leon document solutions punto net."},
            {"tipo": "telefono", "pantalla": "Te escriben por *WhatsApp*", "voz": "Ahora sus clientes ven todos sus servicios y les escriben por WhatsApp desde el celular."},
            {"tipo": "lista", "pantalla": "Sus *servicios*", "items": ["Notary public", "Traducciones", "Taxes", "Envíos y FedEx"], "voz": "Notario público, traducciones, taxes, envíos de dinero y FedEx, todo en un mismo lugar."},
            {"tipo": "cta", "pantalla": "", "voz": "¿Necesitas notario o taxes en Bloomfield? Visita De Leon Document Solutions. ¿Quieres más clientes? Escríbenos por DM para tu auditoría comercial gratuita."}],
            "caption": "📍 ¿Necesitas notario, traducciones, taxes, envíos de dinero o FedEx en Bloomfield, NJ? Visita De Leon Document Solutions 👉 deleondocumentsolutions.net · @deleondocumentsolutions\n\n¿Quieres saber cómo aparece tu negocio local en Google? Envíanos 'AUDITORIA' por DM y auditamos tu ficha comercial gratis 📩",
            "hashtags": "#bloomfieldnj #newjersey #notarypublic #taxes #negocioslocales #paginaweb #diseñoweb #jrwebstudio"}
    return {"escenas": [
        {"tipo": "gancho", "pantalla": "We built this for a *real* business", "voz": "We built this website for a real local business in Bloomfield, New Jersey."},
        {"tipo": "antes", "pantalla": "Before: *no* website", "voz": "Before, customers could only find them through word of mouth or social media."},
        {"tipo": "construye", "pantalla": "Now they're *online*", "voz": "JR Web Studio built their modern website: de leon document solutions dot net."},
        {"tipo": "telefono", "pantalla": "Customers message on *WhatsApp*", "voz": "Now customers see every service and message them on WhatsApp right from their phone."},
        {"tipo": "lista", "pantalla": "Their *services*", "items": ["Notary public", "Translations", "Tax prep", "Money transfers & FedEx"], "voz": "Notary public, translations, tax preparation, money transfers and FedEx, all in one place."},
        {"tipo": "cta", "pantalla": "", "voz": "Need a notary or tax help in Bloomfield? Visit De Leon Document Solutions. Want more clients? Send us a DM for your free business listing audit."}],
        "caption": "📍 Need a notary, translations, tax prep, money transfers or FedEx in Bloomfield, NJ? Visit De Leon Document Solutions 👉 deleondocumentsolutions.net · @deleondocumentsolutions\n\nWant to know how your local business appears on Google? DM us 'AUDIT' for your free business listing audit today 📩",
        "hashtags": "#bloomfieldnj #newjersey #notarypublic #taxprep #smallbusiness #webdesign #localbusiness #jrwebstudio"}


def guion_reserva(nicho, lang):
    tipo = nicho[lang][0]
    if lang == "es":
        return {"escenas": [
            {"tipo": "gancho", "pantalla": f"¿Tu {tipo} *pierde* clientes sin web?", "voz": f"¿Tu {tipo} está perdiendo clientes todos los días por no tener una página web profesional?"},
            {"tipo": "antes", "pantalla": "La competencia te *gana* en Google", "voz": "Hoy la gente busca en Google y elige al que tiene mejor presencia. Si no te ven online, simplemente no existes."},
            {"tipo": "construye", "pantalla": "Tu web moderna y *profesional*", "voz": "Con JR Web Studio transformamos tu negocio con una página moderna, rápida y diseñada para vender más."},
            {"tipo": "telefono", "pantalla": "Ventas y reservas *24/7*", "voz": "Tus clientes podrán reservar, cotizar o comprar directamente desde su celular, a cualquier hora del día."},
            {"tipo": "lista", "pantalla": "Todo lo que *necesitas*", "items": ["Diseño web exclusivo", "Aparece en Google", "Botón de WhatsApp", "Reservas automáticas"], "voz": "Diseño web exclusivo, apareces en Google, botón de WhatsApp y reservas automáticas listas para ti."},
            {"tipo": "cta", "pantalla": "", "voz": "¿Quieres saber cómo ven tu negocio en Google? Escríbenos un mensaje directo para recibir tu auditoría gratuita de ficha comercial."}],
            "caption": f"¿Tu {tipo} aparece bien en Google cuando los clientes buscan cerca? Escríbenos 'AUDITORIA' por mensaje directo y analizamos tu ficha comercial gratis 📩",
            "hashtags": "#negocioslocales #paginaweb #emprendedores #pequeñosnegocios #diseñoweb #marketingdigital #ventasonline #jrwebstudio"}
    return {"escenas": [
        {"tipo": "gancho", "pantalla": f"Is your {tipo} *losing* clients?", "voz": f"Is your {tipo} losing customers every single day just because you don't have a professional website?"},
        {"tipo": "antes", "pantalla": "Competitors win on *Google*", "voz": "Today people search online and choose the business with the best presence. If they can't find you, they go to your competitor."},
        {"tipo": "construye", "pantalla": "A modern web built for *growth*", "voz": "With JR Web Studio we elevate your business with a fast, modern website tailored to attract and convert more clients."},
        {"tipo": "telefono", "pantalla": "Bookings & sales *24/7*", "voz": "Your customers can easily book, order, or contact you straight from their phones, anytime they want."},
        {"tipo": "lista", "pantalla": "Everything you *need*", "items": ["Custom web design", "Google optimization", "WhatsApp button", "Direct bookings"], "voz": "Custom web design, Google optimization, a WhatsApp button, and direct bookings ready to go."},
        {"tipo": "cta", "pantalla": "", "voz": "Want to know how local customers see you on Google? Send us a direct message to claim your free business listing audit."}],
        "caption": f"Is your {tipo} showing up properly when local customers search on Google? DM us 'AUDIT' to get your free business listing audit today 📩",
        "hashtags": "#smallbusiness #webdesign #websitedesign #localbusiness #businessgrowth #entrepreneur #digitalpresence #jrwebstudio"}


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
    # Caso real (De Leon Document Solutions): si Jeff lo pide (NICHO=caso) o toca según CASO_CADA
    hubo_caso = any(h.get("nicho") == CASO["id"] for h in est["hechos"][-CASO_CADA:])
    if pedido in ("caso", "deleon", CASO["id"]) or (not pedido and not hubo_caso):
        nicho = CASO
    reusar = os.environ.get("REUSAR", "").strip().lower() in ("si", "sí")
    viejo = sorted(SALIDA.glob("*.mp4")) if reusar else []
    if reusar and viejo and (SALIDA / "guion.json").exists():
        # Publicar el video de prueba que Jeff ya vio (no se hace uno nuevo)
        g = json.loads((SALIDA / "guion.json").read_text())
        lang = g.get("idioma", lang)
        nicho = next((n for n in NICHOS + [CASO] if n[lang][1] == g["negocio"]["nombre"]), nicho)
    else:
        reusar = False
        medir_ab(est)
        ab = elegir_ab(est)
        log(f"Prueba A/B del gancho: hoy versión {ab} · marcador {est.get('ab')}")
        if nicho is CASO:
            g = guion_caso(lang, est["hechos"])  # no cuenta para la prueba A/B
        else:
            g = guion_gemini(nicho, lang, est["hechos"], ab)
            if g:
                g["ab"] = ab
            else:  # guion de reserva: no cuenta para la prueba
                g = guion_reserva(nicho, lang)
    tipo, nombre, hero, sub, boton, servicios = nicho[lang]
    g["idioma"] = lang
    g["negocio"] = {"nombre": nombre, "dominio": nicho.get("dominio") or re.sub(r"[^a-z]", "", nombre.lower()) + ".com",
                    "real": bool(nicho.get("real")), "color": nicho["color"],
                    "color2": nicho["color2"], "hero": hero, "sub": sub, "boton": boton, "servicios": servicios,
                    "horario": ("Por WhatsApp" if lang == "es" else "Via WhatsApp") if nicho.get("real") else HORARIOS[lang]}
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
