# -*- coding: utf-8 -*-
"""
clipazos.py - Saca clips verticales de GTA 6 de streams de streamers hispanos.

Uso rapido (desde la carpeta clipazos):
    python clipazos.py                      # "saca clips de hoy"
    python clipazos.py --link URL [--link URL2]   # usa esos streams/clips
    python clipazos.py --prueba             # prueba con cualquier juego, 1 clip
    python clipazos.py --retitular GTA6\\2026-11-19   # re-renderiza con los titulos editados en clips.json

Nunca publica nada: solo deja los .mp4 y textos.txt en clipazos\\GTA6\\<fecha>\\
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "streamers.json"

# ---------------------------------------------------------------- ajustes
# Basado en el algoritmo de TikTok 2026: retencion/finalizacion manda.
# Clips de mas de 30 s (pedido del usuario); gancho en los 2 primeros s.
MIN_LEN = 32.0
TARGET_LEN = 45.0
MAX_LEN = 75.0
# Casi todos los clips virales de Twitch/Kick duran 28-30 s: antes se botaban por cortos.
# Ahora se aceptan desde 27.5 s y el adelanto del inicio (TEASER) los pasa de los 30 s.
MIN_CLIP_CORTO = 27.5
MIN_FINAL = 30.5        # lo publicado siempre dura mas de 30 s (pedido del usuario)
TEASER = 2.5            # segundos del mejor momento que se muestran primero (gancho)
CAM_H = 680             # alto de la camara del streamer en el formato camara arriba / juego abajo
PRE_ROLL = 3.0          # segundos antes del pico (gancho: cortar justo antes del momento clave)
SKIP_START = 10 * 60    # en streams largos, ignorar los primeros 10 min (charla/intro)
SKIP_END = 3 * 60
GAME_RE_GTA6 = re.compile(r"gta\s*-?\s*(6|vi)\b|gtavi|gta6|grand\s+theft\s+auto\s+(6|vi)\b", re.I)
TWITCH_GQL_CLIENT = "kimne78kx3ncx6brgo4mv6wki5h1ko"
# Modo gracioso: titulos que pone la gente al clipear y risas en lo que se dice
RISA_TITULO = re.compile(r"ja(ja|j)+|je(je)+|jsj|xd+|lol|lmao|lmfao|kek|risa|gracios|funny|chistos|troll|bug|glitch|"
                         r"absurd|no puede ser|bro|wtf|😂|🤣|💀|😭|loco|ridicul|payas|\bme meo\b|me muero", re.I)
RISA_HABLA = re.compile(r"ja(ja)+|je(je)+|ha(ha)+|jsjs|\brisas?\b|me muero|me meo|qu[eé] risa|xd|lmao|"
                        r"no mames|qu[eé] carajo|qu[eé] verga|bro what|que pendejo|est[aá] loco", re.I)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


_LOGF = None


# titulos que TikTok/YouTube castigan (contenido sexual): esos clips se saltan
NSFW = re.compile(r"boob|naked|desnud|penis|pene\b|nsfw|porn|sexo|\bsex\b|tetas|culo|onlyfans|duch(a|ita)|strip|tac[oó]n|lesb|hot tub|\bass\b|caliente|gore", re.I)


def log(*a):
    global _LOGF
    msg = " ".join(str(x) for x in a)
    print(msg, flush=True)
    try:
        if _LOGF is None:
            _LOGF = open(BASE / "clipazos.log", "a", encoding="utf-8")
            _LOGF.write(f"\n===== {dt.datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
        _LOGF.write(msg + "\n"); _LOGF.flush()
    except Exception:  # noqa
        pass


# ---------------------------------------------------------------- herramientas
def find_ffmpeg():
    p = shutil.which("ffmpeg")
    if p:
        return p
    cands = [Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe"]
    pk = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    if pk.exists():
        cands += list(pk.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"))
    for c in cands:
        if c.exists():
            return str(c)
    sys.exit("No encuentro ffmpeg. Corre instalar.bat y abre una terminal NUEVA.")


FFMPEG = None
YTDLP = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--ignore-config"]


def run(cmd, cwd=None, check=True, capture=False):
    kw = {"timeout": 900} if capture else {}
    r = subprocess.run(cmd, cwd=cwd, capture_output=capture, **kw, text=capture,
                       encoding="utf-8" if capture else None, errors="replace" if capture else None)
    if check and r.returncode != 0:
        msg = (r.stderr or "")[-1500:] if capture else ""
        raise RuntimeError(f"Fallo: {' '.join(map(str, cmd[:6]))}...\n{msg}")
    return r


def ytdlp_json(url, flat=False, extra=()):
    cmd = YTDLP + ["-J" if flat else "-j", "--skip-download"] + (["--flat-playlist"] if flat else []) + list(extra) + [url]
    r = run(cmd, capture=True, check=False)
    if r.returncode != 0 or not r.stdout.strip():
        err = (r.stderr or "").strip().splitlines()
        if err:
            log(f"   ! yt-dlp: {err[-1][:200]}")
        return None
    try:
        return json.loads(r.stdout.strip().splitlines()[-1] if not flat else r.stdout)
    except json.JSONDecodeError:
        return None


def http_json(url, data=None, headers=None, tries=4):
    """Con reintentos: la conexion a veces se corta (errores SSL/EOF)."""
    last = None
    for i in range(tries):
        try:
            return _http_json(url, data, headers)
        except Exception as ex:  # noqa
            last = ex
            time.sleep(3 * (i + 1))
    raise last


def _http_json(url, data=None, headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    body = json.dumps(data).encode() if data is not None else None
    if body:
        h["Content-Type"] = "application/json"
    try:
        from curl_cffi import requests as creq  # viene con yt-dlp[default]; pasa Cloudflare (Kick)
        r = creq.request("POST" if body else "GET", url, data=body, headers=h, impersonate="chrome", timeout=30)
        return r.json()
    except ImportError:
        req = urllib.request.Request(url, data=body, headers=h)
        with urllib.request.urlopen(req, timeout=30) as f:
            return json.loads(f.read().decode("utf-8"))


def slug(s, n=40):
    s = re.sub(r"[^\w\s-]", "", s, flags=re.U).strip().lower()
    s = re.sub(r"[\s_-]+", "_", s)
    return (s[:n] or "clip").strip("_")


# ---------------------------------------------------------------- candidatos
# Un candidato = un pedazo a descargar: {url, start, end, streamer, source, score, title, kind}
def load_config():
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    return {"streamers": []}


def game_ok(text, juego):
    if juego == "cualquiera":
        return True
    return bool(GAME_RE_GTA6.search(text or ""))


def heatmap_peaks(heatmap, duration, k=3, min_gap=90):
    """Picos de 'lo mas repetido' de YouTube (cada segmento ~1% del video)."""
    if not heatmap:
        return []
    segs = [(h["start_time"], h["end_time"], h["value"]) for h in heatmap]
    vals = [v for _, _, v in segs]
    sm = [sum(vals[max(0, i - 1):i + 2]) / len(vals[max(0, i - 1):i + 2]) for i in range(len(vals))]
    order = sorted(range(len(segs)), key=lambda i: vals[i] + 0.5 * sm[i], reverse=True)
    picked = []
    long_stream = duration > 40 * 60
    for i in order:
        s, e, v = segs[i]
        mid = (s + e) / 2
        if long_stream and (mid < SKIP_START or mid > duration - SKIP_END):
            continue
        if v < 0.25:
            break
        if all(abs(mid - p[0]) > min_gap for p in picked):
            picked.append((mid, s, e, v))
        if len(picked) >= k:
            break
    return picked


def youtube_candidates(url, info, streamer, juego, k=3):
    if info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        log(f"   - '{info.get('title', '')[:60]}' sigue EN VIVO (o recien termino): YouTube aun no tiene "
            "la grafica de 'lo mas repetido'. Vuelve a correrlo cuando el directo termine.")
        return []
    dur = info.get("duration") or 0
    title = info.get("title", "")
    if not game_ok(title + " " + (info.get("description") or "")[:300], juego):
        log(f"   - saltado (no parece {juego}): {title[:70]}")
        return []
    views = info.get("view_count") or 0
    out = []
    peaks = heatmap_peaks(info.get("heatmap"), dur, k=k)
    if peaks:
        # El heatmap solo dice "en estos ~2 min" (1% del directo). El chat dice el SEGUNDO exacto.
        per_s = youtube_chat_series(url) if dur > 20 * 60 else None
        for mid, s, e, v in peaks:
            hint_abs, fuerza = (None, 0.0)
            if per_s:
                hint_abs, fuerza = chat_burst(per_s, s - 20, e + 40)
            if hint_abs is not None and fuerza >= 1.5:
                w0 = max(0, hint_abs - 50)
                w1 = min(dur, hint_abs + 70)
                out.append(dict(url=url, start=w0, end=w1, streamer=streamer, source="youtube-heatmap+chat",
                                score=v * (views ** 0.5 + 1) * (1 + min(fuerza, 6) / 6), title=title,
                                kind="window", hint=hint_abs - w0))
                continue
            # sin chat: ventana de busqueda alrededor del pico; luego se refina por audio
            w0 = max(0, s - 45)
            w1 = min(dur, e + 75)
            if w1 - w0 > 260:
                w0, w1 = max(0, mid - 110), min(dur, mid + 150)
            out.append(dict(url=url, start=w0, end=w1, streamer=streamer, source="youtube-heatmap",
                            score=v * (views ** 0.5 + 1), title=title, kind="window"))
        con_chat = sum(1 for c in out if c.get("hint") is not None)
        log(f"   + {len(out)} picos de 'lo mas repetido' ({con_chat} ubicados al segundo con el chat) en: {title[:70]}")
        return out
    # sin heatmap -> chat replay -> audio
    chat = youtube_chat_peaks(url, dur, k=k)
    if chat:
        for t, c in chat:
            w0 = max(0, t - 50)
            out.append(dict(url=url, start=w0, end=min(dur, t + 70), streamer=streamer, hint=t - w0,
                            source="youtube-chat", score=c * (views ** 0.5 + 1) / 50, title=title, kind="window"))
        log(f"   + {len(out)} picos de chat en: {title[:70]}")
        return out
    return audio_scan_candidates(url, dur, streamer, title, views, k)


CHAT_LAG = 7  # el chat reacciona unos segundos DESPUES del momento
CHAT_HYPE = re.compile(r"kekw|lul|omegalul|jaja|jeje|xd|lmao|lol|pog|omg|wtf|clip|nooo|ayy|💀|😂|🤣|😱|🔥", re.I)


def youtube_chat_series(url):
    """Mensajes del chat repetido por segundo (los de risa/hype cuentan triple). None si no hay chat."""
    tmp = BASE / "_cache" / "chat"
    tmp.mkdir(parents=True, exist_ok=True)
    vid = re.sub(r"\W", "", url)[-11:]
    out = tmp / vid
    f = next(iter(tmp.glob(vid + "*.live_chat.json")), None)
    if not f:
        log("   ... bajando el chat repetido para ubicar el momento exacto (puede tardar)")
        run(YTDLP + ["--skip-download", "--write-subs", "--sub-langs", "live_chat", "-o", str(out), url], check=False)
        f = next(iter(tmp.glob(vid + "*.live_chat.json")), None)
    if not f:
        return None
    per_s = {}
    with open(f, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = re.search(r'"videoOffsetTimeMsec"\s*:\s*"?(\d+)', line)
            if m:
                sec = int(m.group(1)) // 1000
                per_s[sec] = per_s.get(sec, 0) + (3 if CHAT_HYPE.search(line[-600:]) else 1)
    return per_s or None


def chat_burst(per_s, a, b, win=10):
    """Segundo (ya restado el retraso del chat) con la rafaga mas fuerte entre a y b, y su fuerza
    comparada con lo normal del chat alrededor."""
    best_t, best_v = None, 0.0
    for t in range(int(a), int(b)):
        v = sum(per_s.get(t + i, 0) for i in range(win))
        if v > best_v:
            best_t, best_v = t, v
    if best_t is None:
        return None, 0.0
    ctx = sum(per_s.get(t, 0) for t in range(best_t - 120, best_t + 120)) / 24.0 + 1
    return max(0, best_t - CHAT_LAG), best_v / ctx


def youtube_chat_peaks(url, dur, k=3, bin_s=15):
    per_s = youtube_chat_series(url)
    if not per_s:
        return []
    bins = {}
    for sec, c in per_s.items():
        bins[sec // bin_s] = bins.get(sec // bin_s, 0) + c
    picked = []
    for b, c in sorted(bins.items(), key=lambda x: -x[1]):
        t = b * bin_s
        if dur > 40 * 60 and (t < SKIP_START or t > dur - SKIP_END):
            continue
        if all(abs(t - p[0]) > 120 for p in picked):
            t2, _ = chat_burst(per_s, t - 10, t + bin_s + 10)
            picked.append((t2 if t2 is not None else t, c))
        if len(picked) >= k:
            break
    return picked


def audio_scan_candidates(url, dur, streamer, title, views, k=3):
    """Ultimo recurso: baja SOLO el audio en baja calidad y busca gritos/reacciones."""
    log("   ... sin heatmap ni chat: analizando solo el audio del stream")
    tmp = BASE / "_cache" / "audio"
    tmp.mkdir(parents=True, exist_ok=True)
    out = tmp / (slug(title, 30) + ".%(ext)s")
    run(YTDLP + ["-f", "worstaudio/bestaudio", "-o", str(out), url], check=False)
    f = next(iter(tmp.glob(slug(title, 30) + ".*")), None)
    if not f:
        return []
    env = energy_curve(f, sr=2000)
    peaks = energy_peaks(env, k=k, skip_long=dur > 40 * 60, total=dur)
    return [dict(url=url, start=max(0, t - 60), end=t + 90, streamer=streamer, source="audio",
                 score=v * (views ** 0.5 + 1) / 10, title=title, kind="window") for t, v in peaks]


def youtube_streams(handle, hours, juego, k, display=None):
    """Directos, videos y shorts recientes del canal de YouTube del streamer."""
    display = display or handle
    cands = []
    for tab, n in (("streams", 6), ("videos", 6), ("shorts", 10)):
        pl = ytdlp_json(f"https://www.youtube.com/@{handle}/{tab}", flat=True, extra=["--playlist-items", f"1-{n}"])
        if not pl:
            continue
        for e in pl.get("entries") or []:
            u = e.get("url") or f"https://www.youtube.com/watch?v={e.get('id')}"
            if e.get("live_status") == "is_live":
                continue  # en vivo: esperar al VOD (aun no hay heatmap)
            if tab == "shorts" and not game_ok(e.get("title") or "", juego):
                continue  # ahorra tiempo: solo shorts que digan GTA 6
            info = ytdlp_json(u)
            if not info:
                continue
            ts = info.get("release_timestamp") or info.get("timestamp")
            if ts and time.time() - ts > hours * 3600:
                continue
            if not ts and info.get("upload_date"):
                d = dt.datetime.strptime(info["upload_date"], "%Y%m%d")
                if (dt.datetime.now() - d).total_seconds() > (hours + 24) * 3600:
                    continue
            dur = info.get("duration") or 0
            if 0 < dur <= 90:  # short / clip corto: se usa entero
                title = info.get("title", "")
                if not game_ok(title + " " + (info.get("description") or "")[:300], juego):
                    continue
                v = info.get("view_count") or 0
                log(f"   · short de YouTube de {display}: {title[:50]}")
                cands.append(dict(url=u, start=None, end=None, streamer=display, source="youtube-short",
                                  score=v * 3, title=title, kind="clip", views=v))
                continue
            cands += youtube_candidates(u, info, display, juego, k)
    if not cands:
        log(f"   - YouTube @{handle}: nada de {juego} en las ultimas {hours} h")
    return cands


def twitch_clips(login, hours, juego, display, k):
    """Clips mas vistos del canal (misma consulta que usa yt-dlp; el hash se lee de yt-dlp para que se actualice solo)."""
    try:
        import yt_dlp.extractor.twitch as tw
        h = tw.TwitchBaseIE._OPERATION_HASHES["ClipsCards__User"]
    except Exception:  # noqa
        h = "1cd671bfa12cec480499c087319f26d21925e9695d1f80225aae6a4354f23088"
    body = [{"operationName": "ClipsCards__User",
             "variables": {"login": login, "limit": 20,
                           "criteria": {"filter": "LAST_DAY" if hours <= 30 else "LAST_WEEK"}},
             "extensions": {"persistedQuery": {"version": 1, "sha256Hash": h}}}]
    try:
        data = http_json("https://gql.twitch.tv/gql", body, {"Client-ID": TWITCH_GQL_CLIENT})
        user = (data[0] if isinstance(data, list) else data).get("data", {}).get("user")
        if not user:
            log(f"   - Twitch {login}: canal no encontrado o sin clips")
            return []
        edges = (user.get("clips") or {}).get("edges") or []
    except Exception as ex:  # noqa
        log(f"   ! Twitch {login}: {ex}")
        return []
    nodes = sorted((e.get("node") or {} for e in edges), key=lambda n: -(n.get("viewCount") or 0))
    out = []
    for n in nodes:
        game = (n.get("game") or {}).get("name", "") if isinstance(n.get("game"), dict) else ""
        if not game_ok(game if game else (n.get("title") or ""), juego):
            continue
        if NSFW.search(n.get("title") or ""):
            continue  # con categoria: solo cuenta la categoria (evita "Just Chatting" con GTA6 en el titulo)
        log(f"   · clip Twitch de {login} [{game or '?'}]: {(n.get('title') or '')[:50]}")
        url = n.get("url") or (f"https://clips.twitch.tv/{n['slug']}" if n.get("slug") else None)
        if not url:
            continue
        v = n.get("viewCount") or 0
        out.append(dict(url=url, start=None, end=None, streamer=display, source="twitch-clip", score=v * 3,
                        title=n.get("title") or "", kind="clip", views=v))
        if len(out) >= k:
            break
    if out:
        log(f"   + {len(out)} clips de Twitch de {login}")
    return out


def kick_clips(slug_, hours, juego, display, k):
    rng = "day" if hours <= 30 else "week"
    try:
        data = http_json(f"https://kick.com/api/v2/channels/{slug_}/clips?sort=view&time={rng}")
    except Exception as ex:  # noqa
        log(f"   ! Kick {slug_}: {ex}")
        return []
    out = []
    for c in data.get("clips", []) if isinstance(data, dict) else []:
        ch = c.get("channel") or {}
        ch_slug = (ch.get("slug") or ch.get("username") or "").lower() if isinstance(ch, dict) else ""
        if ch_slug != slug_.lower():
            continue  # Kick a veces devuelve clips de otros canales: solo aceptamos los del streamer
        cat = (c.get("category") or {}).get("name", "")
        if not game_ok(cat if cat else c.get("title", ""), juego):
            continue
        if NSFW.search(c.get("title", "")):
            continue
        src = c.get("clip_url") or c.get("video_url")
        if not src:
            continue
        v = c.get("views") or c.get("view_count") or 0
        log(f"   · clip Kick de {ch_slug} [{cat}]: {c.get('title', '')[:50]}")
        out.append(dict(url=src, start=None, end=None, streamer=display, source="kick-clip", score=v * 3,
                        title=c.get("title", ""), kind="clip", views=v))
        if len(out) >= k:
            break
    if out:
        log(f"   + {len(out)} clips de Kick de {slug_}")
    return out


def link_candidates(url, juego, k):
    if "twitch.tv" in url and "/videos/" in url:
        info = ytdlp_json(url) or {}
        login = (info.get("uploader_id") or "").lower()
        vid_title = info.get("title", url)
        log(f"   VOD de Twitch ({login}); sin heatmap: analizo el audio")
        return audio_scan_candidates(url, info.get("duration") or 0, info.get("uploader") or login,
                                     vid_title, info.get("view_count") or 0, k)
    if "clips.twitch.tv" in url or "/clip/" in url or "kick.com" in url and "clip" in url:
        info = ytdlp_json(url) or {}
        return [dict(url=url, start=None, end=None, streamer=info.get("uploader") or info.get("creator") or "streamer",
                     source="clip-link", score=1e9, title=info.get("title", ""), kind="clip")]
    info = ytdlp_json(url)
    if not info:
        log(f"   ! no pude leer {url}")
        return []
    return youtube_candidates(url, info, info.get("uploader") or info.get("channel") or "streamer", juego, k)


# ---------------------------------------------------------------- audio
def energy_curve(path, sr=8000, start=None, dur=None):
    import numpy as np
    cmd = [FFMPEG, "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.2f}"]
    cmd += ["-i", str(path)]
    if dur is not None:
        cmd += ["-t", f"{dur:.2f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = sr // 4  # 0.25 s
    n = len(a) // hop
    if n == 0:
        return np.zeros(1)
    rms = np.sqrt((a[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-9)
    db = 20 * np.log10(rms)
    return db  # una muestra cada 0.25 s


def energy_peaks(db, k=3, skip_long=False, total=0, min_gap=120):
    import numpy as np
    if len(db) < 8:
        return []
    win = 8  # 2 s
    sm = np.convolve(db, np.ones(win) / win, mode="same")
    base = np.convolve(db, np.ones(240) / 240, mode="same")  # 60 s de contexto
    sc = sm - base
    order = np.argsort(-sc)
    picked = []
    for i in order:
        t = i * 0.25
        if skip_long and (t < SKIP_START or t > total - SKIP_END):
            continue
        if all(abs(t - p[0]) > min_gap for p in picked):
            picked.append((t, float(sc[i])))
        if len(picked) >= k:
            break
    return picked


def choose_window(path, total, hint=None):
    """Dentro de un pedazo descargado, ubica el momento clave (pico de reaccion) y arma la ventana.
    hint = segundo (dentro del pedazo) donde el chat dice que paso algo."""
    import numpy as np
    db = energy_curve(path)
    if len(db) < 20:
        return 0.0, min(total, TARGET_LEN), 0.0
    sm = np.convolve(db, np.ones(6) / 6, mode="same")
    ctx = np.convolve(db, np.ones(80) / 80, mode="same")
    # reaccion = mas fuerte que lo normal Y un salto brusco (grito, risa explosiva), no solo volumen alto
    salto = np.maximum(0, sm - np.concatenate([np.full(12, sm[0]), sm[:-12]]))
    sc = sm - 0.6 * ctx + 0.5 * salto
    if hint is not None:
        t = np.arange(len(sc)) * 0.25
        sc = sc + 8.0 * np.exp(-((t - hint) / 12.0) ** 2)  # preferir lo que marca el chat
    lo = int(PRE_ROLL * 4)
    hi = max(lo + 1, len(sc) - int(6 * 4))
    peak_i = lo + int(np.argmax(sc[lo:hi]))
    peak_t = peak_i * 0.25
    # el pico "real" suele empezar un poco antes del maximo de volumen: buscar el arranque de la subida
    thr = ctx[peak_i] + 0.5 * (sm[peak_i] - ctx[peak_i])
    j = peak_i
    while j > 0 and sm[j] > thr and peak_t - j * 0.25 < 6:
        j -= 1
    onset = j * 0.25
    start = max(0.0, onset - PRE_ROLL)
    # final: seguir mientras la reaccion siga viva, luego cerrar
    end = onset + 8
    quiet = 0
    k = int(end * 4)
    while k < len(sm) and (k * 0.25 - start) < MAX_LEN:
        quiet = quiet + 1 if sm[k] < ctx[k] - 1 else 0
        if quiet >= 10 and (k * 0.25 - start) >= MIN_LEN:  # 2.5 s de calma
            break
        k += 1
    end = k * 0.25
    if end - start < MIN_LEN:
        end = min(total, start + MIN_LEN)
        if end - start < MIN_LEN:  # el pedazo se acaba: empezar antes para llegar al minuto
            start = max(0.0, end - MIN_LEN)
    if end - start > TARGET_LEN + 15 and quiet < 10:
        end = start + TARGET_LEN + 15
    return start, min(end, total), float(sc[peak_i])


# ---------------------------------------------------------------- transcripcion
_WHISPER = None
DURACION = None  # segundos fijos por clip (--duracion)


IDIOMAS = {}  # nombre del streamer -> "es" / "en" (de streamers.json)


def transcribe(path, start, end, lang="es"):
    global _WHISPER
    from faster_whisper import WhisperModel
    if _WHISPER is None:
        log("   (cargando whisper 'small' en CPU...)")
        _WHISPER = WhisperModel("small", device="cpu", compute_type="int8")
    # Audio con ffmpeg -> numpy (evita PyAV, que en versiones nuevas rompe faster-whisper)
    import numpy as np
    raw = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(path),
                          "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if audio.size == 0:
        return []
    segs, _ = _WHISPER.transcribe(audio, language=lang, word_timestamps=True, vad_filter=True,
                                  beam_size=5, condition_on_previous_text=False)
    words = []
    for s in segs:
        for w in s.words or []:
            t = w.word.strip()
            if t:
                words.append({"w": t, "s": round(w.start, 2), "e": round(w.end, 2)})
    return words


def snap_end_to_words(words, length):
    """Que el clip no corte a mitad de palabra."""
    for w in words:
        if w["s"] < length < w["e"]:
            return min(w["e"] + 0.3, MAX_LEN)
    return length


# ---------------------------------------------------------------- subtitulos + render
def ass_time(t):
    t = max(0, t)
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def ass_clean(s):
    return s.replace("{", "").replace("}", "").replace("\\", "")


def no_emoji(s):
    # las fuentes del video no tienen emojis: en pantalla va sin ellos (en textos.txt si van)
    return re.sub(r"[^\w\s¡!¿?.,:'\"#&%+-]", "", s, flags=re.U).strip()


def wrap_title(t, n=24):
    words, lines, cur = t.split(" "), [], ""  # split(" "): no separa "GTA 6" (espacio duro)
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "\\N".join(lines[:3])


def build_ass(words, title, length, out, font=os.environ.get("CLIPAZOS_FONT", "Arial Black"), cam=False):
    sub_y = 1330 if cam else 1400
    title_y = CAM_H - 100 if cam else 170
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,3,5,40,40,0,1
Style: Title,{font},66,&H00FFFFFF,&H00FFFFFF,&H00000000,&HE6000000,1,0,0,0,100,100,0,0,3,18,0,8,70,70,{title_y},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    if title:
        # Titulo-gancho solo al principio: despues estorba y hace que el video se vea quieto.
        ev.append(f"Dialogue: 1,{ass_time(0)},{ass_time(min(length, 6.5))},Title,,0,0,0,,"
                  f"{{\\fscx80\\fscy80\\t(0,180,\\fscx100\\fscy100)}}{wrap_title(ass_clean(no_emoji(title)).upper())}")
    # grupos de hasta 3 palabras; palabra actual en amarillo y mas grande
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        if len(cur) >= 3 or gap > 0.45 or re.search(r"[.,!?¡¿…]$", w["w"]):
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    for gi, g in enumerate(groups):
        g_end = g[-1]["e"] + 0.25
        if gi + 1 < len(groups):
            g_end = min(g_end, groups[gi + 1][0]["s"])
        for wi, w in enumerate(g):
            s = w["s"]
            e = g[wi + 1]["s"] if wi + 1 < len(g) else g_end
            if e <= s or s >= length:
                continue
            chars = sum(len(x["w"]) for x in g) + len(g) - 1
            fs = max(56, min(96, int(980 / (max(chars, 1) * 0.72))))
            parts = []
            for wj, x in enumerate(g):
                txt = ass_clean(re.sub(r"[.,]$", "", x["w"])).upper()
                if wj == wi:
                    parts.append("{\\c&H00E5FF&\\fscx112\\fscy112}" + txt + "{\\c&HFFFFFF&\\fscx100\\fscy100}")
                else:
                    parts.append(txt)
            ev.append(f"Dialogue: 0,{ass_time(s)},{ass_time(min(e, length))},Sub,,0,0,0,,"
                      f"{{\\pos(540,{sub_y})\\fs{fs}}}" + " ".join(parts))
    Path(out).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def detectar_camara(src, start, end, n=14):
    """Busca la camara del streamer (una cara quieta en el mismo sitio y pegada a un borde).
    Devuelve (x, y, w, h) en pixeles del video o None si no esta seguro."""
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(src))
        W, H = int(cap.get(3)), int(cap.get(4))
        if W < H:
            return None
        esc = 1280 / W
        cas = [cv2.CascadeClassifier(cv2.data.haarcascades + f) for f in
               ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml", "haarcascade_profileface.xml")]
        caras, grises = [], []
        for i in range(n):
            cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * (start + (end - start) * (i + 0.5) / n))
            ok, fr = cap.read()
            if not ok:
                continue
            g = cv2.cvtColor(cv2.resize(fr, (1280, int(H * esc))), cv2.COLOR_BGR2GRAY)
            grises.append(g.astype(np.float32))
            k = len(grises) - 1
            for c in cas:
                for (x, y, w, h) in c.detectMultiScale(g, 1.08, 4, minSize=(34, 34), maxSize=(330, 330)):
                    caras.append((k, x + w / 2, y + h / 2, w))
        cap.release()
        if len(grises) < n // 2:
            return None
        alto = grises[0].shape[0]
        mejor, votos = None, 0
        for _, cx, cy, w in caras:
            # el centro de la pantalla es el juego: ahi las caras son personajes
            if 0.33 < cx / 1280 < 0.67 and 0.2 < cy / alto < 0.85:
                continue
            g = [f for f in caras if abs(f[1] - cx) < 0.7 * w and abs(f[2] - cy) < 0.7 * w and 0.5 < f[3] / w < 2]
            v = len({f[0] for f in g})
            if v > votos:
                mejor, votos = g, v
        if not mejor or votos < 0.45 * len(grises):
            return None
        cx, cy, fw = (float(np.median([f[i] for f in mejor])) for i in (1, 2, 3))
        # bordes de la camara: lineas que no se mueven en ningun fotograma
        gx = np.percentile([np.abs(np.diff(g, axis=1)) for g in grises], 20, axis=0)
        gy = np.percentile([np.abs(np.diff(g, axis=0)) for g in grises], 20, axis=0)
        y0, y1 = int(max(0, cy - fw)), int(min(alto - 1, cy + fw))
        x0, x1 = int(max(0, cx - fw)), int(min(1279, cx + fw))
        col, fil = gx[y0:y1].mean(axis=0), gy[:, x0:x1].mean(axis=1)

        def borde(v, c, sent, tope):
            rango = [int(c + sent * d) for d in range(int(0.75 * fw), int(3.2 * fw))]
            rango = [i for i in rango if 0 <= i < len(v)]
            llega = len(rango) < int(3.2 * fw) - int(0.75 * fw)
            if rango:
                i = max(rango, key=lambda q: v[q])
                if v[i] > 9 and v[i] > 4 * np.median(v):
                    return i + 2 * -sent
            return tope if llega else int(c + sent * 1.7 * fw)
        L, R = borde(col, cx, -1, 0), borde(col, cx, 1, 1279)
        T, B = borde(fil, cy, -1, 0), borde(fil, cy, 1, alto - 1)
        w, h = R - L, B - T
        if w < 80 or h < 70:
            return None
        asp = 1080 / CAM_H
        if w / h > asp:      # sobra ancho: recortar centrado en la cara
            nw = h * asp
            L = min(max(L, cx - nw / 2), R - nw)
            w = nw
        else:
            nh = w / asp
            T = min(max(T, cy - 0.5 * nh), B - nh)
            h = nh
        box = [int(v / esc) // 2 * 2 for v in (L, T, w, h)]
        box[2], box[3] = min(box[2], W - box[0]) // 2 * 2, min(box[3], H - box[1]) // 2 * 2
        return tuple(box)
    except Exception as ex:  # noqa
        log(f"   (sin deteccion de camara: {ex})")
        return None


def mejor_instante(path, s, e, dur):
    """Segundo (dentro de s..e) donde empieza el momento mas fuerte, para el adelanto del inicio."""
    import numpy as np
    db = energy_curve(path, start=s, dur=e - s)
    sm = np.convolve(db, np.ones(6) / 6, mode="same")
    ctx = np.convolve(db, np.ones(60) / 60, mode="same")
    sc = sm - 0.6 * ctx
    lo, hi = int(8 * 4), int((e - s - dur - 0.5) * 4)
    if hi <= lo:
        return None
    return max(0.0, (lo + int(np.argmax(sc[lo:hi]))) * 0.25 - 0.5)


def render(src, start, end, ass_name, out_path, workdir, zoom=1.15, cam=None, teaser=None):
    """1080x1920. Con camara: streamer arriba y juego abajo. Sin camara: juego grande, fondo desenfocado.
    teaser = (inicio, duracion) del mejor momento, que se muestra antes del clip."""
    tramos = ([(teaser[0], teaser[0] + teaser[1])] if teaser else []) + [(start, end)]
    cmd = [FFMPEG, "-v", "error", "-y"]
    for a, b in tramos:
        cmd += ["-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", str(src)]
    n = len(tramos)
    f = "".join(f"[{i}:v]fps=30,setpts=PTS-STARTPTS,setsar=1[v{i}];"
                f"[{i}:a]aresample=44100,asetpts=PTS-STARTPTS[a{i}];" for i in range(n))
    f += "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac];"
    if cam:
        x, y, w, h = cam
        gh = 1920 - CAM_H
        f += (f"[vc]split=2[c][g];"
              f"[c]crop={w}:{h}:{x}:{y},scale=1080:{CAM_H}:flags=lanczos,setsar=1[cam];"
              f"[g]scale=-2:{gh},crop=1080:{gh},setsar=1[jue];[cam][jue]vstack")
    else:
        f += ("[vc]split=2[a][b];"
              "[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
              "gblur=sigma=28,eq=brightness=-0.10:saturation=1.15[bg];"
              "[b]scale=1080:1350:force_original_aspect_ratio=increase,crop=1080:1350[fg];"
              "[bg][fg]overlay=0:(H-h)/2")
    f += f",ass={ass_name},format=yuv420p[v];[ac]loudnorm=I=-14:TP=-1.5:LRA=11[au]"
    cmd += ["-filter_complex", f, "-map", "[v]", "-map", "[au]", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-profile:v", "high", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
            "-movflags", "+faststart", str(out_path)]
    run(cmd, cwd=workdir)
    # miniatura para revisar rapido que sea juego y no charla
    run([FFMPEG, "-v", "error", "-y", "-ss", "2", "-i", str(out_path), "-frames:v", "1", "-vf", "scale=360:-2",
         str(Path(out_path).with_suffix(".jpg"))], check=False)


# ---------------------------------------------------------------- titulos y textos
CATEGORIAS = [  # (clave, patron en la transcripcion)
    ("risa", r"jaja|jeje|xd|me muero|haha|lmao|lmfao|i'm dying"),
    ("policia", r"polic|patrulla|sirena|nos persig|cana|tombo|cops?\b|police|chase"),
    ("sorpresa", r"no+ no+|qu[eé] hiciste|noo+"),
    ("muerte", r"mor[ií]|me mataron|muerto|disparo|pum|i died|killed|dead|shot"),
    ("choque", r"carro|auto|coche|choc|moto|crash|\bcar\b"),
    ("robo", r"dinero|plata|millon|banco|robo|robar|money|bank|rob"),
    ("reaccion", r"puta|mierda|wtf|qu[eé] es eso|what the|bro what|no way"),
]

TITULOS = {
    "risa": "😂 {s} no puede parar de reír en {g}",
    "policia": "🚔 {s} vs la policía en {g}",
    "sorpresa": "😱 {s} no se lo esperaba en {g}",
    "muerte": "💀 Lo que le pasó a {s} en {g}",
    "choque": "🚗 El choque más absurdo de {s} en {g}",
    "robo": "💰 {s} intenta el robo perfecto en {g}",
    "reaccion": "🤯 La reacción de {s} en {g}",
    "otro": "🔥 {s} jugando {g}",
}

# Bio (descripcion de TikTok): ~100-150 caracteres, con "GTA 6" (TikTok la lee para clasificar)
# y una pregunta para provocar comentarios.
BIOS = {
    "risa": ["{s} se muere de risa jugando {g} 😂 ¿Tú también te hubieras reído?",
             "Nadie aguanta la risa con esto en {g} 😂 Etiqueta a tu amigo que haría lo mismo"],
    "policia": ["{s} contra toda la policía de Vice City en {g} 🚔 ¿Escapa o no escapa?",
                "Persecución épica de {s} en {g} 🚨 ¿Qué hubieras hecho tú?"],
    "sorpresa": ["{s} no se esperaba esto en {g} 😱 Mira su reacción hasta el final",
                 "Nadie vio venir esto en {g} 😳 ¿Tú lo hubieras visto venir?"],
    "muerte": ["{s} no duró ni 5 segundos en {g} 💀 ¿Cuánto hubieras durado tú?",
               "El peor final para {s} en {g} 💀 Comenta F"],
    "choque": ["{s} y los carros en {g} no se llevan bien 🚗💥 ¿Manejas igual?",
               "El choque más absurdo de {s} en {g} 🚗 Míralo hasta el final"],
    "robo": ["{s} intenta hacerse millonario en {g} 💰 ¿Le sale bien o no?",
             "El robo de {s} en {g} salió… diferente 💸 ¿Qué nota le das?"],
    "reaccion": ["La reacción de {s} jugando {g} lo dice todo 🤯 ¿Qué hubieras dicho tú?",
                 "{s} perdió la cabeza con esto en {g} 🤯 Comenta tu reacción"],
    "otro": ["Mira lo que hizo {s} en {g} 🔥 ¿Qué hubieras hecho tú?",
             "Esto solo le pasa a {s} en {g} 🔥 Comenta lo que piensas"],
}
CIERRE = "Clips de {g} todos los días 🎮 Síguenos"


def categoria(words):
    txt = " ".join(w["w"] for w in words).lower()
    for k, pat in CATEGORIAS:
        if re.search(pat, txt):
            return k
    return "otro"


EMOJI = {"risa": "😂", "policia": "🚔", "sorpresa": "😱", "muerte": "💀", "choque": "🚗",
         "robo": "💰", "reaccion": "🤯", "otro": "🔥"}
GENERICOS = ["🔥 {s} jugando {g}", "😳 Mira lo que hizo {s} en {g}", "🎮 {s} en {g}",
             "👀 {s} probando {g}", "🔥 Así juega {s} {g}"]
TITULO_MALO = re.compile(r"^(gta ?(6|vi)|grand theft auto( vi)?|clip|stream|directo|live|[\W_\d]+)$", re.I)


def titulo_original(t):
    """Titulo que le puso el que hizo el clip en Twitch/Kick, limpio; '' si no sirve."""
    t = re.sub(r"https?://\S+|#\w+|@\w+", "", t or "")
    t = re.sub(r"\s+", " ", t).strip(" -|·:")
    letras = re.sub(r"[^A-Za-zÁÉÍÓÚÑáéíóúñü]", "", t)
    if len(letras) < 3 or TITULO_MALO.match(t):
        return ""
    if re.fullmatch(r"(?i)(ja|je|ji|xd|a)+", letras):
        return ""
    return t[:70]


GANCHOS = {  # titulos de respaldo por tipo de momento (cortos, con "GTA 6" para el buscador de TikTok)
    "risa": ["😂 {s} no aguantó la risa en {g}", "😂 Lo más gracioso de {s} en {g}",
             "😂 {s} llorando de risa en {g}"],
    "policia": ["🚔 {s} vs TODA la policía de {g}", "🚨 {s} huyendo de la policía en {g}",
                "🚔 La peor persecución de {s} en {g}"],
    "sorpresa": ["😱 {s} no se esperaba ESTO en {g}", "😳 Mira la cara de {s} en {g}",
                 "😱 Nadie vio venir esto en {g}"],
    "muerte": ["💀 {s} no duró ni 5 segundos en {g}", "💀 La muerte más absurda de {s} en {g}",
               "💀 Así murió {s} en {g}"],
    "choque": ["🚗 {s} no sabe manejar en {g}", "💥 El choque más absurdo de {s} en {g}",
               "🚗 {s} al volante en {g} 💀"],
    "robo": ["💰 {s} intenta el robo perfecto en {g}", "💸 El robo de {s} salió MAL en {g}",
             "💰 {s} se hizo rico en {g}?"],
    "reaccion": ["🤯 {s} perdió la cabeza en {g}", "🤯 La reacción de {s} lo dice todo",
                 "😤 {s} explotó jugando {g}"],
    "otro": ["👀 Mira lo que hizo {s} en {g}", "😳 Esto solo le pasa a {s} en {g}",
             "🔥 {s} rompió {g}"],
}
BASURA = re.compile(r"amara|subt[ií]tul|gracias por ver|suscr[ií]b|like y|dale like", re.I)
FUERTE = re.compile(r"no+ no+|noo+|qu[eé] (hiciste|es eso|pas[oó])|ay+ |dios|wtf|mierda|puta|corre|vamos|"
                    r"me (mat|muer|cag)|ayuda|polic", re.I)


APRENDIDO = {}  # lo que aprendio el Analista de los titulos (estado/analista.json)


def cargar_aprendido():
    try:
        APRENDIDO.update(json.loads((BASE / "estado" / "analista.json").read_text(encoding="utf-8")).get("titulos") or {})
    except Exception:  # noqa
        pass


def sugerencias_virales():
    """Consejos de la semana del Copiador de virales (estado/virales.json) para Cazaclips."""
    try:
        return json.loads((BASE / "estado" / "virales.json").read_text(encoding="utf-8")).get("cazaclips") or []
    except Exception:  # noqa
        return []


def rinde_cat(cat):
    """Cuanto rinde ese tipo de momento segun el Analista (1 = normal), con tope para no exagerar."""
    v = (APRENDIDO.get("categorias") or {}).get(cat) or {}
    return max(0.7, min(1.5, float(v.get("rinde", 1) or 1)))


def frase_gancho(words, max_t=20):
    """La mejor frase corta que dice el streamer (2-7 palabras) para poner de titulo entre comillas."""
    frases, cur = [], []
    for i, w in enumerate(words):
        if w["s"] > max_t:
            break
        cur.append(w)
        fin = re.search(r"[.!?¡¿…]$", w["w"]) or (i + 1 < len(words) and words[i + 1]["s"] - w["e"] > 0.7)
        if fin:
            frases.append(cur); cur = []
    if cur:
        frases.append(cur)
    best, best_p = "", 1
    for f in frases:
        txt = " ".join(x["w"] for x in f).strip(" ,.;:-")
        n = len(txt.split())
        if not (2 <= n <= 7) or not (6 <= len(txt) <= 38) or BASURA.search(txt):
            continue
        if len(set(t.lower() for t in txt.split())) < max(2, n // 2):
            continue  # "no no no no" repetido -> se queda corto, pero sirve si es fuerte
        p = 0
        p += 3 if RISA_HABLA.search(txt) else 0
        p += 3 if FUERTE.search(txt) else 0
        p += 2 if re.search(r"[!?]$", txt) else 0
        p += 1 if f[0]["s"] < 6 else 0  # que se escuche al inicio = gancho
        low = txt.lower()  # palabras que el Analista vio que traen vistas (o que no)
        p += 2 * sum(1 for w in APRENDIDO.get("palabras_buenas", []) if w in low)
        p -= 2 * sum(1 for w in APRENDIDO.get("palabras_malas", []) if w in low)
        if p > best_p:
            best, best_p = txt, p
    if not best:
        return ""
    best = re.sub(r"^[¡¿]+|[.,;:]+$", "", best).upper()
    if best.endswith("?") and "¿" not in best:
        best = "¿" + best
    elif not best.endswith(("!", "?")):
        best += "!"
    if best.endswith("!") and "¡" not in best:
        best = "¡" + best
    return best


def hook_title(words, streamer, juego_tag, original="", idx=0):
    g = "GTA 6" if juego_tag == "gta6" else "el juego"
    cat = categoria(words)
    emo = EMOJI[cat]
    t = titulo_original(original)
    fm = APRENDIDO.get("formatos") or {}
    if APRENDIDO.get("formato_ganador") == "cita" and fm.get("cita", {}).get("rinde", 1) > 1.15 * fm.get("original", {}).get("rinde", 1):
        q0 = frase_gancho(words) if IDIOMAS.get(streamer, "es") == "es" else ""
        if q0:  # el Analista vio que las frases del streamer pegan mas que el titulo original
            return f'{emo} {streamer} en {g}: "{q0}"'
    if t and len(t.split()) >= 3:  # titulo de quien hizo el clip (suele describir bien el momento)
        if streamer.lower().replace(" ", "") not in t.lower().replace(" ", ""):
            t = f"{streamer}: {t}"
        if juego_tag == "gta6" and not GAME_RE_GTA6.search(t):
            t += " (GTA 6)"
        t = re.sub(r"(?i)\bgta (6|vi)\b", "GTA\u00a06", t)
        return f"{emo} {t}"[:75]
    q = frase_gancho(words) if IDIOMAS.get(streamer, "es") == "es" else ""
    if q:
        return f'{emo} {streamer} en {g}: "{q}"'
    opts = GANCHOS[cat]
    return opts[idx % len(opts)].format(s=streamer, g=g)


PREGUNTAS = {
    "risa": ["¿Te reíste o no? 😂", "Etiqueta al amigo que haría esto 😂"],
    "policia": ["¿Tú te escapabas? 🚔", "¿Cuántas estrellas aguantas tú? 🚨"],
    "sorpresa": ["¿Lo viste venir? 😳", "¿Qué harías tú ahí? 😱"],
    "muerte": ["Comenta F 💀", "¿Cuánto durabas tú? 💀"],
    "choque": ["¿Manejas mejor o peor? 🚗", "Del 1 al 10, ¿qué tan mal maneja? 💥"],
    "robo": ["¿Le salió bien o mal? 💰", "¿Tú te quedabas con el dinero? 💸"],
    "reaccion": ["¿Cómo reaccionabas tú? 🤯", "¿Exageró o no? 🤔"],
    "otro": ["¿Qué hubieras hecho tú? 👇", "¿Te ha pasado en GTA 6? 👇"],
}


def make_bio(words, streamer, juego_tag, idx=0, hook=""):
    """Descripcion unica por clip: lo que pasa en ESE clip + una pregunta (antes se repetia la misma plantilla)."""
    cat = categoria(words)
    q = PREGUNTAS[cat][idx % 2]
    if hook:
        return f"{hook} {q}".replace("\u00a0", " ")
    g = "GTA 6" if juego_tag == "gta6" else "el juego"
    return BIOS[cat][idx % 2].format(s=streamer, g=g) + " " + q


def hashtags(streamer):
    tag = re.sub(r"[^\w]", "", streamer.lower(), flags=re.U)
    return f"#{tag} #gta6 #gtavi #streamers #humor"


def write_textos(outdir, clips):
    lines = []
    for c in clips:
        bio = c.get("bio") or make_bio(c.get("words", []), c["streamer"], "gta6")
        lines.append(f"=== {c['file']} ({c['dur']:.0f} s) ===")
        lines.append(f"TÍTULO: {c['hook']} | Créditos: {c['streamer']}")
        lines.append(f"BIO: {bio}")
        lines.append(f"HASHTAGS: {hashtags(c['streamer'])}")
        lines.append("")
        lines.append("Copia para TikTok (bio + créditos + hashtags):")
        lines.append(f"{bio} | Créditos: {c['streamer']} {hashtags(c['streamer'])}")
        lines.append("")
    (outdir / "textos.txt").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- pipeline
def download_piece(c, cache):
    name = slug(f"{c['streamer']}_{c['title']}", 40) + (f"_{int(c['start'])}" if c["start"] is not None else "")
    out = cache / f"{name}.mp4"
    if out.exists() and out.stat().st_size > 10000:
        return out
    cmd = YTDLP + ["-f", "bv*[height<=1080][vcodec^=avc1]+ba/bv*[height<=1080]+ba/b[height<=1080]/b",
                   "--merge-output-format", "mp4", "-o", str(out)]
    if FFMPEG:
        cmd += ["--ffmpeg-location", str(Path(FFMPEG).parent)]
    if c["start"] is not None:
        cmd += ["--download-sections", f"*{c['start']:.0f}-{c['end']:.0f}", "--force-keyframes-at-cuts"]
    cmd.append(c["url"])
    r = run(cmd, capture=True, check=False)
    if r.returncode != 0:
        raise RuntimeError("yt-dlp no pudo descargar:\n" + (r.stderr or r.stdout or "")[-1800:])
    if not out.exists():
        alt = next(iter(cache.glob(out.stem + ".*")), None)
        if alt:
            alt.rename(out)
    return out


def duration_of(path):
    r = run([FFMPEG, "-i", str(path)], check=False, capture=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0


def make_clip(c, outdir, cache, idx, juego_tag, zoom):
    log(f"\n[{idx}] {c['streamer']} · {c['source']} · {c['title'][:60]}")
    piece = download_piece(c, cache)
    total = duration_of(piece)
    if c["kind"] == "clip" and total < MIN_CLIP_CORTO and not DURACION and c.get("source") != "clip-link":
        raise RuntimeError(f"clip muy corto ({total:.0f} s), busco otro mas largo")
    if c["kind"] == "clip" and total <= MIN_LEN + 8:
        s, e, energy = 0.0, total, 0.0
    else:
        s, e, energy = choose_window(piece, total, c.get("hint"))
    if DURACION:
        if total <= DURACION + 2:
            s, e = 0.0, total
        else:
            s = max(0.0, min(s, total - DURACION))
            e = s + DURACION
    lang = os.environ.get("CLIPAZOS_IDIOMA") or IDIOMAS.get(c["streamer"], "es")
    if lang == "auto":  # campanas de streamers en otros idiomas: whisper lo detecta solo
        lang = None
    try:
        words = transcribe(piece, s, e, lang)
    except Exception as ex:  # noqa  (clips sin voz: whisper falla; se publican sin subtitulos)
        log(f"   (sin subtitulos: {str(ex)[:80]})")
        words = []
    length = snap_end_to_words(words, e - s) if not DURACION else e - s
    e = min(total, s + length)
    words = [w for w in words if w["s"] < length]
    hook = hook_title(words, c["streamer"], juego_tag, c.get("title", "") if c["kind"] == "clip" else "", idx)
    bio = make_bio(words, c["streamer"], juego_tag, idx, hook)
    import unicodedata
    base = no_emoji(hook).replace(c["streamer"], "")
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    fname = f"{idx:02d}_{slug(c['streamer'], 15)}_{slug(base, 30)}.mp4"
    ass = f"_sub_{idx:02d}.ass"
    # titulo de plantilla ("mira lo que hizo X") = no sabemos que pasa en el clip: baja en la lista
    generico = hook in [x.format(s=c["streamer"], g="GTA 6") for v in GANCHOS.values() for x in v]
    cam = detectar_camara(piece, s, e)
    teaser, tw = None, words
    if not DURACION:
        td = max(TEASER, MIN_FINAL + 0.5 - (e - s))
        ti = mejor_instante(piece, s, e, td)
        if ti is not None:
            teaser = (s + ti, td)
            tw = [dict(w, s=max(0.0, w["s"] - ti), e=min(td, w["e"] - ti)) for w in words if ti <= w["s"] < ti + td]
            tw += [dict(w, s=w["s"] + td, e=w["e"] + td) for w in words]
    largo = e - s + (teaser[1] if teaser else 0)
    if not DURACION and c.get("source") != "clip-link" and largo < MIN_FINAL:
        raise RuntimeError(f"queda muy corto ({largo:.0f} s)")
    build_ass(tw, hook, largo, outdir / ass, cam=bool(cam))
    render(piece, s, e, ass, outdir / fname, outdir, zoom, cam, teaser)
    (outdir / ass).unlink(missing_ok=True)
    log(f"   ✔ {fname}  ({largo:.0f} s, {'camara arriba ' + str(cam) if cam else 'sin camara'}, "
        f"{'con' if teaser else 'sin'} adelanto)")
    return dict(file=fname, streamer=c["streamer"], source=c["source"], url=c["url"], clave=clave_clip(c), title_src=c["title"],
                piece=str(piece), start=round(s, 2), end=round(e, 2), dur=largo, cam=cam, teaser=teaser, words_video=tw, hook=hook, bio=bio,
                score=float(c["score"]) * (1 + max(0.0, energy) / 10) * (0.4 if generico else 1), words=words,
                text=" ".join(w["w"] for w in words))


def puntos_risa(c):
    """Cuantas señales de risa tiene un clip ya hecho (lo que se dice + titulo del clip)."""
    habla = len(RISA_HABLA.findall(c.get("text", "")))
    titulo = 1 if RISA_TITULO.search(c.get("title_src", "") or "") else 0
    return min(habla, 6) * 2 + titulo * 3


def clave_clip(c):
    """Identifica un momento: el link, y si es un directo largo, tambien el segundo donde empieza."""
    return c["url"] if c.get("start") is None else f"{c['url']}#t={int(c['start'])}"


def variar(done, primeros=4):
    """Los que se publican hoy: streamers distintos y como mucho 1 en ingles (la cuenta es en espanol)."""
    top, resto, usados, ingles = [], [], set(), 0
    for c in done:
        en = IDIOMAS.get(c["streamer"], "es") == "en"
        if len(top) < primeros and c["streamer"] not in usados and not (en and ingles >= 1):
            top.append(c); usados.add(c["streamer"]); ingles += en
        else:
            resto.append(c)
    return top + resto


def gather(args, cfg):
    juego = "cualquiera" if args.prueba else args.juego
    cands = []
    if args.link:
        for u in args.link:
            log(f"\n▶ Link: {u}")
            cands += link_candidates(u, juego, args.por_stream)
        return cands
    hours = args.horas
    lista = cfg.get("streamers", [])
    if args.streamer:
        lista = [st for st in lista if st["nombre"].lower() == args.streamer.lower()]
        if not lista:
            log(f"No encuentro a '{args.streamer}' en streamers.json")
    for st in lista:
        name = st["nombre"]
        log(f"\n▶ {name}")
        if st.get("twitch") and args.fuente in ("todas", "twitch"):
            log(f"   buscando en Twitch ({st['twitch']})...")
            cands += twitch_clips(st["twitch"], hours, juego, name, args.por_stream)
        if st.get("kick") and args.fuente in ("todas", "kick"):
            log(f"   buscando en Kick ({st['kick']})...")
            cands += kick_clips(st["kick"], hours, juego, name, args.por_stream)
        if st.get("youtube") and args.fuente in ("todas", "youtube"):
            log(f"   buscando en YouTube (@{st['youtube']})...")
            try:
                cands += youtube_streams(st["youtube"], hours, juego, args.por_stream, name)
            except Exception as ex:  # noqa
                log(f"   ! YouTube {st['youtube']}: {ex}")
        if args.prueba and cands:
            break
    return cands


def main():
    global FFMPEG
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")  # consola de Windows
        except Exception:  # noqa
            pass
    if sys.version_info >= (3, 14):
        log(f"Aviso: estas usando Python {sys.version.split()[0]}; usa Python 3.12 (los .bat ya lo hacen con 'py -3.12').")
    ap = argparse.ArgumentParser(description="Saca clips verticales de GTA 6 (no publica nada).")
    ap.add_argument("--link", action="append", help="URL de stream/VOD/clip (YouTube, Twitch, Kick). Repetible.")
    ap.add_argument("--duracion", type=float, help="Duracion fija de cada clip en segundos (ej. 30)")
    ap.add_argument("--excluir", default="", help="Titulos de clips a saltar, separados por |")
    ap.add_argument("--streamer", help="Solo este streamer de streamers.json (ej. RDjavi)")
    ap.add_argument("--max", type=int, default=15, help="Maximo de clips a sacar (default 15)")
    ap.add_argument("--por-stream", type=int, default=4, help="Maximo de momentos por stream/canal")
    ap.add_argument("--horas", type=int, default=30, help="Ventana de 'hoy' en horas (default 30)")
    ap.add_argument("--juego", default="gta6", choices=["gta6", "cualquiera"])
    ap.add_argument("--zoom", type=float, default=1.15, help="Zoom del video central (1.0 = sin recorte)")
    ap.add_argument("--fecha", default=dt.date.today().isoformat())
    ap.add_argument("--prueba", action="store_true", help="Prueba: cualquier juego, 1 clip")
    ap.add_argument("--fuente", default="todas", choices=["youtube", "twitch", "kick", "todas"],
                    help="De donde sacar los clips (default todas)")
    ap.add_argument("--serio", action="store_true", help="Desactiva el modo gracioso (elige solo por vistas)")
    ap.add_argument("--retitular", help="Carpeta del dia: re-renderiza usando los 'hook' editados en clips.json")
    args = ap.parse_args()
    FFMPEG = find_ffmpeg()
    global DURACION
    DURACION = args.duracion
    if args.prueba:
        args.max, args.por_stream, args.horas = 1, 1, 24 * 7

    if args.retitular:
        outdir = Path(args.retitular)
        if not outdir.is_absolute():
            outdir = BASE / outdir
        data = json.loads((outdir / "clips.json").read_text(encoding="utf-8"))
        for i, c in enumerate(data, 1):
            ass = f"_sub_{i:02d}.ass"
            build_ass(c.get("words_video") or c["words"], c["hook"], c["dur"], outdir / ass, cam=bool(c.get("cam")))
            render(c["piece"], c["start"], c["end"], ass, outdir / c["file"], outdir, args.zoom,
                   c.get("cam"), c.get("teaser"))
            (outdir / ass).unlink(missing_ok=True)
            log(f"✔ {c['file']}")
        write_textos(outdir, data)
        log("Listo: textos.txt actualizado.")
        return

    cfg = load_config()
    cargar_aprendido()
    for c in sugerencias_virales()[:3]:
        log("   consejo viral de la semana:", c)
    try:
        from datetime import datetime as _dt, timezone as _tz
        tj = json.loads((BASE / "estado" / "tendencias.json").read_text(encoding="utf-8"))
        if 0 <= (_dt.now(_tz.utc).date() - _dt.strptime(tj.get("fecha", ""), "%Y-%m-%d").date()).days <= 1:
            for c in (tj.get("cazaclips") or [])[:3]:
                log("   tendencia de hoy:", c)
    except Exception:  # noqa
        pass
    if APRENDIDO:
        log("Lo que aprendio el Analista de los titulos: " + json.dumps({k: APRENDIDO.get(k) for k in ("formato_ganador", "palabras_buenas")}, ensure_ascii=False))
    IDIOMAS.update({st["nombre"]: st.get("idioma", "es") for st in cfg.get("streamers", [])})
    sub = "PRUEBA" if args.prueba else "GTA6"
    outdir = Path(os.environ.get("CLIPAZOS_OUT", BASE)) / sub / args.fecha
    outdir.mkdir(parents=True, exist_ok=True)
    cache = BASE / "_cache" / args.fecha
    cache.mkdir(parents=True, exist_ok=True)

    cands = gather(args, cfg)
    pesos = {st["nombre"]: float(st.get("peso", 1) or 1) for st in cfg.get("streamers", [])}
    if any(v != 1 for v in pesos.values()):  # el Analista sube a los que pegan y baja a los que no
        for c in cands:
            c["score"] *= pesos.get(c["streamer"], 1)
        log("Pesos del Analista: " + ", ".join(f"{k} x{v}" for k, v in sorted(pesos.items(), key=lambda x: -x[1]) if v != 1))
    if not cands:
        log("\nNo encontré streams/clips de GTA 6 de hoy. Prueba con --link URL o --horas 48.")
        return
    hist = BASE / "publicados.txt"  # clips ya subidos a redes: no repetirlos
    if hist.exists() and not args.link:
        ya = set(hist.read_text(encoding="utf-8").split())
        antes = len(cands)
        cands = [c for c in cands if clave_clip(c) not in ya]
        if antes - len(cands):
            log(f"Saltando {antes - len(cands)} clip(s) ya publicados otro dia.")
    excl = [x.strip().lower() for x in args.excluir.split("|") if x.strip()]
    if excl:
        cands = [c for c in cands if (c["title"] or "").strip().lower() not in excl]
    gracioso = not args.serio and not args.link
    if gracioso:  # los titulos con risa suben en la lista
        for c in cands:
            if RISA_TITULO.search(c.get("title") or ""):
                c["score"] *= 4
    cands.sort(key=lambda c: -c["score"])
    meta = args.max + min(args.max, 5) if gracioso else args.max  # procesa 5 extra y se queda con los mas graciosos
    log(f"\n{len(cands)} candidatos; procesando {meta} (modo gracioso: {'si' if gracioso else 'no'})...")
    done = []
    for c in cands:
        if len(done) >= meta:
            break
        try:
            tag = os.environ.get("CLIPAZOS_JUEGO_TAG") or ("otro" if args.prueba else "gta6")
            done.append(make_clip(c, outdir, cache, len(done) + 1, tag, args.zoom))
        except Exception as ex:  # noqa
            log(f"   ✘ fallo este momento: {str(ex)[:2000]}")
    if not done:
        log("No se pudo generar ningún clip.")
        return
    if gracioso and len(done) > args.max:
        import math
        for c in done:
            c["risa"] = puntos_risa(c)
        for c in done:  # el tipo de momento que mas rinde en redes sube un poco (Analista)
            c["rinde"] = rinde_cat(categoria(c.get("words") or []))
        done.sort(key=lambda c: -((1 + 0.05 * c["risa"]) * c["rinde"] * math.log10(c["score"] + 10)))  # mandan las vistas; la risa suma
        for c in done[args.max:]:  # borrar los menos graciosos
            log(f"   - descartado (poca risa {c['risa']}): {c['file']}")
            (outdir / c["file"]).unlink(missing_ok=True)
            (outdir / c["file"]).with_suffix(".jpg").unlink(missing_ok=True)
        done = done[:args.max]
    if not args.link and not args.prueba:
        done = variar(done)
        for c in done:  # nombre temporal para que al renumerar ningun archivo pise a otro
            for ext in (".mp4", ".jpg"):
                a = (outdir / c["file"]).with_suffix(ext)
                if a.exists():
                    a.rename(a.with_name("tmp_" + a.name))
            c["file"] = "tmp_" + c["file"]
        for i, c in enumerate(done, 1):  # renumerar 01, 02... del mas gracioso al menos
            nuevo = f"{i:02d}_" + c["file"].split("_", 2)[2]
            for ext in (".mp4", ".jpg"):
                a, b = (outdir / c["file"]).with_suffix(ext), (outdir / nuevo).with_suffix(ext)
                if a.exists() and a != b:
                    a.rename(b)
            c["file"] = nuevo
            log(f"   ★ {nuevo}  (risa {c.get('risa', 0)}, puntos {c['score']:.0f})")
    (outdir / "clips.json").write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    write_textos(outdir, done)
    best = sorted(done, key=lambda c: -c["score"])[:3]
    log("\n================ RESUMEN ================")
    log(f"Clips: {len(done)}  ->  {outdir}")
    for s in sorted({c['streamer'] for c in done}):
        log(f"  · {s}: {sum(1 for c in done if c['streamer'] == s)}")
    log("Para subir primero:")
    for c in best:
        log(f"  ★ {c['file']}  ({c['dur']:.0f} s, {c['source']})")


if __name__ == "__main__":
    main()
