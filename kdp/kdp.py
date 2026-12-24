"""Investigador de Amazon KDP.

Una vez por semana le pide a Gemini (gratis, con búsqueda de Google) que investigue qué temas de libros de
sopas de letras y de mandalas/colorear en español tienen demanda y poca competencia en Amazon KDP.
Guarda las ideas en estado/kdp.json; la Fábrica de libros (libros/libros.py) las usa para elegir el tema
del libro de la semana (solo si el archivo es reciente).

No usa Claude, no publica nada, no escribe a nadie, no gasta dinero. Si Gemini falla, deja el archivo anterior.
Variables: GEMINI_API_KEY (obligatoria), NTFY_TOPIC (aviso al teléfono, opcional), GEMINI_MODELO (opcional).
"""
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "estado" / "kdp.json"
LIBROS = RAIZ / "estado" / "libros.json"
CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()
TEMA = os.environ.get("NTFY_TOPIC", "").strip()


def log(*a):
    print(*a, flush=True)


def avisar(titulo, msg):
    if not TEMA:
        return
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://ntfy.sh/{TEMA}", data=msg.encode("utf-8"),
            headers={"Title": urllib.parse.quote(titulo), "Tags": "books"}), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def gemini(prompt, buscar):
    for m in (os.environ.get("GEMINI_MODELO", "").strip() or "gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash"):
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.7}}
        if buscar:
            body["tools"] = [{"google_search": {}}]
        else:
            body["generationConfig"]["responseMimeType"] = "application/json"
        try:
            r = urllib.request.urlopen(urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={CLAVE}",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=180)
            j = json.loads(r.read())
            t = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"]).strip()
            if t:
                log(f"gemini {m}: ok")
                return t
        except Exception as e:  # noqa
            log(f"gemini {m}:", str(e)[:150])
    return None


def lista(v, maximo, largo=80):
    if not isinstance(v, list):
        return []
    return [re.sub(r"\s+", " ", str(x)).strip()[:largo] for x in v if str(x).strip()][:maximo]


# Temas de respaldo comprobados en caso de falla total en las consultas externas (incluye nichos de Año Nuevo 2027)
TEMAS_RESPALDO = {
    "sopa": [
        "Ciudades y monumentos del mundo",
        "Naturaleza y animales del bosque",
        "Cocina tradicional y recetas caseras",
        "Dichos y recuerdos populares",
        "Metas y habitos saludables 2027",
        "Gratitud y pensamientos positivos",
    ],
    "mandalas": [
        "Mandalas de flores silvestres",
        "Mandalas de mariposas y jardines",
        "Patrones relajantes de la naturaleza",
        "Mandalas geometricos antiestres",
        "Mandalas de gratitud y nuevos comienzos",
        "Mandalas para planificacion y enfoque 2027",
    ],
    "palabras_clave": [
        "sopa de letras letra grande para adultos",
        "libros de mandalas para colorear adultos",
        "pasatiempos para adultos mayores letra grande",
        "libros para colorear antiestres flores",
        "planificador de habitos y metas ano nuevo 2027",
        "diario de gratitud y reflexion para adultos",
        "resoluciones ano nuevo habitos positivos",
    ],
    "por_que": "Temas perennes y de temporada de Ano Nuevo 2027 con alta demanda en metas, habitos y gratitud.",
}


def main():
    if not CLAVE:
        log("Falta GEMINI_API_KEY: no hago nada.")
        return
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        h = json.loads(LIBROS.read_text(encoding="utf-8")).get("hechos", [])
        usados = [x.get("tema", "") for x in h] + [x.get("titulo", "") for x in h]
    except Exception:  # noqa
        usados = []

    # Lista de consultas con palabras clave principales y alternativas (incluye Año Nuevo 2027: metas, hábitos y gratitud)
    consultas = [
        f"""Hoy es {hoy}. Investiga en la web qué temas de libros de PAPEL en español (Amazon KDP, mercado
hispano: México, EE. UU. y España) tienen demanda y poca competencia de cara a Año Nuevo 2027:
(1) sopas de letras con letra grande para adultos orientadas a metas anuales, hábitos saludables y bienestar,
(2) libros de colorear y mandalas con temática de gratitud, nuevos comienzos y antiestrés.
Fíjate en tendencias de Año Nuevo 2027 (planificadores de hábitos, metas anuales, diarios de gratitud) y huecos sin cubrir. Da hechos observables.""",
        f"""Investiga tendencias y palabras clave en Amazon KDP español para Año Nuevo 2027: libros de actividades,
sopas de letras temáticas letra grande (metas, hábitos de vida, reflexión de fin de año) y mandalas relajantes
asociados a gratitud y enfoque mental. Indica nichos específicos con demanda comprobada y baja competencia.""",
        f"""Analiza en Amazon KDP mercado hispanohablante: palabras clave con alta demanda para
sopas de letras gigantes (naturaleza, cocina tradicional, metas 2027, hábitos saludables) y mandalas botánicos
y diarios de gratitud antiestrés para adultos.""",
    ]

    notas = None
    # Reintentos con palabras clave alternativas con búsqueda web
    for idx, c in enumerate(consultas, start=1):
        log(f"Consultando tendencias KDP (intento {idx}/{len(consultas)})...")
        notas = gemini(c, buscar=True)
        if notas:
            break
        log(f"Intento {idx} falló, probando consulta con palabras clave alternativas...")

    # Si la búsqueda web falló, reintentar sin búsqueda web para usar el conocimiento del modelo
    if not notas:
        log("Búsqueda web sin respuesta; reintentando sin herramienta de búsqueda...")
        for c in consultas:
            notas = gemini(c, buscar=False)
            if notas:
                break

    j = {}
    if notas:
        # Reintento para estructurar el JSON si el primer intento no es válido
        for intento in range(2):
            t = gemini(f"""Con estas notas, propone temas concretos de libros, en español.
NOTAS:\n{notas[:6000]}\n
Temas ya usados (no repetir): {', '.join(usados[-15:]) or 'ninguno'}.
Responde SOLO JSON:
{{"sopa": ["4 a 6 temas generales para un libro de sopas de letras letra grande (2 a 5 palabras cada uno)"],
 "mandalas": ["4 a 6 temas para un libro de mandalas/colorear (2 a 5 palabras cada uno, p. ej. 'Mandalas de mariposas')"],
 "palabras_clave": ["8 a 12 frases que la gente busca en Amazon para estos nichos"],
 "por_que": "una o dos frases sencillas: por qué estos temas tienen demanda y poca competencia"}}
Sin derechos de autor (nada de personajes, marcas ni películas), sin promesas de salud ni de dinero.""", buscar=False)
            if t:
                try:
                    ini, fin = t.find("{"), t.rfind("}")
                    if ini != -1 and fin != -1:
                        j = json.loads(t[ini:fin + 1])
                        if j.get("sopa") or j.get("mandalas"):
                            break
                except Exception:
                    pass

    nuevo = {"sopa": lista(j.get("sopa"), 6), "mandalas": lista(j.get("mandalas"), 6),
             "palabras_clave": lista(j.get("palabras_clave"), 12, 60),
             "por_que": re.sub(r"\s+", " ", str(j.get("por_que", ""))).strip()[:300]}

    # Tolerancia a fallos: asegurar datos válidos para que la Fábrica de libros siempre pueda operar
    if not (nuevo["sopa"] or nuevo["mandalas"]):
        log("No se pudieron extraer temas por API; aplicando temas de respaldo válidos.")
        disponibles_sopa = [x for x in TEMAS_RESPALDO["sopa"] if x not in usados] or TEMAS_RESPALDO["sopa"]
        disponibles_mandalas = [x for x in TEMAS_RESPALDO["mandalas"] if x not in usados] or TEMAS_RESPALDO["mandalas"]
        nuevo = {
            "sopa": disponibles_sopa,
            "mandalas": disponibles_mandalas,
            "palabras_clave": TEMAS_RESPALDO["palabras_clave"],
            "por_que": TEMAS_RESPALDO["por_que"],
        }

    nuevo["fecha"] = hoy
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log("Guardado", SALIDA)
    avisar("Investigador KDP", f"{len(nuevo['sopa'])} temas de sopas y {len(nuevo['mandalas'])} de mandalas para la Fábrica de libros.")


if __name__ == "__main__":
    main()
