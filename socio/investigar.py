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
MODELOS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
MAX_BUSQUEDAS = int(os.environ.get("SOCIO_MAX_BUSQUEDAS", "45") or 45)  # Groq gratis deja unas 100 al día y el General también usa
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
        return None, ""
    for m in modelos:
        cuerpo = {"model": m, "temperature": 0.2 if buscar else 0.6, "max_completion_tokens": 3000, "reasoning_effort": "low",
                  "messages": [{"role": "user", "content": prompt}]}
        if buscar:
            cuerpo.update(tools=[{"type": "browser_search"}], tool_choice="required")
        else:
            cuerpo["response_format"] = {"type": "json_object"}
        for intento in range(2):
            USADAS[0] += bool(buscar)
            try:
                r = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(cuerpo).encode(),
                                           headers={"Authorization": f"Bearer {CLAVE}", "Content-Type": "application/json", "User-Agent": "jr-web-studio-socio/2.0"})
                with urllib.request.urlopen(r, timeout=120) as x:
                    msj = json.loads(x.read())["choices"][0]["message"]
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
            if e.code in (404, 410):
                return {"url": url, "suya": None, "fallas": ["web_rota"]}
            return None  # 403, 429, 5xx: puede ser que no quiera robots; no se puede afirmar nada
        except (urllib.error.URLError, socket.timeout, ssl.SSLError, OSError) as e:
            razon = str(getattr(e, "reason", e))
            if "Name or service not known" in razon or "No address associated" in razon:
                return {"url": url, "suya": None, "fallas": ["web_rota"]}
            if "CERTIFICATE" in razon.upper() and url.startswith("https://"):
                fallas.append("web_insegura")
                url = "http://" + url[8:]
                continue
            return None
    if not html:
        return None
    if re.search(r"(domain (name )?is (for sale|parked)|buy this domain|this domain may be for sale)", html, re.I):
        return {"url": final, "suya": None, "fallas": ["web_rota"]}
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


def investigar(c):
    """Llena la ficha 'c'. Devuelve 'sin_web', 'con_fallas', 'web_bien', 'cerrado' o None (no se pudo investigar)."""
    donde = f"{c.get('direccion', '')} {c.get('pueblo', '')}".strip()
    base = f"\"{c['nombre']}\" ({str(c.get('tipo', '')).replace('_', ' ')}), {donde}, New Jersey, phone {c.get('telefono') or 'unknown'}"
    t, leido = groq(f"""Research this local business on the web: {base}.
Find: its OWN website (own domain, not a directory or booking app), Instagram, Facebook, TikTok, YouTube; its star rating and
number of reviews (Google, Yelp or a review site) and what customers praise; whether opening hours are easy to find; if it closed for good.
Make sure it is the same business (same town, address or phone). Use only what you saw on pages; use null when not found. Do not guess.
Reply ONLY JSON: {{"website": url|null, "instagram": url|null, "facebook": url|null, "tiktok": url|null, "youtube": url|null,
"rating": number|null, "reviews": number|null, "rating_source": url|null, "praise": ["max 8 words each, max 3"], "hours_found": true|false,
"permanently_closed": true|false}}""", buscar=True)
    j = _json(t)
    if not j or not leido:
        return None
    if j.get("permanently_closed") is True:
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
    c["elogios"] = [str(x)[:90] for x in (j.get("praise") or []) if isinstance(x, str) and x.strip()][:3] if leido else []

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
        host = ""  # la IA dio una dirección que no salió en la búsqueda: no se cree
    rev = revisar_web(web, c) if host else None
    if rev and rev["suya"] is not False:
        c["web"], fallas = rev["url"], list(rev["fallas"])
        estado = "con_fallas" if "web_rota" in fallas or len(fallas) >= 2 else "web_bien"
    elif host and not rev:
        c["web"], estado = web[:300], "web_bien"  # tiene web pero no nos dejó mirarla: no se le dice nada
    elif host and rev and rev["suya"] is False:
        return None  # apareció una web que quizá es de otro: mejor no afirmar nada
    else:
        c["web"], fallas, estado = "", ["sin_web"], "sin_web"
    if estado == "web_bien":
        return estado

    # Segunda búsqueda: su Instagram y sus videos
    if c["instagram"]:
        t2, l2 = groq(f"""Open or search this Instagram profile and tell me only what you can actually see: {c['instagram']}
Business: {base}. Also check if it has videos on TikTok or YouTube.
Reply ONLY JSON: {{"profile_seen": true|false, "followers": number|null, "link_in_bio": true|false|null, "videos": true|false|null,
"tiktok": url|null, "youtube": url|null}}""", buscar=True, modelos=MODELOS[:1])
        k = _json(t2) or {}
        if k.get("profile_seen") is True:
            if isinstance(k.get("followers"), (int, float)) and re.search(r"follower", l2, re.I):
                c["seguidores"] = int(k["followers"])
            if k.get("link_in_bio") is False:
                fallas.append("ig_sin_link")
        for red, dom in (("tiktok", "tiktok.com"), ("youtube", "youtube.com")):
            c[red] = c[red] or _url(k.get(red), l2, dom)
        if not c["tiktok"] and not c["youtube"] and k.get("videos") is not True:
            fallas.append("sin_videos")
    else:
        fallas.append("sin_ig")
        if not c["tiktok"] and not c["youtube"]:
            fallas.append("sin_videos")
    if j.get("hours_found") is False:
        fallas.append("sin_horario")
    c["fallas"] = sorted(set(fallas), key=ORDEN.index)
    c["hallazgos"] = [{"es": HALLAZGOS[f][0], "en": HALLAZGOS[f][1]} for f in c["fallas"]]
    return estado


# ---------------------------------------------------------------- El mensaje
FRASE = {  # el gancho de cada falla, dicho con tacto
    "sin_web": ("al buscarlos no encontré una página web suya", "when I looked you up I couldn't find a website of your own"),
    "web_rota": ("la página web que sale en internet no me abrió", "the website listed online wouldn't open for me"),
    "web_celular": ("su página cuesta leerla en el celular", "your website is hard to read on a phone"),
    "web_insegura": ("su página puede salir como \"no segura\"", "your website can show up as \"not secure\""),
    "web_llamar": ("en su página no encontré un botón para llamar", "I couldn't find a tap-to-call button on your website"),
    "web_google": ("a su página le falta la descripción que sale en Google", "your website is missing the description Google shows"),
    "web_vieja": ("su página muestra un año viejo", "your website shows an old year"),
}
NUM = {2: ("dos", "two"), 3: ("tres", "three"), 4: ("cuatro", "four"), 5: ("cinco", "five"), 6: ("seis", "six"), 7: ("siete", "seven")}


def plantilla(c):
    """Mensaje seguro, armado solo con datos comprobados."""
    n, f = c["nombre"], c.get("fallas") or []
    g = next((FRASE[x] for x in f if x in FRASE), None)
    bueno = c.get("calificacion") and c["calificacion"] >= 4.3
    es = f"¡Hola, {n}! Soy Jefferson, de JR Web Studio, aquí en New Jersey. "
    en = f"Hi {n}! I'm Jefferson from JR Web Studio, here in New Jersey. "
    if bueno:
        es += "Vi que sus clientes los califican muy bien. "
        en += "I saw your customers rate you really well. "
    if g:
        es += f"Pero {g[0]}, y por ahí se les pueden ir clientes. " if bueno else f"Vi que {g[0]}, y por ahí se les pueden ir clientes. "
        en += f"But {g[1]}, and that can cost you customers. " if bueno else f"I noticed that {g[1]}, and that can cost you customers. "
        k = NUM.get(len(f))
        es += (f"Anoté {k[0]} detalles que se pueden mejorar. " if k else "") + "¿Se los mando? Es gratis y sin compromiso."
        en += (f"I wrote down {k[1]} things you could improve. " if k else "") + "Want me to send them over? It's free, no strings attached."
    else:
        es += "Hago páginas web para negocios locales. ¿Le gustaría que revise gratis cómo se ve su negocio en internet?"
        en += "I build websites for local businesses. Would you like a free check of how your business looks online?"
    return en, es


def _sirve(t, c, idioma):
    """Revisa lo que escribió la IA: corto, firmado, sin números ni promesas inventadas y en un solo idioma."""
    if not isinstance(t, str) or not 20 <= len(t.split()) <= 75 or "Jefferson" not in t or "JR Web Studio" not in t:
        return False
    if re.search(r"[$%]|https?://|garant|guarantee|\[|\{", t, re.I):
        return False
    permitidos = set(re.findall(r"\d+", c["nombre"]))
    if set(re.findall(r"\d+", t)) - permitidos:
        return False
    otro = r"\b(the|your|you|website|with|free)\b" if idioma == "es" else r"\b(página|para|sus|los|gratis|clientes|negocio)\b"
    return not re.search(otro, t.replace(c["nombre"], "").replace("JR Web Studio", ""), re.I)


def mensajes(c):
    """(inglés, español). La IA lo escribe con los datos comprobados; si algo no cuadra, sale la plantilla."""
    en, es = plantilla(c)
    if not c.get("hallazgos"):
        return en, es
    gancho = next((x for x in c["fallas"] if x in FRASE), None)
    t, _ = groq(f"""Escribe dos mensajes de texto para el dueño de un negocio local. Los manda Jefferson, de JR Web Studio (páginas web en New Jersey).
Negocio: {c['nombre']} ({c.get('tipo_es', '')}) en {c.get('pueblo') or 'New Jersey'}.
Lo que elogian sus clientes: {'; '.join(c.get('elogios') or []) or 'no se sabe'}
Falla principal que vimos: {HALLAZGOS[gancho][0] if gancho else c['hallazgos'][0]['es']}
En total anotamos {len(c['hallazgos'])} detalles por mejorar.
Estructura: saludo con el nombre del negocio y quién es Jefferson; un elogio concreto y sincero (solo si se sabe); la falla principal en una
frase, con tacto; di que anotaste más detalles SIN decir cuáles, para dar curiosidad; termina con una pregunta fácil de contestar ("¿se los mando?").
Reglas: entre 35 y 60 palabras cada uno. Tono de vecino amable, no de vendedor. Nada de precios, porcentajes, enlaces, números en cifras,
promesas ni datos que no estén aquí. No digas "no tiene": di "no encontré". Trata al dueño de "ustedes".
El inglés 100% en inglés y el español 100% en español, sin mezclar.
Responde SOLO con JSON: {{"en": "...", "es": "..."}}""")
    j = _json(t) or {}
    a, b = str(j.get("en") or "").strip(), str(j.get("es") or "").strip()
    return (a if _sirve(a, c, "en") else en), (b if _sirve(b, c, "es") else es)
