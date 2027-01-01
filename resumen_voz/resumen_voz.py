"""Resumen por voz (idea 30 del plan de 30).

Cada noche toma lo que hizo el General en el día (estado/general.json) y lo cuenta en ~1 minuto de audio,
en español sencillo, con la voz gratis Kokoro. Lo sube como mp3 público (release "resumen-voz"),
guarda estado/resumen_voz.json (para la Torre) y le manda a Jeff un aviso al teléfono con el botón "Escuchar".
IAs gratis: Gemini y, si no hay cuota, Groq. Si ninguna responde, lee el informe limpio. No usa Claude.

Variables: GEMINI_API_KEY, GROQ_API_KEY (opcional), NTFY_TOPIC, GH_TOKEN, KOKORO_DIR, PRUEBA=si (no sube ni avisa).
"""
import json
import os
import re
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
NY = ZoneInfo("America/New_York")
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
PRUEBA = os.environ.get("PRUEBA", "").strip().lower() in ("si", "sí", "1", "true")
MODELO = os.environ.get("KOKORO_DIR", os.path.expanduser("~/kokoro"))
SALIDA = RAIZ / "salida"
ETIQUETA = "resumen-voz"
GUARDAR_DIAS = 14  # audios que se quedan en la release (los más viejos los borra este mismo bot: son suyos)

# Cómo se pronuncian algunas palabras (la voz lee esto)
PRON = [(r"JR Web Studio", "Yei Ar Web Estudio"), (r"\bJR\b", "Yei Ar"), (r"WhatsApp", "guatsap"), (r"Google", "Gúgol"),
        (r"Instagram", "Ínstagram"), (r"TikTok", "Tik Tok"), (r"New Jersey|Nueva Jersey", "Nueva Yérsi"), (r"\bKDP\b", "ka de pe"),
        (r"Gemini", "Yémini"), (r"Hotmart", "Jotmart"), (r"\bGitHub\b", "Guit Jab"), (r"%", " por ciento"), (r"\$\s?([\d.,]+)", r"\1 dólares")]


def log(*a):
    print(*a, flush=True)


def informes_de_hoy():
    est = json.loads((RAIZ / "estado/general.json").read_text())
    hoy = f"{datetime.now(NY):%Y-%m-%d}"
    hist = [h for h in est.get("historial", []) if str(h.get("fecha", "")).startswith(hoy)]
    if not hist and est.get("ultimo"):
        hist = [{"fecha": hoy, "resumen": est["ultimo"].get("reporte", "")}]
    return hoy, hist


def metricas_jrwebstudio():
    # Recoge métricas de prospección y seguimiento para reportar el camino a la primera venta
    partes = []

    # 1. Prospectos registrados y su estado
    for nom in ("estado/prospectos.json", "estado/prospeccion.json"):
        ruta = RAIZ / nom
        if ruta.exists():
            try:
                datos = json.loads(ruta.read_text(encoding="utf-8"))
                lista = datos if isinstance(datos, list) else datos.get("prospectos", datos.get("leads", []))
                if isinstance(lista, list) and lista:
                    conteo = len(lista)
                    estados = {}
                    for p in lista:
                        if isinstance(p, dict):
                            st = p.get("estado") or p.get("status") or "nuevo"
                            estados[st] = estados.get(st, 0) + 1
                    detalles = ", ".join(f"{v} {k}" for k, v in estados.items())
                    partes.append(f"Prospección: {conteo} prospectos en total ({detalles}).")
                elif isinstance(datos, dict) and "total" in datos:
                    partes.append(f"Prospección: {datos.get('total')} prospectos.")
            except Exception as e:
                log("error leyendo prospectos:", e)
            break

    # 2. Seguimientos realizados o pendientes
    for nom in ("estado/seguimiento.json", "estado/seguimientos.json"):
        ruta = RAIZ / nom
        if ruta.exists():
            try:
                datos = json.loads(ruta.read_text(encoding="utf-8"))
                lista = datos if isinstance(datos, list) else datos.get("seguimientos", datos.get("historial", []))
                if isinstance(lista, list) and lista:
                    partes.append(f"Seguimiento: {len(lista)} seguimientos registrados.")
                elif isinstance(datos, dict):
                    tot = datos.get("total", datos.get("realizados", len(datos)))
                    partes.append(f"Seguimiento: {tot} contactos en seguimiento.")
            except Exception as e:
                log("error leyendo seguimiento:", e)
            break

    # 3. Estado consolidado de jrwebstudio.json si existe
    ruta_jr = RAIZ / "estado/jrwebstudio.json"
    if ruta_jr.exists():
        try:
            datos_jr = json.loads(ruta_jr.read_text(encoding="utf-8"))
            if isinstance(datos_jr, dict):
                resumen = datos_jr.get("resumen") or datos_jr.get("estado")
                if resumen:
                    partes.append(f"Estado JR Web Studio: {resumen}.")
        except Exception as e:
            log("error leyendo jrwebstudio.json:", e)

    return " ".join(partes) if partes else "Sin prospección nueva registrada hoy; foco en cerrar la primera venta."


def limpio(t):
    t = re.sub(r"[^\w\s.,;:¿?¡!()%$/+\-áéíóúüñÁÉÍÓÚÜÑ]", " ", t or "")
    return re.sub(r"\s+", " ", t).strip()


def pedir_ia(prompt):
    clave = os.environ.get("GEMINI_API_KEY", "").strip()
    for m in ("gemini-flash-latest", "gemini-flash-lite-latest"):
        if not clave:
            break
        try:
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.5}}
            r = urllib.request.urlopen(urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={clave}",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=120)
            t = "".join(p.get("text", "") for p in json.loads(r.read())["candidates"][0]["content"]["parts"]).strip()
            if t:
                log("IA: Gemini", m)
                return t
        except Exception as e:  # noqa
            log("Gemini", m, str(e)[:120])
    groq = os.environ.get("GROQ_API_KEY", "").strip()
    if groq:
        try:
            body = {"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.5}
            r = urllib.request.urlopen(urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {groq}", "User-Agent": "resumen-voz"}), timeout=120)
            t = json.loads(r.read())["choices"][0]["message"]["content"].strip()
            if t:
                log("IA: Groq")
                return t
        except Exception as e:  # noqa
            log("Groq", str(e)[:120])
    return None


def guion(hoy, hist, met_jr=None):
    if met_jr is None:
        met_jr = metricas_jrwebstudio()
    crudo = "\n\n".join(f"[{h.get('fecha')}] {h.get('resumen', '')}" for h in hist)[-6000:]
    prompt = f"""Eres el General, el bot jefe de los bots de Jeff. Cuéntale a Jeff, en voz alta, cómo fue el día {hoy}.
Reglas:
- Español latino sencillo, cálido y directo, como un mensaje de voz a un amigo (Jeff no es técnico).
- Entre 120 y 160 palabras (más o menos 1 minuto hablado). Sin emojis, sin listas, sin markdown, sin enlaces.
- Empieza con "Hola Jeff, soy el General." Luego: lo más importante del día, lo que mejoré, y qué necesito de él (si algo).
- Incluye el avance de JR Web Studio hacia la primera venta (prospección y seguimiento con los datos provistos abajo).
- Solo cosas que estén en los informes de abajo: no inventes números, ventas ni clientes.
- Escribe los números como se dicen (por ejemplo "diez mil cuarenta y tres dólares").
INFORMES DE HOY:
{crudo}

MÉTRICAS DE PROSPECCIÓN Y SEGUIMIENTO (JR WEB STUDIO):
{met_jr}"""
    t = pedir_ia(prompt)
    if t:
        t = limpio(t)
        if 300 < len(t) < 1600:
            return t
    # Sin IA: lee el primer informe limpio e incluye el avance de JR Web Studio
    base = limpio(hist[-1].get("resumen", "")) if hist else "Hoy no tengo informe todavía."
    extra_jr = f" En JR Web Studio: {limpio(met_jr)}." if met_jr else ""
    return ("Hola Jeff, soy el General. " + base + extra_jr)[:900]


def hablar(texto, ruta_mp3):
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    dicho = texto
    for pat, rep in PRON:
        dicho = re.sub(pat, rep, dicho)
    tts = Kokoro(f"{MODELO}/kokoro.onnx", f"{MODELO}/voices.bin")
    # Por frases: así la voz no se traba con textos largos
    frases = [f for f in re.split(r"(?<=[.!?])\s+", dicho) if f.strip()]
    pistas, sr = [], 24000
    for f in frases:
        a, sr = tts.create(f, voice=os.environ.get("VOZ_ES", "em_alex"), speed=1.0, lang="es-419")
        pistas += [a.astype(np.float32), np.zeros(int(sr * 0.3), np.float32)]
    audio = np.concatenate(pistas)
    wav = ruta_mp3.with_suffix(".wav")
    sf.write(wav, audio, sr)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ac", "1", "-b:a", "64k", str(ruta_mp3)], check=True)
    wav.unlink()
    return len(audio) / sr


def subir(ruta):
    subprocess.run(["gh", "release", "create", ETIQUETA, "--repo", REPO, "--title", "Resumen por voz del General",
                    "--notes", "Audios diarios del General (1 minuto). Los hace el bot resumen_voz."], capture_output=True, text=True)
    r = subprocess.run(["gh", "release", "upload", ETIQUETA, str(ruta), "--repo", REPO, "--clobber"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("no pude subir el audio: " + r.stderr[:300])
    # Limpieza: solo borra audios viejos de ESTA release (los creó este bot)
    try:
        rel = json.loads(subprocess.run(["gh", "api", f"repos/{REPO}/releases/tags/{ETIQUETA}"], capture_output=True, text=True).stdout)
        viejos = sorted((a for a in rel.get("assets", []) if re.match(r"resumen-\d{4}-\d{2}-\d{2}\.mp3$", a["name"])),
                        key=lambda a: a["name"])[:-GUARDAR_DIAS]
        for a in viejos:
            subprocess.run(["gh", "api", "-X", "DELETE", f"repos/{REPO}/releases/assets/{a['id']}"], capture_output=True)
    except Exception as e:  # noqa
        log("limpieza:", e)
    return f"https://github.com/{REPO}/releases/download/{ETIQUETA}/{ruta.name}"


def avisar(texto, url):
    if not TEMA:
        return
    m = {"topic": TEMA, "title": "El General te cuenta el día (1 min)", "message": texto[:900], "tags": ["loud_sound"],
         "click": url, "actions": [{"action": "view", "label": "Escuchar", "url": url}]}
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=json.dumps(m).encode(),
                                                      headers={"Content-Type": "application/json"}), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def main():
    hoy, hist = informes_de_hoy()
    met_jr = metricas_jrwebstudio()
    log("JR WEB STUDIO:", met_jr)
    texto = guion(hoy, hist, met_jr)
    log("GUION:", texto)
    SALIDA.mkdir(exist_ok=True)
    mp3 = SALIDA / f"resumen-{hoy}.mp3"
    segundos = hablar(texto, mp3)
    log(f"Audio: {mp3} ({segundos:.0f} s)")
    if PRUEBA:
        log("PRUEBA: no subo ni aviso.")
        return
    url = subir(mp3)
    datos = {"fecha": hoy, "url": url, "segundos": round(segundos), "texto": texto,
             "actualizado": int(datetime.now(timezone.utc).timestamp())}
    (RAIZ / "estado/resumen_voz.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1))
    avisar(texto, url)
    log("Listo:", url)


if __name__ == "__main__":
    main()
