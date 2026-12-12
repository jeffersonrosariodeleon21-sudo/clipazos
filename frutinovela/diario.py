"""
diario.py - Cada dia: hace el siguiente capitulo de "Frutas del Crimen" y lo programa en Buffer
(TikTok, Instagram Reels y YouTube Shorts). Corre en GitHub Actions; no usa Claude.

Variables:
  EPISODIO   forzar un capitulo (ej. ep03). Vacio = el siguiente que no se ha publicado.
  PUBLICAR   "si" = programa los posts; "borrador" = borradores en Buffer; "no" = solo hace el video.
  HORA       hora de New York para publicar (default 19 = 7 PM).
  REDES      solo estas redes (ej. youtube). Vacio = todas.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "frutinovela"))
import publicar  # noqa: E402  (reusa la conexion con Buffer)
import render  # noqa: E402

EPIS = BASE / "frutinovela" / "episodios"
ESTADO = BASE / "estado" / "frutinovela.json"
NY = publicar.NY


def log(*a):
    print(*a, flush=True)


def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:  # noqa
        return {"publicados": []}


def guardar_estado(est, msg):
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in (["git", "config", "user.name", "Frutinovela"],
              ["git", "config", "user.email", "clipazos-bot@users.noreply.github.com"],
              ["git", "add", str(ESTADO)], ["git", "commit", "-qm", msg]):
        subprocess.run(c, cwd=BASE, capture_output=True)
    for _ in range(3):
        if subprocess.run(["git", "pull", "-q", "--rebase"], cwd=BASE).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=BASE).returncode == 0:
            return
    log("   ! no pude guardar el estado en GitHub")


def siguiente(est):
    forzado = (os.environ.get("EPISODIO") or "").strip()
    if forzado:
        return EPIS / f"{forzado}.json"
    for p in sorted(EPIS.glob("ep*.json")):
        n = json.loads(p.read_text(encoding="utf-8"))["capitulo"]
        if n not in est["publicados"]:
            return p
    return None


def hora_post():
    h = int(os.environ.get("HORA") or 19)
    ahora = dt.datetime.now(NY)
    t = ahora.replace(hour=h, minute=0, second=0, microsecond=0)
    if t < ahora + dt.timedelta(minutes=25):
        t = ahora + dt.timedelta(minutes=25)
    return t


def crear(canal, url, cuando, borrador, ep):
    red = canal["service"]
    texto = render.texto_post(ep)
    inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"video": {"url": url}}], "text": publicar.limpio(texto, 2000)}
    if borrador:
        inp["saveToDraft"] = True
    if red == "instagram":
        inp["metadata"] = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    elif red == "youtube":
        titulo = f"{ep['titulo']} | GTA 6 pero con FRUTAS · Cap. {ep['capitulo']} #shorts"
        titulo = re.sub(r"[<>]", "", titulo)[:100]
        inp["text"] = publicar.limpio(texto + " #shorts", 4900)
        inp["metadata"] = {"youtube": {"title": titulo, "categoryId": "20", "type": "short",
                                       "madeForKids": False, "privacy": "public"}}
    res = publicar.gql(publicar.CREAR, {"input": inp})["createPost"]
    if res.get("__typename") != "PostActionSuccess":
        raise RuntimeError(res.get("message") or str(res))
    return res["post"]


def main():
    est = leer_estado()
    hoy = dt.datetime.now(NY).strftime("%Y-%m-%d")
    if est.get("ultimo_dia") == hoy and not (os.environ.get("EPISODIO") or "").strip() \
            and (os.environ.get("PUBLICAR") or "").lower() not in ("no", ""):
        log(f"Hoy ({hoy}) ya se programo un capitulo. Nada que hacer.")
        return
    ep_path = siguiente(est)
    if not ep_path or not ep_path.exists():
        log("SE ACABARON LOS CAPITULOS: pide a Claude la siguiente temporada (frutinovela/episodios).")
        return
    quedan = len([p for p in EPIS.glob("ep*.json")
                  if json.loads(p.read_text(encoding="utf-8"))["capitulo"] not in est["publicados"]]) - 1
    log(f"Capitulo de hoy: {ep_path.name} (despues de este quedan {max(0, quedan)})")
    video, ep = render.hacer(ep_path, BASE / "salida")

    modo = (os.environ.get("PUBLICAR") or "borrador").strip().lower()
    if modo in ("no", "0", "") or not os.environ.get("BUFFER_API_KEY"):
        log("No publico (PUBLICAR=no o sin BUFFER_API_KEY).")
        return
    borrador = modo != "si"
    repo = os.environ["GITHUB_REPOSITORY"]
    tag = f"fruti-cap{ep['capitulo']:02d}-" + dt.datetime.now(NY).strftime("%Y%m%d-%H%M")
    r = subprocess.run(["gh", "release", "create", tag, "--repo", repo, "--title", tag,
                        "--notes", "Capitulo de Frutas del Crimen para Buffer."], capture_output=True, text=True)
    if r.returncode != 0:
        log("No pude crear el release: " + (r.stderr or r.stdout)[:300]); sys.exit(1)
    publicar.RELEASE["tag"] = tag
    url = publicar.subir_publico(video)
    cuando = hora_post()
    chs = publicar.canales()
    solo = {r.strip() for r in (os.environ.get("REDES") or "").split(",") if r.strip()}
    if solo:
        chs = {k: v for k, v in chs.items() if k in solo}
    log(f"Canales: {', '.join(chs)} · publica {cuando:%Y-%m-%d %I:%M %p} (New York)")
    ok = 0
    for red, canal in chs.items():
        try:
            p = crear(canal, url, cuando, borrador, ep)
            log(f"   ✔ {red}: {'borrador' if borrador else 'programado'} ({p.get('status')})"); ok += 1
        except Exception as ex:  # noqa
            log(f"   ✘ {red}: {str(ex)[:300]}")
    if ok:
        est["publicados"] = sorted(set(est["publicados"]) | {ep["capitulo"]})
        est["ultimo_dia"] = cuando.strftime("%Y-%m-%d")
        guardar_estado(est, f"Frutinovela: capitulo {ep['capitulo']} programado")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
