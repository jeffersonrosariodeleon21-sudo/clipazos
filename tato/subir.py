# -*- coding: utf-8 -*-
"""Sube un episodio de Tato el gallo a las cuentas de clips (TikTok e Instagram) con Buffer. Gratis, sin Claude.
El video llega en la rama `tato-videos` (ARCHIVO). MODO: cuentas = solo decir a qué cuentas iría; borrador; si = se programa.
Jeff aprueba cada episodio en el chat antes de que alguien lo lance con MODO=si."""
import datetime as dt, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import publicar

modo = (os.environ.get("MODO") or "cuentas").strip().lower()
chs = {k: v for k, v in publicar.canales().items() if k in ("tiktok", "instagram")}
for r, c in chs.items():
    print(f"CUENTA {r}: {c['name']}")
try:   # campos que Buffer acepta para TikTok (para marcar el video como hecho con IA)
    q = publicar.gql('{ __type(name: "TikTokPostMetadataInput") { inputFields { name type { name kind ofType { name } } } } }')["__type"]
    campos = [f["name"] for f in (q or {}).get("inputFields") or []]
except Exception as ex:  # noqa
    campos = []; print("sin campos de TikTok:", str(ex)[:150])
print("CAMPOS TIKTOK:", campos)
ia = next((c for c in campos if "ai" in c.lower() and ("generated" in c.lower() or "aigc" in c.lower())), None)
if modo not in ("si", "borrador"):
    sys.exit(0)
video, texto = Path("videos") / os.environ["ARCHIVO"], os.environ["TEXTO"].strip()
if not video.exists() or not texto:
    sys.exit("Falta el video o el texto")
tag = "tato-" + dt.datetime.now(publicar.NY).strftime("%Y%m%d-%H%M")
subprocess.run(["gh", "release", "create", tag, "--repo", os.environ["GITHUB_REPOSITORY"], "--title", tag, "--notes", "Episodio de Tato para Buffer."], check=True)
publicar.RELEASE["tag"] = tag
url = publicar.subir_publico(video)
ahora = dt.datetime.now(publicar.NY)
hh, mm = (os.environ.get("HORA") or "19:00").split(":")
cuando = ahora.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
if cuando < ahora + dt.timedelta(minutes=10):
    cuando += dt.timedelta(days=1)
mal = 0
for red, c in chs.items():
    inp = {"channelId": c["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "assets": [{"video": {"url": url}}], "text": publicar.limpio(texto, 2000)}
    if modo == "borrador":
        inp["saveToDraft"] = True
    if red == "instagram":
        inp["metadata"] = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    elif ia:
        inp["metadata"] = {"tiktok": {ia: True}}
    try:
        r = publicar.gql(publicar.CREAR, {"input": inp})["createPost"]
        if r.get("__typename") != "PostActionSuccess":
            raise RuntimeError(r.get("message") or str(r))
        print(f"LISTO {red} ({c['name']}): {cuando:%Y-%m-%d %I:%M %p} New York · {r['post'].get('status')}")
    except Exception as ex:  # noqa
        mal += 1; print(f"FALLO {red}: {str(ex)[:300]}")
sys.exit(1 if mal else 0)
