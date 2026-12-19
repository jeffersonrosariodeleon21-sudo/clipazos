"""Detector de gastos y límites gratis (idea 20).

Una vez al día revisa que los servicios que usan los bots sigan siendo gratis y no estén cerca del límite:
  - GitHub: si el repositorio sigue siendo público (así las Actions son gratis) y cuánto le queda de cupo de la API.
  - Gemini: si la clave funciona y si ya llegó al límite gratis (error 429) o pide pagar/facturación.
  - Buffer: si la clave sigue funcionando (si falla por plan o pago, avisa).
  - ntfy: cuántos avisos se mandaron en 24 horas (el plan gratis permite unos 250 al día).
Guarda el resultado en estado/gastos.json (la Torre y el General lo pueden leer) y avisa al teléfono SOLO si hay algo.
No usa Claude, no gasta dinero, no escribe a nadie, no borra nada.
Variables: GEMINI_API_KEY, BUFFER_API_KEY, BUFFER_API_KEY_JR, NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY (todas opcionales).
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "estado" / "gastos.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "").strip()
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
LIMITE_NTFY = 250


def log(*a):
    print(*a, flush=True)


def pedir(url, datos=None, cab=None, timeout=30):
    """Devuelve (código, texto). Nunca lanza error."""
    try:
        req = urllib.request.Request(url, data=datos, headers=cab or {})
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read().decode("utf-8", "replace")
        except Exception:  # noqa
            return e.code, ""
    except Exception as e:  # noqa
        return 0, str(e)[:100]


def gh(ruta):
    cab = {"Accept": "application/vnd.github+json", "User-Agent": "gastos"}
    if os.environ.get("GH_TOKEN"):
        cab["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    c, t = pedir("https://api.github.com" + ruta, cab=cab)
    try:
        return c, json.loads(t)
    except Exception:  # noqa
        return c, {}


def revisar_github():
    r = {"servicio": "GitHub", "estado": "ok", "nota": ""}
    if not REPO:
        r["nota"] = "sin repositorio que revisar"
        return r
    c, d = gh(f"/repos/{REPO}")
    if c == 200:
        if d.get("private"):
            r["estado"] = "alerta"
            r["nota"] = "El repositorio es PRIVADO: las Actions tienen minutos limitados y pueden cobrar."
        else:
            r["nota"] = "Repositorio público: las Actions son gratis."
    else:
        r["estado"] = "duda"
        r["nota"] = f"No pude revisar el repositorio (código {c})."
    c, d = gh("/rate_limit")
    core = (d.get("resources") or {}).get("core") if c == 200 else None
    if core and core.get("limit"):
        usado = 1 - core["remaining"] / core["limit"]
        r["nota"] += f" Cupo de la API: {core['remaining']}/{core['limit']}."
        if usado > 0.8 and r["estado"] == "ok":
            r["estado"] = "cerca"
    return r


def revisar_gemini():
    r = {"servicio": "Gemini", "estado": "ok", "nota": ""}
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if not k:
        r["estado"] = "duda"
        r["nota"] = "No hay clave de Gemini para revisar."
        return r
    base = "https://generativelanguage.googleapis.com/v1beta/"
    c, t = pedir(base + f"models?pageSize=1&key={k}")
    if c != 200:
        r["estado"] = "alerta"
        r["nota"] = f"La clave de Gemini no responde (código {c})."
        return r
    # una pregunta mínima para ver si ya se acabó el cupo gratis
    cuerpo = json.dumps({"contents": [{"role": "user", "parts": [{"text": "ok"}]}],
                         "generationConfig": {"maxOutputTokens": 5}}).encode()
    c, t = pedir(base + f"models/gemini-flash-latest:generateContent?key={k}", datos=cuerpo,
                 cab={"Content-Type": "application/json"}, timeout=60)
    bajo = t.lower()
    if c == 200:
        r["nota"] = "Funciona y todavía hay cupo gratis."
    elif c == 429:
        r["estado"] = "cerca"
        r["nota"] = "Llegó al límite gratis por ahora (error 429). Se libera solo; no se cobra."
    elif c in (402, 403) or "billing" in bajo or "payment" in bajo:
        r["estado"] = "alerta"
        r["nota"] = f"Gemini habla de pago o facturación (código {c}). Hay que revisarlo."
    else:
        r["estado"] = "duda"
        r["nota"] = f"Respuesta rara de Gemini (código {c})."
    return r


def revisar_buffer():
    r = {"servicio": "Buffer", "estado": "ok", "nota": ""}
    ok, mal = [], []
    for nombre in ("BUFFER_API_KEY", "BUFFER_API_KEY_JR"):
        k = os.environ.get(nombre, "").strip()
        if not k:
            continue
        c, t = pedir("https://api.buffer.com", datos=json.dumps({"query": "query { account { id } }"}).encode(),
                     cab={"Content-Type": "application/json", "Authorization": "Bearer " + k, "User-Agent": "gastos"})
        bajo = t.lower()
        if c == 200 and '"errors"' not in bajo:
            ok.append(nombre)
        else:
            mal.append(f"{nombre} (código {c})")
            if c == 429 or "limit" in bajo or "upgrade" in bajo or "plan" in bajo:
                r["estado"] = "cerca"
    if not ok and not mal:
        r["estado"] = "duda"
        r["nota"] = "No hay claves de Buffer para revisar."
        return r
    if mal:
        if r["estado"] == "ok":
            r["estado"] = "alerta"
        r["nota"] = "Problemas con: " + ", ".join(mal) + " (puede ser clave vencida, límite o plan)."
    else:
        r["nota"] = "Las claves funcionan. El plan gratis de Buffer tiene pocos canales y posts en cola."
    return r


def revisar_ntfy():
    r = {"servicio": "ntfy", "estado": "ok", "nota": ""}
    if not TEMA:
        r["estado"] = "duda"
        r["nota"] = "No hay tema de ntfy para revisar."
        return r
    c, t = pedir(f"https://ntfy.sh/{urllib.parse.quote(TEMA)}/json?poll=1&since=24h", timeout=40)
    if c != 200:
        r["estado"] = "duda"
        r["nota"] = f"No pude contar los avisos (código {c})."
        return r
    n = sum(1 for ln in t.splitlines() if '"event":"message"' in ln.replace(" ", ""))
    r["nota"] = f"{n} avisos en 24 horas (el plan gratis permite unos {LIMITE_NTFY})."
    r["avisos_24h"] = n
    if n >= LIMITE_NTFY:
        r["estado"] = "alerta"
    elif n >= LIMITE_NTFY * 0.8:
        r["estado"] = "cerca"
    return r


def avisar(titulo, msg):
    if not TEMA:
        return
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://ntfy.sh/{TEMA}", data=msg[:3900].encode("utf-8"),
            headers={"Title": urllib.parse.quote(titulo), "Tags": "money_with_wings"}), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def main():
    res = []
    for f in (revisar_github, revisar_gemini, revisar_buffer, revisar_ntfy):
        try:
            res.append(f())
        except Exception as e:  # noqa
            res.append({"servicio": f.__name__, "estado": "duda", "nota": f"falló la revisión: {str(e)[:80]}"})
    for x in res:
        log(f"{x['servicio']}: {x['estado']} · {x['nota']}")
    malos = [x for x in res if x["estado"] in ("alerta", "cerca")]
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps({
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "todo_gratis": not malos, "servicios": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    if malos:
        avisar("Ojo con los límites gratis", "\n".join(f"{x['servicio']}: {x['nota']}" for x in malos))


if __name__ == "__main__":
    main()
