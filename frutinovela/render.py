"""
render.py - Hace un capitulo de la frutinovela "FRUTAS DEL CRIMEN" (GTA 6 pero con frutas).

Todo gratis: personajes y fondos dibujados con codigo (cairo), voces de Microsoft Edge (edge-tts),
efectos y musica sintetizados aqui mismo, y el video armado con ffmpeg.

Uso:  python frutinovela/render.py frutinovela/episodios/ep01.json  [carpeta_salida]
Si no hay conexion con edge-tts, usa silencios (sirve para revisar la imagen).
"""
import asyncio
import json
import math
import os
import random
import re
import subprocess
import sys
import wave
from pathlib import Path

import cairocffi as cairo
from collections import namedtuple

Ext = namedtuple('Ext', 'x_bearing y_bearing width height x_advance y_advance')


def medir(ctx, s):
    return Ext(*ctx.text_extents(s))
import numpy as np

W, H, FPS, SR = 1080, 1920, 30, 44100
FONT = "DejaVu Sans"
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")

VOCES = {  # voz, velocidad, tono
    "pina": ("es-MX-JorgeNeural", "-4%", "-10Hz"),
    "fresa": ("es-MX-DaliaNeural", "+6%", "+4Hz"),
    "platano": ("es-CO-GonzaloNeural", "+14%", "+28Hz"),
    "narrador": ("es-US-AlonsoNeural", "-12%", "-12Hz"),
}
NOMBRES = {"pina": "PIÑA", "fresa": "FRESA", "platano": "PLÁTANO", "narrador": ""}
COLOR = {"pina": (1, .78, .1), "fresa": (1, .3, .4), "platano": (1, .95, .3), "narrador": (1, 1, 1)}


# ------------------------------------------------------------------ voces
async def _tts(texto, voz, rate, pitch, mp3):
    import edge_tts
    com = edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch, boundary="WordBoundary")
    palabras = []
    with open(mp3, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                palabras.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return palabras


def leer_wav(path):
    with wave.open(str(path)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a


def voz_linea(quien, texto, tmp, i):
    voz, rate, pitch = VOCES[quien]
    mp3, wav = tmp / f"l{i:02d}.mp3", tmp / f"l{i:02d}.wav"
    try:
        try:
            palabras = asyncio.run(_tts(texto, voz, rate, pitch, mp3))
        except Exception:  # noqa  voz no disponible -> otra mexicana
            palabras = asyncio.run(_tts(texto, "es-MX-JorgeNeural" if quien != "fresa" else "es-MX-DaliaNeural",
                                        rate, pitch, mp3))
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(mp3), "-ac", "1", "-ar", str(SR), str(wav)], check=True)
        audio = leer_wav(wav)
        # recorta silencio inicial/final
        idx = np.where(np.abs(audio) > 0.01)[0]
        ini = max(0, idx[0] - int(0.03 * SR)) if len(idx) else 0
        fin = min(len(audio), idx[-1] + int(0.08 * SR)) if len(idx) else len(audio)
        audio = audio[ini:fin]
        palabras = [(a - ini / SR, b - ini / SR, t) for a, b, t in palabras]
    except Exception as ex:  # noqa  sin internet: silencio con duracion estimada
        print(f"   (sin voz para la linea {i}: {str(ex)[:80]})", flush=True)
        dur = max(1.2, 0.068 * len(texto))
        audio = np.zeros(int(dur * SR), dtype=np.float32)
        palabras = []
    if not palabras:  # reparte las palabras a lo largo de la linea
        ws = texto.split()
        tot = sum(len(w) + 2 for w in ws)
        dur, t = len(audio) / SR, 0
        for w in ws:
            d = dur * (len(w) + 2) / tot
            palabras.append((t, t + d, w)); t += d
    return audio, palabras


# ------------------------------------------------------------------ sonidos sintetizados
def env(n, a=0.01, r=0.1):
    e = np.ones(n, dtype=np.float32)
    na, nr = int(a * SR), int(r * SR)
    if na: e[:na] = np.linspace(0, 1, na)
    if nr: e[-nr:] *= np.linspace(1, 0, nr)
    return e


def sfx(nombre, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    if nombre == "sirena":
        f = 780 + 220 * np.sin(2 * np.pi * t / 1.3)
        ph = 2 * np.pi * np.cumsum(f) / SR
        s = 0.6 * np.sin(ph) + 0.25 * np.sign(np.sin(ph))
        return (0.10 * s * env(n, .3, .4)).astype(np.float32)
    if nombre == "alarma":
        s = np.sign(np.sin(2 * np.pi * 1050 * t)) * ((t % 0.36) < 0.18)
        return (0.07 * s * env(n, .01, .2)).astype(np.float32)
    if nombre == "golpe":
        n = int(1.4 * SR); t = np.arange(n) / SR
        s = np.sin(2 * np.pi * (70 - 30 * t) * t) * np.exp(-3 * t) + 0.4 * rng.standard_normal(n) * np.exp(-14 * t)
        return (0.55 * s).astype(np.float32)
    if nombre == "frenazo":
        n = int(1.0 * SR); t = np.arange(n) / SR
        s = np.sin(2 * np.pi * (1900 - 900 * t) * t) * 0.4 + rng.standard_normal(n) * 0.5
        return (0.12 * s * env(n, .02, .3)).astype(np.float32)
    return np.zeros(n, dtype=np.float32)


def musica(dur):
    """Bajo tenso en La menor + platillos suaves (todo sintetizado)."""
    n = int(dur * SR)
    out = np.zeros(n, dtype=np.float32)
    bpm, notas = 100, [55, 55, 65.4, 55, 49, 49, 58.3, 61.7]
    paso = 60 / bpm / 2
    rng = np.random.default_rng(3)
    k = 0
    while k * paso < dur:
        i0 = int(k * paso * SR); ln = int(paso * SR * 0.9)
        ln = min(ln, n - i0)
        if ln <= 0: break
        t = np.arange(ln) / SR
        f = notas[(k // 2) % len(notas)]
        nota = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t)) * np.exp(-4 * t)
        out[i0:i0 + ln] += 0.09 * nota
        if k % 2 == 1:
            hh = rng.standard_normal(min(ln, int(0.04 * SR)))
            out[i0:i0 + len(hh)] += 0.02 * hh * np.linspace(1, 0, len(hh))
        k += 1
    return out


# ------------------------------------------------------------------ dibujo: utilidades
def grad_v(ctx, x0, y0, x1, y1, paradas):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for p, c in paradas:
        g.add_color_stop_rgba(p, *c) if len(c) == 4 else g.add_color_stop_rgb(p, *c)
    return g


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def texto(ctx, s, x, y, size, color=(1, 1, 1), borde=10, centro=True, sombra=True):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)
    ext = medir(ctx, s)
    xx = x - (ext.width / 2 + ext.x_bearing) if centro else x
    if sombra:
        ctx.move_to(xx + 6, y + 8); ctx.text_path(s)
        ctx.set_source_rgba(0, 0, 0, .45); ctx.fill()
    ctx.move_to(xx, y); ctx.text_path(s)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(borde); ctx.stroke_preserve()
    ctx.set_source_rgb(*color); ctx.fill()
    return ext


def palmera(ctx, x, y, h, color, lado=1):
    ctx.set_source_rgba(*color)
    ctx.move_to(x - 10, y); ctx.curve_to(x - 5, y - h * .5, x + 25 * lado, y - h * .8, x + 30 * lado, y - h)
    ctx.line_to(x + 48 * lado, y - h); ctx.curve_to(x + 35 * lado, y - h * .8, x + 18, y - h * .5, x + 14, y)
    ctx.close_path(); ctx.fill()
    cx, cy = x + 39 * lado, y - h
    for ang in (-160, -125, -90, -55, -20, 15, 200):
        a = math.radians(ang)
        ex, ey = cx + math.cos(a) * h * .45, cy + math.sin(a) * h * .25 + h * .12
        mx, my = cx + math.cos(a) * h * .22, cy + math.sin(a) * h * .2 - h * .1
        ctx.move_to(cx, cy)
        ctx.curve_to(mx, my - 25, ex, ey - 30, ex, ey)
        ctx.curve_to(ex - 10, ey - 5, mx, my + 18, cx, cy + 8)
        ctx.close_path(); ctx.fill()


def ciudad(ctx, base, color, ventanas, seed, alto=(250, 650)):
    rnd = random.Random(seed)
    x = -20
    while x < W + 20:
        w = rnd.randint(80, 170); h = rnd.randint(*alto)
        ctx.set_source_rgb(*color); ctx.rectangle(x, base - h, w, h); ctx.fill()
        if ventanas:
            for wy in range(int(base - h + 25), int(base - 20), 38):
                for wx in range(x + 14, x + w - 20, 30):
                    if rnd.random() < 0.38:
                        ctx.set_source_rgba(*ventanas, rnd.uniform(.4, .95)); ctx.rectangle(wx, wy, 14, 20); ctx.fill()
        x += w + rnd.randint(-10, 12)


# ------------------------------------------------------------------ fondos (estaticos, se pintan una vez)
def fondo_estatico(nombre):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    if nombre in ("azotea", "playa"):
        ctx.set_source(grad_v(ctx, 0, 0, 0, 1150, [(0, hexc("1b0b3b")), (.45, hexc("7a1f7a")), (.75, hexc("e8457c")),
                                                     (1, hexc("ffb35c"))]))
        ctx.paint()
        # sol estilo synthwave
        sy = 930 if nombre == "azotea" else 980
        ctx.save(); ctx.arc(540, sy, 260, 0, 2 * math.pi); ctx.clip()
        ctx.set_source(grad_v(ctx, 0, sy - 260, 0, sy + 260, [(0, hexc("ffe66d")), (1, hexc("ff5e7e"))])); ctx.paint()
        ctx.set_source_rgb(*hexc("e8457c"))
        for i in range(7):
            yy = sy + 30 + i * 34
            ctx.rectangle(0, yy, W, 4 + i * 2.2); ctx.fill()
        ctx.restore()
        if nombre == "azotea":
            ciudad(ctx, 1260, hexc("2a0f45"), (1, .85, .45), 11, (300, 760))
            ciudad(ctx, 1290, hexc("170828"), (1, .6, .8), 12, (150, 420))
            palmera(ctx, 70, 1300, 520, (0.06, 0.02, 0.1, 1), 1)
            palmera(ctx, 1010, 1300, 600, (0.06, 0.02, 0.1, 1), -1)
            # azotea
            ctx.set_source(grad_v(ctx, 0, 1260, 0, H, [(0, hexc("3b2a4f")), (1, hexc("120a1c"))]))
            ctx.rectangle(0, 1260, W, H - 1260); ctx.fill()
            ctx.set_source_rgb(*hexc("5a4470")); ctx.rectangle(0, 1250, W, 22); ctx.fill()
        else:
            # mar y arena
            ctx.set_source(grad_v(ctx, 0, 1150, 0, 1420, [(0, hexc("3a1c6b")), (1, hexc("0e1a4a"))]))
            ctx.rectangle(0, 1150, W, 270); ctx.fill()
            ctx.set_source_rgba(1, .7, .5, .5)
            for i in range(14):
                yy = 1170 + i * 18; ww = 300 - i * 12
                ctx.rectangle(540 - ww / 2 + (i % 3 - 1) * 20, yy, ww, 3); ctx.fill()
            ctx.set_source(grad_v(ctx, 0, 1400, 0, H, [(0, hexc("e8b27a")), (1, hexc("8a5a3c"))]))
            ctx.move_to(0, 1420); ctx.curve_to(300, 1390, 700, 1440, W, 1400); ctx.line_to(W, H); ctx.line_to(0, H)
            ctx.close_path(); ctx.fill()
            palmera(ctx, 60, 1440, 700, (0.08, 0.03, 0.12, 1), 1)
            palmera(ctx, 1030, 1430, 560, (0.08, 0.03, 0.12, 1), -1)
    elif nombre == "joyeria":
        ctx.set_source(grad_v(ctx, 0, 0, 0, H, [(0, hexc("0a0f2e")), (.6, hexc("1a1446")), (1, hexc("06060f"))]))
        ctx.paint()
        # neon
        for a, wl in ((.12, 34), (.25, 18), (1, 6)):
            ctx.set_source_rgba(1, .25, .75, a); ctx.set_line_width(wl)
            rrect(ctx, 120, 230, 840, 210, 40); ctx.stroke()
        texto(ctx, "JOYERÍA", 540, 325, 86, (1, .55, .9), 8, sombra=False)
        texto(ctx, "DEL COCO", 540, 415, 70, (.5, 1, 1), 8, sombra=False)
        # piso a cuadros
        for r in range(12):
            for c in range(10):
                if (r + c) % 2 == 0:
                    y0 = 1420 + r * 45; ctx.set_source_rgba(1, 1, 1, .05 + r * .006)
                    ctx.rectangle(c * 108, y0, 108, 45); ctx.fill()
        # vitrina
        ctx.set_source_rgba(.6, .9, 1, .12); rrect(ctx, 400, 1020, 280, 200, 18); ctx.fill()
        ctx.set_source_rgba(.7, .95, 1, .7); ctx.set_line_width(5); rrect(ctx, 400, 1020, 280, 200, 18); ctx.stroke()
        ctx.set_source_rgb(*hexc("5b1a3a")); rrect(ctx, 380, 1210, 320, 150, 12); ctx.fill()
    elif nombre == "persecucion":
        ctx.set_source(grad_v(ctx, 0, 0, 0, 1000, [(0, hexc("050414")), (.7, hexc("1d0f3d")), (1, hexc("4a1d5e"))]))
        ctx.paint()
        rnd = random.Random(5)
        for _ in range(90):
            ctx.set_source_rgba(1, 1, 1, rnd.uniform(.2, .8))
            ctx.arc(rnd.uniform(0, W), rnd.uniform(0, 700), rnd.uniform(1, 2.6), 0, 7); ctx.fill()
        ctx.set_source_rgba(1, .95, .8, .9); ctx.arc(860, 260, 70, 0, 7); ctx.fill()
        ciudad(ctx, 1000, hexc("12082a"), (1, .8, .5), 21, (200, 520))
    elif nombre in ("transicion", "final"):
        ctx.set_source(grad_v(ctx, 0, 0, 0, H, [(0, hexc("0b0614")), (1, hexc("2a0b2e"))])); ctx.paint()
    return surf


def fondo_vivo(ctx, nombre, t, esc):
    """Partes que se mueven: carretera, luces de policia, alarma."""
    if nombre == "persecucion":
        # carretera en perspectiva
        ctx.set_source(grad_v(ctx, 0, 1000, 0, H, [(0, hexc("1b1b2b")), (1, hexc("0a0a12"))]))
        ctx.move_to(440, 1000); ctx.line_to(640, 1000); ctx.line_to(W + 500, H); ctx.line_to(-500, H); ctx.close_path(); ctx.fill()
        for k in range(10):
            z = ((k + t * 3.2) % 10) / 10
            y = 1000 + (H - 1000) * z ** 2
            hgt = 10 + 120 * z ** 2
            wd = 6 + 30 * z ** 2
            ctx.set_source_rgba(1, .85, .2, .9); ctx.rectangle(540 - wd / 2, y, wd, hgt); ctx.fill()
        # palmeras que pasan
        for k in range(3):
            z = ((k / 3 + t * .45) % 1)
            x = 400 - 900 * z ** 2; h = 120 + 1100 * z ** 2
            palmera(ctx, x, 1000 + 900 * z ** 2, h, (0.02, 0.01, 0.05, 1), 1)
            palmera(ctx, W - x, 1000 + 900 * z ** 2, h, (0.02, 0.01, 0.05, 1), -1)
        # lineas de velocidad
        rnd = random.Random(int(t * 12))
        ctx.set_source_rgba(1, 1, 1, .18); ctx.set_line_width(4)
        for _ in range(10):
            y = rnd.uniform(300, 1700); x = rnd.choice([rnd.uniform(0, 180), rnd.uniform(900, W)])
            ctx.move_to(x, y); ctx.line_to(x + (-1 if x < 540 else 1) * rnd.uniform(80, 200), y + rnd.uniform(40, 120)); ctx.stroke()


def carro(ctx, t, quieto=False):
    """Convertible rosa visto de frente; tapa a los personajes de la cintura para abajo."""
    bote = 0 if quieto else math.sin(t * 22) * 4
    ctx.save(); ctx.translate(0, bote)
    # parabrisas
    ctx.set_source_rgba(.7, .9, 1, .25)
    ctx.move_to(170, 1150); ctx.line_to(910, 1150); ctx.line_to(860, 980); ctx.line_to(220, 980); ctx.close_path(); ctx.fill()
    ctx.set_source_rgb(.85, .85, .9); ctx.set_line_width(10)
    ctx.move_to(170, 1150); ctx.line_to(220, 980); ctx.line_to(860, 980); ctx.line_to(910, 1150); ctx.stroke()
    # carroceria
    ctx.set_source(grad_v(ctx, 0, 1140, 0, 1560, [(0, hexc("ff4fa3")), (1, hexc("a8135f"))]))
    rrect(ctx, 60, 1140, 960, 420, 90); ctx.fill()
    ctx.set_source_rgba(1, 1, 1, .35); rrect(ctx, 110, 1165, 860, 30, 15); ctx.fill()
    # parrilla y focos
    ctx.set_source_rgb(.15, .15, .2); rrect(ctx, 330, 1380, 420, 110, 30); ctx.fill()
    ctx.set_source_rgb(.6, .6, .7); ctx.set_line_width(6)
    for i in range(6):
        ctx.move_to(360 + i * 72, 1395); ctx.line_to(360 + i * 72, 1475); ctx.stroke()
    for fx in (180, 900):
        g = cairo.RadialGradient(fx, 1320, 10, fx, 1320, 130)
        g.add_color_stop_rgba(0, 1, 1, .85, 1); g.add_color_stop_rgba(1, 1, 1, .85, 0)
        ctx.set_source(g); ctx.arc(fx, 1320, 130, 0, 7); ctx.fill()
        ctx.set_source_rgb(1, 1, .9); ctx.arc(fx, 1320, 55, 0, 7); ctx.fill()
    # llantas
    ctx.set_source_rgb(.05, .05, .07)
    rrect(ctx, 90, 1540, 160, 140, 30); ctx.fill(); rrect(ctx, 830, 1540, 160, 140, 30); ctx.fill()
    ctx.restore()


def policia(ctx, t):
    ciclo = (t * 4) % 2
    rojo = ciclo < 1
    for lado, c in ((0, (1, .1, .15) if rojo else (.15, .3, 1)), (1, (.15, .3, 1) if rojo else (1, .1, .15))):
        x = 0 if lado == 0 else W
        g = cairo.RadialGradient(x, 300, 20, x, 300, 900)
        g.add_color_stop_rgba(0, *c, .55); g.add_color_stop_rgba(1, *c, 0)
        ctx.set_source(g); ctx.paint()


# ------------------------------------------------------------------ personajes
def cara(ctx, tipo, boca, parpadeo, expr, mira, ex=55, ey=-40, er=34, my=55, lentes=False):
    # ojos
    if not lentes or expr == "shock":
        for s in (-1, 1):
            cx = s * ex
            r = er * (1.25 if expr == "shock" else 1)
            if parpadeo:
                ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(6)
                ctx.move_to(cx - r, ey); ctx.line_to(cx + r, ey); ctx.stroke()
            else:
                ctx.set_source_rgb(1, 1, 1); ctx.save(); ctx.translate(cx, ey); ctx.scale(1, 1.15)
                ctx.arc(0, 0, r, 0, 7); ctx.restore(); ctx.fill_preserve()
                ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(5); ctx.stroke()
                pr = r * (.35 if expr == "shock" else .5)
                ctx.arc(cx + mira * r * .35, ey + 4, pr, 0, 7); ctx.fill()
                ctx.set_source_rgb(1, 1, 1); ctx.arc(cx + mira * r * .35 + pr * .35, ey - pr * .3, pr * .3, 0, 7); ctx.fill()
                if tipo == "fresa":  # pestanas
                    ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(5)
                    for k in (-1, 0, 1):
                        ctx.move_to(cx + k * r * .5 + s * 5, ey - r * 1.05)
                        ctx.line_to(cx + k * r * .7 + s * 14, ey - r * 1.5); ctx.stroke()
    if lentes:
        dy = 40 if expr == "shock" else 0
        ctx.set_source_rgb(.02, .02, .04)
        for s in (-1, 1):
            rrect(ctx, s * ex - 58, ey - 34 + dy, 116, 70, 22); ctx.fill()
        ctx.set_line_width(10); ctx.move_to(-ex + 50, ey - 10 + dy); ctx.line_to(ex - 50, ey - 10 + dy); ctx.stroke()
        ctx.set_source_rgba(1, 1, 1, .35)
        for s in (-1, 1):
            ctx.move_to(s * ex - 40, ey - 20 + dy); ctx.line_to(s * ex - 10, ey - 20 + dy); ctx.line_to(s * ex - 30, ey + 15 + dy)
            ctx.close_path(); ctx.fill()
    # cejas
    ctx.set_source_rgb(0.08, 0.04, 0.02); ctx.set_line_width(11); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    by = ey - er * 1.55 - (18 if expr in ("shock", "nervioso") else 0) - (30 if lentes and expr != "shock" else 0)
    for s in (-1, 1):
        ang = {"enojado": 0.42, "nervioso": -0.35, "shock": -0.2, "picara": (0.3 if s < 0 else -0.25)}.get(expr, 0)
        x0, x1 = s * ex - 34, s * ex + 34
        ctx.move_to(x0, by + (ang * 40 if s > 0 else -ang * 40) * (1 if x0 < 0 else 1) * 0)
        y_in = by + ang * 34  # extremo interior
        y_out = by - ang * 34
        if s < 0:
            ctx.move_to(x0, y_out); ctx.line_to(x1, y_in)
        else:
            ctx.move_to(x0, y_in); ctx.line_to(x1, y_out)
        ctx.stroke()
    # boca
    if boca > 0.06:
        h = 10 + 62 * boca
        w = 58 + 18 * boca
        ctx.save(); ctx.translate(0, my); ctx.scale(w / 2, h / 2); ctx.arc(0, 0, 1, 0, 7); ctx.restore()
        ctx.set_source_rgb(.35, .02, .06); ctx.fill_preserve()
        ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(5); ctx.stroke()
        ctx.set_source_rgb(1, .45, .5)
        ctx.save(); ctx.translate(0, my + h * .28); ctx.scale(w * .3, h * .18); ctx.arc(0, 0, 1, 0, 7); ctx.restore(); ctx.fill()
    else:
        ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(7)
        if expr == "picara":
            ctx.move_to(-35, my); ctx.curve_to(-10, my + 18, 20, my + 10, 40, my - 14)
        elif expr in ("enojado", "nervioso"):
            ctx.move_to(-32, my + 8); ctx.curve_to(-10, my - 8, 10, my - 8, 32, my + 8)
        else:
            ctx.move_to(-36, my - 4); ctx.curve_to(-12, my + 20, 12, my + 20, 36, my - 4)
        ctx.stroke()


def pina(ctx, boca, parp, expr, mira, t):
    # corona
    ctx.set_source_rgb(*hexc("2f9e44"))
    for i, a in enumerate((-60, -35, -12, 12, 35, 60)):
        ang = math.radians(a + math.sin(t * 3 + i) * 4)
        ln = 170 if abs(a) < 20 else 130
        x1, y1 = math.sin(ang) * ln, -185 - math.cos(ang) * ln
        ctx.move_to(-24 + i * 9, -170); ctx.curve_to(x1 * .4 - 18, -250, x1 - 10, y1 + 30, x1, y1)
        ctx.curve_to(x1 + 10, y1 + 40, x1 * .4 + 18, -240, 24 + i * 2, -170); ctx.close_path(); ctx.fill()
    ctx.set_source_rgb(*hexc("1f6e30")); ctx.set_line_width(4)
    # cuerpo
    ctx.save(); ctx.scale(1, 1.22); ctx.arc(0, 0, 160, 0, 7); ctx.restore()
    ctx.set_source(grad_v(ctx, -160, -200, 160, 200, [(0, hexc("ffd43b")), (1, hexc("e67700"))])); ctx.fill_preserve()
    ctx.save(); ctx.clip()
    ctx.set_source_rgba(.6, .3, 0, .55); ctx.set_line_width(5)
    for k in range(-8, 9):
        ctx.move_to(k * 55 - 300, -260); ctx.line_to(k * 55 + 300, 260); ctx.stroke()
        ctx.move_to(k * 55 + 300, -260); ctx.line_to(k * 55 - 300, 260); ctx.stroke()
    ctx.restore()
    ctx.set_source_rgb(.45, .2, 0); ctx.set_line_width(7); ctx.save(); ctx.scale(1, 1.22); ctx.arc(0, 0, 160, 0, 7); ctx.restore(); ctx.stroke()
    # cadena de oro
    ctx.set_source_rgb(1, .85, .2)
    for k in range(13):
        x = -110 + k * 220 / 12
        ctx.arc(x, 95 + 55 * (1 - (x / 115) ** 2), 9, 0, 7); ctx.fill()
    ctx.set_source_rgb(1, .78, .1); ctx.arc(0, 160, 30, 0, 7); ctx.fill_preserve()
    ctx.set_source_rgb(.5, .35, 0); ctx.set_line_width(4); ctx.stroke()
    texto(ctx, "$", 0, 174, 40, (.5, .35, 0), 0, sombra=False)
    cara(ctx, "pina", boca, parp, expr, mira, ex=62, ey=-50, er=32, my=58, lentes=True)


def fresa(ctx, boca, parp, expr, mira, t):
    def forma():
        ctx.move_to(0, -150)
        ctx.curve_to(110, -200, 200, -110, 175, 10)
        ctx.curve_to(150, 120, 60, 200, 0, 230)
        ctx.curve_to(-60, 200, -150, 120, -175, 10)
        ctx.curve_to(-200, -110, -110, -200, 0, -150); ctx.close_path()
    forma()
    ctx.set_source(grad_v(ctx, -170, -180, 170, 230, [(0, hexc("ff6b6b")), (1, hexc("c9184a"))])); ctx.fill_preserve()
    ctx.save(); ctx.clip()
    ctx.set_source_rgba(1, .9, .4, .9)
    for r in range(-4, 6):
        for c in range(-4, 5):
            x = c * 62 + (r % 2) * 31; y = r * 52
            if (abs(x) < 120 and -90 < y < 100):
                continue
            ctx.save(); ctx.translate(x, y); ctx.scale(5, 9); ctx.arc(0, 0, 1, 0, 7); ctx.restore(); ctx.fill()
    ctx.restore()
    forma(); ctx.set_source_rgb(.45, 0, .1); ctx.set_line_width(7); ctx.stroke()
    # hojas
    ctx.set_source_rgb(*hexc("40c057"))
    for i in range(6):
        a = math.radians(-90 + (i - 2.5) * 32 + math.sin(t * 2 + i) * 3)
        x1, y1 = math.cos(a) * 120, -165 + math.sin(a) * 50
        ctx.move_to(-18, -165); ctx.curve_to(x1 * .5, -195, x1, y1 - 20, x1, y1)
        ctx.curve_to(x1 * .6, y1 + 22, 10, -150, 18, -165); ctx.close_path(); ctx.fill()
    ctx.set_source_rgb(*hexc("2b8a3e")); ctx.rectangle(-8, -250, 16, 70); ctx.fill()
    # labios rosas cuando calla
    cara(ctx, "fresa", boca, parp, expr, mira, ex=58, ey=-35, er=34, my=62)
    ctx.set_source_rgba(1, .5, .6, .6)
    for s in (-1, 1):
        ctx.save(); ctx.translate(s * 105, 20); ctx.scale(28, 15); ctx.arc(0, 0, 1, 0, 7); ctx.restore(); ctx.fill()


def platano(ctx, boca, parp, expr, mira, t):
    def forma():
        ctx.move_to(-40, -260)
        ctx.curve_to(130, -180, 170, 60, 60, 240)
        ctx.curve_to(10, 260, -60, 250, -120, 220)
        ctx.curve_to(-20, 160, 40, -30, -90, -230); ctx.close_path()
    forma()
    ctx.set_source(grad_v(ctx, -120, -260, 160, 240, [(0, hexc("fff3a3")), (1, hexc("f2c200"))])); ctx.fill_preserve()
    ctx.set_source_rgb(.55, .4, 0); ctx.set_line_width(7); ctx.stroke()
    ctx.set_source_rgb(.35, .22, .05)
    ctx.arc(-65, -245, 22, 0, 7); ctx.fill()
    ctx.arc(-110, 225, 16, 0, 7); ctx.fill()
    ctx.set_source_rgba(.75, .55, 0, .5); ctx.set_line_width(5)
    ctx.move_to(-30, -200); ctx.curve_to(80, -120, 100, 60, 20, 220); ctx.stroke()
    ctx.save(); ctx.translate(40, -10)
    cara(ctx, "platano", boca, parp, expr, mira, ex=42, ey=-40, er=30, my=50)
    if expr == "nervioso":  # gota de sudor
        ctx.set_source_rgba(.5, .8, 1, .9)
        yy = -110 + (t * 60) % 60
        ctx.move_to(95, yy - 30); ctx.curve_to(120, yy, 110, yy + 20, 95, yy + 20)
        ctx.curve_to(80, yy + 20, 70, yy, 95, yy - 30); ctx.fill()
    ctx.restore()


DIBUJO = {"pina": pina, "fresa": fresa, "platano": platano}


def diamante(ctx, x, y, t, s=1.0):
    ctx.save(); ctx.translate(x, y + math.sin(t * 3) * 8); ctx.scale(s, s)
    g = cairo.RadialGradient(0, 0, 5, 0, 0, 140); g.add_color_stop_rgba(0, .6, 1, 1, .6); g.add_color_stop_rgba(1, .6, 1, 1, 0)
    ctx.set_source(g); ctx.arc(0, 0, 140, 0, 7); ctx.fill()
    ctx.move_to(-60, -20); ctx.line_to(-30, -55); ctx.line_to(30, -55); ctx.line_to(60, -20); ctx.line_to(0, 60); ctx.close_path()
    ctx.set_source(grad_v(ctx, 0, -55, 0, 60, [(0, hexc("e3fafc")), (1, hexc("3bc9db"))])); ctx.fill_preserve()
    ctx.set_source_rgb(.1, .5, .6); ctx.set_line_width(4); ctx.stroke()
    ctx.move_to(-60, -20); ctx.line_to(60, -20); ctx.move_to(-30, -55); ctx.line_to(-15, -20); ctx.line_to(0, 60)
    ctx.move_to(30, -55); ctx.line_to(15, -20); ctx.line_to(0, 60); ctx.stroke()
    a = (t * 4) % 1
    ctx.set_source_rgba(1, 1, 1, 1 - a); ctx.set_line_width(5)
    for k in range(4):
        ang = k * math.pi / 2 + .4
        ctx.move_to(math.cos(ang) * 50, math.sin(ang) * 50 - 10); ctx.line_to(math.cos(ang) * (80 + 30 * a), math.sin(ang) * (80 + 30 * a) - 10)
        ctx.stroke()
    ctx.restore()


# ------------------------------------------------------------------ subtitulos
def subtitulo(ctx, linea, t):
    quien, palabras = linea["quien"], linea["palabras"]
    tl = t - linea["ini"]
    # grupos de hasta 3 palabras (como Cazaclips)
    grupos, cur = [], []
    for i, p in enumerate(palabras):
        cur.append(p)
        if len(cur) >= 3 or re.search(r"[.,!?¡¿…]$", p[2]) or i == len(palabras) - 1:
            grupos.append(cur); cur = []
    g_act = None
    for g in grupos:
        if g[0][0] - 0.05 <= tl <= g[-1][1] + 0.25:
            g_act = g
    if g_act is None:
        g_act = grupos[-1] if tl > palabras[-1][1] else grupos[0]
    if NOMBRES[quien]:
        ctx.set_source_rgba(*COLOR[quien], 1)
        ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(44)
        e = medir(ctx, NOMBRES[quien])
        rrect(ctx, 540 - e.width / 2 - 26, 1335, e.width + 52, 66, 33); ctx.fill()
        ctx.set_source_rgb(0, 0, 0); ctx.move_to(540 - e.width / 2 - e.x_bearing, 1384); ctx.show_text(NOMBRES[quien])
    partes = [re.sub(r"[.,]$", "", p[2]).upper() for p in g_act]
    total = " ".join(partes)
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(100)
    espacio = medir(ctx, "M").x_advance * 0.45
    base = sum(medir(ctx, p).x_advance for p in partes) + espacio * (len(partes) - 1)
    size = max(48, min(104, 100 * 940 / max(base, 1)))
    ctx.set_font_size(size)
    anchos = [medir(ctx, p).x_advance + espacio * size / 100 for p in partes]
    total_w = sum(anchos) - espacio * size / 100
    x = 540 - total_w / 2
    for p, a, w in zip(partes, anchos, g_act):
        activo = w[0] <= tl < w[1] + 0.05
        c = COLOR[quien] if activo and quien != "narrador" else ((1, .9, .2) if activo else (1, 1, 1))
        texto(ctx, p, x, 1530, size, c, 12, centro=False)
        x += a


# ------------------------------------------------------------------ armado
def construir(ep, tmp):
    lineas, escenas, t, i = [], [], 0.0, 0
    for esc in ep["escenas"]:
        ini = t
        t += 0.25
        for quien, txt, expr in esc["lineas"]:
            audio, palabras = voz_linea(quien, txt, tmp, i); i += 1
            dur = len(audio) / SR
            lineas.append(dict(quien=quien, texto=txt, expr=expr, ini=t, fin=t + dur, audio=audio, palabras=palabras,
                               escena=len(escenas)))
            t += dur + 0.28
        minimo = 2.2 if esc["fondo"] in ("transicion", "final") else 0
        t = max(t + 0.2, ini + minimo)
        if esc["fondo"] == "final":
            t += 2.0
        escenas.append(dict(esc, ini=ini, fin=t))
    return lineas, escenas, t


def amplitud(linea):
    a = linea["audio"]
    hop = SR // FPS
    n = len(a) // hop + 1
    env_ = np.array([np.sqrt(np.mean(a[k * hop:(k + 1) * hop] ** 2)) if k * hop < len(a) else 0 for k in range(n)])
    mx = env_.max() or 1
    return np.clip(env_ / mx * 1.4, 0, 1)


def main():
    ep_path = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("frutinovela/salida")
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "_tmp"; tmp.mkdir(exist_ok=True)
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    print(f"Capitulo {ep['capitulo']}: {ep['titulo']}", flush=True)
    lineas, escenas, total = construir(ep, tmp)
    for l in lineas:
        l["amp"] = amplitud(l)
    print(f"Duracion: {total:.1f} s", flush=True)

    # ---------------- audio
    n = int(total * SR) + SR
    mix = np.zeros(n, dtype=np.float32)
    voz = np.zeros(n, dtype=np.float32)
    for l in lineas:
        i0 = int(l["ini"] * SR); voz[i0:i0 + len(l["audio"])] += l["audio"]
    for e in escenas:
        for s in e.get("sfx", []):
            dur = e["fin"] - e["ini"]
            x = sfx(s, dur); i0 = int(e["ini"] * SR)
            mix[i0:i0 + len(x)] += x[:n - i0]
    m = musica(total)
    duck = 1 - 0.55 * np.clip(np.convolve(np.abs(voz), np.ones(2000) / 2000, "same") * 8, 0, 1)
    mix[:len(m)] += m * duck[:len(m)]
    mix += voz
    mix = np.clip(mix / max(1.0, np.abs(mix).max() / 0.95), -1, 1)
    wav = tmp / "mezcla.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())

    # ---------------- video
    nombre = f"frutas_del_crimen_cap{ep['capitulo']:02d}.mp4"
    destino = out / nombre
    ff = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(wav), "-filter_complex",
                           "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]", "-map", "0:v", "-map", "[a]",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(destino)],
                          stdin=subprocess.PIPE)
    fondos = {}
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    rnd = random.Random(1)
    parpadeos = {k: sorted(rnd.uniform(0, total) for _ in range(int(total / 2.8))) for k in DIBUJO}
    nframes = int(total * FPS)
    solo = os.environ.get("SOLO_FRAMES")  # para revisar: "12,300,600"
    solo = {int(x) for x in solo.split(",")} if solo else None
    for f in range(nframes):
        if solo is not None and f not in solo:
            continue
        t = f / FPS
        e = next((x for x in escenas if x["ini"] <= t < x["fin"]), escenas[-1])
        te = t - e["ini"]
        fn = e["fondo"]
        if fn not in fondos:
            fondos[fn] = fondo_estatico(fn)
        hablando = next((l for l in lineas if l["ini"] <= t < l["fin"] + 0.15), None)
        ultima = next((l for l in reversed(lineas) if l["ini"] <= t and l["escena"] == escenas.index(e)), None)
        ctx.save()
        # camara: zoom lento + temblor
        z = 1 + 0.05 * min(1, te / max(1, e["fin"] - e["ini"]))
        if te < 0.25:
            z += (0.25 - te) * 0.4  # golpe de entrada
        sx = sy = 0
        if e.get("temblor") or e.get("policia"):
            sx, sy = math.sin(t * 47) * 6, math.cos(t * 39) * 6
        ctx.translate(W / 2 + sx, H / 2 + sy); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2)
        ctx.set_source_surface(fondos[fn]); ctx.paint()
        fondo_vivo(ctx, fn, t, e)
        if fn == "joyeria":
            diamante(ctx, 540, 1110, t, 0.8)
        for nombre_p, px, py, ps in e.get("personajes", []):
            habla = hablando is not None and hablando["quien"] == nombre_p
            boca = 0
            if habla:
                k = int((t - hablando["ini"]) * FPS)
                boca = float(hablando["amp"][k]) if k < len(hablando["amp"]) else 0
            exprs = [l for l in lineas if l["quien"] == nombre_p and l["escena"] == escenas.index(e) and l["ini"] <= t + 0.1]
            expr = exprs[-1]["expr"] if exprs else "normal"
            if hablando and hablando["quien"] != nombre_p and hablando["expr"] == "shock":
                expr = "shock"
            parp = any(0 <= t - b < 0.12 for b in parpadeos[nombre_p])
            otro = next((p for p in e.get("personajes", []) if hablando and p[0] == hablando["quien"]), None)
            mira = 0 if not otro or otro[0] == nombre_p else (1 if otro[1] > px else -1)
            bob = math.sin(t * 2.2 + px) * 7 + (math.sin(t * 18) * 6 * boca if habla else 0)
            ctx.save(); ctx.translate(px, py + bob)
            sq = 1 + 0.035 * boca
            ctx.scale(ps * sq, ps / sq)
            DIBUJO[nombre_p](ctx, boca, parp, expr, mira, t)
            ctx.restore()
            if e.get("diamante") == nombre_p:
                diamante(ctx, px + 185, py + 120, t, 0.7)
        if fn == "persecucion":
            carro(ctx, t)
        ctx.restore()
        if e.get("policia"):
            policia(ctx, t)
        if e.get("alarma"):
            a = 0.28 * (0.5 + 0.5 * math.sin(t * 2 * math.pi * 2.8))
            ctx.set_source_rgba(1, 0, 0, a); ctx.paint()
            texto(ctx, "¡ALARMA!", 540, 620, 120, (1, .2, .2), 14)
        if fn == "transicion":
            r = random.Random(f)
            for _ in range(14):
                ctx.set_source_rgba(1, 1, 1, r.uniform(.03, .12)); ctx.rectangle(0, r.uniform(0, H), W, r.uniform(2, 10)); ctx.fill()
            if te < 0.15:
                ctx.set_source_rgba(1, 1, 1, 1 - te / 0.15); ctx.paint()
            texto(ctx, e.get("texto_grande", ""), 540 + r.uniform(-4, 4), 980, 90, (1, .85, .2), 14)
            texto(ctx, "◀◀", 540, 760, 90, (1, 1, 1), 8)
        if fn == "final":
            texto(ctx, ep["serie"], 540, 520, 80, (1, .3, .45), 14)
            texto(ctx, "¿AMOR... O DINERO?", 540, 720, 78, (1, 1, 1), 12)
            for k, (nm, x) in enumerate((("platano", 230), ("pina", 540), ("fresa", 850))):
                ctx.save(); ctx.translate(x, 1080 + math.sin(t * 2 + k) * 8); ctx.scale(.85, .85)
                DIBUJO[nm](ctx, 0, False, "picara" if nm == "fresa" else "shock" if nm == "pina" else "nervioso", 0, t)
                ctx.restore()
            if te > 1.0:
                texto(ctx, f"CAPÍTULO {ep['capitulo'] + 1} · MAÑANA", 540, 1700, 62, (1, .85, .2), 10)
        # cabecera de serie (gancho de busqueda)
        if t < 3.5 or fn == "final":
            ctx.set_source_rgba(0, 0, 0, .55); rrect(ctx, 170, 120, 740, 120, 30); ctx.fill()
            texto(ctx, "GTA 6... PERO CON FRUTAS", 540, 198, 54, (1, 1, 1), 8)
        texto(ctx, f"CAP. {ep['capitulo']}", 40, 300, 46, (1, .85, .2), 8, centro=False)
        if hablando:
            subtitulo(ctx, hablando, t)
        surf.flush()
        if solo is not None:
            surf.write_to_png(str(out / f"frame_{f:05d}.png"))
        else:
            ff.stdin.write(bytes(surf.get_data()))
        if f % 300 == 0:
            print(f"   {f}/{nframes}", flush=True)
    ff.stdin.close(); ff.wait()
    if solo is not None:
        destino.unlink(missing_ok=True)
    # texto para publicar
    (out / "textos.txt").write_text(
        f"{ep['serie']} · Capítulo {ep['capitulo']}: {ep['titulo']} 🍍🍓🍌\n"
        "GTA 6... pero con frutas. ¿Fresa lo traicionó por amor o por dinero? 👇\n"
        "#gta6 #frutinovelas #frutas #gta #serie\n", encoding="utf-8")
    print(f"Listo: {destino}", flush=True)


if __name__ == "__main__":
    main()
