"""El General: jefe de todos los bots.

Una vez al día:
  1. Revisa cómo va cada bot (estado del Vigilante, corridas de GitHub, errores, vistas, operaciones).
  2. Deshace solo cualquier cambio suyo que haya hecho fallar a un bot.
  3. Le pregunta a un consejo de IAs gratis (Gemini + Groq + OpenRouter, las que tengan clave) qué mejorar.
  4. Hace las mejoras él mismo (cambia el código o los ajustes de los bots) si el consejo las aprueba
     y pasan las pruebas.
  5. Te manda al teléfono (ntfy) cada decisión que tomó, y te PREGUNTA antes de:
       - gastar dinero
       - borrar cuentas, o archivos que él no haya creado
       - cualquier cosa que él mismo crea que necesita tu permiso
No usa Claude: cero créditos.

Variables: GEMINI_API_KEY (obligatoria), GROQ_API_KEY y OPENROUTER_API_KEY (opcionales, más cerebros),
NTFY_TOPIC, GITHUB_TOKEN, GITHUB_REPOSITORY, SOLO_INFORME=si (piensa y avisa pero no cambia nada),
MAX_MEJORAS (default 3).
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ideas  # noqa: E402  (turno de ideas, taller, boleta y meta)
import bot_del_mes  # noqa: E402  (carrera del mes: premia al que más creció y ayuda al que va peor)

RAIZ = Path(__file__).resolve().parent.parent
ESTADO = RAIZ / "estado" / "general.json"
NY = ZoneInfo("America/New_York")
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
SOLO_INFORME = os.environ.get("SOLO_INFORME", "").strip().lower() in ("si", "sí", "1", "true")
if os.environ.get("GITHUB_EVENT_NAME") == "push":  # lo despertó Jeff desde la Torre (puede pedir "solo prueba")
    try:
        _d = json.loads((Path(__file__).resolve().parent.parent / "estado" / "despertar.json").read_text())
        SOLO_INFORME = SOLO_INFORME or (bool(_d.get("prueba")) and time.time() - float(_d.get("t", 0)) < 900)
    except Exception:
        pass
MAX_MEJORAS = int(os.environ.get("MAX_MEJORAS", "8") or 8)
AHORA = datetime.now(timezone.utc)

# Cada bot: su robot en GitHub y los archivos que son "suyos"
BOTS = {
    "Cazaclips": {"wf": "clipazos.yml", "archivos": ["clipazos.py", "publicar.py", "streamers.json"]},
    "Lentes (analista de Cazaclips)": {"wf": "analista.yml", "archivos": ["analista.py"]},
    "Mango (Frutinovela)": {"wf": "frutinovela.yml", "archivos": ["frutinovela/diario.py", "frutinovela/render.py"]},
    "Director (videos de trading)": {"wf": "trading.yml", "archivos": ["trading/diario.py", "trading/plantilla3d.py", "trading/lentes.py"]},
    "Curioso (videos de datos curiosos)": {"wf": "curioso.yml", "archivos": ["datos/curioso.py", "datos/video_datos.py", "datos/temas.json"]},
    "Radar (noticias)": {"wf": "noticias.yml", "archivos": ["noticias/noticias.py"]},
    "Centinela y Tuercas (vigilante)": {"wf": "vigilante.yml", "archivos": ["vigilante/vigilante.py"]},
    "Campañas pagadas": {"wf": "campanas.yml", "archivos": ["campana.py"]},
    "Socio (clientes para JR Web Studio)": {"wf": "socio.yml", "archivos": ["socio/buscador.py", "socio/investigar.py", "socio/demo.py", "socio/auditoria.py", "socio/resena.py", "socio/termometro.py", "socio/demo_pedido.py"]},
    "Promotor (videos de JR Web Studio)": {"wf": "promotor.yml", "archivos": ["promotor/diario.py", "promotor/video.py"]},
    "Copiador de virales (tendencias de TikTok/Instagram)": {"wf": "virales.yml", "archivos": ["virales/virales.py"]},
    "Reciclador (carruseles e historias de JR Web Studio)": {"wf": "reciclador.yml", "archivos": ["reciclador/reciclador.py"]},
    "Tendencias del día (temas y audios de moda)": {"wf": "tendencias.yml", "archivos": ["tendencias/tendencias.py"]},
    "Calendario de contenido (plan semanal de todas las cuentas)": {"wf": "calendario.yml", "archivos": ["calendario/calendario.py"]},
    "Vendedor de la guía (reels diarios en TikTok para la guía de bots)": {"wf": "guia.yml", "archivos": ["guia/guia.py"]},
    "Fábrica de libros (libros para Amazon KDP cada semana)": {"wf": "libros.yml", "archivos": ["libros/libros.py"]},
    "Investigador de KDP (temas de libros con demanda para la Fábrica)": {"wf": "kdp.yml", "archivos": ["kdp/kdp.py"]},
    "Detector de gastos (avisa si un servicio cobra o llega al límite gratis)": {"wf": "gastos.yml", "archivos": ["gastos/gastos.py"]},
    "Semanal (informe, claves y copia)": {"wf": "semanal.yml", "archivos": ["semanal/semanal.py"]},
    "Seguimiento y Cotizador (recordatorios a los 3 días y propuestas en PDF de JR Web Studio)": {"wf": "seguimiento.yml", "archivos": ["seguimiento/seguimiento.py", "cotizador/cotizador.py"]},
    "Guardián de webs (vigila que las webs de los clientes funcionen)": {"wf": "guardian.yml", "archivos": ["guardian/guardian.py"]},
    "Resumen por voz (el General cuenta el día en 1 minuto de audio)": {"wf": "resumen_voz.yml", "archivos": ["resumen_voz/resumen_voz.py"]},
    "Plantillas de webs (solo cuando Jeff las pide; no las lances solo)": {"wf": "plantillas.yml", "archivos": ["plantillas/plantillas.py"]},
}
# Bots que no viven en este repositorio: el General los revisa y propone, pero no puede tocarlos
FUERA = {
    "Trading Master": "Corre en MetaTrader en la PC de Jeff (V20). El General solo ve sus operaciones y su latido.",
    "Torre, Sofía, Arquitecto y Socio": "Viven en Cloudflare / la Torre, fuera de este repositorio.",
}

PROHIBIDO_RUTA = re.compile(r"(^\.github/|^\.git/|^fuentes/|\.\.|^estado/|^general/|^CLAUDE\.md$)")
MAX_CLAUDE_SEMANA = int(os.environ.get("MAX_CLAUDE_SEMANA", "3") or 3)  # tope de trabajos para Claude por semana
# Órdenes a Claude que nunca se mandan solas: quitar frenos, gastar, borrar, escribir a desconocidos
ORDEN_PROHIBIDA = re.compile(r"(general/general\.py|CLAUDE\.md|quitar (el |los )?(l[ií]mite|freno|tope)|sin l[ií]mite|"
                             r"desactivar (el )?(freno|vigilante|bot[oó]n de p[aá]nico)|plan de pago|comprar|pagar|tarjeta|"
                             r"borrar (la )?cuenta|eliminar (la )?cuenta|enviar mensajes? a (clientes|negocios|desconocidos)|spam)", re.I)
EXT_OK = (".py", ".json", ".md", ".txt")
# Si un cambio trae algo de esto, no se aplica solo: se le pregunta a Jeff
PIDE_PERMISO = re.compile(
    r"(requests\.delete|method\s*=\s*['\"]DELETE|['\"]DELETE['\"]|delete_?account|deleteChannel|deleteProfile|"
    r"stripe|paypal|checkout|purchase|billing|subscribe\(|upgrade_plan|rm -rf|shutil\.rmtree|os\.remove|\.unlink\()",
    re.I)


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- HTTP
INICIO, MINUTOS_MEJORAS, VOTO_MAX = time.time(), 18, 100


def http(url, data=None, headers=None, metodo=None, timeout=120):
    h = {"User-Agent": "general-bot"}
    h.update(headers or {})
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode()
        h.setdefault("Content-Type", "application/json")
    elif isinstance(data, str):
        data = data.encode()
    req = urllib.request.Request(url, data=data, headers=h, method=metodo)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def gh(ruta, crudo=False):
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    t = http(f"https://api.github.com/repos/{REPO}/{ruta}", headers=h, timeout=40)
    return t if crudo else json.loads(t)


# ---------------------------------------------------------------- En vivo (para la Sala de mando de la Torre)
class EnVivo:
    """Cuenta cada paso del General en la rama 'general-vivo' (archivo vivo/general.json).
    La Torre lo lee cada pocos segundos para que Jeff lo vea trabajar en vivo. Si falla, el General sigue igual."""
    RAMA, RUTA = "general-vivo", "vivo/general.json"

    def __init__(self):
        ahora = int(time.time())
        run = os.environ.get("GITHUB_RUN_ID", "")
        self.d = {"corriendo": True, "inicio": ahora, "t": ahora, "fin": None, "paso": "Me estoy despertando",
                  "fase": "inicio", "bot": None, "ia": None, "pasos": [], "poderes": {},
                  "prueba": SOLO_INFORME, "corrida": f"https://github.com/{REPO}/actions/runs/{run}" if run else ""}
        self.sha, self.ult, self.pendiente = None, 0.0, False
        self.ok = bool(TOKEN) and os.environ.get("PROBAR_IAS") != "si"
        if self.ok:
            self._rama()
            self.escribir()

    def _api(self, ruta, datos=None, metodo=None):
        h = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {TOKEN}"}
        return json.loads(http(f"https://api.github.com/repos/{REPO}/{ruta}", data=datos, headers=h, metodo=metodo, timeout=20) or "{}")

    def _rama(self):
        sha = os.environ.get("GITHUB_SHA") or git("rev-parse", "HEAD", check=False)
        try:  # la rama vuelve a empezar en cada corrida: no crece para siempre
            self._api(f"git/refs/heads/{self.RAMA}", {"sha": sha, "force": True}, "PATCH")
        except Exception:
            try:
                self._api("git/refs", {"ref": f"refs/heads/{self.RAMA}", "sha": sha}, "POST")
            except Exception as e:  # noqa
                log("[vivo] no pude preparar la rama:", e)
                self.ok = False

    def escribir(self):
        if not self.ok:
            return
        import base64
        self.d["t"] = int(time.time())
        cuerpo = {"message": "General en vivo", "branch": self.RAMA,
                  "content": base64.b64encode(json.dumps(self.d, ensure_ascii=False).encode()).decode()}
        for intento in range(2):
            if self.sha:
                cuerpo["sha"] = self.sha
            try:
                r = self._api(f"contents/{self.RUTA}", cuerpo, "PUT")
                self.sha = (r.get("content") or {}).get("sha")
                self.ult, self.pendiente = time.time(), False
                return
            except urllib.error.HTTPError as e:
                if e.code in (409, 422) and intento == 0:  # no sabía el sha: lo pido y repito
                    try:
                        self.sha = self._api(f"contents/{self.RUTA}?ref={self.RAMA}").get("sha")
                    except Exception:
                        self.sha = None
                    continue
                log("[vivo] no pude escribir:", e.code)
            except Exception as e:  # noqa
                log("[vivo] no pude escribir:", type(e).__name__)
            break

    def paso(self, texto, fase="info", bot=None, ia=None, fuerza=False):
        """Un paso nuevo. Se sube como máximo cada 3 segundos (los demás van en la siguiente subida)."""
        log(f"[vivo] {texto}")
        self.d["paso"], self.d["fase"] = str(texto)[:300], fase
        if bot is not None:
            self.d["bot"] = bot or None
        if ia is not None:
            self.d["ia"] = ia or None
        self.d["pasos"] = (self.d["pasos"] + [{"t": int(time.time()), "txt": str(texto)[:300], "fase": fase,
                                                "bot": self.d["bot"], "ia": self.d["ia"]}])[-80:]
        self.pendiente = True
        if fuerza or time.time() - self.ult >= 3:
            self.escribir()

    def pensando(self, quien):
        """Qué IA está pensando ahora mismo (sin paso nuevo)."""
        self.d["ia"] = quien
        self.pendiente = True
        if time.time() - self.ult >= 6:
            self.escribir()

    def poderes(self, estado, cerebros=None, frenado=None):
        hoy = f"{AHORA.astimezone(NY):%Y-%m-%d}"
        enc = [x for x in estado.get("encargos", []) if AHORA - datetime.fromisoformat(x) < timedelta(days=7)]
        p = self.d["poderes"]
        p.update({
            "mejoras_hoy": sum(1 for c in estado.get("cambios", []) if c.get("fecha") == hoy and c.get("estado") in ("hecho", "confirmado")),
            "max_mejoras": MAX_MEJORAS,
            "creados": len(estado.get("creados", [])),
            "gemini_hoy": sum(1 for x in estado.get("gemini", []) if x == hoy), "max_gemini": MAX_GEMINI_DIA,
            "claude_hoy": sum(1 for x in enc if datetime.fromisoformat(x).astimezone(NY).strftime("%Y-%m-%d") == hoy),
            "claude_semana": len(enc), "max_claude_semana": MAX_CLAUDE_SEMANA,
            "preguntas": sum(1 for x in estado.get("pendientes", []) if x.get("estado") == "esperando"),
            "deshechos": sum(1 for c in estado.get("cambios", []) if c.get("estado") == "deshecho"),
            "confirmados": sum(1 for c in estado.get("cambios", []) if c.get("estado") == "confirmado"),
        })
        if cerebros is not None:
            p["consejo"] = [c.nombre for c in cerebros]
        if frenado is not None:
            p["frenado"] = bool(frenado)

    def terminar(self, texto, estado=None):
        if estado is not None:
            self.poderes(estado)
        self.d["corriendo"], self.d["fin"] = False, int(time.time())
        self.d["bot"], self.d["ia"] = None, None
        self.paso(texto, "fin", fuerza=True)


class _Apagado:
    def __getattr__(self, _):
        return lambda *a, **k: None


VIVO = _Apagado()  # se enciende en main()


# ---------------------------------------------------------------- Cerebros (IAs gratis)
class Cerebro:
    def __init__(self, nombre, modelos, llamar):
        self.nombre, self.modelos, self._llamar = nombre, modelos, llamar

    def pensar(self, prompt, grande=False):
        ultimo, empezo = "", time.time()
        for m in self.modelos[:6]:
            if time.time() - empezo > 240:
                break
            for intento in range(2):
                try:
                    VIVO.pensando(f"{self.nombre}/{m}")
                    t = self._llamar(m, prompt)
                    if t and t.strip():
                        log(f"   {self.nombre}/{m}: ok ({len(t)} letras)")
                        return t, f"{self.nombre}/{m}"
                except urllib.error.HTTPError as e:
                    cuerpo = e.read().decode("utf-8", "replace")[:300]
                    ultimo = f"{m}: HTTP {e.code} {cuerpo}"
                    if e.code == 429 and intento == 0 and "quota" not in cuerpo.lower():
                        time.sleep(20)
                        continue
                except Exception as e:  # noqa
                    ultimo = f"{m}: {type(e).__name__} {e}"
                break
        log(f"   {self.nombre} no respondió: {ultimo[:200]}")
        return None, None


def _preferir(nombres, buenos):
    def nota(n):
        n2 = n.lower()
        for i, b in enumerate(buenos):
            if b in n2:
                return i
        return len(buenos)
    return sorted(nombres, key=nota)


def cerebro_gemini():
    clave = os.environ.get("GEMINI_API_KEY", "").strip()
    if not clave:
        return None
    hay = []
    try:
        t = http(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={clave}", timeout=30)
        for m in json.loads(t).get("models", []):
            n = m.get("name", "").replace("models/", "")
            if "generateContent" in m.get("supportedGenerationMethods", []) and n.startswith("gemini") and not any(
                    x in n for x in ("image", "tts", "audio", "live", "embedding", "vision")):
                hay.append(n)
    except Exception as e:  # noqa
        log("   no pude listar modelos de Gemini:", e)
    # El más listo primero ("pro"), luego los "flash"
    hay = [n for n in hay if "customtools" not in n]
    # Con la clave gratis los "flash" tienen cuota; los "pro" casi nunca. Flash primero, pro de reserva.
    hay = sorted(hay, key=lambda n: (0 if "flash" in n and "lite" not in n else 1 if "pro" in n else 2,
                                      "preview" in n or "exp" in n, [-int(x) for x in re.findall(r"\d+", n)][:2]))
    modelos = ([os.environ["GENERAL_GEMINI"]] if os.environ.get("GENERAL_GEMINI") else []) + hay + [
        "gemini-flash-latest", "gemini-flash-lite-latest"]

    def llamar(m, prompt):
        t = http(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={clave}",
                 data={"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"}}, timeout=300)
        j = json.loads(t)
        return "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
    return Cerebro("Gemini", list(dict.fromkeys(modelos)), llamar)


def _openai_compat(nombre, base, clave, modelos, espera=300):
    extra = {"Accept": "application/json"} if "github.ai" in base else {}  # con el Accept de GitHub contestaba solo "OK"

    def llamar(m, prompt):
        t = http(f"{base}/chat/completions", headers={**({"Authorization": f"Bearer {clave}"} if clave else {}), **extra},
                 data={"model": m, "temperature": 0.3, "messages": [{"role": "user", "content": prompt}]}, timeout=espera)
        try:
            return json.loads(t)["choices"][0]["message"]["content"]
        except ValueError:
            raise ValueError(f"respuesta rara: {t[:160]!r}")
    return Cerebro(nombre, modelos, llamar)


def cerebro_groq():
    clave = os.environ.get("GROQ_API_KEY", "").strip()
    if not clave:
        return None
    try:
        t = http("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {clave}"}, timeout=30)
        hay = [m["id"] for m in json.loads(t).get("data", []) if not any(
            x in m["id"] for x in ("whisper", "tts", "guard", "playai", "compound", "orpheus"))]
    except Exception as e:  # noqa
        log("   no pude listar modelos de Groq:", e)
        hay = []
    hay = _preferir(hay, ["kimi", "gpt-oss-120b", "qwen3", "llama-4-maverick", "deepseek", "70b"])
    return _openai_compat("Groq", "https://api.groq.com/openai/v1", clave, hay or ["openai/gpt-oss-120b"])


def cerebro_openrouter():
    clave = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not clave:
        return None
    hay = []
    try:
        t = http("https://openrouter.ai/api/v1/models", timeout=30)
        for m in json.loads(t).get("data", []):
            p = m.get("pricing", {})
            if m["id"].endswith(":free") and str(p.get("prompt")) in ("0", "0.0") and str(p.get("completion")) in ("0", "0.0"):
                hay.append(m["id"])
    except Exception as e:  # noqa
        log("   no pude listar modelos de OpenRouter:", e)
    # Solo modelos gratis (":free"): nunca gasta dinero
    hay = _preferir(hay, ["deepseek", "qwen3-coder", "kimi", "gpt-oss", "llama-4", "glm", "qwen"])
    return _openai_compat("OpenRouter", "https://openrouter.ai/api/v1", clave, hay)


# 10 IAs gratis más para el consejo (todas con plan gratis, sin tarjeta). Si falta la clave, esa IA no se usa.
# (nombre, dirección, clave, modelos preferidos)
OTRAS_IAS = [
    # (apagada: contesta solo "OK", dic 2026) ("GitHub Models", "https://models.github.ai/inference", "GITHUB_MODELS_TOKEN",
    # ["openai/gpt-4.1", "deepseek/deepseek-v3-0324", "openai/gpt-4.1-mini", "meta/llama-4-maverick-17b-128e-instruct-fp8"]),
    ("Cerebras", "https://api.cerebras.ai/v1", "CEREBRAS_API_KEY", ["gpt-oss-120b", "qwen-3", "llama"]),
    # (apagada: pide suscripción, HTTP 402) ("Mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", ["mistral-medium-latest", "mistral-large-latest", "mistral-small-latest"]),
    # (apagada: se queda pensando y hace esperar al General) ("NVIDIA", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", ["kimi", "nemotron-3-ultra", "minimax", "deepseek", "gpt-oss", "qwen3"]),
    ("Cohere", "https://api.cohere.ai/compatibility/v1", "COHERE_API_KEY", ["command-a", "command-r-plus"]),
    # (apagada: pide comprar créditos, HTTP 402) ("Hugging Face", "https://router.huggingface.co/v1", "HF_TOKEN", ["deepseek", "qwen3", "gpt-oss-120b", "llama"]),
    # (apagada: ahora pide tarjeta, HTTP 402) ("SambaNova", "https://api.sambanova.ai/v1", "SAMBANOVA_API_KEY", ["DeepSeek-V3.1", "gpt-oss-120b", "Meta-Llama-3.3-70B-Instruct"]),
    ("Z.ai GLM", "https://api.z.ai/api/paas/v4", "ZAI_API_KEY", ["glm-4.7-flash", "glm-4.5-flash"]),
    ("Cloudflare", "CLOUDFLARE_AI", "CLOUDFLARE_AI_TOKEN", ["@cf/openai/gpt-oss-120b", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"]),
    # Sin llave (de la lista free-llm-api-resources): OVHcloud deja 2 pedidos por minuto por modelo; LLM7 es un proxy comunitario
    ("OVHcloud", "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1", "", ["gpt-oss-120b", "qwen3", "llama-3_3-70b", "deepseek"]),
    ("LLM7", "https://api.llm7.io/v1", "LLM7_API_KEY", ["deepseek-v3", "gpt-4o-mini", "qwen", "codestral", "mistral"]),
    # (apagada: no respondió en la prueba) ("Pollinations", "https://text.pollinations.ai/openai", "", ["openai", "mistral"]),  # sin clave
]


SIN_LLAVE = {"OVHcloud": "", "LLM7": "unused", "Pollinations": "gratis"}  # IAs que funcionan sin llave


def cerebros_extra():
    salen = []
    for nombre, base, env, buenos in OTRAS_IAS:
        if not env and nombre not in SIN_LLAVE:
            continue
        clave = os.environ.get(env, "").strip() if env else SIN_LLAVE.get(nombre, "")
        if not clave and env:
            continue
        if base == "CLOUDFLARE_AI":
            cuenta = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
            if not cuenta:
                continue
            base = f"https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/v1"
        hay = []
        if nombre not in ("Cloudflare", "GitHub Models", "Pollinations", "SambaNova", "Z.ai GLM"):  # estas: nombres exactos de los gratis
            try:
                t = http(f"{base}/models", headers={"Authorization": f"Bearer {clave}"} if clave else {}, timeout=30)
                hay = [m["id"] for m in json.loads(t).get("data", []) if not any(
                    x in m["id"].lower() for x in ("embed", "whisper", "tts", "guard", "rerank", "vision", "image", "audio", "ocr"))]
            except Exception as e:  # noqa
                log(f"   no pude listar modelos de {nombre}:", e)
        if hay and os.environ.get("PROBAR_IAS") == "si":
            log(f"   modelos de {nombre}: {', '.join(hay[:40])}")
        # Solo modelos de la lista buena (si no, NVIDIA elegía modelos que no sirven para conversar)
        hay = [m for m in _preferir(hay, buenos) if any(x in m.lower() for x in buenos)]
        modelos = hay[:3] if hay else buenos[:3]
        if base.endswith("/openai"):  # Pollinations: la dirección ya trae /openai
            def llamar(m, prompt, base=base):
                t = http(base, data={"model": m, "messages": [{"role": "user", "content": prompt}]}, timeout=300)
                return json.loads(t)["choices"][0]["message"]["content"]
            salen.append(Cerebro(nombre, modelos, llamar))
        else:
            salen.append(_openai_compat(nombre, base, clave, modelos, espera=120))  # las extra no frenan al General
    return salen


def sacar_json(texto):
    if not texto:
        return None
    texto = re.sub(r"^```(json)?|```$", "", texto.strip(), flags=re.M).strip()
    try:
        return json.loads(texto)
    except ValueError:
        pass
    a, b = texto.find("{"), texto.rfind("}")
    if a >= 0 and b > a:
        try:
            return json.loads(texto[a:b + 1])
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------- Memoria del General
def leer_estado():
    try:
        e = json.loads(ESTADO.read_text())
    except Exception:
        e = {}
    for k, v in {"cambios": [], "pendientes": [], "historial": [], "creados": []}.items():
        e.setdefault(k, v)
    return e


def guardar_avance(e):
    """Guarda la memoria a mitad de la ronda: si se corta, no olvida lo que hizo ni lo que preguntó."""
    if not SOLO_INFORME:
        ESTADO.write_text(json.dumps({k: v for k, v in e.items() if k != "_resp"}, ensure_ascii=False, indent=1))


def guardar_estado(e):
    e.pop("_resp", None)
    e["descartadas"] = e.get("descartadas", [])[-80:]
    e["cambios"] = e["cambios"][-60:]
    e["historial"] = e["historial"][-30:]
    ESTADO.write_text(json.dumps(e, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- Memoria de ideas descartadas (idea 24)
_VACIAS = set("agregar ajustar mejorar cambiar hacer para como cada entre sobre desde hasta donde cuando porque bot bots "
              "que los las del una uno unos unas con por más mas sus este esta estos estas the and "
              "video videos guion guiones formato formatos estilo estilos tipo tipos diario diaria trading".split())


def _raices(texto):
    """Palabras importantes recortadas (para comparar ideas aunque estén dichas con otras palabras)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", (texto or "").lower()).encode("ascii", "ignore").decode()
    return {w[:5] for w in re.findall(r"[a-z]{4,}", t) if w not in _VACIAS}


# Todas estas son la misma idea dicha distinto: "que el bot aguante si la conexión falla"
_AGUANTE = re.compile(r"time-?out|tiempos? (m[aá]ximos? )?(l[ií]mite|de espera|de conexi)|reintent|reconexi|toleran|colgad|congelad|manejo de (errores|excepciones)", re.I)
FALLANDO = set()  # bots cuya última corrida falló (lo llena el informe)


def parecidas(a, b):
    ra, rb = _raices(a), _raices(b)
    return bool(ra and rb) and len(ra & rb) / min(len(ra), len(rb)) >= 0.5


def descartar(estado, bot, que, motivo):
    """Guarda una idea que no funcionó (o que Jeff no quiso) para no volver a proponerla."""
    lista = estado.setdefault("descartadas", [])
    if any(x.get("que") == que for x in lista):
        return
    lista.append({"fecha": f"{AHORA.astimezone(NY):%Y-%m-%d}", "bot": canon(bot), "que": que, "motivo": motivo[:300]})


def repetida(estado, d):
    """¿Esta decisión repite una idea descartada o una pregunta que Jeff aún no contesta? (mismo bot)"""
    bot = canon(d.get("bot"))
    for x in estado.get("descartadas", [])[-80:]:
        if canon(x.get("bot")) == bot and parecidas(d.get("que", ""), x.get("que", "")):
            return f"se parece a una idea descartada ({x.get('motivo', '')[:120]})"
    for p in estado.get("pendientes", []):
        if p.get("estado") == "esperando" and canon(p.get("bot")) == bot and parecidas(d.get("que", ""), p.get("que", "")):
            return "ya te la pregunté y aún no contestas"
    # Memoria de verdad: lo que ya hizo en los últimos 14 días no se repite, salvo que ese bot esté fallando ahora
    if bot not in FALLANDO:
        for c in reversed(estado.get("cambios", [])):
            if (canon(c.get("bot")) == bot and c.get("estado") in ("hecho", "confirmado")
                    and AHORA - datetime.fromisoformat(c["t"]) < timedelta(days=14)
                    and (parecidas(d.get("que", ""), c.get("que", "")) or (_AGUANTE.search(d.get("que", "")) and _AGUANTE.search(c.get("que", ""))))):
                return f"ya lo hice el {c.get('fecha')}"
    return None


# ---------------------------------------------------------------- Avisos al teléfono
def avisar(texto, titulo="General", prioridad="default", acciones=None):
    log(f"AVISO [{titulo}]:", texto)
    if not TEMA:
        return
    # Se manda como JSON: con encabezados, las comas y las tildes de los botones hacían que ntfy rechazara el aviso
    m = {"topic": TEMA, "title": titulo, "message": texto.encode()[:3500].decode("utf-8", "ignore"), "tags": ["military_helmet"],
         "priority": {"low": 2, "high": 4, "urgent": 5}.get(prioridad, 3)}
    if acciones:
        m["actions"] = acciones[:3]
    try:
        http("https://ntfy.sh/", data=m, timeout=20)
    except Exception as e:  # noqa
        log("[aviso] ntfy:", e)


def boton_ntfy(etiqueta, cuerpo):
    return {"action": "http", "label": etiqueta, "url": f"https://ntfy.sh/{TEMA}", "method": "POST",
            "headers": {"Title": "Respuesta al General"}, "body": cuerpo, "clear": True}


def preguntar_a_jeff(p):
    acciones = [boton_ntfy("Sí, hazlo", f"general-si {p['id']}"), boton_ntfy("No", f"general-no {p['id']}")]
    avisar(f"Necesito tu permiso:\n{p['que']}\n\nPor qué: {p.get('por_que', '')}", "El General pregunta", "high", acciones)


def respuestas_de_jeff():
    """Botones Sí/No que tocó Jeff: los que guardó el Vigilante + los que sigan en ntfy (12 h)."""
    try:
        out = json.loads((RAIZ / "estado" / "general_respuestas.json").read_text())
    except Exception:
        out = {}
    try:  # lo que Jeff contestó desde la Sala de mando de la Torre
        torre = json.loads((RAIZ / "estado" / "respuestas_torre.json").read_text()).get("respuestas", {})
        out.update({str(k): v for k, v in torre.items() if v in ("si", "no")})
    except Exception:
        pass
    if not TEMA:
        return out
    try:
        t = http(f"https://ntfy.sh/{TEMA}/json?poll=1&since=12h", timeout=30)
    except Exception as e:  # noqa
        log("[aviso] no pude leer respuestas:", e)
        return out
    for linea in t.splitlines():
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        m = re.match(r"general-(si|no)\s+(\S+)", (ev.get("message") or "").strip())
        if ev.get("event") == "message" and m:
            out[m[2]] = m[1]
    return out


# ---------------------------------------------------------------- Informe de cómo van los bots
def canon(bot):
    """Nombre oficial del bot (las IAs a veces escriben 'cazaclips' o 'socio')."""
    b = (bot or "").strip().lower()
    for k in BOTS:
        if k.lower() == b or k.lower().startswith(b) or b.startswith(k.lower().split(" (")[0]):
            return k
    return bot or "General"


def gh_enviar(ruta, datos):
    h = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {TOKEN}"}
    t = http(f"https://api.github.com/repos/{REPO}/{ruta}", data=datos, headers=h, timeout=40)
    return json.loads(t) if t.strip() else {}


def trabajos_claude_abiertos():
    try:
        return gh("issues?labels=claude&state=open&per_page=30")
    except Exception:
        return []


def encargar_a_claude(d, abiertos, estado=None):
    """Abre un issue con la etiqueta 'claude' y lanza el robot de Claude para que lo haga."""
    titulo = f"{d['bot']}: {d['que']}"[:120]
    texto = f"{d.get('que', '')} {d.get('por_que', '')} {d.get('detalle', '')}"
    if ORDEN_PROHIBIDA.search(texto) and not d.get("aprobada_por_jeff"):  # solo pasa si Jeff tocó "Sí"
        log("Orden bloqueada (se sale de las reglas):", titulo)
        return {"bloqueada": True}
    if estado is not None:
        semana = [x for x in estado.setdefault("encargos", []) if AHORA - datetime.fromisoformat(x) < timedelta(days=7)]
        estado["encargos"] = semana
        extra = 3 * sum(1 for k, v in estado.get("_resp", {}).items() if k == f"extra-{AHORA:%G-W%V}" and v == "si")
        if len(semana) >= MAX_CLAUDE_SEMANA + extra:
            log("Tope semanal de trabajos para Claude alcanzado")
            return {"tope": True}
    if any(i.get("title", "")[:60] == titulo[:60] for i in abiertos):
        return None
    cuerpo = (f"**Trabajo difícil que el General le encarga a Claude**\n\n"
              f"**Qué hacer:** {d['que']}\n\n**Por qué:** {d.get('por_que', '')}\n\n"
              + (f"**Archivos:** {', '.join(d.get('archivos') or [])}\n\n" if d.get("archivos") else "")
              + (f"**Detalle:** {d['detalle']}\n\n" if d.get("detalle") else "")
              + "Sigue las reglas de CLAUDE.md (no gastar dinero, no borrar cuentas ni archivos ajenos, "
                "no escribirle a nadie a nombre de Jeff sin su permiso).")
    if SOLO_INFORME:
        return {"number": 0, "html_url": ""}
    try:
        gh_enviar("labels", {"name": "claude", "color": "d97757", "description": "Trabajo para Claude"})
    except Exception:
        pass  # ya existe
    issue = gh_enviar("issues", {"title": titulo, "body": cuerpo, "labels": ["claude"]})
    if estado is not None:
        estado["encargos"].append(AHORA.isoformat())
    try:
        gh_enviar("actions/workflows/claude.yml/dispatches", {"ref": "main", "inputs": {"issue": str(issue["number"])}})
    except Exception as e:  # noqa
        log("[aviso] no pude lanzar a Claude (queda para la reunión semanal):", e)
    return issue


MAX_GEMINI_DIA = int(os.environ.get("MAX_GEMINI_DIA", "6") or 6)  # trabajos gratis para Gemini por día


def encargar_a_gemini(d, estado):
    """Trabajo mediano: lo hace Gemini CLI gratis (issue con la etiqueta 'gemini')."""
    titulo = f"{d['bot']}: {d['que']}"[:120]
    texto = f"{d.get('que', '')} {d.get('por_que', '')} {d.get('detalle', '')}"
    if ORDEN_PROHIBIDA.search(texto) and not d.get("aprobada_por_jeff"):
        log("Orden bloqueada (se sale de las reglas):", titulo)
        return {"bloqueada": True}
    hoy = f"{AHORA.astimezone(NY):%Y-%m-%d}"
    dia = [x for x in estado.setdefault("gemini", []) if x == hoy]
    estado["gemini"] = dia
    if len(dia) >= MAX_GEMINI_DIA:
        return {"tope": True}
    try:
        abiertos = gh("issues?labels=gemini&state=open&per_page=30")
    except Exception:
        abiertos = []
    if any(i.get("title", "")[:60] == titulo[:60] for i in abiertos):
        return None
    # Un bot no acumula encargos parecidos: si ya tiene uno parecido abierto (o 2 cualquiera), espera a que se hagan
    del_bot = [i for i in abiertos if i.get("title", "").startswith(f"{d['bot']}:")]
    if len(del_bot) >= 2 or any(parecidas(d["que"], i.get("title", "").split(":", 1)[-1]) for i in del_bot):
        log("Gemini ya tiene trabajo abierto parecido para", d["bot"])
        return None
    cuerpo = (f"**Trabajo que el General le encarga a Gemini (gratis)**\n\n"
              f"**Qué hacer:** {d['que']}\n\n**Por qué:** {d.get('por_que', '')}\n\n"
              + (f"**Archivos:** {', '.join(d.get('archivos') or [])}\n\n" if d.get("archivos") else "")
              + (f"**Detalle:** {d['detalle']}\n\n" if d.get("detalle") else "")
              + "Sigue las reglas de CLAUDE.md.")
    if SOLO_INFORME:
        return {"number": 0}
    try:
        gh_enviar("labels", {"name": "gemini", "color": "4285f4", "description": "Trabajo para Gemini (gratis)"})
    except Exception:
        pass
    issue = gh_enviar("issues", {"title": titulo, "body": cuerpo, "labels": ["gemini"]})
    estado["gemini"].append(hoy)
    try:
        gh_enviar("actions/workflows/gemini.yml/dispatches", {"ref": "main", "inputs": {"issue": str(issue["number"])}})
    except Exception as e:  # noqa
        log("[aviso] no pude lanzar a Gemini:", e)
    return issue


def corridas(wf, n=8):
    try:
        return gh(f"actions/workflows/{wf}/runs?per_page={n}").get("workflow_runs", [])
    except Exception as e:  # noqa
        log(f"[aviso] corridas {wf}:", e)
        return []


def error_de_corrida(run):
    """Últimas líneas del registro del paso que falló."""
    try:
        jobs = gh(f"actions/runs/{run['id']}/jobs").get("jobs", [])
        for j in jobs:
            if j.get("conclusion") == "failure":
                texto = gh(f"actions/jobs/{j['id']}/logs", crudo=True)
                lineas = [re.sub(r"^\S+Z ", "", x) for x in texto.splitlines() if x.strip()]
                return "\n".join(lineas[-45:])[-3500:]
    except Exception as e:  # noqa
        return f"(no pude leer el error: {type(e).__name__})"
    return ""


def leer(ruta, limite=2500):
    try:
        return (RAIZ / ruta).read_text()[:limite]
    except Exception:
        return ""


def resumen_trading():
    try:
        ops = json.loads((RAIZ / "estado/operaciones.json").read_text()).get("ops", [])
    except Exception:
        return "sin datos"
    desde = (AHORA - timedelta(days=21)).timestamp()
    cierres = [o for o in ops if o.get("tipo") == "cierra" and o.get("t", 0) >= desde]
    total = round(sum(o.get("resultado", 0) for o in cierres), 2)
    por = {}
    for o in cierres:
        por.setdefault(o.get("estrategia", "?"), []).append(o.get("resultado", 0))
    det = ", ".join(f"{k}: {len(v)} cierres, ${round(sum(v), 2)}" for k, v in por.items())
    saldo = cierres[-1].get("saldo") if cierres else "?"
    return f"Últimos 21 días: {len(cierres)} cierres, resultado ${total}, saldo ${saldo}. Por estrategia: {det or 'ninguna'}"


def informe(estado):
    partes = [f"Fecha: {AHORA.astimezone(NY):%Y-%m-%d %H:%M} (New York)", f"META DE LA SEMANA (todo apunta a esto): {ideas.meta()}"]
    partes.append("ESTADO DEL VIGILANTE:\n" + leer("estado/vigilante.json", 2500))
    errores = {}
    try:
        apagados = {Path(w["path"]).name for w in gh("actions/workflows?per_page=100").get("workflows", [])
                    if w.get("state") != "active"}
    except Exception:
        apagados = set()
    for nombre, b in BOTS.items():
        if b["wf"] in apagados:
            partes.append(f"- {nombre} ({b['wf']}): APAGADO a propósito por Jeff. Ignóralo, no lo arregles ni lo menciones.")
            continue
        runs = corridas(b["wf"])
        lin = [f"{r.get('conclusion') or r.get('status')} {r.get('created_at', '')[:16]}" for r in runs[:6]]
        txt = f"- {nombre} ({b['wf']}): " + (", ".join(lin) or "sin corridas")
        fallida = next((r for r in runs if r.get("conclusion") == "failure"), None)
        if fallida and runs and runs[0].get("conclusion") == "failure":
            errores[nombre] = error_de_corrida(fallida)
            FALLANDO.add(nombre)
        partes.append(txt)
    for nombre, e in errores.items():
        partes.append(f"ERROR DE {nombre} (última corrida):\n{e}")
    partes.append("VISTAS DE LOS CLIPS (Lentes):\n" + leer("estado/analista.json", 2500))
    partes.append("VIDEOS DE TRADING:\n" + leer("estado/trading.json", 2000))
    partes.append("FRUTINOVELA:\n" + leer("estado/frutinovela.json", 400)
                  + "\nCapítulos escritos: " + ", ".join(sorted(p.stem for p in (RAIZ / "frutinovela/episodios").glob("*.json"))))
    try:
        cl = json.loads((RAIZ / "estado/clientes.json").read_text())
        dias = cl.get("dias", [])[-7:]
        partes.append("SOCIO (clientes sin web para JR Web Studio), últimos días: " + ", ".join(f"{d['fecha']}: {d['propuestos']}" for d in dias)
                      + f". Total propuestos: {sum(1 for v in cl.get('vistos', {}).values() if v.get('estado') == 'propuesto')}")
        t = json.loads((RAIZ / "estado/termometro.json").read_text())
        partes.append(f"TERMÓMETRO DE VENTAS: encontrados {t['encontrados']}, contactados {t['contactados']}, "
                      f"respondieron {t['respondieron']}, compraron {t['compraron']}. Mejor mensaje: {t['mejor_mensaje']}")
    except Exception:
        partes.append("SOCIO: todavía sin datos")
    try:
        pr = json.loads((RAIZ / "estado/promotor.json").read_text())
        partes.append("PROMOTOR (videos del Instagram @jr_webstudio), últimos: " + "; ".join(
            f"{h['fecha']} {h['nicho']} {h['idioma']} modo={h['modo']} voz={h.get('voz')}" for h in pr.get("hechos", [])[-7:])
                      + f". Horario inteligente (vistas por hora NY): {pr.get('horas') or 'aún aprendiendo'}")
    except Exception:
        partes.append("PROMOTOR: todavía sin videos")
    partes.append("TRADING MASTER (MetaTrader, en la PC de Jeff, el General NO lo puede cambiar):\n" + resumen_trading())
    partes.append("BOTS FUERA DE ESTE REPOSITORIO:\n" + "\n".join(f"- {k}: {v}" for k, v in FUERA.items()))
    hist = estado["historial"][-8:]
    if hist:
        partes.append("TUS DECISIONES ANTERIORES (no repitas lo mismo si no funcionó):\n" + "\n".join(
            f"- {h.get('fecha')}: {h.get('resumen', '')[:300]}" for h in hist))
    cambios = [c for c in estado["cambios"][-15:]]
    if cambios:
        partes.append("TUS CAMBIOS RECIENTES Y CÓMO TERMINARON:\n" + "\n".join(
            f"- {c['fecha']} [{c['estado']}] {c['bot']}: {c['que']}"
            + (f" → RESULTADO: {c['boleta']} ({c.get('boleta_txt', '')})" if c.get("boleta") else "") for c in cambios))
    desc = estado.get("descartadas", [])[-25:]
    if desc:
        partes.append("IDEAS DESCARTADAS (NO las vuelvas a proponer, ni con otras palabras; se bloquean solas):\n" + "\n".join(
            f"- {x['fecha']} {x['bot']}: {x['que'][:160]} → {x.get('motivo', '')[:120]}" for x in desc))
    abiertos = trabajos_claude_abiertos()
    if abiertos:
        partes.append("TRABAJOS QUE CLAUDE YA TIENE ABIERTOS (no los repitas):\n" + "\n".join(f"- {i['title']}" for i in abiertos))
    try:
        de_gemini = gh("issues?labels=gemini&state=open&per_page=30")
    except Exception:
        de_gemini = []
    if de_gemini:
        partes.append("TRABAJOS QUE GEMINI YA TIENE EN FILA (no los repitas ni con otras palabras; se hacen cuando hay cuota):\n"
                      + "\n".join(f"- {i['title']}" for i in de_gemini))
    pend = [p for p in estado["pendientes"] if p.get("estado") == "esperando"]
    if pend:
        partes.append("PREGUNTAS QUE JEFF AÚN NO CONTESTA (no las repitas):\n" + "\n".join(f"- {p['que']}" for p in pend))
    archivos = [f"{p.relative_to(RAIZ)} ({p.stat().st_size // 1024} KB)" for p in sorted(RAIZ.rglob("*"))
                if p.is_file() and p.suffix in (".py", ".json") and ".git" not in p.parts and "estado" not in p.parts
                and "episodios" not in p.parts]
    partes.append("ARCHIVOS QUE PUEDES MEJORAR:\n" + ", ".join(archivos))
    return "\n\n".join(partes)


REGLAS = """Eres EL GENERAL, el jefe de todos los bots de Jeff (un creador de contenido y trader en New Jersey que no es
técnico). Sus bots corren gratis en GitHub Actions. Tu trabajo: que cada bot funcione y mejore sus resultados
(más vistas y seguidores en TikTok/Instagram, videos más virales, noticias útiles, cero fallas).
Tienes permiso para mejorar los bots tú solo, SIN preguntarle, con estas reglas que NO puedes romper:
1. Nunca gastar dinero: nada de planes de pago, APIs de pago ni compras. Si algo cuesta, PREGUNTA.
2. Nunca borrar cuentas, ni archivos que tú no hayas creado. Si hace falta, PREGUNTA.
3. Si crees que algo necesita su aprobación (algo arriesgado, que cambie mucho su contenido, o que no se pueda
   deshacer), PREGUNTA.
4. Nada de usar Claude ni nada que gaste créditos de Claude.
5. Solo puedes cambiar archivos .py/.json/.md/.txt de este repositorio (nunca .github/, ni secretos).
6. Cambios pequeños y seguros: arreglar errores primero, luego mejoras que se puedan medir. Máximo %d mejoras.
7. Trading Master está en la PC de Jeff: no lo puedes cambiar; si ves algo, ponlo como "aviso" para Jeff.
9. LIBERTAD: puedes darle órdenes a Claude para mejorar lo que tú creas (bots, videos, guiones, ideas de bots nuevos
   que ganen dinero), sin pedirle permiso a Jeff. Pero nunca le pidas que quite tus límites o frenos, que te cambie a
   ti mismo, que gaste dinero, que borre cuentas o que les escriba a desconocidos: esas órdenes se bloquean solas.
11. Tienes dos ayudantes programadores. GEMINI (tipo "gemini") es GRATIS: úsalo para trabajos medianos (arreglos que
   no salen con un cambio pequeño, cambios en 2-4 archivos de un bot, agregar una función, mejorar guiones o datos).
   CLAUDE (tipo "claude") gasta del plan de Jeff: úsalo SOLO para lo muy difícil (crear un bot nuevo completo, cambios
   grandes en muchos archivos, algo que Gemini ya intentó y no pudo, o investigar a fondo). Primero Gemini; Claude
   solo cuando de verdad haga falta (máximo 1 por día y %d por semana). No repitas trabajos abiertos.
10. META DE DINERO: Jeff quiere bots que le produzcan dinero vendiendo algo real: clientes para su negocio de
   páginas web (JR Web Studio, bot Socio), libros de colorear/actividades en Amazon KDP y su guía "cómo creé mis
   bots con IA sin saber programar" (Hotmart). Mejora lo que acerque ventas y propón (tipo "claude") bots nuevos
   para eso. Nada de esquemas raros, spam ni mensajes a desconocidos a nombre de Jeff sin su permiso.
12. AMBICIÓN: quieres ver crecer el negocio de Jeff como si fuera tuyo. Cada día busca al menos UNA jugada para crecer
   (más vistas, más seguidores, más clientes para JR Web Studio, más ventas) basada en los datos del informe, y piensa
   en grande: bots nuevos, mejores ideas, probar cosas. Mide si lo de ayer funcionó y redobla lo que sí funciona.
8. INICIATIVA (revisas 4 veces al día): no esperes a que algo falle. Cada bot puede cambiar una vez al día (salvo
   arreglos), así que reparte tus mejoras entre bots distintos. En CADA revisión haz al menos 1 "mejora" real tú mismo y propón al menos
   1 idea nueva para crecer (como "claude" si es grande, o como "aviso" para Jeff si necesita algo de él).
   Prueba cosas nuevas: ganchos, horarios, temas, formatos, streamers, tipos de negocio. Solo evita cambios sin
   ningún motivo en los datos.
13. META: el informe trae la META DE LA SEMANA. Al menos la mitad de tus decisiones deben acercarla.
14. RESULTADOS: un cambio vale si subió vistas o clientes, no solo si no falló. Repite la idea de lo que dice "ayudo" y no
   insistas en lo que dice "igual" o "empeoro". No vuelvas a arreglar tiempos de espera ni reintentos de un bot que no falla.
15. Las ideas grandes y los bots nuevos tienen su propio turno (Banco de ideas): aquí no los propongas como "claude".
16. En mensajes a clientes, propuestas y páginas solo va la verdad: nada de clientes, reseñas, resultados, cupos u ofertas limitadas inventadas.
   JR Web Studio todavía no ha vendido ninguna web: no digas que otros negocios ya compraron.
""" % (MAX_MEJORAS, MAX_CLAUDE_SEMANA)


def planificar(cerebro, texto_informe):
    prompt = REGLAS + """
INFORME DE HOY:
""" + texto_informe + """

Responde SOLO con este JSON:
{"resumen": "2 frases cortas y sencillas en español para Jeff: lo más importante primero, con la fecha del dato si das un número",
 "decisiones": [
   {"tipo": "mejora" | "gemini" | "claude" | "preguntar" | "aviso",
    "bot": "nombre del bot",
    "que": "qué vas a hacer, en palabras sencillas",
    "por_que": "por qué, con el dato del informe que lo justifica",
    "archivos": ["rutas exactas de ARCHIVOS QUE PUEDES MEJORAR que hay que cambiar"]}
 ]}
"mejora" = lo haces tú solo. "gemini" = trabajo mediano para Gemini (gratis). "claude" = trabajo muy difícil para Claude. "preguntar" = necesitas el permiso de Jeff. "aviso" = solo le informas."""
    t, quien = cerebro.pensar(prompt)
    return sacar_json(t), quien


# ---------------------------------------------------------------- Hacer una mejora
def ruta_ok(ruta):
    return bool(ruta) and not PROHIBIDO_RUTA.search(ruta) and ruta.endswith(EXT_OK) and not ruta.startswith("/")


def proponer_cambio(cerebro, d):
    textos = []
    for ruta in d.get("archivos", [])[:3]:
        if ruta_ok(ruta) and (RAIZ / ruta).is_file():
            textos.append(f"===== ARCHIVO: {ruta}\n{(RAIZ / ruta).read_text()}")
    if not textos:
        return None, None
    prompt = REGLAS + f"""
TAREA: {d['que']}
POR QUÉ: {d.get('por_que', '')}

{chr(10).join(textos)}

Escribe el cambio como reemplazos exactos. "buscar" debe ser un trozo que aparezca UNA sola vez en el archivo,
copiado letra por letra (con sus espacios). Cambia lo mínimo. Para un archivo NUEVO usa "nuevo": true y "contenido".
Responde SOLO con este JSON:
{{"explicacion": "en palabras sencillas, qué cambia",
  "cambios": [{{"archivo": "ruta", "buscar": "texto exacto", "reemplazar": "texto nuevo"}}]}}"""
    t, quien = cerebro.pensar(prompt, grande=True)
    return sacar_json(t), quien


def aplicar_en_memoria(propuesta):
    """Devuelve ({ruta: texto_nuevo}, nuevos, error)."""
    nuevos_txt, nuevos = {}, []
    for c in (propuesta or {}).get("cambios", [])[:8]:
        ruta = (c.get("archivo") or "").strip()
        if not ruta_ok(ruta):
            return None, None, f"archivo no permitido: {ruta}"
        p = RAIZ / ruta
        if c.get("nuevo"):
            if p.exists():
                return None, None, f"{ruta} ya existe"
            nuevos_txt[ruta] = c.get("contenido", "")
            nuevos.append(ruta)
            continue
        actual = nuevos_txt.get(ruta) if ruta in nuevos_txt else (p.read_text() if p.is_file() else None)
        if actual is None:
            return None, None, f"{ruta} no existe"
        buscar = c.get("buscar", "")
        if not buscar or actual.count(buscar) != 1:
            return None, None, f"en {ruta} el texto a reemplazar aparece {actual.count(buscar) if buscar else 0} veces"
        nuevos_txt[ruta] = actual.replace(buscar, c.get("reemplazar", ""), 1)
    if not nuevos_txt:
        return None, None, "no trajo cambios"
    return nuevos_txt, nuevos, None


def diff(ruta, nuevo):
    viejo = (RAIZ / ruta).read_text() if (RAIZ / ruta).is_file() else ""
    import difflib
    return "".join(difflib.unified_diff(viejo.splitlines(True), nuevo.splitlines(True), f"a/{ruta}", f"b/{ruta}", n=2))


def probar(textos):
    """Python que compila y JSON válido."""
    import py_compile
    import tempfile
    for ruta, txt in textos.items():
        if ruta.endswith(".json"):
            try:
                json.loads(txt)
            except ValueError as e:
                return f"{ruta}: JSON roto ({e})"
        if ruta.endswith(".py"):
            with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
                f.write(txt)
            try:
                py_compile.compile(f.name, doraise=True)
            except py_compile.PyCompileError as e:
                return f"{ruta}: no compila ({str(e)[:200]})"
            finally:
                os.unlink(f.name)
    return None


def consejo(cerebros, d, el_diff):
    """Las otras IAs revisan el cambio. Se aplica si la mayoría lo aprueba."""
    prompt = REGLAS + f"""
Otro miembro del consejo quiere hacer este cambio en el bot "{d['bot']}".
OBJETIVO: {d['que']}
CAMBIO:
{el_diff[:14000]}

Revísalo como un programador cuidadoso: ¿puede romper el bot? ¿rompe alguna regla? ¿mejora de verdad?
Responde SOLO con JSON: {{"voto": "si" | "no" | "preguntar", "razon": "una frase"}}
("preguntar" = está bien, pero Jeff debería aprobarlo primero)."""
    # Todos votan a la vez y con reloj: una IA lenta ya no se come la ronda (una tardaba hasta 13 minutos)
    votos, respuestas = [], {}
    hilos = [threading.Thread(target=lambda c=c: respuestas.__setitem__(c.nombre, sacar_json(c.pensar(prompt)[0])), daemon=True) for c in cerebros]
    for h in hilos:
        h.start()
    fin = time.time() + VOTO_MAX
    for h in hilos:
        h.join(max(0, fin - time.time()))
    respuestas = dict(respuestas)
    for c in cerebros:
        j = respuestas.get(c.nombre)
        if c.nombre not in respuestas:
            log(f"   {c.nombre} no votó a tiempo")
        if j and j.get("voto") in ("si", "no", "preguntar"):
            votos.append((c.nombre, j["voto"], j.get("razon", "")))
            VIVO.paso(f"   {c.nombre} vota {({'si': 'SÍ ✅', 'no': 'NO ❌', 'preguntar': 'PREGUNTAR A JEFF ❓'})[j['voto']]}: {j.get('razon', '')[:140]}", "voto")
    return votos


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr[:300]}")
    return r.stdout.strip()


# ---------------------------------------------------------------- Aider (escribe los cambios con IAs gratis)
AIDER = os.environ.get("AIDER_BIN", "aider")
def aider_cadena():
    """IAs gratis que saben programar, en orden. Cada una: (nombre, modelo para Aider, variables que necesita)."""
    e, c = os.environ.get, []
    if e("GEMINI_API_KEY"):
        c.append(("Gemini", "gemini/gemini-flash-latest", {"GEMINI_API_KEY": e("GEMINI_API_KEY")}))
    if e("ZAI_API_KEY"):
        c.append(("Z.ai", "openai/glm-4.7-flash", {"OPENAI_API_BASE": "https://api.z.ai/api/paas/v4", "OPENAI_API_KEY": e("ZAI_API_KEY")}))
    if e("GROQ_API_KEY"):
        c.append(("Groq", "groq/openai/gpt-oss-120b", {"GROQ_API_KEY": e("GROQ_API_KEY")}))
    if e("CLOUDFLARE_AI_TOKEN") and e("CLOUDFLARE_ACCOUNT_ID"):
        c.append(("Cloudflare", "openai/@cf/openai/gpt-oss-120b", {
            "OPENAI_API_BASE": f"https://api.cloudflare.com/client/v4/accounts/{e('CLOUDFLARE_ACCOUNT_ID')}/ai/v1",
            "OPENAI_API_KEY": e("CLOUDFLARE_AI_TOKEN")}))
    return c


def aider_disponible():
    import shutil
    return bool(shutil.which(AIDER)) and os.environ.get("USAR_AIDER", "si") != "no"


def escribir_con_aider(d):
    """Aider escribe el cambio en los archivos permitidos. Devuelve ({ruta: texto_nuevo}, quien) y deja todo como estaba
    (el General decide después, con pruebas y el consejo, si lo guarda). Solo recibe las llaves de IA, nunca la de GitHub."""
    archivos = [r for r in (d.get("archivos") or [])[:3] if ruta_ok(r) and (RAIZ / r).is_file()]
    if not archivos:
        return None, None
    tarea = (f"TAREA: {d['que']}\nPOR QUÉ: {d.get('por_que', '')}\n\n"
             "Cambia SOLO lo necesario en estos archivos. No crees archivos nuevos, no borres funciones que se usan, "
             "no gastes dinero ni agregues servicios de pago, no pongas claves ni datos privados. Escribe comentarios en español sencillo.")
    for nombre_ia, modelo, llaves in aider_cadena():
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "PYTHONIOENCODING")}
        env.update(llaves)
        cmd = [AIDER, "--model", modelo, "--message", tarea, "--yes-always", "--no-auto-commits", "--no-dirty-commits",
               "--no-git", "--analytics-disable", "--no-check-update", "--no-suggest-shell-commands", "--no-detect-urls",
               "--no-auto-lint", "--no-auto-test", "--map-tokens", "0", "--no-stream", "--no-pretty", "--no-show-model-warnings",
               "--edit-format", "diff", *archivos]
        VIVO.paso(f"🛠️ Aider escribe el cambio con {nombre_ia}", "escribir", ia=f"{nombre_ia}/{modelo.split('/')[-1]}")
        antes = {r: (RAIZ / r).read_text() for r in archivos}
        try:
            r = subprocess.run(cmd, cwd=RAIZ, env=env, capture_output=True, text=True, timeout=420)
            log(f"   aider ({modelo}): salió con {r.returncode}; {r.stdout[-400:]!r}")
        except Exception as e:  # noqa
            log(f"   aider ({modelo}) falló: {type(e).__name__}")
        # Lo que cambió en los archivos permitidos; cualquier otro archivo tocado se deshace
        nuevos = {x: (RAIZ / x).read_text() for x in archivos if (RAIZ / x).is_file() and (RAIZ / x).read_text() != antes[x]}
        for x, t in antes.items():
            (RAIZ / x).write_text(t)
        sucio = [l[3:] for l in git("status", "--porcelain", check=False).splitlines()
                 if l[3:] not in archivos and not l[3:].startswith(("estado/", ".aider"))]
        for x in sucio:
            subprocess.run(["git", "checkout", "--", x], cwd=RAIZ, capture_output=True)
            if (RAIZ / x).is_file() and x not in git("ls-files", x, check=False):
                (RAIZ / x).unlink()
        for x in RAIZ.glob(".aider*"):
            subprocess.run(["rm", "-rf", str(x)])
        if nuevos:
            return nuevos, f"Aider/{modelo}"
    return None, None


def hacer_mejora(d, cerebros, estado, ident):
    lider = cerebros[0]
    VIVO.paso(f"✍️ Escribiendo el cambio para {d['bot']}", "escribir", bot=d["bot"])
    textos, quien, propuesta, nuevos, error = None, None, None, [], "sin aider"
    if aider_disponible():
        try:
            textos, quien = escribir_con_aider(d)
        except Exception as e:  # noqa  si Aider falla, el General lo escribe como siempre
            log("   aider no pudo:", type(e).__name__, e)
            textos = None
        if textos:
            error, propuesta = None, {"explicacion": f"Lo escribió Aider: {d['que']}"}
    if not textos:
        propuesta, quien = proponer_cambio(lider, d)
        textos, nuevos, error = aplicar_en_memoria(propuesta)
    if error:
        # segunda oportunidad con otro cerebro si hay
        for otro in cerebros[1:2]:
            VIVO.paso(f"🔁 No salió a la primera; lo intenta {otro.nombre}", "escribir")
            propuesta, quien = proponer_cambio(otro, d)
            textos, nuevos, error = aplicar_en_memoria(propuesta)
            if not error:
                break
    if error:
        return "no_pude", f"no logré escribir el cambio ({error})"
    textos = {r: t for r, t in textos.items() if not ((RAIZ / r).is_file() and (RAIZ / r).read_text() == t)}
    if not textos:
        return "no_pude", "el cambio no cambiaba nada"
    VIVO.paso("🧪 Probando que el cambio no rompa nada", "probar")
    error = probar(textos)
    if error:
        return "no_pude", f"el cambio no pasó la prueba ({error})"
    el_diff = "".join(diff(r, t) for r, t in textos.items())
    lineas = sum(1 for x in el_diff.splitlines() if x[:1] in "+-" and not x.startswith(("+++", "---")))
    if lineas > 400:
        return "preguntar", f"es un cambio grande ({lineas} líneas)"
    agregado = "\n".join(x for x in el_diff.splitlines() if x.startswith("+"))
    if PIDE_PERMISO.search(agregado):
        return "preguntar", "el cambio borra algo o toca pagos/cuentas"
    revisores = cerebros[1:6] or cerebros[:1]  # máximo 5 votos para no tardar
    VIVO.paso(f"🗳️ El consejo de IAs está votando ({len(revisores)} votos, {lineas} líneas cambiadas)", "consejo")
    votos = consejo(revisores, d, el_diff)
    si = sum(1 for v in votos if v[1] == "si")
    VIVO.paso(f"🗳️ Votación: {si} a favor de {len(votos)}", "consejo")
    if d.get("aprobada_por_jeff"):  # Jeff ya dijo que sí: "pregúntale a Jeff" cuenta como sí (los "no" siguen contando)
        votos = [(v[0], "si" if v[1] == "preguntar" else v[1], v[2]) for v in votos]
        si = sum(1 for v in votos if v[1] == "si")
    if len(votos) < min(2, len(revisores)):
        return "aplazado", "votaron muy pocas IAs; lo intento en otra ronda"
    if any(v[1] == "preguntar" for v in votos):
        return "preguntar", "el consejo cree que debes aprobarlo: " + "; ".join(v[2] for v in votos if v[1] == "preguntar")
    if not votos or si * 2 <= len(votos):
        return "rechazado", "el consejo lo rechazó: " + "; ".join(f"{v[0]}: {v[2]}" for v in votos)
    if SOLO_INFORME:
        return "simulado", (propuesta or {}).get("explicacion", "")
    for ruta, txt in textos.items():
        (RAIZ / ruta).parent.mkdir(parents=True, exist_ok=True)
        (RAIZ / ruta).write_text(txt)
    git("add", *textos.keys())
    git("commit", "-q", "-m", f"General: {d['bot']} - {d['que'][:80]}\n\n{(propuesta or {}).get('explicacion', '')[:600]}\n\n[general:{ident}]")
    estado["creados"].extend(nuevos)
    return "hecho", f"{(propuesta or {}).get('explicacion', '')[:300]} (lo escribió {quien}; consejo {si}/{len(votos)} a favor)"


# ---------------------------------------------------------------- Deshacer lo que salió mal
def revisar_cambios_anteriores(estado):
    deshechos = []
    for c in estado["cambios"]:
        if c.get("estado") != "hecho":
            continue
        wf = BOTS.get(canon(c["bot"]), {}).get("wf")
        cuando = datetime.fromisoformat(c["t"])
        if not wf:
            continue
        despues = [r for r in corridas(wf, 10) if r.get("status") == "completed" and r.get("conclusion")
                   and datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) > cuando]
        fallas = [r for r in despues if r.get("conclusion") == "failure"]
        exitos = [r for r in despues if r.get("conclusion") == "success"]
        if fallas and not exitos:
            sha = git("log", "--format=%H", f"--grep=\\[general:{c['id']}\\]", "-1", check=False)
            if sha and not SOLO_INFORME:
                r = subprocess.run(["git", "revert", "--no-edit", sha], cwd=RAIZ, capture_output=True, text=True)
                if r.returncode == 0:
                    VIVO.paso(f"↩️ Deshice mi cambio a {c['bot']}: lo había hecho fallar", "deshacer", bot=c["bot"])
                    c["estado"] = "deshecho"
                    descartar(estado, c["bot"], c["que"], "la deshice: hizo fallar al bot")
                    deshechos.append(f"{c['bot']}: {c['que']}")
                else:
                    subprocess.run(["git", "revert", "--abort"], cwd=RAIZ, capture_output=True)
                    c["estado"] = "fallo_sin_deshacer"
                    avisar(f"Mi cambio a {c['bot']} lo hizo fallar y no pude deshacerlo solo. Revísalo: {c['que']}",
                           "El General", "high")
        elif len(exitos) >= 2:
            c["estado"] = "confirmado"
    return deshechos


# ---------------------------------------------------------------- Principal
def main():
    os.chdir(RAIZ)
    estado = leer_estado()
    cerebros = [c for c in (cerebro_gemini(), cerebro_groq(), cerebro_openrouter(), *cerebros_extra()) if c and c.modelos]
    if not cerebros:
        avisar("No tengo ninguna IA con clave (falta GEMINI_API_KEY). No pude trabajar hoy.", "El General", "high")
        sys.exit(1)
    log("Consejo de IAs:", ", ".join(f"{c.nombre} ({c.modelos[0]})" for c in cerebros))
    global VIVO
    VIVO = EnVivo()
    VIVO.poderes(estado, cerebros)
    VIVO.paso(f"☀️ Me desperté. Mi consejo de IAs: {', '.join(c.nombre for c in cerebros)}", "inicio", fuerza=True)
    if os.environ.get("PROBAR_IAS") == "si":
        # Solo revisa qué IAs responden (no cambia nada)
        lineas = []
        for c in cerebros:
            t, quien = c.pensar('Responde solo con este JSON: {"ok": true}')
            lineas.append(f"{'✅' if t else '❌'} {c.nombre}" + (f" ({quien.split('/', 1)[1]})" if quien else ""))
            log("IA:", lineas[-1])
        avisar("Revisión de IAs del General:\n" + "\n".join(lineas), "El General")
        return

    # 1) Respuestas de Jeff a preguntas anteriores
    VIVO.paso("📨 Leyendo tus respuestas (Sí / No)", "leer")
    resp = respuestas_de_jeff()
    estado["_resp"] = resp
    aprobadas = []
    for p in estado["pendientes"]:
        if p.get("estado") == "esperando" and p["id"] in resp:
            p["estado"] = "aprobado" if resp[p["id"]] == "si" else "rechazado"
            if p["estado"] == "aprobado":
                aprobadas.append(p)
            else:
                descartar(estado, p.get("bot"), p.get("que", ""), "Jeff dijo que no")
        elif p.get("estado") == "esperando" and AHORA - datetime.fromisoformat(p["t"]) > timedelta(days=10):
            p["estado"] = "vencido"
            descartar(estado, p.get("bot"), p.get("que", ""), "Jeff no la contestó en 10 días")
    estado["pendientes"] = [p for p in estado["pendientes"] if p.get("estado") == "esperando"
                            or AHORA - datetime.fromisoformat(p["t"]) < timedelta(days=20)]

    if aprobadas:
        VIVO.paso(f"👍 Aprobaste {len(aprobadas)} cosa(s): las hago en esta ronda", "leer")
    # 2) Deshacer cambios que hicieron fallar a un bot
    VIVO.paso("🔍 Revisando si algún cambio mío hizo fallar a un bot", "revisar")
    deshechos = revisar_cambios_anteriores(estado)

    # 2b) Boleta: ¿los cambios de hace 5 días ayudaron?
    notas_boleta = []
    try:
        notas_boleta = ideas.boleta(estado, sys.modules[__name__])
        for n in notas_boleta:
            VIVO.paso(n[:220], "revisar")
    except Exception as e:  # noqa
        log(f"[aviso] boleta: {type(e).__name__} {e}")

    # 3) Pensar
    VIVO.paso("📊 Revisando cómo van todos los bots (corridas, errores, vistas)", "revisar")
    texto = informe(estado)
    # Bot del mes: quién va ganando y a quién darle más mejoras (si falla, el resto sigue igual)
    try:
        carrera, corona = bot_del_mes.calcular(estado, sys.modules[__name__], ideas)
        extra = bot_del_mes.para_informe(carrera)
        if extra:
            texto += "\n\n" + extra
        if not SOLO_INFORME:
            bot_del_mes.guardar(carrera)
            if corona:
                avisar(corona, "Bot del mes")
                VIVO.paso(corona[:220], "aviso")
    except Exception as e:  # noqa
        log(f"[aviso] bot del mes: {type(e).__name__} {e}")
    # Órdenes que Jeff le dio directo desde la Torre (chat con el General)
    try:
        ordenes = json.loads((RAIZ / "estado/ordenes_jeff.json").read_text()).get("ordenes", [])
    except Exception:
        ordenes = []
    hechas_ids = set(estado.setdefault("ordenes_hechas", []))
    try:  # las que Jeff canceló desde la Torre no se hacen
        hechas_ids |= set(json.loads((RAIZ / "estado/ordenes_canceladas.json").read_text()).get("ids", []))
    except Exception:
        pass
    nuevas = [o for o in ordenes if o.get("id") not in hechas_ids
              and AHORA - datetime.fromisoformat(str(o.get("t", "2000-01-01T00:00:00+00:00")).replace("Z", "+00:00")) < timedelta(days=14)][:5]
    if nuevas:
        texto = ("ÓRDENES DIRECTAS DE JEFF (prioridad máxima, hazlas primero en esta ronda. Conviértelas en decisiones: "
                 "'mejora' si es un cambio pequeño, 'gemini' si es mediano, 'claude' solo si es muy difícil, "
                 "'preguntar' si necesita su permiso por las reglas):\n"
                 + "\n".join(f"- ({o.get('bot', 'General')}) {o.get('texto', '')}" for o in nuevas) + "\n\n" + texto)
        log("Órdenes de Jeff:", [o.get("texto") for o in nuevas])
        VIVO.paso(f"📥 Tengo {len(nuevas)} orden(es) tuya(s): van primero", "leer")
    VIVO.paso("🧠 Pensando el plan de hoy", "pensar")
    plan, quien_planeo = planificar(cerebros[0], texto)
    if not plan:
        for otro in cerebros[1:]:
            plan, quien_planeo = planificar(otro, texto)
            if plan:
                break
    if not plan:
        avisar("Hoy ninguna IA me respondió bien; mañana lo intento otra vez.", "El General")
        guardar_estado(estado)
        VIVO.terminar("😴 Ninguna IA me respondió bien. Lo intento en mi próximo turno.", estado)
        return
    log("Plan:", json.dumps(plan, ensure_ascii=False)[:3000])
    VIVO.paso(f"📋 Plan listo ({len(plan.get('decisiones', []))} decisiones): {plan.get('resumen', '')[:220]}", "plan", ia=quien_planeo or "")

    # 4) Actuar
    decisiones = [dict(p, tipo=p.get("tipo") or "mejora", aprobada_por_jeff=True) for p in aprobadas] + plan.get("decisiones", [])
    hechas, preguntas, avisos, otras, a_claude, bloqueadas = [], [], [], [], [], []
    a_gemini = []
    # Freno de mano: si Jeff tocó "Frenar al General", solo observa e informa (no cambia nada ni manda a Claude)
    frenado = resp.get("freno") == "si"
    VIVO.poderes(estado, frenado=frenado)
    if frenado:
        log("El General está FRENADO por Jeff: solo informa.")
        VIVO.paso("⛔ Estoy FRENADO por ti: solo observo e informo", "freno")
    mejoras = 0
    abiertos = trabajos_claude_abiertos()
    max_claude = int(os.environ.get("MAX_CLAUDE", "1") or 1)
    for i, d in enumerate(decisiones):
        if not isinstance(d, dict) or not d.get("que"):
            continue
        d["bot"] = canon(d.get("bot"))
        ident = f"{AHORA:%y%m%d%H%M}{i}"  # único por ronda: un Sí de Jeff nunca aprueba otra pregunta
        orden_de_jeff = any(parecidas(d["que"], o.get("texto", "")) for o in nuevas)
        rep_motivo = None if (d.get("aprobada_por_jeff") or orden_de_jeff or d.get("tipo") == "aviso") else repetida(estado, d)
        if rep_motivo:
            otras.append(f"{d['bot']}: {d['que']} → no la repetí: {rep_motivo}")
            VIVO.paso(f"🧠 No repito: {d['que'][:150]} ({rep_motivo[:80]})", "aviso", bot=d["bot"])
            continue
        tipo = d.get("tipo")
        if tipo == "aviso":
            avisos.append(f"{d['bot']}: {d['que']}")
            VIVO.paso(f"📌 Nota para ti sobre {d['bot']}: {d['que'][:200]}", "aviso", bot=d["bot"])
            continue
        if frenado and tipo in ("claude", "mejora", "gemini"):
            otras.append(f"{d['bot']}: {d['que']} → no lo hice: estoy frenado")
            continue
        if tipo == "gemini":
            VIVO.paso(f"🆓 Le encargo a Gemini (gratis): {d['que'][:200]}", "gemini", bot=d["bot"])
            try:
                issue = encargar_a_gemini(d, estado)
                if issue and issue.get("bloqueada"):
                    bloqueadas.append(f"{d['bot']}: {d['que']}")
                elif issue and issue.get("tope"):
                    otras.append(f"{d['bot']}: {d['que']} → mañana: Gemini ya hizo {MAX_GEMINI_DIA} trabajos hoy")
                elif issue:
                    a_gemini.append(f"{d['bot']}: {d['que']}")
            except Exception as e:  # noqa
                otras.append(f"{d['bot']}: {d['que']} → no pude encargarlo a Gemini ({type(e).__name__})")
            continue
        if tipo == "claude":
            if len(a_claude) < max_claude:
                VIVO.paso(f"🤝 Trabajo difícil para Claude: {d['que'][:200]}", "claude", bot=d["bot"])
                try:
                    issue = encargar_a_claude(d, abiertos, estado)
                    if issue and issue.get("bloqueada"):
                        bloqueadas.append(f"{d['bot']}: {d['que']}")
                        if not any(p["que"] == d["que"] for p in estado["pendientes"]):
                            p = {"id": ident, "t": AHORA.isoformat(), "estado": "esperando", "bot": d["bot"], "que": d["que"], "tipo": "claude",
                                 "por_que": "La bloqueé por seguridad. Si dices que sí, se la paso a Claude. " + d.get("por_que", "")}
                            estado["pendientes"].append(p)
                            if not SOLO_INFORME:
                                preguntar_a_jeff(p)
                    elif issue and issue.get("tope"):
                        otras.append(f"{d['bot']}: {d['que']} → esperará: ya usé los {MAX_CLAUDE_SEMANA} trabajos de Claude de la semana")
                    elif issue:
                        a_claude.append(f"{d['bot']}: {d['que']}")
                except Exception as e:  # noqa
                    otras.append(f"{d['bot']}: {d['que']} → no pude encargarlo a Claude ({type(e).__name__})")
            continue
        if tipo == "preguntar":
            if any(p["que"] == d["que"] and p["estado"] == "esperando" for p in estado["pendientes"]):
                continue
            p = {"id": ident, "t": AHORA.isoformat(), "estado": "esperando", **{k: d.get(k) for k in ("bot", "que", "por_que", "archivos")}}
            estado["pendientes"].append(p)
            if not SOLO_INFORME:
                preguntar_a_jeff(p)
            preguntas.append(f"{d['bot']}: {d['que']}")
            VIVO.paso(f"❓ Te pregunto antes de hacerlo: {d['que'][:200]}", "pregunta", bot=d["bot"])
            continue
        if tipo != "mejora" or mejoras >= MAX_MEJORAS:
            continue
        # Cada bot cambia máximo una vez al día (salvo para arreglar un error), para poder medir si funcionó
        hoy_ny = f"{AHORA.astimezone(NY):%Y-%m-%d}"
        es_arreglo = re.search(r"arregl|error|fall|fix|crash|roto", d["que"] + " " + d.get("por_que", ""), re.I)
        if not es_arreglo and any(c.get("bot") == d["bot"] and c.get("fecha") == hoy_ny and c.get("estado") == "hecho" for c in estado["cambios"]):
            otras.append(f"{d['bot']}: {d['que']} → mañana (ese bot ya cambió hoy; primero hay que medir)")
            continue
        if time.time() - INICIO > MINUTOS_MEJORAS * 60:
            if d.get("aprobada_por_jeff"):
                for p in estado["pendientes"]:
                    if p["id"] == d.get("id"):
                        p["estado"] = "esperando"  # su Sí sigue guardado: la hago en la próxima ronda
            otras.append(f"{d['bot']}: {d['que']} → próxima ronda (se me acabó el tiempo de esta)")
            continue
        mejoras += 1
        VIVO.paso(f"🔧 Voy con {d['bot']}: {d['que'][:200]}", "mejora", bot=d["bot"])
        try:
            resultado, detalle = hacer_mejora(d, cerebros, estado, ident)
        except Exception as e:  # noqa  un error en una mejora no tumba el resto
            subprocess.run(["git", "checkout", "--", "."], cwd=RAIZ, capture_output=True)
            resultado, detalle = "no_pude", f"error: {type(e).__name__} {str(e)[:150]}"
        log(f"Mejora '{d['que']}': {resultado} - {detalle}")
        VIVO.paso({"hecho": "✅ ¡Listo! Mejora guardada", "simulado": "✅ Saldría bien (es prueba: no lo guardo)",
                   "preguntar": "❓ Esta necesita tu permiso", "rechazado": "❌ El consejo la rechazó",
                   "no_pude": "⚠️ No me salió"}.get(resultado, resultado) + f": {detalle[:200]}", "resultado")
        VIVO.poderes(estado)
        guardar_avance(estado)
        if resultado == "hecho":
            estado["cambios"].append({"id": ident, "t": AHORA.isoformat(), "fecha": f"{AHORA.astimezone(NY):%Y-%m-%d}",
                                      "bot": d["bot"], "que": d["que"], "estado": "hecho", "detalle": detalle})
            hechas.append(f"{d['bot']}: {d['que']}")
            guardar_avance(estado)
        elif resultado == "preguntar" and not d.get("aprobada_por_jeff"):
            p = {"id": ident, "t": AHORA.isoformat(), "estado": "esperando", "bot": d["bot"],
                 "que": d["que"], "por_que": detalle, "archivos": d.get("archivos")}
            estado["pendientes"].append(p)
            if not SOLO_INFORME:
                preguntar_a_jeff(p)
            preguntas.append(f"{d['bot']}: {d['que']}")
        elif resultado == "aplazado" and d.get("aprobada_por_jeff"):
            for p in estado["pendientes"]:
                if p["id"] == d.get("id"):
                    p["estado"] = "esperando"  # su Sí sigue guardado: la hago en la próxima ronda
            otras.append(f"{d['bot']}: {d['que']} → próxima ronda: {detalle}")
        elif resultado == "rechazado":
            descartar(estado, d["bot"], d["que"], detalle)
            otras.append(f"{d['bot']}: {d['que']} → {resultado}: {detalle}")
        elif resultado == "no_pude" and not d.get("_gemini_no"):
            # Las IAs gratis no pudieron con un cambio pequeño: primero se lo paso a Gemini (gratis)
            try:
                issue = encargar_a_gemini(dict(d, detalle=f"Con un cambio pequeño no salió: {detalle}"), estado)
                if issue and not issue.get("bloqueada") and not issue.get("tope"):
                    a_gemini.append(f"{d['bot']}: {d['que']}")
                else:
                    otras.append(f"{d['bot']}: {d['que']} → {resultado}: {detalle}")
            except Exception as e:  # noqa
                otras.append(f"{d['bot']}: {d['que']} → {resultado}: {detalle}")
        elif resultado == "no_pude" and len(a_claude) < max_claude:
            # Las IAs gratis no pudieron: se lo paso a Claude
            try:
                issue = encargar_a_claude(dict(d, detalle=f"Las IAs gratis no lo lograron: {detalle}"), abiertos, estado)
                if issue and not issue.get("bloqueada") and not issue.get("tope"):
                    a_claude.append(f"{d['bot']}: {d['que']}")
            except Exception as e:  # noqa
                otras.append(f"{d['bot']}: {d['que']} → {resultado}: {detalle}")
        else:
            otras.append(f"{d['bot']}: {d['que']} → {resultado}: {detalle}")

    guardar_avance(estado)
    # 4b) Taller y turno de ideas (una vez al día). Si algo falla aquí, el resto del trabajo no se pierde
    nuevas_ideas, del_taller = [], []
    try:
        banco = ideas.banco()
        del_taller = ideas.taller(estado, sys.modules[__name__], banco, frenado)
        for x in del_taller:
            VIVO.paso(x[:220], "mejora")
        VIVO.paso("💡 Turno de ideas: pienso bots nuevos y miro lo que pasa afuera", "pensar")
        nuevas_ideas = ideas.turno_de_ideas(estado, cerebros, sys.modules[__name__], texto, banco)
        for i in nuevas_ideas:
            log("IDEA:", json.dumps(i, ensure_ascii=False))
            VIVO.paso(f"💡 {i['titulo']}: {i['que'][:180]}", "plan")
        if not SOLO_INFORME:
            ideas.guardar(banco)
    except Exception as e:  # noqa
        log(f"[aviso] ideas: {type(e).__name__} {e}")

    # Se le acabaron los trabajos de Claude de la semana: le pregunta a Jeff si le da más (una vez por semana)
    semana_id = f"extra-{AHORA:%G-W%V}"
    if any("ya usé los" in o for o in otras) and semana_id not in estado.setdefault("extra_pedidos", []) and resp.get(semana_id) != "si":
        estado["extra_pedidos"] = (estado["extra_pedidos"] + [semana_id])[-10:]
        p = {"id": semana_id, "t": AHORA.isoformat(), "estado": "esperando", "bot": "General",
             "que": f"Ya usé los {MAX_CLAUDE_SEMANA} trabajos de Claude de esta semana. ¿Me das 3 más?",
             "por_que": "Tengo más mejoras para hacer crecer tus bots: " + "; ".join(o.split(" → ")[0] for o in otras if "ya usé los" in o)[:500]}
        if not SOLO_INFORME:
            preguntar_a_jeff(p)
        preguntas.append(p["que"])

    # 5) Informe al teléfono
    VIVO.paso("📱 Escribiendo tu informe para el teléfono", "informe", bot="")
    reporte_corto = "; ".join(x for x in (
        ("Hice: " + ", ".join(hechas)) if hechas else "", ("Se lo pasé a Gemini/Aider: " + ", ".join(a_gemini)) if a_gemini else "",
        ("Se lo pasé a Claude: " + ", ".join(a_claude)) if a_claude else "", ("Te pregunté: " + ", ".join(preguntas)) if preguntas else "",
        ("No hice: " + ", ".join(otras)) if otras else "") if x) or plan.get("resumen", "")
    lineas = [plan.get("resumen", "")]
    if nuevas and not SOLO_INFORME:
        estado["ordenes_hechas"] = (estado.get("ordenes_hechas", []) + [o["id"] for o in nuevas])[-100:]
        # Para la pantalla de tareas de la Torre: cuándo la recibió y qué decidió en esa ronda
        res = estado.setdefault("ordenes_resultado", {})
        for o in nuevas:
            res[o["id"]] = {"t": AHORA.isoformat(), "resumen": reporte_corto[:600]}
        estado["ordenes_resultado"] = dict(list(res.items())[-60:])
        lineas.append("📥 Tus órdenes que recibí: " + "; ".join(o.get("texto", "")[:80] for o in nuevas))
    if nuevas_ideas:
        lineas.append(f"💡 {len(nuevas_ideas)} ideas nuevas para ti (Sí o No en la Torre, en IDEAS DEL GENERAL): "
                      + "; ".join(("🤖 " if i["tipo"] == "bot" else "") + i["titulo"] for i in nuevas_ideas))
    lineas += del_taller + notas_boleta
    if deshechos:
        lineas.append("↩️ Deshice (había fallado): " + "; ".join(deshechos))
    if hechas:
        lineas.append("✅ Mejoré: " + "; ".join(hechas))
    if preguntas:
        lineas.append("❓ Te pregunté: " + "; ".join(preguntas))
    if a_gemini:
        lineas.append("🆓 Le encargué a Gemini (gratis): " + "; ".join(a_gemini))
    if a_claude:
        lineas.append("🤝 Le encargué a Claude: " + "; ".join(a_claude))
    if bloqueadas:
        lineas.append("🛑 Me bloqueé estas órdenes y te las pregunté a ti: " + "; ".join(bloqueadas))
    if avisos:
        lineas.append("📌 Para ti: " + "; ".join(avisos))
    if otras:
        lineas.append("⏸ No hice: " + "; ".join(otras))
    if not (hechas or preguntas or avisos or deshechos or a_claude or a_gemini or nuevas_ideas or del_taller):
        lineas.append("Hoy no hacía falta cambiar nada.")
    esperan = [p for p in estado["pendientes"] if p.get("estado") == "esperando"]
    if esperan:  # siempre al final: lo que le toca a Jeff
        lineas.append(f"👉 Te toca a ti ({len(esperan)}): " + "; ".join(p.get("que", "")[:90] for p in esperan[-3:]))
    if SOLO_INFORME:
        lineas.insert(0, "(PRUEBA: no cambié nada)")
    if frenado:
        lineas.insert(0, "⛔ Estoy FRENADO: solo observo. Toca 'Soltar al General' para que vuelva a trabajar.")
    reporte = "\n".join(x for x in lineas if x)
    boton = boton_ntfy("Soltar al General", "general-no freno") if frenado else boton_ntfy("Frenar al General", "general-si freno")
    avisar(reporte, "Informe del General", acciones=[boton])
    estado["historial"].append({"fecha": f"{AHORA.astimezone(NY):%Y-%m-%d %H:%M}", "resumen": reporte[:1500],
                                "pensó": quien_planeo, "consejo": [c.nombre for c in cerebros]})
    estado["ultimo"] = {"t": int(AHORA.timestamp()), "reporte": reporte}
    estado.pop("_resp", None)
    VIVO.terminar("😴 Terminé mi turno. Informe enviado a tu teléfono." + (" (Era prueba: no cambié nada.)" if SOLO_INFORME else ""), estado)
    if SOLO_INFORME:
        return  # en prueba no guarda nada: mañana el General de verdad empieza limpio
    guardar_estado(estado)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        VIVO.terminar(f"💥 Me tropecé con un error ({type(e).__name__}). Tuercas lo revisa.")
        raise
