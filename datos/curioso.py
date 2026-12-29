# -*- coding: utf-8 -*-
"""
datos/curioso.py - Curioso: videos de datos curiosos con fotos reales. Gratis, no usa Claude.

1. Elige un tema de datos/temas.json que no se haya hecho.
2. Lee los artículos en Wikipedia: esos son los ÚNICOS hechos permitidos.
3. Busca fotos con licencia libre (dominio público, CC0 o CC BY) en Wikimedia Commons.
4. Gemini (gratis) escribe el guion y elige la foto de cada escena; una segunda pasada revisa cada dato.
5. video_datos.py hace el video vertical con voz, fotos y subtítulos.
   ESTILO=pov (el normal desde el 28 dic 2026): en vez de fotos, animación en primera persona hecha en la GPU
   gratis de Kaggle (datos/kaggle/pov.py) y armada con video_pov.py. ESTILO=fotos: el estilo de fotos reales.
6. PUBLICAR: no = solo deja el video (con link al celular); borrador / si = lo programa en Buffer,
   en la cuenta de TikTok que diga "canal" en estado/curioso.json. Sin canal nunca publica.
7. Mide las vistas de sus videos y repite más la categoría que mejor funciona.

Variables: GEMINI_API_KEY, BUFFER_API_KEY, NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY, KOKORO_DIR,
PUBLICAR (no/borrador/si), CATEGORIA (auto/historia/animales/espacio), TEMA (id), HORA (18:07).
"""
import base64
import datetime as dt
import html
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np

AQUI = Path(__file__).resolve().parent
BASE = AQUI.parent
sys.path[:0] = [str(AQUI), str(BASE / "trading"), str(BASE)]
import diario as T  # noqa: E402  (Gemini y verificador de datos, compartidos con el Director)
import publicar  # noqa: E402

NY = T.NY
ESTADO = BASE / "estado" / "curioso.json"
SALIDA = BASE / "salida_datos"
UA = {"User-Agent": "clipazos-curioso/1.0 (https://github.com/jeffersonrosariodeleon21-sudo/clipazos)"}
ESTILO = (os.environ.get("ESTILO") or "pov").strip().lower()
LICENCIA = re.compile(r"^(public domain|pd\b|cc0|no restrictions|cc by \d)", re.I)  # sin BY-SA ni NC
NO_FOTO = re.compile(r"(flag|bandera|logo|icon|coat of arms|escudo|locator|signature|firma|\bmap\b|mapa|disambig|commons|wiki|montage|collage|\btop\b|cadaver|corpse|bodies)", re.I)
CIERRE = "Sígueme para otro dato que no te enseñaron."
log = T.log


def avisar(titulo, msg, link=None):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    log(f"AVISO: {titulo} · {msg}")
    if not tema:
        return
    h = {"Title": titulo.encode("latin-1", "ignore").decode("latin-1"), "Tags": "bulb"}
    if link:
        h["Click"] = link
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + tema, data=msg.encode(), headers=h), timeout=20)
    except Exception as ex:  # noqa
        log("ntfy:", ex)


def fallo(msg):
    avisar("Curioso: hoy no salió video", msg)
    sys.exit(1)


T.fallo = fallo  # si Gemini falla, el aviso sale a nombre de Curioso


# ---------------- Wikipedia y Commons ----------------
def bajar(url, intentos=4):
    for i in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            if ex.code not in (429, 500, 502, 503) or i == intentos - 1:
                raise
            time.sleep(5 * (i + 1))


def api(sitio, **p):
    p.update(format="json", formatversion="2")
    return json.loads(bajar(f"https://{sitio}/w/api.php?" + urllib.parse.urlencode(p)))


def articulo(nombre):
    """(título real, texto, título en inglés). Busca si el nombre no es exacto."""
    def pedir(t):
        d = api("es.wikipedia.org", action="query", prop="extracts|langlinks", explaintext=1, redirects=1,
                lllang="en", titles=t)["query"]["pages"][0]
        ll = d.get("langlinks") or []
        return d.get("title"), d.get("extract") or "", (ll[0].get("title") if ll else None)
    r = pedir(nombre)
    if len(r[1]) < 600:
        b = api("es.wikipedia.org", action="query", list="search", srsearch=nombre, srlimit=1)["query"]["search"]
        if b:
            r = pedir(b[0]["title"])
    return r


def _fotos(sitio, **p):
    try:
        pags = api(sitio, action="query", prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1600,
                   **p).get("query", {}).get("pages", [])
    except Exception as ex:  # noqa
        log(f"   fotos {sitio}: {ex}")
        return []
    out = []
    for g in pags:
        ii = (g.get("imageinfo") or [{}])[0]
        m = ii.get("extmetadata") or {}
        v = lambda k: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str((m.get(k) or {}).get("value", ""))))).strip()
        nombre = re.sub(r"^\w+:", "", g.get("title", ""))
        if ii.get("mime") not in ("image/jpeg", "image/png") or min(ii.get("width", 0), ii.get("height", 0)) < 600:
            continue
        if not LICENCIA.match(v("LicenseShortName")) or NO_FOTO.search(nombre):
            continue
        out.append({"nombre": nombre, "url": ii.get("thumburl") or ii["url"], "desc": v("ImageDescription")[:220],
                    "autor": v("Artist")[:60], "licencia": v("LicenseShortName")})
    return out


def fotos(arts):
    vistas, por = set(), []
    for titulo, _, en in arts:
        grupo = _fotos("es.wikipedia.org", generator="images", titles=titulo, gimlimit=50)
        if en:
            grupo += _fotos("en.wikipedia.org", generator="images", titles=en, gimlimit=50)
        for q in dict.fromkeys((f'"{en or titulo}"', re.sub(r"[^\w ]", " ", en or titulo))):
            grupo += _fotos("commons.wikimedia.org", generator="search", gsrnamespace=6, gsrlimit=30, gsrsearch=f"{q} filetype:bitmap")
        n, out = 0, []
        for f in grupo:
            if f["nombre"].lower().replace("_", " ") not in vistas and n < 16:
                vistas.add(f["nombre"].lower().replace("_", " "))
                out.append(f)
                n += 1
        por.append(out)
    # intercaladas: así hay fotos de TODOS los artículos aunque se corte la lista
    out = [g[i] for i in range(16) for g in por if i < len(g)]
    log(f"   fotos libres: {len(out)}")
    return out


def mirar(fs, tema, arts):
    """Gemini mira cada foto y descarta las que no tienen que ver, collages, mapas, textos o imágenes fuertes.
    Devuelve las que sirven, con la descripción de lo que de verdad se ve."""
    buenas = []
    for k in range(0, len(fs), 10):
        lote, partes = fs[k:k+10], []
        for i, f in enumerate(lote):
            try:
                im = cv2.imdecode(np.frombuffer(bajar(f["url"]), np.uint8), cv2.IMREAD_COLOR)
                e = 512/max(im.shape[:2])
                jpg = cv2.imencode(".jpg", cv2.resize(im, None, fx=e, fy=e, interpolation=cv2.INTER_AREA), [1, 80])[1]
            except Exception as ex:  # noqa
                log(f"   foto {f['nombre']}: {ex}")
                continue
            partes += [{"text": f"FOTO {i}: archivo '{f['nombre']}'. Descripción: {f['desc']}"},
                       {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpg.tobytes()).decode()}}]
            time.sleep(.5)
        if not partes:
            continue
        partes.append({"text": f"""Son candidatas para un video sobre: {tema['angulo']} (artículos: {', '.join(a[0] for a in arts)}).
Para cada foto di si sirve. NO sirve si: no tiene relación directa con el tema, es un collage o montaje de varias fotos,
un mapa, una página de texto, un sello o logo, sale muy oscura o borrosa, o muestra muertos, heridos, sangre o desnudos.
Responde SOLO JSON: {{"fotos": [{{"n": 0, "sirve": true, "muestra": "qué se ve, en máx. 15 palabras, en español"}}]}}"""})
        r = T.extraer_json(gemini_fotos(partes))
        for x in r.get("fotos", []):
            if x.get("sirve") is True and str(x.get("n")).isdigit() and int(x["n"]) < len(lote):
                f = lote[int(x["n"])]
                f["desc"] = f"{x.get('muestra', '')} ({f['desc'][:120]})"
                buenas.append(f)
    log(f"   fotos que sirven: {len(buenas)}")
    return buenas


def gemini_fotos(partes):
    clave, error = os.environ["GEMINI_API_KEY"].strip(), ""
    body = {"contents": [{"role": "user", "parts": partes}], "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    for vuelta in range(2):
        for m in sorted(T.modelos(clave), key=lambda x: "lite" not in x)[:8]:
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={clave}",
                        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=180) as r:
                    return "".join(p.get("text", "") for p in json.loads(r.read())["candidates"][0]["content"]["parts"])
            except Exception as ex:  # noqa
                error = f"{m}: {str(ex)[:120]}"
                log("   " + error)
        time.sleep(30)
    raise T.SinDatos("no pude revisar las fotos: " + error)  # sin revisión no se usa ninguna foto


# ---------------- guion ----------------
def prompt_guion(tema, hechos, fs):
    lista = "\n".join(f"{i}: {f['nombre']} — {f['desc']}" for i, f in enumerate(fs))
    return f"""Eres el guionista de un TikTok en español latino de datos curiosos. Un narrador cuenta UNA historia que
atrapa de principio a fin, como se la contaría a un amigo. Palabras sencillas, frases cortas, sin relleno.

TEMA: {tema['angulo']}

HECHOS PERMITIDOS (Wikipedia). Usa SOLO esto. Si un dato no está aquí, no lo digas. Si el texto dice "se cree",
"según la leyenda" o da versiones distintas, dilo así. Si el TEMA no coincide con los hechos, mandan los hechos.
{hechos}

FOTOS DISPONIBLES (número: archivo — descripción):
{lista}

Devuelve SOLO JSON:
{{"titulo": "título con las palabras que la gente buscaría (máx. 60 letras)",
 "gancho": "texto fijo en pantalla los primeros segundos (máx. 7 palabras)",
 "descripcion": "1-2 frases y una pregunta concreta para comentar",
 "hashtags": ["#datoscuriosos", ... 4 o 5 en total],
 "escenas": [{{"texto": "lo que dice el narrador", "fotos": [número, número], "grande": "cifra o palabra gigante, o null"}}]}}

Reglas del guion:
- De 11 a 14 escenas; cada "texto" de 12 a 22 palabras. Entre 175 y 215 palabras en total (el video debe pasar de 1 minuto).
- Escena 1: lo más increíble de golpe, en una frase de máx. 14 palabras. Nada de "¿sabías que...?", saludos ni introducciones.
- Escena 2: abre una pregunta que solo se responde cerca del final.
- Cada escena empuja a la siguiente (pero, entonces, hasta que...). A mitad, un giro.
- Penúltima escena: responde la pregunta con el dato más fuerte. Última: conecta con el inicio y termina con "{CIERRE}"
- Marca 1 palabra clave por escena entre asteriscos: "duró *38 minutos*" se escribe "duró *38* *minutos*".
- "fotos": 1 o 2 números de fotos que de verdad muestren lo que se dice, según su descripción. No pongas una foto de una
  persona, lugar u objeto distinto al que nombras. Usa al menos 5 fotos distintas si las hay y no repitas la misma en
  escenas seguidas.
- Si el tema compara varias cosas, muestra fotos de cada una; cuando nombres algo que tiene foto, usa esa foto.
- "grande" solo en 2 a 4 escenas (máx. 12 letras), y tiene que ser algo que se dice en esa escena.
- Nada de detalles sangrientos. Los años y números, en cifras."""


def revisar(g, n_fotos):
    esc = g.get("escenas") or []
    if not 9 <= len(esc) <= 16:
        raise ValueError(f"{len(esc)} escenas; deben ser de 11 a 14")
    pal = sum(len(e.get("texto", "").split()) for e in esc)
    if not 160 <= pal <= 240:
        raise ValueError(f"{pal} palabras en total; deben ser de 175 a 215")
    if len(esc[0]["texto"].split()) > 17:
        raise ValueError("la escena 1 es muy larga (máx. 14 palabras)")
    if re.match(r"\W*(sab[ií]as|hola|hoy te)", esc[0]["texto"], re.I):
        raise ValueError("la escena 1 no puede empezar con saludo ni con '¿sabías que?'")
    usadas = set()
    for e in esc:
        e["texto"] = re.sub(r"\b(a|d)\.\s?C\.?", lambda m: ("antes" if m[1] == "a" else "después") + " de Cristo", e.get("texto") or "")
        if not e.get("texto") or len(e["texto"].split()) > 32:
            raise ValueError("texto vacío o muy largo")
        e["fotos"] = [int(x) for x in (e.get("fotos") or []) if str(x).isdigit() and int(x) < n_fotos][:2]
        usadas.update(e["fotos"])
        if e.get("grande") in ("null", "None", "", None) or len(str(e.get("grande"))) > 14:
            e["grande"] = None
    if len(usadas) < min(5, n_fotos):
        raise ValueError(f"solo usa {len(usadas)} fotos distintas; usa al menos {min(5, n_fotos)}")
    if not esc[0]["fotos"]:
        raise ValueError("la escena 1 necesita foto")
    if "sígueme" not in esc[-1]["texto"].lower():
        esc[-1]["texto"] = esc[-1]["texto"].rstrip() + " " + CIERRE


def verificar(g, hechos):
    """Cada dato del guion, el título, el gancho y la descripción tiene que salir de Wikipedia."""
    copia = {"escenas": g["escenas"] + [{"texto": f"{g.get('titulo')}. {g.get('gancho')}. {g.get('descripcion')}"}]}
    T.verificar(copia, hechos)


def hacer_guion(tema):
    arts = []
    for a in tema["articulos"]:
        t, x, en = articulo(a)
        if len(x) < 600:
            raise T.SinDatos(f"Wikipedia no tiene suficiente sobre {a}")
        log(f"   artículo: {t} ({len(x)} letras)")
        arts.append((t, x, en))
    tope = 14000 // len(arts)
    hechos = "\n\n".join(f"## {t}\n{x[:tope]}" for t, x, _ in arts)
    fs = mirar(fotos(arts)[:30], tema, arts)
    if len(fs) < 5:
        raise T.SinDatos(f"solo hay {len(fs)} fotos libres que sirvan")
    base, error = prompt_guion(tema, hechos, fs), ""
    for _ in range(5):
        texto, _f = T.gemini(base + (f"\n\nTU INTENTO ANTERIOR FALLÓ POR: {error}. Corrígelo." if error else ""), json_mode=True)
        try:
            g = T.extraer_json(texto)
            revisar(g, len(fs))
            verificar(g, hechos)
            break
        except Exception as ex:  # noqa
            error = str(ex)[:400]
            log(f"   guion no válido ({error}), reintento")
    else:
        raise T.SinDatos("Gemini no logró un guion con todos los datos respaldados")
    g["articulos"] = [t for t, _, _ in arts]
    for e in g["escenas"]:
        log(f"   · {e['texto']} {e['fotos']}")
    carpeta = SALIDA / "fotos"
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = {}
    for i in sorted({i for e in g["escenas"] for i in e["fotos"]}):
        try:
            r = carpeta / f"{i}{'.png' if fs[i]['url'].lower().endswith('.png') else '.jpg'}"
            r.write_bytes(bajar(fs[i]["url"]))
            rutas[i] = str(r)
            time.sleep(1)
        except Exception as ex:  # noqa
            log(f"   foto {i}: {ex}")
    if len(rutas) < 3:
        raise T.SinDatos("no pude bajar las fotos")
    g["fotos"] = [dict(fs[i], num=i) for i in rutas]
    for e in g["escenas"]:
        e["rutas"] = [rutas[i] for i in e["fotos"] if i in rutas]
    return g


# ---------------- estilo POV animado ----------------
# El modelo dibuja lo que se nombra: no mencionar "ojo de pez", "bordes negros" ni "sin letras", porque los pinta
OJOS = "The people and animals have big round expressive cartoon eyes. "   # solo si salen: si no, les pone ojos a los objetos
DIBUJO = ("{plano} {manos}{epoca} {ojos}Full-bleed vertical illustration, scenery fills every corner. 3D cartoon animation still, "
          "thick black outlines, cel shading, vivid saturated colors, dramatic cinematic lighting, dynamic wide-angle perspective.")


def prompt_pov(tema, hechos):
    return f"""Eres el guionista de una serie viral de TikTok en español latino: animación en PRIMERA PERSONA ("POV") donde el
espectador VIVE un hecho real. El narrador le habla de tú, en presente, como en un thriller. Palabras sencillas y frases cortas.

POV DE HOY: {tema['pov']}

HECHOS PERMITIDOS (Wikipedia). Todo dato concreto (nombres, fechas, cifras, lugares, qué pasó, quién hizo qué) sale SOLO de aquí.
Si el texto dice "se cree" o hay versiones distintas, dilo así. Puedes añadir lo que el espectador ve, oye o siente, sin inventar datos.
{hechos}

Devuelve SOLO JSON:
{{"titulo": "título con las palabras que la gente buscaría (máx. 60 letras)",
 "gancho": "empieza con 'POV:' y resume la situación (máx. 9 palabras)",
 "descripcion": "1-2 frases y la pregunta A o B del final",
 "hashtags": ["#pov", "#datoscuriosos", ... 4 o 5 en total],
 "manos": "en inglés: una frase con las manos del espectador y sus mangas de la época, p. ej. 'The viewer's own two hands in rough brown wool sleeves are visible at the bottom.' (si es animal, sus patas o tentáculos)",
 "epoca": "en inglés: una frase SOLO con el paisaje y la arquitectura (sin años, nombres de lugares, ropa ni personajes: el dibujante los escribe como letras)",
 "opcion_a": "máx. 4 palabras", "opcion_b": "máx. 4 palabras",
 "escenas": [{{"texto": "lo que dice el narrador", "plano": "en inglés", "mov": "en inglés", "con_manos": true, "seres": true}}]}}

Reglas:
- De 15 a 17 escenas. Cada "texto" de 8 a 13 palabras. Entre 165 y 200 palabras en total (el video debe pasar de 1 minuto).
- Escena 1: el peligro o lo imposible YA está pasando frente a ti. Nada de "imagina", "sabías que", saludos ni fechas al inicio.
- Escenas 2 y 3: dónde y cuándo estás, y qué no entiendes. Desde ahí la situación empeora en cada escena.
- A mitad, un giro real que sorprenda (lo que hicieron las autoridades, los médicos, los soldados...).
- Al final, el desenlace real y el dato más fuerte. Penúltima escena: "Esto pasó de verdad" y por qué se recuerda.
- Última escena: pregunta qué haría el espectador, opción A u opción B, y termina con "Comenta A o B".
- Es una HISTORIA que vives, no una lista de datos: cada escena es algo que ocurre delante de ti o que te hacen hacer a ti.
  Explicaciones o teorías: máximo 1 escena, y solo cerca del final.
- Años y cantidades en cifras (1518, 400), nunca en letras.
- Marca 1 palabra clave por escena entre asteriscos simples, p. ej. *baile*.
- "con_manos": true solo en 5 o 6 escenas donde tus manos HACEN algo (agarrar, empujar, taparte); en las demás, false.
- "seres": true si en el plano se ven personas o animales; false si solo hay objetos, paisaje o tus manos.
- Los planos tienen que verse muy distintos: usa al menos 5 lugares y 4 distancias (cara pegada a ti, mirar arriba, mirar abajo,
  vista lejana, algo que viene corriendo hacia ti, un objeto muy cerca). No pongas gente mirando a los lados de una calle en más de 2.
- Si salen guardias, médicos, soldados o autoridades, describe su ropa exacta de ESA época y lugar. Sin libros, carteles ni papeles escritos.
- "plano" (20 a 35 palabras en inglés): UN instante claro de lo que ven tus ojos: quién está delante, qué hace, expresión, lugar, luz.
  Cada plano cambia mucho del anterior (cara muy cerca, multitud, calle lejana, mirar hacia arriba, tus manos con un objeto).
  Si la frase habla de un animal u objeto, ESE es el protagonista del plano: descríbelo por su forma (p. ej. "a flock of emus: tall
  brown flightless birds with long bare necks and long legs, running on the ground"). Que se entienda sin oír la voz.
  Si sale gente, describe su ropa; si la escena es de animales, no pongas gente. Máximo 1 o 2 personajes principales por plano. Nada de personas famosas con su cara real.
- "mov" (12 a 25 palabras en inglés): qué se mueve en ese plano durante 3 segundos. Movimientos simples. No escribas "camera", "hands"
  ni "handheld" (el modelo dibuja cámaras y manos): di "toward the viewer".
- Nada de sangre, cadáveres, heridas ni crueldad: sugiere el peligro con caras, sombras, humo o gente corriendo."""


def revisar_pov(g):
    esc = g.get("escenas") or []
    if not 13 <= len(esc) <= 19:
        raise ValueError(f"{len(esc)} escenas; deben ser de 15 a 17")
    for e in esc:
        e["texto"] = re.sub(r"\b(a|d)\.\s?C\.?", lambda m: ("antes" if m[1] == "a" else "después") + " de Cristo", e.get("texto") or "")
        if not 3 <= len(e["texto"].split()) <= 17:
            raise ValueError(f"texto de {len(e['texto'].split())} palabras; deben ser de 8 a 13: {e['texto'][:60]}")
        if len((e.get("plano") or "").split()) < 10 or len((e.get("mov") or "").split()) < 5:
            raise ValueError("cada escena necesita 'plano' y 'mov' completos en inglés")
    pal = sum(len(e["texto"].split()) for e in esc)
    if not 150 <= pal <= 225:
        raise ValueError(f"{pal} palabras en total; deben ser de 165 a 200")
    if not str(g.get("gancho", "")).upper().startswith("POV") or not g.get("manos") or not g.get("epoca"):
        raise ValueError("faltan 'gancho' con POV:, 'manos' o 'epoca'")
    if not g.get("opcion_a") or not g.get("opcion_b"):
        raise ValueError("faltan las opciones A y B")


def _kaggle(nombre, etapa, planos, fuentes, minutos):
    """Corre una etapa de datos/kaggle/pov.py en la GPU gratis y devuelve la carpeta con lo que hizo."""
    k, salida = SALIDA / f"kernel-{nombre}", SALIDA / nombre
    k.mkdir(parents=True, exist_ok=True)
    codigo = (AQUI / "kaggle" / "pov.py").read_text(encoding="utf-8")
    codigo = codigo.replace("__PLANOS__", base64.b64encode(json.dumps(planos).encode()).decode())
    (k / "pov.py").write_text(f"""import base64, subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers", "accelerate", "peft", "ftfy", "imageio-ffmpeg", "sentencepiece"])
open("/tmp/pov.py", "wb").write(base64.b64decode("{base64.b64encode(codigo.encode()).decode()}"))
subprocess.run([sys.executable, "/tmp/pov.py", "{etapa}"], check=True)
""", encoding="utf-8")
    yo = "jeffersonencarnacion/curioso-pov-"
    (k / "kernel-metadata.json").write_text(json.dumps({
        "id": yo + nombre, "title": "curioso-pov-" + nombre, "code_file": "pov.py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_internet": True, "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [], "competition_sources": [], "kernel_sources": [yo + f for f in fuentes]}))
    r = subprocess.run([sys.executable, str(BASE / "frutinovela" / "kaggle" / "correr.py"), str(k), str(salida), str(minutos)])
    for f in sorted(salida.glob("registro_*.txt")):
        log(f.read_text(encoding="utf-8")[-1800:])
    if r.returncode:   # si no terminó, lo bajado podría ser de otro video: no se usa
        for f in [*salida.glob("*.jpg"), *salida.glob("*.mp4")]:
            f.unlink()
    return salida


CRUDO = "https://raw.githubusercontent.com/jeffersonrosariodeleon21-sudo/clipazos/dibujos-{}/plano_{:02d}.jpg"


def _bajar_aprobados(tema, n):
    """Dibujos ya revisados a mano: viven en la rama dibujos-<tema>, donde ninguna otra corrida los pisa."""
    salida = SALIDA / "dibujos"
    salida.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (salida / f"plano_{i:02d}.jpg").write_bytes(bajar(CRUDO.format(tema, i)))
    return salida


def _jpg(im, lado=512):
    e = lado/max(im.shape[:2])
    j = cv2.imencode(".jpg", cv2.resize(im, None, fx=e, fy=e, interpolation=cv2.INTER_AREA), [1, 82])[1]
    return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(j.tobytes()).decode()}}


def revisar_dibujos(g, rutas):
    """Gemini mira cada dibujo. Devuelve {número: descripción corregida en inglés} de los que hay que repetir."""
    malos = {}
    for k in range(0, len(rutas), 8):
        partes = []
        for i in range(k, min(k + 8, len(rutas))):
            e = g["escenas"][i]
            if not rutas[i].exists():
                malos[i] = e["plano"]
                continue
            partes += [{"text": f"DIBUJO {i}. El narrador dice: {e['texto']} | Se pidió: {e['plano']}"}, _jpg(cv2.imread(str(rutas[i])))]
        if not partes:
            continue
        partes.append({"text": f"""Son dibujos de un video animado sobre: {g['gancho']}. Época: {g['epoca']}
Revisa cada uno con ojo crítico. Está MAL si: no se ve lo que dice el narrador (p. ej. habla de aves y solo hay personas), el animal u
objeto principal es otro o está mezclado con personas, hay ropa, vehículos u objetos de otra época, caras o manos deformes, sangre,
letras inventadas o un borde negro. Para los que estén MAL escribe una descripción nueva EN INGLÉS (25 a 40 palabras), más simple y
directa: el protagonista primero, descrito por su forma, y sin nombrar lo que no quieres que salga.
Responde SOLO JSON: {{"dibujos": [{{"n": 0, "bien": true, "motivo": "", "nuevo": ""}}]}}"""})
        for x in T.extraer_json(gemini_fotos(partes)).get("dibujos", []):
            if x.get("bien") is False and str(x.get("n")).isdigit() and k <= int(x["n"]) < min(k + 8, len(rutas)):
                log(f"   dibujo {x['n']} mal: {str(x.get('motivo'))[:120]}")
                malos[int(x["n"])] = x.get("nuevo") or g["escenas"][int(x["n"])]["plano"]
    return malos


def clips_deformes(clips):
    """Números de los clips que se deforman al moverse: de esos se usa el dibujo con acercamiento."""
    malos = set()
    hay = [(i, c) for i, c in enumerate(clips) if c]
    for k in range(0, len(hay), 6):
        partes = []
        for i, c in hay[k:k+6]:
            v = cv2.VideoCapture(c); n = int(v.get(cv2.CAP_PROP_FRAME_COUNT)); fs = []
            for q in (0, n//2, n - 3):
                v.set(cv2.CAP_PROP_POS_FRAMES, max(0, q)); ok, f = v.read()
                if ok:
                    fs.append(cv2.resize(f, (288, 512), interpolation=cv2.INTER_AREA))
            if fs:
                partes += [{"text": f"CLIP {i}: inicio, mitad y final"}, _jpg(np.hstack(fs), 864)]
        partes.append({"text": """Son cuadros de clips animados. Marca un clip como malo SOLO si en la mitad o el final algo claramente se
deforma: caras derretidas, manos o brazos que aparecen de la nada, manchas de color, cuerpos fundidos. El movimiento normal está bien.
Responde SOLO JSON: {"malos": [números]}"""})
        malos |= {int(x) for x in T.extraer_json(gemini_fotos(partes)).get("malos", []) if str(x).isdigit()}
    return malos


def dibujar_en_kaggle(g):
    """Dibuja los planos, los revisa, repite los malos y anima. Deja en cada escena la ruta de su clip y su dibujo."""
    esc = g["escenas"]
    def pedido(i, plano, semilla):
        e = esc[i]
        return {"n": i, "semilla": semilla, "imagen": DIBUJO.format(
            manos=(g["manos"].rstrip(". ") + ". ") if e.get("con_manos") else "", plano=plano,
            epoca=re.sub(r"\b\d{3,4}\b", "", g["epoca"]), ojos=OJOS if e.get("seres", True) else "")}
    etapa = (os.environ.get("ETAPA") or "todo").strip()   # dibujos = solo dibujar; clips = animar los dibujos ya revisados
    if etapa == "clips":
        d1 = _bajar_aprobados(g["id"], len(esc))
    else:
        d1 = _kaggle("dibujos", "imagenes", [pedido(i, e["plano"], e.get("semilla", 7 + i)) for i, e in enumerate(esc)], [], 75)
    rutas = [d1 / f"plano_{i:02d}.jpg" for i in range(len(esc))]
    if sum(r.exists() for r in rutas) < len(esc)*.8:
        fallo("La GPU gratis no hizo los dibujos; hoy no hay video.")
    if etapa == "dibujos":
        log("Dibujos listos para revisar a mano (rama curioso-previa).")
        sys.exit(0)
    fuentes = [] if etapa == "clips" else ["dibujos"]
    try:
        # con ETAPA=clips los dibujos ya se revisaron: solo se repiten los que traigan "arreglo" en el guion
        malos = {i: e["arreglo"] for i, e in enumerate(esc) if e.get("arreglo")} if etapa == "clips" else revisar_dibujos(g, rutas)
    except T.SinDatos as ex:
        log(f"   sin revisión ({ex})")
        malos, g["sin_revisar"] = {}, True
    log(f"   dibujos por repetir: {sorted(malos)}")
    if malos:
        d2 = _kaggle("arreglos", "imagenes", [dict(pedido(i, t, 100 + i), n=i) for i, t in malos.items()], [], 60)
        fuentes.append("arreglos")
        for i in malos:
            r = d2 / f"plano_{i:02d}.jpg"
            if r.exists():
                rutas[i] = r
                esc[i]["plano"] = malos[i]
    mov = [{"n": i, "de": CRUDO.format(g["id"], i) if etapa == "clips" and rutas[i].parent.name == "dibujos" else rutas[i].parent.name, "mov": f"{e['mov']}. " + ("The viewer's hands move naturally. " if e.get("con_manos") else "")
            + "Fixed point of view, only the characters and background move. 3D cartoon animation, cel shading, consistent characters, smooth simple motion."}
           for i, e in enumerate(esc) if rutas[i].exists()]
    c = _kaggle("clips", "clips", mov, fuentes, 120)
    for i, e in enumerate(esc):
        f = c / f"clip_{i:02d}.mp4"
        e["clip"], e["foto"] = (str(f) if f.exists() else None), (str(rutas[i]) if rutas[i].exists() else None)
    if sum(bool(e["clip"]) for e in esc) < len(esc)*.8:
        fallo("La GPU gratis no terminó las animaciones; hoy no hay video.")
    try:
        feos = clips_deformes([e["clip"] for e in esc])
        log(f"   clips deformes (se usa el dibujo): {sorted(feos)}")
        for i in feos:
            if i < len(esc) and esc[i]["foto"]:
                esc[i]["clip"] = None
    except T.SinDatos as ex:
        log(f"   no pude revisar los clips: {ex}")


def hacer_pov(tema):
    listo = AQUI / "guiones" / f"{tema['id']}.json"
    if listo.exists():   # guion escrito y revisado a mano: no gasta Gemini
        log("   uso el guion ya escrito")
        return json.loads(listo.read_text(encoding="utf-8"))
    arts = []
    for a in tema["articulos"]:
        t, x, _ = articulo(a)
        log(f"   artículo: {t} ({len(x)} letras)")
        if len(x) >= 600:
            arts.append((t, x))
    if not arts:
        raise T.SinDatos("Wikipedia no tiene suficiente")
    hechos = "\n\n".join(f"## {t}\n{x[:16000 // len(arts)]}" for t, x in arts)
    base, error = prompt_pov(tema, hechos), ""
    for _ in range(6):
        texto, _f = T.gemini(base + (f"\n\nTU INTENTO ANTERIOR FALLÓ POR: {error}. Corrígelo." if error else ""), json_mode=True)
        try:
            g = T.extraer_json(texto)
            revisar_pov(g)
            verificar(g, "NOTA: el guion está narrado en segunda persona; que el espectador esté allí, lo que siente, ve u oye, y la "
                         "pregunta final A o B son recursos permitidos. Los datos concretos no: esos deben estar aquí.\n" + hechos)
            break
        except Exception as ex:  # noqa
            error = str(ex)[:400]
            log(f"   guion no válido ({error}), reintento")
    else:
        raise T.SinDatos("Gemini no logró un guion con todos los datos respaldados")
    g["articulos"], g["fotos"] = [t for t, _ in arts], []
    for e in g["escenas"]:
        log(f"   · {e['texto']}")
    return g


# ---------------- elegir, medir y publicar ----------------
def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:  # noqa
        return {"canal": "", "hechos": []}


def elegir(est, temas):
    """Lista de temas a probar, el mejor primero. Con 3+ videos medidos por categoría, prefiere la que más vistas trae."""
    if os.environ.get("TEMA"):
        return [(c, t) for c, l in temas.items() for t in l if t["id"] == os.environ["TEMA"].strip()]
    hechos = {h["id"] for h in est["hechos"] if h.get("modo") != "no"}
    cat = (os.environ.get("CATEGORIA") or "auto").strip()
    libres = {c: [t for t in l if t["id"] not in hechos] for c, l in temas.items() if cat in ("", "auto", c)}
    por = {}
    for h in est["hechos"]:
        if isinstance(h.get("vistas"), (int, float)):
            por.setdefault(h["categoria"], []).append(h["vistas"])
    med = {c: statistics.median(v) for c, v in por.items() if len(v) >= 3 and libres.get(c)}
    orden = [c for c in libres if libres[c]]  # historia primero: es el tema principal
    if len(med) >= 2 and random.random() < .75:
        mejor = max(med, key=med.get)
        orden.sort(key=lambda c: c != mejor)
    elif len(est["hechos"]) % 4 == 3:
        orden = orden[1:] + orden[:1]  # 1 de cada 4 videos prueba otra categoría
    return [(c, t) for c in orden for t in libres[c]]


def canal_tiktok(nombre):
    nombre = nombre.lower().lstrip("@").strip()
    if not nombre or publicar.TRADING_CANAL in nombre:
        return None
    for o in publicar.gql("query { account { organizations { id } } }")["account"]["organizations"]:
        for c in publicar.gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service } }",
                              {"o": o["id"]})["channels"]:
            if c["service"] == "tiktok" and nombre in (c.get("name") or "").lower().replace("@", ""):
                return c
    return None


def medir(est, canal):
    import lentes
    vistas = {n["id"]: lentes._metrica(n, "views", "impressions", "reach") for n in lentes._posts_enviados(canal)}
    for h in est["hechos"]:
        if h.get("post") in vistas:
            h["vistas"] = vistas[h["post"]]


def texto_post(g):
    tags = " ".join("#" + t.lstrip("#") for t in (g.get("hashtags") or [])[:5])
    autores = sorted({f["autor"] for f in g["fotos"] if f["licencia"].lower().startswith("cc by") and f["autor"]})
    cred = "Fuente: Wikipedia" + (". Animación hecha con IA" if ESTILO == "pov" else "") + (". Fotos (CC BY): " + ", ".join(autores) if autores else "")
    return publicar.limpio(f"{g.get('descripcion', '')}\n\n{cred}\n{tags}", 2000)


def subir(video, tag):
    r = subprocess.run(["gh", "release", "create", tag, "--repo", os.environ["GITHUB_REPOSITORY"], "--title", tag,
                        "--notes", "Video de datos curiosos."], capture_output=True, text=True)
    if r.returncode != 0:
        fallo("No pude subir el video: " + (r.stderr or r.stdout)[:200])
    publicar.RELEASE["tag"] = tag
    return publicar.subir_publico(video)


def main():
    est = leer_estado()
    est.setdefault("hechos", [])
    modo = (os.environ.get("PUBLICAR") or "no").strip().lower()
    ahora = dt.datetime.now(NY)
    canal = None
    if modo in ("si", "borrador"):
        canal = canal_tiktok(est.get("canal", "")) if os.environ.get("BUFFER_API_KEY") else None
        if not canal:
            log("   todavía no hay cuenta de TikTok conectada para Curioso: el video sale solo como prueba")
            modo = "no"
        else:
            if any(h["fecha"] == f"{ahora:%Y-%m-%d}" and h.get("modo") == "si" for h in est["hechos"]) and not os.environ.get("TEMA"):
                log("Hoy ya se programó el video."); return
            try:
                medir(est, canal)
            except Exception as ex:  # noqa
                log(f"   no pude medir: {ex}")
    temas = json.loads((AQUI / "temas.json").read_text(encoding="utf-8"))
    if ESTILO == "pov":
        temas = {c: [t for t in l if t.get("pov")] for c, l in temas.items()}
    opciones = elegir(est, temas)
    if not opciones:
        fallo("Ya usé todos los temas; pide más temas para Curioso.")
    g = None
    for cat, tema in opciones[:3]:
        log(f"Tema: {tema['id']} ({cat})")
        try:
            g = hacer_pov(tema) if ESTILO == "pov" else hacer_guion(tema)
            break
        except T.SinDatos as ex:
            log(f"   {ex}: pruebo otro tema")
    if not g:
        fallo("No conseguí un guion con datos y fotos buenos en 3 temas.")
    SALIDA.mkdir(exist_ok=True)
    if ESTILO == "pov":
        g["id"] = tema["id"]
        dibujar_en_kaggle(g)
        if g.get("sin_revisar") and modo == "si":
            modo = "borrador"   # nadie revisó los dibujos: no se publica solo
    (SALIDA / "guion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    video = SALIDA / f"curioso-{tema['id']}.mp4"
    import video_datos
    import video_pov
    dur = (video_pov if ESTILO == "pov" else video_datos).main(g, str(video))
    if not video.exists() or video.stat().st_size < 500_000:
        fallo("El video no se generó bien.")
    post = texto_post(g)
    (SALIDA / "textos.txt").write_text(f"{g['titulo']}\n\n{post}\n", encoding="utf-8")
    url = subir(video, f"curioso-{ahora:%Y%m%d-%H%M}")
    hecho = {"id": tema["id"], "categoria": cat, "fecha": f"{ahora:%Y-%m-%d}", "titulo": g["titulo"], "modo": modo,
             "dur": round(dur), "url": url, "texto": post}
    if canal:
        hh, mm = (os.environ.get("HORA") or "18:07").split(":")
        cuando = max(ahora.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0),
                     dt.datetime.now(NY) + dt.timedelta(minutes=15))
        inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
               "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
               "assets": [{"video": {"url": url}}], "text": post}
        if modo == "borrador":
            inp["saveToDraft"] = True
        r = publicar.gql(publicar.CREAR, {"input": inp})["createPost"]
        if r.get("__typename") != "PostActionSuccess":
            fallo("Buffer no aceptó el video: " + str(r.get("message") or r)[:200])
        hecho["post"] = r["post"]["id"]
        avisar("Curioso: video listo", f"{g['titulo']} · sale {cuando:%I:%M %p}{' (borrador)' if modo == 'borrador' else ''}", url)
    else:
        avisar("Curioso: video de prueba listo", f"{g['titulo']} · tócalo para verlo. No se publicó.", url)
    est["hechos"] = (est["hechos"] + [hecho])[-200:]
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
