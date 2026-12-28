"""Copiador de virales.

Una vez por semana le pide a Gemini (gratis) que ordene, a partir de titulares públicos por RSS, qué formatos
están pegando en TikTok/Instagram Reels y escribe recomendaciones concretas en estado/virales.json.
Los guionistas del Promotor y del Director, y el Cazaclips, leen ese archivo.

No usa Claude, no publica nada, no escribe a nadie. Si Gemini falla, deja el archivo anterior como está.
Variables: GEMINI_API_KEY (obligatoria), NTFY_TOPIC (aviso al teléfono, opcional), GEMINI_MODELO (opcional).
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import sys

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tendencias"))
import titulares  # noqa: E402
SALIDA = RAIZ / "estado" / "virales.json"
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
            headers={"Title": urllib.parse.quote(titulo), "Tags": "movie_camera"}), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def modelos():
    fijo = os.environ.get("GEMINI_MODELO", "").strip()
    hay = []
    try:
        t = urllib.request.urlopen(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={CLAVE}", timeout=30).read()
        for m in json.loads(t).get("models", []):
            n = m["name"].replace("models/", "")
            if "flash" in n and "generateContent" in m.get("supportedGenerationMethods", []) \
                    and not re.search(r"image|tts|audio|live|embed|thinking|exp|preview", n):
                hay.append(n)
    except Exception as e:  # noqa
        log("modelos:", e)
    hay.sort(key=lambda n: ("lite" in n, [-int(x) for x in re.findall(r"\d+", n)][:2]))
    return ([fijo] if fijo else []) + hay[:3] + ["gemini-flash-latest"]


def gemini(prompt, buscar):
    for m in modelos()[:4]:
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
            if "429" in str(e) or "503" in str(e):
                time.sleep(20)  # límite por minuto del plan gratis
    return None


def lista(v, maximo, largo=220):
    if not isinstance(v, list):
        return []
    return [re.sub(r"\s+", " ", str(x)).strip()[:largo] for x in v if str(x).strip()][:maximo]


def main():
    if not CLAVE:
        log("Falta GEMINI_API_KEY: no hago nada.")
        return
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # Paso 1: titulares públicos por RSS. Paso 2: Gemini los convierte en consejos ordenados.
    notas = "\n".join(titulares.leer([("TikTok algorithm", "en"), ("TikTok viral video format", "en"), ("Instagram Reels tips", "en"), ("algoritmo TikTok", "es"), ("GTA 6 clips virales", "es"), ("short form video hooks", "en")], dias=30, paises=()))
    if not notas:
        log("No conseguí titulares; dejo las sugerencias anteriores.")
        avisar("Copiador de virales", "No conseguí titulares esta semana; sigo con las sugerencias anteriores.")
        return
    t = gemini(f"""Con estas notas de investigación, escribe recomendaciones CONCRETAS y cortas en español para los guionistas.
TITULARES REALES (tu única fuente de actualidad; no inventes tendencias, audios ni datos que no estén aquí):\n{notas[:9000]}\n
Responde SOLO JSON con esta forma:
{{"formatos": ["3 a 5 formatos que pegan ahora, en una frase cada uno"],
 "promotor": ["3 a 5 consejos para los reels de JR Web Studio (negocios locales): ganchos, ritmo, texto en pantalla, cierre"],
 "director": ["3 a 5 consejos para los videos de trading/mercados: ganchos, ritmo, texto en pantalla, cierre"],
 "cazaclips": ["3 a 5 consejos para clips de GTA 6 de streamers: título, primeros 2 segundos, pregunta para comentarios"]}}
Nada de precios, cifras inventadas, promesas de ganancias ni nombres de cuentas ajenas.""", buscar=False)
    try:
        j = json.loads((t or "")[(t or "").find("{"):(t or "").rfind("}") + 1])
    except Exception:
        j = {}
    nuevo = {k: lista(j.get(k), 5) for k in ("formatos", "promotor", "director", "cazaclips")}
    if not any(nuevo[k] for k in ("promotor", "director", "cazaclips")):
        log("No pude armar las sugerencias; dejo las anteriores.")
        avisar("Copiador de virales", "No pude ordenar las sugerencias esta semana; sigo con las anteriores.")
        return
    nuevo["fecha"] = hoy
    SALIDA.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log("Guardado", SALIDA)
    avisar("Copiador de virales", f"Nuevas sugerencias ({hoy}): {len(nuevo['formatos'])} formatos para Promotor, Director y Cazaclips.")


if __name__ == "__main__":
    main()
