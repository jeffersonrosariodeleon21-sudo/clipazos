"""Socio - investigador: mira a fondo cada negocio antes de que Jeff le escriba.

Busca en internet con Groq (gratis, con navegador incluido) y revisa la web del negocio si la tiene:
  - si ya tiene página web propia, y qué fallas se ven en ella;
  - Instagram, Facebook, TikTok, YouTube y Yelp;
  - calificación, reseñas y qué elogian sus clientes.
Reglas: solo guarda lo que tiene prueba (una dirección que de verdad salió en la búsqueda). Lo que no se encontró se dice
"no encontramos", nunca "no tiene". El repositorio es público: aquí no se guardan críticas ni reseñas malas de nadie.
Variable: GROQ_API_KEY. No usa Claude.
"""
import json
import os
import re
import socket
import ssl
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

CLAVE = os.environ.get("GROQ_API_KEY", "").strip()
MODELOS = ("openai/gpt-oss-20b", "openai/gpt-oss-120b")  # el 20b va primero: el 120b lo usa el General y su cupo es aparte
SIN_CUPO = [False]
MAX_BUSQUEDAS = int(os.environ.get("SOCIO_MAX_BUSQUEDAS", "30") or 30)  # el cupo gratis de Groq es por día y el General también lo usa
USADAS = [0]
CELULAR = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
           "Version/18.0 Mobile/15E148 Safari/604.1")
# Páginas que no son la web propia de un negocio (redes, directorios, reservas)
NO_ES_WEB = re.compile(r"(^|\.)(facebook|instagram|threads|yelp|google|goo|tiktok|youtube|linktr|doordash|ubereats|grubhub|seamless|"
                       r"mapquest|yellowpages|bbb|nextdoor|tripadvisor|booksy|vagaro|styleseat|square|fresha|birdeye|exa|wanderboat|"
                       r"bestprosintown|tuugo|spasmap|nailmastersusa|localitybiz|atly|barbershops|mylocalbarber|shearpopularity|"
                       r"healthgrades|zocdoc|webmd|vitals|angi|thumbtack|houzz|manta|chamberofcommerce|linkedin|x|twitter|carfax|"
                       r"opentable|toasttab|clover|menupix|restaurantji|allmenus|zmenu|loc8nearme|foursquare|apple|bing|wikipedia|"
                       r"dentistry|opencare|npidb|npino|usnews|dnb|bizapedia|opencorporates|dandb|superpages|citysearch|hotfrog)\.")


def log(*a):
    print(*a, flush=True)


def _plano(t):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower())


def groq(prompt, buscar=False, modelos=MODELOS):
    """Devuelve (texto, todo lo que leyó en internet). (None, '') si no hay cupo."""
    if not CLAVE or (buscar and USADAS[0] >= MAX_BUSQUEDAS):
        SIN_CUPO[0] = True
        return None, ""
    for m in modelos:
        cuerpo = {"model": m, "temperature": 0.2 if buscar else 0.6, "max_completion_tokens": 3000, "reasoning_effort": "low",
                  "messages": [{"role": "user", "content": prompt}]}
        if buscar:
            cuerpo.update(tools=[{"type": "browser_search"}], tool_choice="required")
        else:
            cuerpo["response_format"] = {"type": "json_object"}
        for intento in range(2):
            try:
                r = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(cuerpo).encode(),
                                           headers={"Authorization": f"Bearer {CLAVE}", "Content-Type": "application/json", "User-Agent": "jr-web-studio-socio/2.0"})
                with urllib.request.urlopen(r, timeout=120) as x:
                    msj = json.loads(x.read())["choices"][0]["message"]
                USADAS[0] += bool(buscar)
                return msj.get("content") or "", json.dumps(msj.get("executed_tools") or [], ensure_ascii=False)
            except urllib.error.HTTPError as e:
                espera = float(e.headers.get("retry-after") or 20)
                log(f"[aviso] groq {m}: HTTP {e.code} (esperar {espera:.0f} s)")
                if e.code != 429 or espera > 70:
                    break
                time.sleep(espera + 2)
            except Exception as e:  # noqa
                log(f"[aviso] groq {m}: {type(e).__name__} {str(e)[:100]}")
                break
    SIN_CUPO[0] = SIN_CUPO[0] or bool(buscar)
    return None, ""


def _json(t):
    a, b = (t or "").find("{"), (t or "").rfind("}")
    try:
        j = json.loads(t[a:b + 1]) if a >= 0 else None
        return j if isinstance(j, dict) else None
    except ValueError:
        return None


def _url(v, leido, dominio=None):
    """Acepta una dirección solo si es https/http y si de verdad salió en lo que leyó la búsqueda."""
    if not isinstance(v, str) or not re.match(r"https?://[\w.-]+\.\w{2,}", v.strip()):
        return ""
    v = v.strip()
    host = (urllib.parse.urlparse(v).hostname or "").lower().removeprefix("www.")
    if dominio and not (host == dominio or host.endswith("." + dominio)):
        return ""
    camino = urllib.parse.urlparse(v).path.strip("/").split("/")[0].lower() if dominio else ""
    if dominio and not camino:
        return ""  # la portada de Instagram no es el perfil de nadie
    texto = leido.lower()
    return v[:300] if host in texto and (not camino or camino in texto) else ""


# ---------------------------------------------------------------- Su página web (se revisa de verdad, sin IA)
def no_existe(host):
    """True solo si el dominio (con y sin www) no existe, según el DNS público de Google. En la duda, False."""
    host = host.removeprefix("www.")
    for h in (host, "www." + host):
        try:
            with urllib.request.urlopen(f"https://dns.google/resolve?name={urllib.parse.quote(h)}&type=A", timeout=15) as r:
                if json.loads(r.read()).get("Status") != 3:  # 3 = no existe
                    return False
        except Exception:
            return False
    return True


def es_su_dominio(host, nombre):
    """El dominio se parece al nombre del negocio (para no culparlo de la web de otro)."""
    h = _plano(host.removeprefix("www.").rsplit(".", 1)[0])
    palabras = [_plano(p) for p in re.findall(r"[\w']{3,}", nombre)]
    juntas = sum(len(p) for p in palabras if p and p in h)
    return _plano(nombre) in h or (len(h) > 0 and juntas >= 0.6 * len(h))


def revisar_web(url, c):
    """Abre la página como un celular. Devuelve {'url', 'suya', 'fallas': [clave...]} o None si no se pudo mirar."""
    url = url if "://" in url else "http://" + url
    fallas, html, final = [], "", url
    for intento in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": CELULAR, "Accept-Language": "en-US,en"}), timeout=25) as r:
                html, final = r.read(1_500_000).decode("utf-8", "replace"), r.geturl()
            break
        except urllib.error.HTTPError as e:
            return None  # 403, 404, 429, 5xx: muchas páginas contestan así a los robots; no se puede afirmar nada
        except (urllib.error.URLError, socket.timeout, ssl.SSLError, OSError) as e:
            razon = str(getattr(e, "reason", e))
            host = urllib.parse.urlparse(url).hostname or ""
            if es_su_dominio(host, c["nombre"]) and no_existe(host):
                return {"url": url, "suya": None, "fallas": ["web_rota"]}
            if "CERTIFICATE" in razon.upper() and url.startswith("https://"):
                fallas.append("web_insegura")
                url = "http://" + url[8:]
                continue
            return None
    if not html:
        return None
    if re.search(r"(domain (name )?is (for sale|parked)|buy this domain|this domain may be for sale)", html, re.I):
        return {"url": final, "suya": None, "fallas": ["web_rota"]} if es_su_dominio(urllib.parse.urlparse(url).hostname or "", c["nombre"]) else None
    plano = _plano(re.sub(r"<[^>]+>", " ", html))
    tel = re.sub(r"\D", "", c.get("telefono") or "")[-10:]
    palabras = [p for p in re.findall(r"\w{4,}", c["nombre"].lower()) if p not in ("salon", "shop", "nails", "barber", "service", "center", "dental")]
    suya = bool(tel and tel in plano) or _plano(c["nombre"]) in plano or (bool(palabras) and all(_plano(p) in plano for p in palabras[:3]))
    if final.startswith("http://") and "web_insegura" not in fallas:
        fallas.append("web_insegura")
    if not re.search(r"<meta[^>]+name=[\"']?viewport", html, re.I):
        fallas.append("web_celular")
    if not re.search(r"<meta[^>]+name=[\"']?description[\"']?[^>]+content=[\"'][^\"']{20,}", html, re.I) and \
       not re.search(r"<meta[^>]+content=[\"'][^\"']{20,}[\"'][^>]+name=[\"']?description", html, re.I):
        fallas.append("web_google")
    if len(html) > 3000 and not re.search(r"href=[\"']?\s*(tel:|sms:|https?://(wa\.me|api\.whatsapp))", html, re.I):
        fallas.append("web_llamar")
    anios = [int(a) for a in re.findall(r"(?:©|&copy;|copyright)[^<]{0,40}?(20[0-2]\d)", html, re.I)]
    if anios and max(anios) <= datetime.now().year - 3:
        fallas.append("web_vieja")
    return {"url": final[:300], "suya": suya, "fallas": fallas}


# ---------------------------------------------------------------- Investigación completa
HALLAZGOS = {  # clave: (español, inglés). En orden de importancia.
    "sin_web": ("No encontramos una página web propia: quien los busca termina en páginas de otros.",
                "We couldn't find a website of your own: people who look you up end up on other companies' pages."),
    "web_rota": ("La página web que aparece en internet no abre.", "The website listed online doesn't open."),
    "web_celular": ("Su página no está adaptada al celular: hay que hacer zoom para leerla.",
                    "The website isn't set up for phones: visitors have to zoom in to read it."),
    "web_insegura": ("El navegador puede marcar su página como \"no segura\" (le falta el candado https).",
                     "Browsers may flag the website as \"not secure\" (it's missing the https padlock)."),
    "web_llamar": ("En su página no encontramos un botón para llamar o escribir con un toque.",
                   "We couldn't find a tap-to-call or message button on the website."),
    "web_google": ("A su página le falta la descripción que Google muestra debajo del nombre.",
                   "The website is missing the description Google shows under its name."),
    "web_vieja": ("El pie de su página tiene un año viejo, y eso hace dudar si sigue abierto.",
                  "The footer shows an old year, which can make people wonder if the business is still open."),
    "ig_sin_link": ("En su Instagram no encontramos un enlace para reservar o ver sus servicios.",
                    "We couldn't find a link on the Instagram profile to book or see services."),
    "sin_ig": ("No encontramos su Instagram al buscarlos por su nombre.", "We couldn't find an Instagram profile when searching by name."),
    "sin_videos": ("No encontramos videos de su trabajo en TikTok ni en YouTube.", "We couldn't find videos of the work on TikTok or YouTube."),
    "sin_horario": ("No encontramos su horario con facilidad.", "We couldn't easily find the opening hours."),
}
ORDEN = list(HALLAZGOS)

# Guiones específicos por tipo de negocio
GUIONES = {
    "roofing": ("Soy Jefferson de JR Web Studio. Veo que es una empresa de techos en NJ. Hago páginas web para roofers y ayudo a que los clientes los encuentren cuando buscan 'roofing company near me'. ¿Quieres que revise gratis cómo se ve tu web?",
                "Soy Jefferson de JR Web Studio. Veo que es una empresa de techos en NJ. Hago páginas web para roofers y ayudo a que los clientes los encuentren cuando buscan 'empresa de techos cerca de mí'. ¿Quieres que revise gratis cómo se ve tu web?"),
    "mudanzas": ("Soy Jefferson de JR Web Studio. Veo que es una empresa de mudanzas en NJ. Hago páginas web para mudanzas y ayudo a que los clientes te encuentren cuando buscan 'moving company near me'. ¿Quieres que revise gratis cómo se ve tu web?",
                "Soy Jefferson de JR Web Studio. Veo que es una empresa de mudanzas en NJ. Hago páginas web para mudanzas y ayudo a que los clientes te encuentren cuando buscan 'empresa de mudanzas cerca de mí'. ¿Quieres que revise gratis cómo se ve tu web?"),
    "taller": ("Soy Jefferson de JR Web Studio. Veo que es un taller en NJ. Hago páginas web para talleres y ayudo a que los clientes te encuentren cuando buscan 'auto repair near me'. ¿Quieres que revise gratis cómo se ve tu web?",
               "Soy Jefferson de JR Web Studio. Veo que es un taller en NJ. Hago páginas web para talleres y ayudo a que los clientes te encuentren cuando buscan 'taller mecánico cerca de mí'. ¿Quieres que revise gratis cómo se ve tu web?"),
}


def _frase(t, idioma):
    """Elogio usable dentro de una oración: 2 a 6 palabras, empieza con artículo y en su idioma."""
    if not isinstance(t, str) or not 2 <= len(t.split()) <= 6 or not re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ,' -]+", t.strip()):
        return False
    return bool(re.match(r"(el|la|los|las|su|sus) " if idioma == "es" else r"(the|their|your) ", t.strip(), re.I))


def investigar(c):
    """Llena la ficha 'c'. Devuelve 'sin_web', 'con_fallas', 'web_bien', 'cerrado' o None (no se pudo investigar)."""
    donde = f"{c.get('direccion', '')} {c.get('pueblo', '')}".strip()
    base = f"\"{c['nombre']}\" ({str(c.get('tipo', '')).replace('_', ' ')}), {donde}, New Jersey, phone {c.get('telefono') or 'unknown'}"
    t, leido = groq(f"""Research this local business on the web: {base}.
Find: its OWN website (own domain, not a directory or booking app), Instagram, Facebook, TikTok, YouTube; its star rating and
number of reviews (Google, Yelp or a review site) and what customers praise; whether opening hours are easy to find; if it closed for good (only if a page says "permanently closed"; "closed now" just means outside opening hours).
Also: if you find its Instagram, whether the profile shows a link in the bio, and whether it has videos on TikTok or YouTube.
Be economical: at most 3 searches and open at most 2 pages.
Make sure it is the same business (same town, address or phone). Use only what you saw on pages; use null when not found. Do not guess.
Reply ONLY JSON: {{"website": url|null, "instagram": url|null, "facebook": url|null, "tiktok": url|null, "youtube": url|null,
"rating": number|null, "reviews": number|null, "rating_source": url|null, "praise": [{{"en": "what customers praise, as a noun phrase of 2-5 words in English, e.g. the friendly staff", "es": "the same in Spanish, e.g. el trato amable"}}] (max 3, [] if none), "hours_found": true|false, "instagram_link_in_bio": true|false|null, "has_videos": true|false|null,
"permanently_closed": true|false}}""", buscar=True)
    j = _json(t)
    if not j or not leido:
        return None
    if j.get("permanently_closed") is True and re.search(r"permanently closed|closed permanently|cerrado permanentemente", leido, re.I):
        return "cerrado"
    c["investigado"] = f"{datetime.now():%Y-%m-%d}"
    for red, dom in (("instagram", "instagram.com"), ("facebook", "facebook.com"), ("tiktok", "tiktok.com"), ("youtube", "youtube.com")):
        c[red] = _url(j.get(red), leido, dom) or (c.get("redes") if dom in str(c.get("redes")) and str(c.get("redes")).startswith("http") else "") or ""
    fuente = _url(j.get("rating_source"), leido)
    nota, n = j.get("rating"), j.get("reviews")
    if fuente and isinstance(nota, (int, float)) and 1 <= nota <= 5 and str(nota).rstrip("0").rstrip(".") in leido:
        c["calificacion"] = round(float(nota), 1)
        c["resenas"] = int(n) if isinstance(n, (int, float)) and str(int(n)) in leido else None
        c["fuente_resenas"] = fuente
    c["elogios"], c["elogios_en"] = [], []
    for x in (j.get("praise") or [])[:3]:
        if isinstance(x, dict) and _frase(x.get("en"), "en") and _frase(x.get("es"), "es"):
            c["elogios"].append(x["es"].strip().lower())
            c["elogios_en"].append(x["en"].strip().lower())

    fallas, web = [], str(j.get("website") or "")
    host = (urllib.parse.urlparse(web if "://" in web else "http://" + web).hostname or "").lower() if web else ""
    # Lo que Jeff ya tenía anotado también puede ser su web (o el dominio de su email)
    if not host or NO_ES_WEB.search("." + host):
        host, web = "", ""
        r = str(c.get("redes") or "")
        m = re.match(r"(?:https?://)?(?:[^@\s/]+@)?([\w-]+(?:\.[\w-]+)+)", r)
        if m and "@" not in r and not NO_ES_WEB.search("." + m.group(1).lower()):
            web, host = r, m.group(1).lower()
        else:
            host = ""
    elif host not in leido.lower():
        if es_su_dominio(host, c["nombre"]):
            return None  # quizá sí es su web, pero no salió en la búsqueda: mejor no afirmar nada
        host = ""  # la IA dio una dirección que no salió en la búsqueda: no se cree
    rev = revisar_web(web, c) if host else None
    if rev and rev["suya"] is not False:
        c["web"], fallas = rev["url"], list(rev["fallas"])
        estado = "con_fallas" if "web_rota" in fallas or len(fallas) >= 2 else "web_bien"
    elif host and not rev:
        c["web"], estado = web[:300], "web_bien"  # tiene web pero no nos dejó mirarla: no se le dice nada
    elif host and rev and rev["suya"] is False:
        if es_su_dominio(host, c["nombre"]):
            return None  # se parece a la suya pero no se pudo comprobar: mejor no afirmar nada
        c["web"], fallas, estado = "", ["sin_web"], "sin_web"  # era la web de otro negocio
    else:
        c["web"], fallas, estado = "", ["sin_web"], "sin_web"
    if estado == "web_bien":
        return estado

    if c["instagram"]:
        if j.get("instagram_link_in_bio") is False and "instagram.com" in leido.lower():
            fallas.append("ig_sin_link")
    else:
        fallas.append("sin_ig")
    if not c["tiktok"] and not c["youtube"] and j.get("has_videos") is not True:
        fallas.append("sin_videos")
    if j.get("hours_found") is False:
        fallas.append("sin_horario")
    c["fallas"] = sorted(set(fallas), key=ORDEN.index)
    c["hallazgos"] = [{"es": HALLAZGOS[f][0], "en": HALLAZGOS[f][1]} for f in c["fallas"]]
    return estado


# ---------------------------------------------------------------- El mensaje
# Se arma con frases fijas y datos comprobados: la IA ya no lo escribe, porque cambiaba los números y exageraba.
GANCHO = {
    "sin_web": ("Los busqué en internet y no encontré una página suya, así que quien los busca termina en la página de otros.",
                "I looked you up online and couldn't find a website of your own, so people searching for you end up on someone else's page."),
    "web_rota": ("Intenté entrar a su página web y no abre, así que quien los busca se queda sin verlos.",
                 "I tried to visit your website and it doesn't open, so people who look you up can't see what you do."),
    "web_celular": ("Entré a su página desde el celular y cuesta leerla, y por ahí llega casi todo el mundo hoy.",
                    "I opened your website on my phone and it's hard to read, and that's how most people visit today."),
    "web_insegura": ("Entré a su página y el navegador puede marcarla como \"no segura\", y eso espanta a cualquiera.",
                     "I visited your website and browsers can flag it as \"not secure\", which scares people away."),
    "web_llamar": ("Entré a su página y no encontré cómo llamarles con un toque desde el celular.",
                   "I visited your website and couldn't find a way to call you with one tap from my phone."),
    "web_google": ("Vi que a su página le falta la descripción que Google muestra debajo del nombre.",
                   "I noticed your website is missing the description Google shows under its name."),
    "web_vieja": ("Entré a su página y muestra un año viejo, y más de uno puede pensar que ya cerraron.",
                  "I visited your website and it shows an old year, so some people may think you've closed."),
}
NUM = {2: ("dos detalles más", "two more things"), 3: ("tres detalles más", "three more things"), 4: ("cuatro detalles más", "four more things"),
       5: ("cinco detalles más", "five more things"), 6: ("seis detalles más", "six more things")}


def mensajes(c):
    """(inglés, español)."""
    n, f = c["nombre"], c.get("fallas") or []
    
    # Inferir tipo de negocio si no está explícito
    tipo = c.get("tipo", "").lower()
    if not tipo:
        nombre = c.get("nombre", "").lower()
        if "roof" in nombre or "techo" in nombre:
            tipo = "roofing"
        elif "mudanza" in nombre or "moving" in nombre:
            tipo = "mudanzas"
        elif "taller" in nombre or "mecanico" in nombre:
            tipo = "taller"

    es = [f"¡Hola, {n}! Soy Jefferson, de JR Web Studio, aquí en New Jersey."]
    en = [f"Hi {n}! I'm Jefferson from JR Web Studio, here in New Jersey."]

    # Script específico por tipo de negocio
    if tipo in GUIONES:
        es.append(GUIONES[tipo][0])
        en.append(GUIONES[tipo][1])
        return " ".join(en), " ".join(es)

    if c.get("elogios") and (c.get("calificacion") or 0) >= 4.3:
        es.append(f"Sus clientes hablan muy bien de {c['elogios'][0]}.".replace(" de el ", " del "))
        en.append(f"Your customers speak highly of {c['elogios_en'][0]}.")
    elif (c.get("calificacion") or 0) >= 4.3:
        es.append("Vi que sus clientes los califican muy bien.")
        en.append("I saw that your customers rate you really well.")
    g = next((x for x in f if x in GANCHO), None)
    if not g:
        es.append("Hago páginas web para negocios locales. ¿Les gustaría que revise gratis cómo se ve su negocio en internet?")
        en.append("I build websites for local businesses. Would you like a free check of how your business looks online?")
        return " ".join(en), " ".join(es)
    es.append(GANCHO[g][0])
    en.append(GANCHO[g][1])
    mas = NUM.get(len(f) - 1)
    es.append(f"Anoté {mas[0]} que se arreglan fácil. ¿Se los mando? Es gratis y sin compromiso." if mas else "Tengo una idea para arreglarlo. ¿Se la mando? Es gratis y sin compromiso.")
    en.append(f"I wrote down {mas[1]} that are easy to fix. Want me to send them? It's free, no strings attached." if mas else "I have an idea to fix it. Want me to send it? It's free, no strings attached.")
    return " ".join(en), " ".join(es)
