"""Calendario de contenido.

Los domingos arma la semana (lunes a domingo) de todas las cuentas: qué se publica cada día y con qué idea.
Guarda el resultado en estado/calendario.json para que la Torre lo muestre. Solo planea: no publica ni escribe a nadie.
Usa Gemini (gratis); si falla, deja un calendario básico con los horarios fijos de los bots.
No usa Claude. Variables: GEMINI_API_KEY (opcional), NTFY_TOPIC (opcional), GEMINI_MODELO (opcional).
"""
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "estado" / "calendario.json"
CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
# Cuentas y qué publican (según los horarios de sus workflows). dias = 0 lunes ... 6 domingo
CUENTAS = {
    "JR Web Studio (Promotor)": {"dias": [0, 1, 2, 3, 4, 5, 6], "hora": "9:40 AM", "que": "reel para negocios locales"},
    "Trading (Director)": {"dias": [0, 1, 2, 3, 4, 5, 6], "hora": "8:45 AM", "que": "video de trading/mercados"},
    "Clips de streamers (Cazaclips)": {"dias": [0, 1, 2, 3, 4, 5, 6], "hora": "11:30 PM", "que": "clips de GTA 6"},
    "Frutinovela (Mango)": {"dias": [0, 1, 2, 3, 4, 5, 6], "hora": "5:10 PM", "que": "capítulo de la novela"},
}


def log(*a):
    print(*a, flush=True)


def avisar(titulo, msg):
    if not TEMA:
        return
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://ntfy.sh/{TEMA}", data=msg.encode("utf-8"),
            headers={"Title": urllib.parse.quote(titulo), "Tags": "calendar"}), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def leer(nombre):
    try:
        return json.loads((RAIZ / "estado" / nombre).read_text(encoding="utf-8"))
    except Exception:  # noqa
        return {}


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


def gemini(prompt):
    for m in modelos()[:4]:
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"}}
        try:
            r = urllib.request.urlopen(urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={CLAVE}",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=120)
            j = json.loads(r.read())
            t = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"]).strip()
            if t:
                log(f"gemini {m}: ok")
                return t
        except Exception as e:  # noqa
            log(f"gemini {m}:", str(e)[:150])
    return None


def limpio(x, largo=200):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:largo]


def contexto():
    """Resumen corto de lo reciente, para que Gemini no repita ideas."""
    partes = []
    pr = leer("promotor.json").get("hechos", [])[-8:]
    partes.append("Últimos reels de JR Web Studio: " + "; ".join(limpio(h.get("gancho"), 80) for h in pr))
    tr = leer("trading.json")
    partes.append("Últimos videos de trading: " + "; ".join(limpio(p.get("titulo"), 80) for p in tr.get("posts", [])[-6:]))
    t = leer("tendencias.json")
    if t.get("temas"):
        partes.append("Tendencias recientes: " + "; ".join(limpio(x, 100) for x in t["temas"][:5]))
    return "\n".join(partes)


def base(lunes):
    """Calendario básico (sin IA): solo horarios fijos."""
    sem = []
    for i in range(7):
        dia = lunes + timedelta(days=i)
        pubs = [{"cuenta": c, "hora": d["hora"], "que": d["que"], "idea": ""} for c, d in CUENTAS.items() if i in d["dias"]]
        sem.append({"dia": DIAS[i], "fecha": dia.strftime("%Y-%m-%d"), "publicaciones": pubs})
    return sem


def main():
    hoy = datetime.now(timezone.utc).date()
    lunes = hoy + timedelta(days=(7 - hoy.weekday()) % 7 or 7) if hoy.weekday() == 6 else hoy - timedelta(days=hoy.weekday())
    sem = base(lunes)
    ideas = False
    if CLAVE:
        cuentas = "\n".join(f"- {c}: {d['que']}" for c, d in CUENTAS.items())
        t = gemini(f"""Planea una semana de contenido (lunes {lunes} a domingo) en español para estas cuentas:
{cuentas}
{contexto()}
Da una idea corta y concreta por cuenta y por día, variada (no repitas), sin cifras inventadas ni promesas de ganancias.
Responde SOLO JSON: {{"semana": [{{"dia": "Lunes", "ideas": {{"<nombre exacto de la cuenta>": "idea"}}}}, ... 7 días]}}""")
        try:
            j = json.loads(t[t.find("{"):t.rfind("}") + 1])
            por_dia = {limpio(x.get("dia")).lower(): x.get("ideas") or {} for x in j.get("semana", []) if isinstance(x, dict)}
            for d in sem:
                ide = por_dia.get(d["dia"].lower(), {})
                if isinstance(ide, dict):
                    for p in d["publicaciones"]:
                        p["idea"] = limpio(ide.get(p["cuenta"]))
                        ideas = ideas or bool(p["idea"])
        except Exception as e:  # noqa
            log("No entendí a Gemini:", str(e)[:100])
    else:
        log("Sin GEMINI_API_KEY: calendario básico, sin ideas.")
    out = {"generado": hoy.strftime("%Y-%m-%d"), "semana_del": lunes.strftime("%Y-%m-%d"), "con_ideas": ideas, "dias": sem}
    SALIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log("Guardado", SALIDA)
    avisar("Calendario de contenido", f"Semana del {lunes}: {sum(len(d['publicaciones']) for d in sem)} publicaciones planeadas.")


if __name__ == "__main__":
    main()
