"""
campana.py - Clips para campanas pagadas de Content Rewards (ej. ArthurTV - GTA Clips).

Cada dia: saca clips del material de la campana con Cazaclips, los publica SOLO en las redes que
pide la campana (con la mencion y hashtags obligatorios) y avisa al telefono (ntfy) con el link,
para que el usuario lo envie en Content Rewards dentro de los 30 minutos que exige la plataforma.
No usa Claude.

Variables: CAMPANA (archivo en campanas/, default arthurtv), PUBLICAR (si/borrador/no),
HORA (hora de New York para publicar, default 20), BUFFER_API_KEY, NTFY_TOPIC, GH_TOKEN.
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

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import publicar  # noqa: E402

NY = publicar.NY
ESTADO = BASE / "estado" / "campanas.json"


def log(*a):
    print(*a, flush=True)


def leer_json(p, defecto):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa
        return defecto


def videos_del_playlist(url):
    r = subprocess.run(["yt-dlp", "--flat-playlist", "-J", url], capture_output=True, text=True)
    try:
        data = json.loads(r.stdout)
    except Exception:  # noqa
        log("No pude leer el playlist:", (r.stderr or "")[-400:])
        return []
    return [f"https://www.youtube.com/watch?v={e['id']}" for e in data.get("entries") or [] if e.get("id")]


def sacar_clips(video, n, carpeta, fecha):
    env = dict(os.environ, CLIPAZOS_OUT=str(carpeta), CLIPAZOS_IDIOMA="auto", CLIPAZOS_JUEGO_TAG="otro")
    subprocess.run([sys.executable, str(BASE / "clipazos.py"), "--link", video, "--max", str(n),
                    "--por-stream", str(max(4, n * 2)), "--juego", "cualquiera", "--fecha", fecha], env=env)
    d = carpeta / "GTA6" / fecha
    clips = leer_json(d / "clips.json", [])
    return [dict(c, ruta=d / c["file"]) for c in clips if (d / c["file"]).exists()]


def avisar(titulo, msg, link=None, pagina=None):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    log(f"AVISO: {titulo} · {msg} · {link or ''}")
    if not tema:
        log("   (sin NTFY_TOPIC: no llega al telefono)")
        return
    h = {"Title": titulo.encode("latin-1", "ignore").decode("latin-1").strip(), "Tags": "moneybag", "Priority": "high"}
    acciones = []
    if link:
        h["Click"] = link
        acciones.append(f"view, Abrir TikTok, {link}")
    if pagina:
        acciones.append(f"view, Enviar en Content Rewards, {pagina}")
    if acciones:
        h["Actions"] = "; ".join(acciones)
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + tema, data=msg.encode("utf-8"), headers=h),
                               timeout=20)
    except Exception as ex:  # noqa
        log("ntfy:", ex)


def link_publicado(post_id):
    """Intenta sacar el link del TikTok ya publicado desde Buffer (si el API lo da)."""
    for campo in ("externalLink", "link", "url"):
        try:
            d = publicar.gql("query($i: PostId!) { post(input: {id: $i}) { status " + campo + " } }", {"i": post_id})
            p = (d or {}).get("post") or {}
            if p.get(campo):
                return p.get("status"), p[campo]
            if p.get("status"):
                return p.get("status"), None
        except Exception as ex:  # noqa
            if "Cannot query field" in str(ex) or "Unknown" in str(ex):
                continue
            return None, None
    return None, None


def main():
    nombre = os.environ.get("CAMPANA") or "arthurtv"
    cfg = leer_json(BASE / "campanas" / f"{nombre}.json", None)
    if not cfg or not cfg.get("activa"):
        log(f"Campana {nombre} no existe o esta pausada.")
        return
    est = leer_json(ESTADO, {})
    mio = est.setdefault(nombre, {"usados": [], "videos": {}})
    hoy = dt.datetime.now(NY).strftime("%Y-%m-%d")
    modo = (os.environ.get("PUBLICAR") or "borrador").strip().lower()
    if mio.get("ultimo_dia") == hoy and modo not in ("no", ""):
        log("Hoy ya se publicaron los clips de esta campana.")
        return

    videos = videos_del_playlist(cfg["playlist"])
    log(f"{cfg['nombre']}: {len(videos)} videos en el playlist")
    videos.sort(key=lambda v: mio["videos"].get(v, 0))  # primero los menos usados
    n = int(cfg.get("por_dia", 2))
    carpeta = BASE / "salida_campana"
    listos = []
    for i, v in enumerate(videos[:6]):
        if len(listos) >= n:
            break
        clips = sacar_clips(v, n - len(listos) + 1, carpeta, f"{nombre}-{hoy}-{i}")
        for c in clips:
            clave = c.get("clave") or f"{v}#{c.get('start')}"
            if clave in mio["usados"] or len(listos) >= n:
                continue
            c["clave"] = clave; c["video"] = v
            listos.append(c)
    if not listos:
        avisar("Campaña sin clips", f"No pude sacar clips nuevos de {cfg['nombre']} hoy.")
        sys.exit(1)
    log(f"Clips listos: {[c['file'] for c in listos]}")
    if modo in ("no", "0", "") or not os.environ.get("BUFFER_API_KEY"):
        log("PUBLICAR=no: solo hago los clips.")
        return

    # esperar a la hora de publicar (el workflow arranca antes para tener los clips listos)
    hora = int(os.environ.get("HORA") or 20)
    objetivo = dt.datetime.now(NY).replace(hour=hora, minute=0, second=0, microsecond=0)
    espera = (objetivo - dt.datetime.now(NY)).total_seconds()
    if 0 < espera < 3 * 3600:
        log(f"Espero {espera / 60:.0f} min hasta las {hora}:00")
        time.sleep(espera)

    chs = {k: v for k, v in publicar.canales().items() if k in cfg.get("redes", ["tiktok"])}
    if not chs:
        avisar("Campaña", "No encontré la cuenta de TikTok en Buffer.")
        sys.exit(1)
    repo = os.environ["GITHUB_REPOSITORY"]
    tag = f"campana-{nombre}-" + dt.datetime.now(NY).strftime("%Y%m%d-%H%M")
    subprocess.run(["gh", "release", "create", tag, "--repo", repo, "--title", tag, "--notes", "Clips de campana"],
                   capture_output=True)
    publicar.RELEASE["tag"] = tag
    publicados = []
    for k, c in enumerate(listos):
        cuando = dt.datetime.now(NY) + dt.timedelta(minutes=2 + k * int(cfg.get("minutos_entre_posts", 10)))
        url = publicar.subir_publico(c["ruta"])
        texto = f"{c.get('bio') or c.get('hook', '')} {cfg['mencion']} {cfg['hashtags']}"
        for red, canal in chs.items():
            inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
                   "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                   "assets": [{"video": {"url": url}}], "text": publicar.limpio(texto, 2000)}
            res = publicar.gql(publicar.CREAR, {"input": inp})["createPost"]
            if res.get("__typename") != "PostActionSuccess":
                log(f"   ✘ {red}: {res.get('message')}")
                continue
            log(f"   ✔ {red}: {c['file']} a las {cuando:%I:%M %p}")
            publicados.append(dict(id=res["post"]["id"], cuando=cuando, clip=c))
        mio["usados"].append(c["clave"])
        mio["videos"][c["video"]] = mio["videos"].get(c["video"], 0) + 1
    mio["ultimo_dia"] = hoy
    ESTADO.parent.mkdir(exist_ok=True)
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
    for cmd in (["git", "config", "user.name", "Campanas"], ["git", "config", "user.email", "clipazos-bot@users.noreply.github.com"],
                ["git", "add", str(ESTADO)], ["git", "commit", "-qm", f"Campana {nombre}: clips {hoy}"],
                ["git", "pull", "-q", "--rebase"], ["git", "push", "-q"]):
        subprocess.run(cmd, cwd=BASE, capture_output=True)

    # avisar al telefono cuando cada post salga (hay 30 min para enviarlo en Content Rewards)
    pendientes = list(publicados)
    limite = time.time() + 60 * (25 + len(publicados) * int(cfg.get("minutos_entre_posts", 10)))
    while pendientes and time.time() < limite:
        time.sleep(45)
        for p in list(pendientes):
            if dt.datetime.now(NY) < p["cuando"]:
                continue
            status, link = link_publicado(p["id"])
            if status in ("sent", "Sent", "SENT") or link:
                avisar("💰 Clip de campaña publicado",
                       f"{cfg['nombre']}: ya está en TikTok. Envía el link en Content Rewards antes de 30 min."
                       + ("" if link else " Copia el link desde tu TikTok."), link, cfg.get("pagina"))
                pendientes.remove(p)
            elif status and "error" in str(status).lower():
                avisar("Campaña: error al publicar", f"{p['clip']['file']} no se pudo publicar en TikTok.")
                pendientes.remove(p)
    for p in pendientes:
        avisar("💰 Clip de campaña (revisa TikTok)",
               f"{cfg['nombre']}: debería estar publicado. Copia el link desde TikTok y envíalo en Content Rewards.",
               None, cfg.get("pagina"))


if __name__ == "__main__":
    main()
