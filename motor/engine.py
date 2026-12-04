import math, os, random, subprocess, sys, json
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFont
import sprites

W, H, FPS = 1080, 1920, 30
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_fc = {}
def F(sz, bold=True):
    k = (sz, bold)
    if k not in _fc: _fc[k] = ImageFont.truetype(FB if bold else FR, sz)
    return _fc[k]
GREEN, RED, GOLD, BLUE, INK = (22, 185, 100), (235, 50, 70), (255, 190, 0), (40, 130, 255), (35, 30, 60)

# ---------- audio ----------
def make_audio(lines, out_wav, gap=0.22):
    from voz import tts
    chunks, times, t, sr = [], [], 0.35, 24000
    chunks.append(np.zeros(int(0.35 * sr), np.float32))
    for ln in lines:
        a, sr = tts(ln["who"], ln["say"])
        a = a.astype(np.float32)
        times.append((t, t + len(a) / sr))
        chunks.append(a); chunks.append(np.zeros(int(ln.get("pause", gap) * sr), np.float32))
        t += len(a) / sr + ln.get("pause", gap)
    chunks.append(np.zeros(int(0.6 * sr), np.float32))
    audio = np.concatenate(chunks)
    sf.write(out_wav, audio, sr)
    return times, len(audio) / sr, audio, sr

# ---------- background ----------
def make_bg(pal):
    top, mid, bot = pal
    y = np.linspace(0, 1, H)[:, None]
    c = np.where(y < 0.5, np.array(top) + (np.array(mid) - np.array(top)) * (y / 0.5),
                 np.array(mid) + (np.array(bot) - np.array(mid)) * ((y - 0.5) / 0.5))
    base = np.repeat(c[:, None, :], W, axis=1).reshape(H, W, 3)
    return Image.fromarray(base.astype(np.uint8))

def ray_frames(bg, n=40):
    frames = []
    cx, cy, R = W // 2, 1330, 2200
    for i in range(n):
        im = bg.copy().convert("RGBA")
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        off = i / n * (2 * math.pi / 14)
        for k in range(14):
            a = off + k * 2 * math.pi / 14
            d.polygon([(cx, cy), (cx + R * math.cos(a - 0.09), cy + R * math.sin(a - 0.09)), (cx + R * math.cos(a + 0.09), cy + R * math.sin(a + 0.09))], fill=(255, 255, 255, 30))
        im.alpha_composite(lay)
        frames.append(im)
    return frames

# ---------- text helpers ----------
def wrap(d, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=font) <= maxw: cur = t
        else:
            if cur: lines.append(cur)
            cur = w_
    if cur: lines.append(cur)
    return lines

def ctext(d, xy, text, font, fill, stroke=0, sc=(0, 0, 0)):
    d.text(xy, text, font=font, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=sc)

# ---------- panels ----------
PX0, PY0, PX1, PY1 = 60, 250, 1020, 965

def draw_candles(d, box, seq, marks=(), norm=None):
    """seq: list of (open, close, high, low) in 0..1 units. marks: list of (index, 'COMPRA'|'VENDE'|text, color, up)"""
    x0, y0, x1, y1 = box
    lo = min(l for _, _, _, l in seq); hi = max(h for _, _, h, _ in seq)
    lo, hi = (lo, hi) if norm is None else norm
    seq = [tuple((v - lo) / (hi - lo) * 0.84 + 0.08 for v in c) for c in seq]
    n = len(seq)
    cw = (x1 - x0) / n
    Y = lambda v: y1 - v * (y1 - y0)
    for i, (o, c, h, l) in enumerate(seq):
        xm = x0 + cw * (i + 0.5)
        col = GREEN if c >= o else RED
        d.line([(xm, Y(h)), (xm, Y(l))], fill=col, width=5)
        d.rounded_rectangle([xm - cw * 0.32, Y(max(o, c)), xm + cw * 0.32, max(Y(min(o, c)), Y(max(o, c)) + 4)], 4, fill=col)
    for i, txt, col, up in marks:
        xm = x0 + cw * (i + 0.5)
        o, c, h, l = seq[i]
        if up:
            ya = Y(l) + 20
            d.polygon([(xm, ya), (xm - 22, ya + 34), (xm + 22, ya + 34)], fill=col)
            tw = d.textlength(txt, font=F(34)) + 30
            d.rounded_rectangle([xm - tw / 2, ya + 40, xm + tw / 2, ya + 90], 16, fill=col)
            ctext(d, (xm, ya + 65), txt, F(34), (255, 255, 255))
        else:
            ya = Y(h) - 20
            d.polygon([(xm, ya), (xm - 22, ya - 34), (xm + 22, ya - 34)], fill=col)
            tw = d.textlength(txt, font=F(34)) + 30
            d.rounded_rectangle([xm - tw / 2, ya - 90, xm + tw / 2, ya - 40], 16, fill=col)
            ctext(d, (xm, ya - 65), txt, F(34), (255, 255, 255))

def series(moves, start=0.5, wig=0.03, seed=1):
    r = random.Random(seed); seq, p = [], start
    for m in moves:
        o = p; c = p + m
        h = max(o, c) + wig * (0.5 + r.random()); l = min(o, c) - wig * (0.5 + r.random())
        seq.append((o, c, h, l)); p = c
    return seq

def panel_img(p, t_in):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([PX0 + 8, PY0 + 12, PX1 + 8, PY1 + 12], 48, fill=(0, 0, 0, 60))
    d.rounded_rectangle([PX0, PY0, PX1, PY1], 48, fill=(255, 255, 255, 248), outline=(255, 215, 90), width=8)
    cx = (PX0 + PX1) // 2
    ty = PY0 + 30
    if p.get("title"):
        tl = wrap(d, p["title"], F(58), PX1 - PX0 - 80)
        for i, l in enumerate(tl):
            ctext(d, (cx, ty + 40 + i * 68), l, F(58), p.get("tcol", INK))
        ty += 40 + len(tl) * 68
    k = p["type"]
    if k == "text":
        fs = p.get("fs", 50); tot = 0
        for item in p["lines"]:
            txt = item[0] if isinstance(item, (list, tuple)) else item
            tot += len(wrap(d, txt, F(fs), PX1 - PX0 - 110)) * fs * 1.25 + fs * 0.45
        y = max(ty + 30, ty + (PY1 - 30 - ty - tot) / 2)
        for item in p["lines"]:
            col = INK; txt = item
            if isinstance(item, (list, tuple)): txt, col = item
            fs = p.get("fs", 50)
            for l in wrap(d, txt, F(fs), PX1 - PX0 - 110):
                ctext(d, (cx, y + fs * 0.6), l, F(fs), col); y += fs * 1.25
            y += fs * 0.45
    elif k == "big":
        ctext(d, (cx, ty + 210), p["big"], F(p.get("bfs", 170)), p.get("bcol", GREEN))
        y = ty + 360
        for l in wrap(d, p.get("sub", ""), F(48), PX1 - PX0 - 100):
            ctext(d, (cx, y), l, F(48), INK); y += 60
    elif k == "bars":
        items = p["items"]; n = len(items)
        y = ty + 40; rowh = min(105, (PY1 - 60 - y) / n)
        mx = max(abs(v) for _, v in items) or 1
        mid = cx + 90
        for i, (name, v) in enumerate(items):
            yy = y + i * rowh
            d.text((PX0 + 50, yy + rowh / 2), name, font=F(44), fill=INK, anchor="lm")
            L = (PX1 - 70 - mid) * min(1, abs(v) / mx) * min(1, t_in * 2.5)
            col = GREEN if v >= 0 else RED
            if v >= 0: d.rounded_rectangle([mid, yy + 20, mid + max(L, 6), yy + rowh - 20], 14, fill=col)
            else: d.rounded_rectangle([mid, yy + 20, mid + max(L, 6), yy + rowh - 20], 14, fill=col)
            d.text((mid + max(L, 6) + 12 if L < 170 else mid + L - 12, yy + rowh / 2), f"{v:+.1f}%", font=F(40),
                   fill=col if L < 170 else (255, 255, 255), anchor="lm" if L < 170 else "rm")
    elif k == "candles":
        box = (PX0 + 70, ty + 110, PX1 - 70, PY1 - 150)
        seq = p["seq"]; nshow = max(1, min(len(seq), int(len(seq) * min(1, t_in * 1.6)) + 1))
        lo = min(c[3] for c in seq); hi = max(c[2] for c in seq)
        draw_candles(d, box, seq[:nshow], [m for m in p.get("marks", []) if m[0] < nshow], norm=(lo, hi))
        if p.get("note"): ctext(d, (cx, PY1 - 45), p["note"], F(40), p.get("ncol", INK))
    elif k == "cal":
        y = ty + 25
        for day, txt, col in p["rows"]:
            d.rounded_rectangle([PX0 + 40, y, PX0 + 290, y + 120], 24, fill=col)
            dl = day.split("|")
            ctext(d, (PX0 + 165, y + 40), dl[0], F(38), (255, 255, 255))
            if len(dl) > 1: ctext(d, (PX0 + 165, y + 86), dl[1], F(40), (255, 255, 255))
            ll = wrap(d, txt, F(40), PX1 - PX0 - 360)
            for j, l in enumerate(ll[:2]):
                d.text((PX0 + 315, y + 60 + (j - (len(ll[:2]) - 1) / 2) * 48), l, font=F(40), fill=INK, anchor="lm")
            y += 145
    return im

# ---------- main render ----------
def render(spec, outdir):
    os.makedirs(outdir, exist_ok=True)
    lines = spec["lines"]
    wav = f"{outdir}/voz.wav"
    h = str(hash(json.dumps([[l["who"], l["say"], l.get("pause")] for l in lines])))
    cf = f"{outdir}/times.json"
    if os.path.exists(cf) and json.load(open(cf)).get("h") == h:
        times = json.load(open(cf))["t"]; audio, sr = sf.read(wav, dtype="float32"); total = len(audio) / sr
    else:
        times, total, audio, sr = make_audio(lines, wav)
        json.dump({"h": h, "t": times}, open(cf, "w"))
    # amplitude envelope per frame
    nfr = int(math.ceil(total * FPS))
    env = np.array([np.abs(audio[int(i / FPS * sr): int((i + 1) / FPS * sr)]).mean() if int(i / FPS * sr) < len(audio) else 0 for i in range(nfr)])
    env = env / (env.max() + 1e-9)
    bg = make_bg(spec.get("pal", [(120, 40, 200), (235, 70, 150), (255, 150, 60)]))
    rays = ray_frames(bg)
    SP = sprites.build()
    # static stage layer
    stage = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(stage)
    sd.ellipse([-200, 1480, W + 200, 1760], fill=(200, 20, 50, 255))
    sd.ellipse([-200, 1480, W + 200, 1760], outline=(255, 200, 60), width=12)
    # header
    hdr = Image.new("RGBA", (W, H), (0, 0, 0, 0)); hd = ImageDraw.Draw(hdr)
    ht = spec["header"]; tw = hd.textlength(ht, font=F(56)) + 80
    hd.rounded_rectangle([W / 2 - tw / 2, 110, W / 2 + tw / 2, 200], 45, fill=(25, 15, 50, 230), outline=(255, 200, 60), width=5)
    ctext(hd, (W / 2, 155), ht, F(56), (255, 215, 80))
    disc = spec.get("disclaimer", "Contenido educativo. No es consejo financiero.")
    for j, l in enumerate(wrap(hd, disc, F(30, False), W - 120)):
        ctext(hd, (W / 2, 1800 + j * 40), l, F(30, False), (255, 255, 255, 220), 2, (60, 20, 60))
    # panel cache per line index
    panel_for, cur = [], None
    for ln in lines:
        if "panel" in ln: cur = ln["panel"]
        panel_for.append(cur)
    random.seed(3)
    bubbles = [(random.uniform(0, W), random.uniform(0, H), random.uniform(8, 26), random.uniform(40, 110)) for _ in range(26)]
    pcache = {}
    def line_at(t):
        for i, (a, b) in enumerate(times):
            if a - 0.1 <= t <= b + 0.25: return i
        for i, (a, b) in enumerate(times):
            if t < a: return max(0, i - 1)
        return len(times) - 1
    pstart = {}
    for i in range(len(lines)):
        key = id(panel_for[i])
        if key not in pstart: pstart[key] = times[i][0]
    tmp = f"{outdir}/tmp_video.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    only = spec.get("_test")
    frames = [int(x * FPS) for x in only] if only else range(nfr)
    for fi in frames:
        t = fi / FPS
        img = rays[fi % len(rays)].copy()
        d = ImageDraw.Draw(img, "RGBA")
        for (bx, by, r, sp) in bubbles:
            yy = (by - sp * t) % (H + 100) - 50
            d.ellipse([bx - r, yy - r, bx + r, yy + r], fill=(255, 255, 255, 50), outline=(255, 255, 255, 110), width=2)
        img.alpha_composite(stage); img.alpha_composite(hdr)
        li = line_at(t); ln = lines[li]
        pn = panel_for[li]
        if pn is not None:
            ti = t - pstart[id(pn)]
            ck = (id(pn), min(10, int(ti * 10)) if pn["type"] in ("bars", "candles") else 0)
            if ck not in pcache: pcache[ck] = panel_img(pn, ck[1] / 10 if pn["type"] in ("bars", "candles") else 1)
            pim = pcache[ck]
            sc = min(1, 0.85 + ti * 1.2)
            if sc < 1:
                pw = pim.resize((int(W * sc), int(H * sc)))
                cxp, cyp = (PX0 + PX1) / 2, (PY0 + PY1) / 2
                img.alpha_composite(pw, (int(cxp - cxp * sc), int(cyp - cyp * sc)))
            else:
                img.alpha_composite(pim)
        speaking = times[li][0] <= t <= times[li][1]
        for who, x0 in (("K", 40), ("W", 640)):
            talk = speaking and ln["who"] == who
            mo = talk and env[min(fi, nfr - 1)] > 0.18
            blink = (t * 1000 + (0 if who == "K" else 700)) % 3700 < 130
            bob = math.sin(t * (9 if talk else 2.2) + (0 if who == "K" else 1)) * (9 if talk else 4)
            spr = SP[f"{who}_{int(mo)}_{int(blink)}"]
            yb = 1640 - spr.height
            img.alpha_composite(spr, (x0 + (0 if who == "K" else 0), int(yb + bob)))
        # caption
        if speaking:
            words = ln.get("cap", ln["say"].replace("[[", "").replace("]]", "")).split()
            a, b = times[li]; n = len(words)
            nch = math.ceil(n / 5); chunk = math.ceil(n / nch); k = min(nch - 1, int((t - a) / max(0.01, (b - a)) * nch))
            txt = " ".join(words[k * chunk:(k + 1) * chunk])
            col = (255, 220, 70) if ln["who"] == "K" else (140, 220, 255)
            dl = wrap(d, txt, F(64), W - 140)
            for j, l in enumerate(dl):
                ctext(d, (W / 2, 1050 + j * 74 - (len(dl) - 1) * 37), l, F(62), col, 8, (25, 10, 40))
        # end card overlay
        if spec.get("endcard_text") and t >= times[-1][0]:
            et = spec["endcard_text"]
            al = min(1, (t - times[-1][0]) * 3)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
            tw = od.textlength(et, font=F(66)) + 90
            od.rounded_rectangle([W / 2 - tw / 2, 870 - 70, W / 2 + tw / 2, 870 + 70], 60, fill=(255, 40, 90, int(240 * al)), outline=(255, 255, 255, int(255 * al)), width=6)
            ctext(od, (W / 2, 870), et, F(66), (255, 255, 255, int(255 * al)))
            img.alpha_composite(ov)
        if only:
            img.convert("RGB").save(f"{outdir}/test_{t:.1f}.png")
        else:
            p.stdin.write(img.convert("RGB").tobytes())
    p.stdin.close(); p.wait()
    if only: os.remove(tmp) if os.path.exists(tmp) else None; return None
    if p.returncode == 0:
        final = f"{outdir}/{spec['name']}.mp4"
        os.replace(tmp, final)
        return final
