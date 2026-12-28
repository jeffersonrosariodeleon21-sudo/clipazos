# -*- coding: utf-8 -*-
"""
publicar.py - Programa los mejores clips del dia en Buffer (TikTok, Instagram Reels, YouTube Shorts).

Usa la clave BUFFER_API_KEY (secreto de GitHub). Los videos se suben a un link publico
publico (un "release" del repositorio en GitHub) porque Buffer solo acepta videos por link.

Variables de entorno:
  BUFFER_API_KEY  clave de la API de Buffer (obligatoria)
  PUBLICAR        "si" = programa los posts; "borrador" = los deja como borradores en Buffer
  POR_RED         cuantos clips por red al dia (default 4)
  HORAS_POST      horas de publicacion en New York, separadas por coma (default 12,15,18,21)
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
API = "https://api.buffer.com"
REDES = ("tiktok", "instagram", "youtube")
# Buffer deja solo 3 posts de YouTube en cualquier ventana de 24 h; con 2 al dia nunca se pasa.
# Redes donde se publican los clips de streams. YouTube quitado (dic 2026): desde el 1 oct 2026 YouTube
# frena el alcance de los canales que resuben clips de otros; ese canal queda para contenido original.
CLIPS_REDES = {r.strip() for r in os.environ.get("CLIPS_REDES", "tiktok,instagram").split(",") if r.strip()}
YT_HORAS = {int(h) for h in os.environ.get("YT_HORAS", "12,21").split(",") if h.strip()}


def log(*a):
    print(*a, flush=True)


def gql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}",
        "User-Agent": "clipazos/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode())
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"])[:800])
    return data["data"]


TRADING_CANAL = os.environ.get("TRADING_CANAL", "themarketrecap0").lower().lstrip("@")


def es_trading(c):
    return TRADING_CANAL in (c.get("name") or "").lower().replace("@", "")


def canal_datos_nombre():
    """Nombre del TikTok de datos curiosos (bot Curioso), guardado en estado/curioso.json."""
    try:
        return (json.loads((BASE / "estado" / "curioso.json").read_text(encoding="utf-8")).get("canal") or "").lower().lstrip("@").strip()
    except Exception:  # noqa
        return ""


def es_reservado(c):
    """Cuentas con robot propio (trading y datos curiosos): Cazaclips nunca publica en ellas ni las mide."""
    d = canal_datos_nombre()
    return es_trading(c) or bool(d and d in (c.get("name") or "").lower().replace("@", ""))


def canal_trading():
    """El TikTok de trading (@themarketrecap0) conectado en Buffer, o None."""
    orgs = gql("query { account { organizations { id name } } }")["account"]["organizations"]
    for o in orgs:
        chs = gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service } }",
                  {"o": o["id"]})["channels"]
        for c in chs:
            if c["service"] == "tiktok" and es_trading(c):
                return c
    return None


def canales():
    orgs = gql("query { account { organizations { id name } } }")["account"]["organizations"]
    out = {}
    for o in orgs:
        chs = gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service } }",
                  {"o": o["id"]})["channels"]
        for c in chs:
            if es_reservado(c):
                continue  # el de trading y el de datos curiosos los usan solo sus robots
            if c["service"] in REDES and c["service"] not in out:
                out[c["service"]] = c
    return out


RELEASE = {}


def subir_publico(path):
    """Sube el video como archivo de un 'release' de GitHub (link publico directo; el repo debe ser publico)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise RuntimeError("falta GITHUB_REPOSITORY (esto corre en GitHub Actions)")
    tag = RELEASE.get("tag")
    if not tag:
        tag = "clips-" + dt.datetime.now(NY).strftime("%Y%m%d-%H%M")
        r = subprocess.run(["gh", "release", "create", tag, "--repo", repo, "--title", tag,
                            "--notes", "Clips del dia para Buffer (se borran solos despues de unos dias)."],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("no pude crear el release: " + (r.stderr or r.stdout)[:300])
        RELEASE["tag"] = tag
    r = subprocess.run(["gh", "release", "upload", tag, str(path), "--repo", repo, "--clobber"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("no pude subir el video: " + (r.stderr or r.stdout)[:300])
    url = f"https://github.com/{repo}/releases/download/{tag}/{Path(path).name}"
    # comprobar que se ve sin iniciar sesion (si el repo es privado, Buffer no lo puede bajar)
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "clipazos/1.0"})
        urllib.request.urlopen(req, timeout=60)
    except Exception as ex:  # noqa
        raise RuntimeError(f"el link no es publico ({ex}). El repositorio tiene que ser publico.")
    return url


def limpiar_releases(guardar=6):
    repo = os.environ.get("GITHUB_REPOSITORY")
    r = subprocess.run(["gh", "release", "list", "--repo", repo, "--limit", "100", "--json", "tagName,createdAt"],
                       capture_output=True, text=True)
    try:
        rels = sorted((x for x in json.loads(r.stdout or "[]") if x["tagName"].startswith("clips-")),
                      key=lambda x: x["createdAt"], reverse=True)
    except Exception:  # noqa
        return
    for x in rels[guardar:]:
        subprocess.run(["gh", "release", "delete", x["tagName"], "--repo", repo, "--yes", "--cleanup-tag"],
                       capture_output=True)


def horarios(n):
    horas = [int(h) for h in os.environ.get("HORAS_POST", "12,15,18,21").split(",") if h.strip()]
    if not os.environ.get("HORAS_POST"):  # horas que sugiere el Analista de Cazaclips (si ya tiene datos)
        try:
            sug = json.loads((BASE / "estado" / "analista.json").read_text(encoding="utf-8")).get("horas_sugeridas") or []
            if len(sug) >= 4 and all(9 <= int(h) <= 23 for h in sug):
                horas = sorted(int(h) for h in sug)[:4]
                if not os.environ.get("YT_HORAS"):  # YouTube: 2 al dia, la primera y la ultima hora
                    YT_HORAS.clear()
                    YT_HORAS.update({horas[0], horas[-1]})
        except Exception:  # noqa
            pass
    ahora = dt.datetime.now(NY) + dt.timedelta(minutes=30)
    out, dia = [], ahora.date()
    while len(out) < n:
        for h in horas:
            t = dt.datetime.combine(dia, dt.time(h, 0), NY)
            if t > ahora and len(out) < n:
                out.append(t)
        dia += dt.timedelta(days=1)
    return out


def limpio(s, n):
    s = re.sub(r"[<>]", "", s or "").strip()
    return s[:n]


def hashtags(streamer):
    tag = re.sub(r"[^\w]", "", streamer.lower(), flags=re.U)
    return f"#{tag} #gta6 #gtavi #streamers #humor"


CREAR = """mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id status dueAt } }
    ... on MutationError { message }
  }
}"""


def crear_post(canal, clip, url, cuando, borrador):
    red = canal["service"]
    texto = f"{clip['bio']} | Créditos: {clip['streamer']} {hashtags(clip['streamer'])}"
    inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"video": {"url": url}}], "text": texto}
    if borrador:
        inp["saveToDraft"] = True
    if red == "instagram":
        inp["metadata"] = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    elif red == "youtube":
        titulo = limpio(re.sub(r"[^\w\s¡!¿?:\"'|,.()-]", "", clip["hook"].replace("\u00a0", " "), flags=re.U), 90).strip()
        inp["text"] = limpio(texto + " #shorts", 4900)
        inp["metadata"] = {"youtube": {"title": f"{titulo} #shorts"[:100], "categoryId": "20",
                                       "type": "short", "madeForKids": False, "privacy": "public"}}
    res = gql(CREAR, {"input": inp})["createPost"]
    if res.get("__typename") != "PostActionSuccess":
        raise RuntimeError(res.get("message") or str(res))
    return res["post"]


HIST = BASE / "publicados.txt"  # links de origen ya subidos (para no repetir clips otro dia)


def historial():
    return set(HIST.read_text(encoding="utf-8").split()) if HIST.exists() else set()


def guardar_historial(urls):
    if not urls:
        return
    with open(HIST, "a", encoding="utf-8") as f:
        for u in urls:
            f.write(u + "\n")
    cmds = [["git", "config", "user.name", "clipazos-bot"],
            ["git", "config", "user.email", "clipazos-bot@users.noreply.github.com"],
            ["git", "add", "publicados.txt"],
            ["git", "commit", "-m", "Clips publicados " + dt.datetime.now(NY).strftime("%Y-%m-%d")],
            ["git", "pull", "--rebase", "-q"], ["git", "push", "-q"]]
    for c in cmds:
        r = subprocess.run(c, cwd=BASE, capture_output=True, text=True)
        if r.returncode != 0:
            log(f"   ! historial: {' '.join(c[:2])}: {(r.stderr or r.stdout)[:200]}")
            break


def ultima_carpeta():
    dias = [d for d in (BASE / "GTA6").glob("*") if (d / "clips.json").exists()]
    return max(dias, key=lambda d: (d / "clips.json").stat().st_mtime) if dias else None


def main():
    if not os.environ.get("BUFFER_API_KEY"):
        log("Sin BUFFER_API_KEY: no publico nada.")
        return
    modo = (os.environ.get("PUBLICAR") or "borrador").strip().lower()
    if modo in ("no", "0", ""):
        log("PUBLICAR=no: no publico nada.")
        return
    borrador = modo != "si"
    n = int(os.environ.get("POR_RED") or 4)
    carpeta = ultima_carpeta()
    if not carpeta:
        log("No hay clips de hoy para publicar.")
        return
    clips = json.loads((carpeta / "clips.json").read_text(encoding="utf-8"))
    clips = [c for c in clips if (carpeta / c["file"]).exists()]
    clips.sort(key=lambda c: c["file"])  # 01 = el mejor
    ya = historial()
    nuevos = [c for c in clips if (c.get("clave") or c.get("url")) not in ya]
    if len(nuevos) < len(clips):
        log(f"Saltando {len(clips) - len(nuevos)} clip(s) que ya se subieron otro dia.")
    clips = nuevos[:n]
    chs = canales()
    log(f"Canales en Buffer: {', '.join(f'{k} ({v['name']})' for k, v in chs.items()) or 'ninguno'}")
    faltan = [r for r in REDES if r in CLIPS_REDES and r not in chs]
    if faltan:
        log(f"Aviso: no encontre en Buffer: {', '.join(faltan)}")
    cuando = horarios(len(clips))
    resumen, subidos = [], []
    for clip, hora in zip(clips, cuando):
        log(f"\n▶ {clip['file']}  ->  {hora:%Y-%m-%d %I:%M %p} (New York)")
        try:
            url = subir_publico(carpeta / clip["file"])
        except Exception as ex:  # noqa
            log(f"   ✘ {ex}")
            continue
        for red, canal in chs.items():
            if red not in CLIPS_REDES:
                continue
            # YouTube en Buffer: maximo 3 posts en 24 h moviles -> solo 2 al dia (12 PM y 9 PM)
            if red == "youtube" and hora.hour not in YT_HORAS:
                log(f"   · youtube: salto este (YouTube solo a las {', '.join(str(h) for h in sorted(YT_HORAS))} h)")
                continue
            try:
                p = crear_post(canal, clip, url, hora, borrador)
                log(f"   ✔ {red}: {'borrador' if borrador else 'programado'} ({p.get('status')})")
                resumen.append(f"{hora:%I:%M %p} {red}: {clip['file']}")
                k = clip.get("clave") or clip.get("url")
                if k and k not in subidos:
                    subidos.append(k)
            except Exception as ex:  # noqa
                log(f"   ✘ {red}: {str(ex)[:300]}")
    guardar_historial(subidos)
    limpiar_releases()
    log("\n========= BUFFER =========")
    log(("BORRADORES (revisalos en Buffer)" if borrador else "PROGRAMADOS") + f": {len(resumen)}")
    for r in resumen:
        log("  · " + r)


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:  # noqa
        log(f"Error con Buffer: {ex}")
        sys.exit(0)
