"""Socio - buscador de clientes para JR Web Studio.

Cada día de semana:
  1. Busca en OpenStreetMap (gratis) negocios locales de North Jersey que NO tienen página web.
  2. Con Gemini + Google (gratis) confirma que de verdad no tienen web (solo Facebook/Instagram cuenta como "sin web").
  3. Escribe un mensaje corto para cada uno (uno en inglés y otro en español, sin mezclar).
  4. Te manda al teléfono los mejores del día y deja la lista completa en clientes/HOY.md.
Nunca escribe a nadie por ti: tú decides a quién le mandas el mensaje.

Variables: GEMINI_API_KEY, NTFY_TOPIC, POR_DIA (default 8), CONDADOS (default Essex,Passaic,Hudson,Union,Bergen).
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import unicodedata
import urllib.request
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import auditoria  # noqa: E402
import demo  # noqa: E402
ESTADO = RAIZ / "estado" / "clientes.json"
HOY_MD = RAIZ / "clientes" / "HOY.md"
DEMOS = RAIZ / "clientes" / "demos"
AUDITORIAS = RAIZ / "clientes" / "auditorias"
NY = ZoneInfo("America/New_York")
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()
POR_DIA = int(os.environ.get("POR_DIA", "8") or 8)
CONDADOS = [c.strip() for c in os.environ.get("CONDADOS", "Essex,Passaic,Hudson,Union,Bergen").split(",") if c.strip()]
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
_DUENO, _, _NOMBRE_REPO = REPO.partition("/")
URL_DEMOS = f"https://{_DUENO}.github.io/{_NOMBRE_REPO}/clientes/demos/"  # GitHub Pages (gratis)
URL_PDFS = f"https://{_DUENO}.github.io/{_NOMBRE_REPO}/clientes/auditorias/"

# Qué negocios buscar y cuánto valen (más puntos = mejor cliente para una web)
TIPOS = {
    "shop": {"hairdresser": 5, "beauty": 5, "barber": 5, "nails": 4, "tattoo": 3, "bakery": 3, "florist": 3,
             "car_repair": 5, "tyres": 3, "tailor": 2, "laundry": 2, "dry_cleaning": 2, "pet_grooming": 3,
             "clothes": 2, "furniture": 2, "cosmetics": 2, "deli": 2, "butcher": 2, "car": 3,
             "car_detailing": 5, "auto_detailing": 5, "detailing": 5, "auto_repair": 5, "mechanic": 5, "hardware": 3, "locksmith": 4,
             "beauty_salon": 5, "hair_salon": 5, "nail_salon": 4, "spa": 4,
             "workshop": 5, "metal_construction": 5, "joinery": 5, "cabinet_maker": 5,
             "upholsterer": 4, "auto_body": 5, "dental_clinic": 5, "dentist": 5,
             "car_workshop": 5, "repair": 5, "body_repair": 5},
    "amenity": {"restaurant": 4, "cafe": 3, "fast_food": 3, "dentist": 5, "dental_clinic": 5, "car_wash": 4, "driving_school": 3,
                "veterinary": 5, "veterinary_clinic": 5, "vet": 5, "ice_cream": 2, "gym": 3, "daycare": 3, "laundry": 3,
                "mexican_restaurant": 4, "colombian_restaurant": 4, "peruvian_restaurant": 4,
                "salvadoran_restaurant": 4, "dominican_restaurant": 4, "cuban_restaurant": 4,
                "puerto_rican_restaurant": 4, "latin_restaurant": 4, "pupuseria": 4, "taqueria": 4,
                "doctors": 5, "clinic": 5, "dentists": 5, "car_detailing": 5, "auto_detailing": 5},
    "craft": {"electrician": 5, "plumber": 5, "hvac": 5, "carpenter": 4, "painter": 4, "roofer": 5,
              "photographer": 3, "caterer": 3, "cleaning": 5, "contractor": 5, "landscaping": 5,
              "builder": 5, "handyman": 5, "masonry": 4, "flooring": 4, "paving": 4, "pest_control": 4,
              "moving": 5, "mover": 5, "moving_company": 5, "tree_service": 4, "window_cleaning": 4, "general_contractor": 5,
              "roofing_contractor": 5, "roofing": 5, "roofers": 5, "plumbing_contractor": 5, "electrical_contractor": 5,
              "remodeling": 5, "home_improvement": 5, "deck_builder": 5, "siding": 5,
              "concrete": 4, "fence": 4, "paving_contractor": 4, "masonry_contractor": 4,
              "workshop": 5, "blacksmith": 5, "taller": 5, "mechanic": 5, "auto_repair": 5, "car_repair": 5,
              "car_detailing": 5, "auto_detailing": 5, "detailing": 5},
    "office": {"insurance": 3, "accountant": 5, "tax_advisor": 5, "bookkeeping": 5, "cpa": 5, "lawyer": 3, "estate_agent": 3,
               "architect": 4, "consulting": 3, "security": 3, "dental_clinic": 5, "dentist": 5, "veterinary": 5,
               "moving_company": 5, "moving": 5, "mover": 5, "roofing": 5, "roofing_contractor": 5},
}
NOMBRE_TIPO = {"hairdresser": "peluquería", "beauty": "salón de belleza", "barber": "barbería", "nails": "uñas",
               "car_repair": "taller mecánico", "restaurant": "restaurante", "cafe": "cafetería", "fast_food": "comida rápida",
               "dentist": "dentista", "bakery": "panadería", "florist": "floristería", "tax_advisor": "contador e impuestos",
               "accountant": "contador (CPA)", "bookkeeping": "servicios de contabilidad", "cpa": "contador público (CPA)",
               "insurance": "seguros", "plumber": "plomero", "electrician": "electricista",
               "cleaning": "servicios de limpieza", "car_wash": "lavado de autos", "deli": "deli", "lawyer": "abogado",
               "contractor": "contratista general", "landscaping": "jardinería y paisajismo", "car_detailing": "taller de detallado automotriz",
               "builder": "constructor", "auto_repair": "taller mecánico y reparación", "mechanic": "mecánico automotriz", "hardware": "ferretería",
               "locksmith": "cerrajería", "gym": "gimnasio", "daycare": "guardería", "carpenter": "carpintero",
               "painter": "pintor", "roofer": "techador", "photographer": "fotógrafo", "caterer": "catering",
               "handyman": "reparaciones generales", "masonry": "albañilería", "flooring": "pisos y alfombras",
               "paving": "pavimentación y asfalto", "pest_control": "control de plagas", "moving": "mudanzas",
               "tree_service": "corte y poda de árboles", "window_cleaning": "limpieza de ventanas", "architect": "arquitecto",
               "consulting": "consultoría", "security": "seguridad", "estate_agent": "bienes raíces",
               "beauty_salon": "salón de belleza", "hair_salon": "salón de belleza y peluquería", "nail_salon": "salón de uñas",
               "spa": "spa y estética", "mexican_restaurant": "restaurante mexicano", "colombian_restaurant": "restaurante colombiano",
               "peruvian_restaurant": "restaurante peruano", "salvadoran_restaurant": "restaurante salvadoreño",
               "dominican_restaurant": "restaurante dominicano", "cuban_restaurant": "restaurante cubano",
               "puerto_rican_restaurant": "restaurante puertorriqueño", "latin_restaurant": "restaurante latino",
               "pupuseria": "pupusería", "taqueria": "taquería", "general_contractor": "contratista general",
               "roofing_contractor": "contratista de techos", "plumbing_contractor": "contratista de plomería",
               "electrical_contractor": "contratista eléctrico", "remodeling": "remodelación y construcción",
               "home_improvement": "mejoras para el hogar", "deck_builder": "construcción de terrazas y decks",
               "siding": "instalación de revestimientos (siding)", "concrete": "servicios de concreto y cimientos",
               "fence": "instalación de cercas y vallas", "paving_contractor": "contratista de pavimentación",
               "masonry_contractor": "contratista de albañilería", "dental_clinic": "clínica dental",
               "workshop": "taller mecánico", "metal_construction": "taller de metal", "joinery": "taller de carpintería y ebanistería",
               "cabinet_maker": "ebanistería y talleres de muebles", "upholsterer": "tapicería",
               "auto_body": "taller de chapistería y pintura", "blacksmith": "herrería y taller",
               "dentist": "dentista", "car_workshop": "taller mecánico", "repair": "taller de reparación",
               "body_repair": "taller de carrocería", "doctors": "clínica médica", "clinic": "clínica",
               "dentists": "dentista", "taller": "taller mecánico",
               "roofing": "contratista de techos y tejados", "roofers": "contratista de techos",
               "moving_company": "empresa de mudanzas", "mover": "servicio de mudanzas",
               "auto_detailing": "taller de detallado automotriz", "detailing": "detallado automotriz",
               "veterinary": "veterinaria / clínica veterinaria", "veterinary_clinic": "clínica veterinaria", "vet": "veterinaria"}


def log(*a):
    print(*a, flush=True)


def http(url, data=None, headers=None, timeout=180, reintentos=1):
    h = {"User-Agent": "jr-web-studio-socio/1.0"}
    h.update(headers or {})
    cuerpo = None
    if isinstance(data, (dict, list)):
        cuerpo = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    elif isinstance(data, str):
        cuerpo = data.encode()
    elif isinstance(data, bytes):
        cuerpo = data
    ultimo_error = None
    for intento in range(reintentos + 1):
        try:
            req = urllib.request.Request(url, data=cuerpo, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            ultimo_error = e
            # Reintentar si el servidor está saturado o da error temporal
            if e.code in (429, 500, 502, 503, 504) and intento < reintentos:
                time.sleep(2 * (intento + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            ultimo_error = e
            # Reintentar por corte de red o tiempo de respuesta lento
            if intento < reintentos:
                time.sleep(2 * (intento + 1))
            else:
                raise
        except Exception as e:
            ultimo_error = e
            raise
    if ultimo_error:
        raise ultimo_error


def leer_estado():
    try:
        e = json.loads(ESTADO.read_text())
    except Exception:
        e = {}
    e.setdefault("vistos", {})
    e.setdefault("dias", [])
    return e


def normalizar(nombre):
    """Nombre en minúsculas, sin acentos ni signos, para comparar: "José's 7-Eleven" -> "joses 7 eleven"."""
    n = unicodedata.normalize("NFKD", nombre or "").encode("ascii", "ignore").decode().lower().replace("-", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", n)).strip()


# Cadenas grandes: se comparan como palabras completas ("mobil" no descarta "Mobile Car Wash")
CADENAS = re.compile(r"\b(walgreens|cvs|subway|mcdonalds?|starbucks|dunkin|7 ?eleven|target|walmart|costco|aldi|lidl|"
                     r"trader joes?|whole foods|popeyes|wendys?|burger king|taco bell|dominos?|pizza hut|papa johns?|"
                     r"chipotle|bank of america|chase bank|wells fargo|td bank|pnc|citibank|us postal|ups store|fedex|"
                     r"wawa|sheetz|speedway|shell|bp|exxon|mobil|chevron)\b")


def cargar_ids_existentes():
    """Carga IDs y nombres ya vistos o ya en lista para evitar prospectos repetidos."""
    ids = set()
    nombres = set()
    estado = leer_estado()
    for vid, info in estado.get("vistos", {}).items():
        ids.add(vid)
        if isinstance(info, dict) and info.get("nombre"):
            nombres.add(normalizar(info["nombre"]))
    
    # También revisar lista.json si existe
    try:
        if LISTA.exists():
            lista = json.loads(LISTA.read_text())
            for item in lista:
                if item.get("id"):
                    ids.add(item["id"])
                if item.get("nombre"):
                    nombres.add(normalizar(item["nombre"]))
    except Exception:
        pass
    return ids, nombres


# ---------------------------------------------------------------- 1) OpenStreetMap
SERVIDORES_OSM = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)


def query_osm_condados(condados, timeout_seg=180):
    regex = "|".join(condados)
    partes = []
    for clave, vals in TIPOS.items():
        v = "|".join(vals)
        partes.append(f'nwr(area.c)["name"]["{clave}"~"^({v})$"][!"website"][!"contact:website"][!"brand"][!"brand:wikidata"];')
    return f"""[out:json][timeout:{timeout_seg}];
area["ISO3166-2"="US-NJ"]->.nj;
rel["boundary"="administrative"]["admin_level"="6"]["name"~"^({regex}) County$"](area.nj);
map_to_area->.c;
({chr(10).join(partes)});
out center tags;"""


def consultar_osm(q, timeout_http=220, reintentos_servidor=2):
    """Consulta Overpass con reintentos y tolerancia a servidores lentos."""
    for ronda in range(reintentos_servidor):
        for servidor in SERVIDORES_OSM:
            try:
                # Tiempo de espera amplio para permitir respuestas lentas de Overpass
                t = http(servidor, data="data=" + urllib.parse.quote(q),
                         headers={"Content-Type": "application/x-www-form-urlencoded"},
                         timeout=timeout_http, reintentos=1)
                el = json.loads(t).get("elements", [])
                if el:
                    log(f"OpenStreetMap ({servidor.split('/')[2]}): {len(el)} negocios sin web")
                    return el
            except Exception as e:  # noqa
                log(f"[aviso] {servidor} (intento {ronda + 1}): {type(e).__name__} {str(e)[:150]}")
                time.sleep(3 * (ronda + 1))
    return []


def buscar_osm():
    # Intento 1: consultar todos los condados juntos con reintentos
    q_global = query_osm_condados(CONDADOS, timeout_seg=180)
    elementos = consultar_osm(q_global, timeout_http=220, reintentos_servidor=2)
    if elementos:
        return elementos

    # Si la consulta global falla o expira por tiempos lentos, consultar por condado individual
    log("[aviso] Consulta global lenta o sin resultados, reintentando por condado...")
    vistos = set()
    elementos = []
    for condado in CONDADOS:
        q_c = query_osm_condados([condado], timeout_seg=90)
        sub = consultar_osm(q_c, timeout_http=120, reintentos_servidor=2)
        for el in sub:
            eid = f"{el.get('type', '')[0]}{el.get('id', '')}"
            if eid not in vistos:
                vistos.add(eid)
                elementos.append(el)
        time.sleep(2)  # Pausa breve entre condados
    if elementos:
        log(f"OpenStreetMap (total por condados): {len(elementos)} negocios sin web")
    return elementos


def ficha(el):
    t = el.get("tags", {})
    tipo, puntos = "otro", 1
    for clave, vals in TIPOS.items():
        if t.get(clave) in vals:
            tipo, puntos = t[clave], vals[t[clave]]
            break
    tel = t.get("phone") or t.get("contact:phone") or ""
    pueblo = t.get("addr:city") or t.get("addr:town") or ""
    calle = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x)
    redes = t.get("contact:facebook") or t.get("facebook") or t.get("contact:instagram") or t.get("instagram") or ""
    if tel:
        puntos += 3
    if calle:
        puntos += 1
    if redes:
        puntos += 1  # ya se mueve en internet: más fácil de convencer
    return {"id": f"{el['type'][0]}{el['id']}", "nombre": t.get("name", "").strip(), "tipo": tipo,
            "tipo_es": NOMBRE_TIPO.get(tipo, tipo.replace("_", " ")), "telefono": tel, "direccion": calle,
            "pueblo": pueblo, "redes": redes, "puntos": puntos}


# ---------------------------------------------------------------- 2) Gemini
MODELOS = []
SIN_BUSQUEDA = []  # si la búsqueda de Google se queda sin cupo, se deja de intentar en esta corrida


def modelos():
    if MODELOS:
        return MODELOS
    hay = []
    try:
        t = http(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={CLAVE}", timeout=30)
        hay = [m["name"].replace("models/", "") for m in json.loads(t).get("models", [])
               if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
               and not any(x in m["name"] for x in ("image", "tts", "audio", "live"))]
    except Exception as e:  # noqa
        log("[aviso] modelos:", e)
    hay.sort(key=lambda n: ("lite" in n, "preview" in n or "exp" in n, [-int(x) for x in re.findall(r"\d+", n)][:2]))
    MODELOS.extend(hay + ["gemini-flash-latest", "gemini-flash-lite-latest"])
    return MODELOS


def gemini(prompt, buscar=False):
    if not CLAVE or (buscar and SIN_BUSQUEDA):
        return None
    cuerpo = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.4}}
    if buscar:
        cuerpo["tools"] = [{"google_search": {}}]
    else:
        cuerpo["generationConfig"]["responseMimeType"] = "application/json"
    llenos = 0
    for intento in range(2):
        for m in modelos()[:4]:
            try:
                t = http(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={CLAVE}",
                         data=cuerpo, timeout=90)
                partes = json.loads(t)["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in partes)
            except Exception as e:  # noqa
                llenos += "429" in str(e)
                log(f"[aviso] gemini {m}: {str(e)[:120]}")
        if buscar:
            SIN_BUSQUEDA.append(1)
            log("[aviso] la búsqueda de Google no tiene cupo ahora: sigo sin confirmar")
            return None
        time.sleep(40)  # cupo por minuto: esperar y reintentar una vez
    return None


def sacar_json(t):
    if not t:
        return None
    a, b = t.find("{"), t.rfind("}")
    try:
        return json.loads(t[a:b + 1]) if a >= 0 else None
    except ValueError:
        return None


REDES_SOCIALES = re.compile(r"(facebook|instagram|yelp|google\.|tiktok|linktr|doordash|ubereats|grubhub|seamless|"
                            r"mapquest|yellowpages|bbb\.org|nextdoor|tripadvisor|booksy|vagaro|styleseat|square\.site)", re.I)


def confirmar(c):
    """¿Tiene web propia? Pregunta a Gemini con búsqueda de Google."""
    t = gemini(f"""Busca en Google si este negocio tiene PÁGINA WEB PROPIA (su propio dominio):
Negocio: {c['nombre']} ({c['tipo'].replace('_', ' ')})
Lugar: {c['direccion']} {c['pueblo']}, New Jersey
Responde SOLO con JSON: {{"web": "url de su web propia o null", "abierto": true/false,
"telefono": "teléfono si lo ves o null", "redes": "url de su Facebook/Instagram si lo ves o null",
"dato": "un detalle real del negocio para personalizar un mensaje (máximo 15 palabras) o null"}}
Facebook, Instagram, Yelp, Google Maps, Booksy, etc. NO cuentan como web propia.""", buscar=True)
    j = sacar_json(t)
    if not j:
        return c, None  # no se pudo confirmar: se queda como posible
    web = j.get("web")
    if web and isinstance(web, str) and web.lower() not in ("null", "none", "") and not REDES_SOCIALES.search(web):
        return c, False
    if j.get("abierto") is False:
        return c, False
    for k in ("telefono", "redes", "dato"):
        v = j.get(k)
        if v and isinstance(v, str) and v.lower() != "null":
            if k == "telefono" and not c["telefono"]:
                c["telefono"] = v
                c["puntos"] += 3
            elif k == "redes" and not c["redes"]:
                c["redes"] = v
            elif k == "dato":
                c["dato"] = v
    return c, True


def mensajes(c):
    j = sacar_json(gemini(f"""Escribe dos mensajes cortos (máximo 60 palabras cada uno) para ofrecerle una página web a este
negocio local. Los firma Jefferson, de JR Web Studio (hace páginas web para negocios de New Jersey).
Negocio: {c['nombre']} ({c['tipo_es']}) en {c['pueblo'] or 'New Jersey'}.
Detalle real del negocio: {c.get('dato') or 'ninguno'}
Tono: amable, de vecino, nada de vendedor agresivo. Ofrece hacerle un ejemplo de su web gratis, sin compromiso.
No inventes precios ni datos. Uno 100% en inglés y otro 100% en español (no mezcles idiomas).
Responde SOLO con JSON: {{"en": "mensaje en inglés", "es": "mensaje en español"}}"""))
    if j and j.get("en") and j.get("es"):
        return j["en"].strip(), j["es"].strip()
    n = c["nombre"]
    return (f"Hi {n}! I'm Jefferson from JR Web Studio, I build websites for local New Jersey businesses. "
            f"I noticed you don't have your own website yet, so I'd love to make you a free sample, no strings attached. "
            f"Want me to send it over?",
            f"¡Hola, {n}! Soy Jefferson de JR Web Studio y hago páginas web para negocios de New Jersey. "
            f"Vi que todavía no tienen web propia y me encantaría hacerles un ejemplo gratis, sin compromiso. "
            f"¿Se lo mando?")


# ---------------------------------------------------------------- 3) Aviso
def avisar(texto, url=None):
    log("AVISO:", texto)
    if not TEMA:
        return
    h = {"Title": "Socio: clientes nuevos para JR Web Studio", "Tags": "moneybag", "Priority": "default"}
    if url:
        h["Click"] = url
        h["Actions"] = f"view, Ver la lista, {url}"
    try:
        http(f"https://ntfy.sh/{TEMA}", data=texto[:3900], headers=h, timeout=20)
    except Exception as e:  # noqa
        log("[aviso] ntfy:", e)


LISTA = RAIZ / "clientes" / "lista.json"  # la Torre la muestra con botones (copiar, WhatsApp, llamar)


def guardar_lista(elegidos, hoy):
    try:
        lista = json.loads(LISTA.read_text())
    except Exception:
        lista = []
    ids = {c["id"] for c in elegidos}
    nuevos = [{"id": c["id"], "fecha": hoy, "nombre": c["nombre"], "tipo": c["tipo_es"], "confirmado": bool(c.get("confirmado")),
               "direccion": f"{c['direccion']} {c['pueblo']}".strip(), "telefono": c["telefono"], "redes": c["redes"],
               "mapa": "https://www.google.com/maps/search/" + urllib.parse.quote(f"{c['nombre']} {c['direccion']} {c['pueblo']} NJ"),
               "demo": c.get("demo") or "", "en": c["en"], "es": c["es"],
               "tipo_osm": c["tipo"], "pueblo": c["pueblo"], "calle": c["direccion"]} for c in elegidos]
    lista = (nuevos + [x for x in lista if x.get("id") not in ids])[:60]
    LISTA.write_text(json.dumps(lista, ensure_ascii=False, indent=1))


def main():
    estado = leer_estado()
    ids_vistos, nombres_vistos = cargar_ids_existentes()
    hoy = f"{datetime.now(NY):%Y-%m-%d}"
    todos = [ficha(e) for e in buscar_osm()]
    
    # Filtrar repetidos por ID, nombre normalizado, sin nombre, o cadenas/franquicias comunes
    filtrados = []
    for c in todos:
        nombre = c["nombre"]
        if not nombre or c["id"] in ids_vistos:
            continue
        nombre_norm = normalizar(nombre)
        if not nombre_norm or nombre_norm in nombres_vistos:
            continue
        # Verificar si es cadena o franquicia grande
        if CADENAS.search(nombre_norm):
            continue
        # Evitar nombres genéricos muy cortos o sospechosos
        if len(nombre_norm) < 3:
            continue
        filtrados.append(c)
        nombres_vistos.add(nombre_norm)
        ids_vistos.add(c["id"])

    todos = filtrados
    todos.sort(key=lambda c: -c["puntos"])
    log(f"Nuevos posibles clientes (tras filtros de duplicados/cadenas): {len(todos)}")

    elegidos, por_tipo = [], {}
    for c in todos[:POR_DIA * 40]:
        if len(elegidos) >= POR_DIA:
            break
        if por_tipo.get(c["tipo_es"], 0) >= 2:
            continue  # variedad: máximo 2 del mismo tipo por día
        por_tipo[c["tipo_es"]] = por_tipo.get(c["tipo_es"], 0) + 1
        c, sin_web = confirmar(c)
        if sin_web is False:
            estado["vistos"][c["id"]] = {"nombre": c["nombre"], "estado": "ya_tiene_web", "fecha": hoy}
            log(f"  - {c['nombre']}: ya tiene web, lo salto")
            continue
        c["confirmado"] = sin_web is True
        c["en"], c["es"] = mensajes(c)
        # La web de ejemplo ya NO se hace de entrada: Jeff la pide desde la Torre cuando el negocio está interesado
        # (socio/demo_pedido.py). Así no se trabaja para quien no contesta.
        try:
            c["pdf"] = {k: URL_PDFS + v for k, v in auditoria.crear(c, AUDITORIAS).items()}
        except Exception as e:  # noqa
            log(f"[aviso] auditoría de {c['nombre']}: {e}")
        elegidos.append(c)
        estado["vistos"][c["id"]] = {"nombre": c["nombre"], "estado": "propuesto", "fecha": hoy}
        log(f"  + {c['nombre']} ({c['tipo_es']}, {c['pueblo']}) {c['telefono']}")
        time.sleep(2)

    if not elegidos:
        avisar("Hoy no encontré clientes nuevos sin web. Mañana busco otra vez.")
    else:
        HOY_MD.parent.mkdir(exist_ok=True)
        lineas = [f"# Clientes nuevos para JR Web Studio — {hoy}", "",
                  "Negocios de North Jersey que **no tienen página web propia**. Elige a quién escribirle "
                  "(WhatsApp, llamada o sus redes) y copia el mensaje. Socio nunca escribe por ti.", ""]
        for i, c in enumerate(elegidos, 1):
            maps = "https://www.google.com/maps/search/" + urllib.parse.quote(f"{c['nombre']} {c['direccion']} {c['pueblo']} NJ")
            lineas += [f"## {i}. {c['nombre']}",
                       f"- **Tipo:** {c['tipo_es']}" + (" · ✅ confirmado sin web" if c["confirmado"] else " · posible sin web"),
                       f"- **Dónde:** {c['direccion']} {c['pueblo']} — [ver en el mapa]({maps})",
                       f"- **Teléfono:** {c['telefono'] or 'no aparece (búscalo en el mapa)'}"]
            if c["redes"]:
                lineas.append(f"- **Redes:** {c['redes']}")
            if c.get("demo"):
                lineas.append(f"- **Web de ejemplo (para mandar):** {c['demo']}")
            if c.get("pdf"):
                lineas.append(f"- **Mini-auditoría en PDF (1 página):** [en inglés]({c['pdf']['en']}) · [en español]({c['pdf']['es']})")
            lineas += ["", "**Mensaje en inglés:**", "", f"> {c['en']}", "", "**Mensaje en español:**", "", f"> {c['es']}", ""]
        HOY_MD.write_text("\n".join(lineas))
        guardar_lista(elegidos, hoy)
        url = f"https://github.com/{REPO}/blob/main/clientes/HOY.md"
        resumen = "\n".join(f"{i}. {c['nombre']} ({c['tipo_es']}, {c['pueblo'] or 'NJ'}) {c['telefono']}"
                            for i, c in enumerate(elegidos[:6], 1))
        avisar(f"Encontré {len(elegidos)} negocios sin página web. Los mejores:\n{resumen}\n\n"
               f"Toca para ver los mensajes listos para copiar.", url)
        # Una notificación silenciosa por cliente con botones: WhatsApp y "Le escribí" (para el Seguimiento a los 3 días)
        try:
            sys.path.insert(0, str(RAIZ / "seguimiento"))
            import seguimiento  # noqa: E402
            ids = {c["id"] for c in elegidos}
            for c in json.loads(LISTA.read_text()):
                if c.get("id") in ids:
                    seguimiento.avisar_cliente_nuevo(c)
        except Exception as e:  # noqa
            log("[aviso] botones de seguimiento:", e)
    estado["dias"].append({"fecha": hoy, "propuestos": len(elegidos), "posibles_restantes": max(0, len(todos) - len(elegidos))})
    estado["dias"] = estado["dias"][-90:]
    ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
