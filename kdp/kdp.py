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
    notas = gemini(f"""Hoy es {hoy}. Investiga en la web qué temas de libros de PAPEL en español (Amazon KDP, mercado
hispano: México, EE. UU. y España) tienen demanda y poca competencia en dos nichos: (1) sopas de letras con letra grande
para adultos y abuelos, (2) libros de colorear con mandalas y flores. Fíjate en temporadas cercanas (fiestas, regalos),
búsquedas frecuentes y huecos que casi nadie cubre. Da hechos observables; no inventes cifras ni nombres de autores.""", buscar=True)
    if not notas:
        log("Gemini no respondió; dejo las ideas anteriores.")
        return
    t = gemini(f"""Con estas notas, propone temas concretos de libros, en español.
NOTAS:\n{notas[:6000]}\n
Temas ya usados (no repetir): {', '.join(usados[-15:]) or 'ninguno'}.
Responde SOLO JSON:
{{"sopa": ["4 a 6 temas generales para un libro de sopas de letras letra grande (2 a 5 palabras cada uno)"],
 "mandalas": ["4 a 6 temas para un libro de mandalas/colorear (2 a 5 palabras cada uno, p. ej. 'Mandalas de mariposas')"],
 "palabras_clave": ["8 a 12 frases que la gente busca en Amazon para estos nichos"],
 "por_que": "una o dos frases sencillas: por qué estos temas tienen demanda y poca competencia"}}
Sin derechos de autor (nada de personajes, marcas ni películas), sin promesas de salud ni de dinero.""", buscar=False)
    try:
        j = json.loads(t[t.find("{"):t.rfind("}") + 1])
    except Exception:  # noqa
        j = {}
    nuevo = {"sopa": lista(j.get("sopa"), 6), "mandalas": lista(j.get("mandalas"), 6),
             "palabras_clave": lista(j.get("palabras_clave"), 12, 60),
             "por_que": re.sub(r"\s+", " ", str(j.get("por_que", ""))).strip()[:300]}
    if not (nuevo["sopa"] or nuevo["mandalas"]):
        log("No pude armar las ideas; dejo las anteriores.")
        return
    nuevo["fecha"] = hoy
    SALIDA.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log("Guardado", SALIDA)
    avisar("Investigador KDP", f"{len(nuevo['sopa'])} temas de sopas y {len(nuevo['mandalas'])} de mandalas para la Fábrica de libros.")


if __name__ == "__main__":
    main()
