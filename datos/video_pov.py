# -*- coding: utf-8 -*-
"""Arma el video POV animado a pantalla completa: clips de Kaggle, voz, subtítulos, etiqueta POV y tarjeta final A/B."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf

from video_datos import AMARILLO, FPS, H, W, capa, cartel, fuente, lineas, pega, rrect, subtitulo, texto_borde, tiempos, voz

SUB_Y = 1290


def cuadros(e):
    """Cuadros del clip a pantalla completa. Si falta el clip, la imagen con un acercamiento."""
    if e.get("clip"):
        v = cv2.VideoCapture(e["clip"]); out = []
        while True:
            ok, f = v.read()
            if not ok:
                break
            out.append(f)
        if len(out) > 20:
            return out
    return [cv2.imread(e["foto"])] if e.get("foto") else None


def llena(f, z=1.0):
    h, w = f.shape[:2]; k = max(W/w, H/h)*z
    return cv2.warpAffine(f, np.float32([[k, 0, W/2 - w*k/2], [0, k, H/2 - h*k/2]]), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def tarjeta(a, b):
    def p(c):
        for i, (l, t, col) in enumerate((("A", a, (.12, .45, .95)), ("B", b, (.93, .22, .28)))):
            y = 10 + i*170
            rrect(c, 110, y, 860, 146, 30); c.set_source_rgba(.05, .05, .08, .88); c.fill()
            rrect(c, 110, y, 146, 146, 30); c.set_source_rgb(*col); c.fill()
            fuente(c, 92); c.set_source_rgb(1, 1, 1); x = c.text_extents(l)[4]; c.move_to(183 - x/2, y + 106); c.show_text(l)
            size = 60; fuente(c, size)
            while c.text_extents(t)[4] > 660:
                size -= 2; fuente(c, size)
            c.move_to(290, y + 94); c.show_text(t)
    return capa(360, p)


def titulo(texto):
    def p(c):
        fuente(c, 66); ls = lineas(c, texto.split(), 940, 20)[:3]
        for i, l in enumerate(ls):
            s = " ".join(l); texto_borde(c, s, W/2 - c.text_extents(s)[4]/2, 76 + i*84, (1, 1, 1) if i else AMARILLO, 14)
    return capa(290, p)


def main(g, salida):
    esc = g["escenas"]; audio, sr = voz(esc)
    dur = len(audio)/sr
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "promotor"))
    import video as V
    mus = np.asarray(V.musica(dur, sr), np.float32)[:len(audio)]
    mus = np.pad(mus, (0, len(audio)-len(mus)))*(.09/max(1e-6, float(np.abs(mus).max())))
    wav = tempfile.mktemp(suffix=".wav")
    sf.write(wav, np.clip(audio*(.85/max(1e-6, float(np.abs(audio).max()))) + mus, -.98, .98), sr)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", wav, "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "10M", "-bufsize", "20M",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", salida], stdin=subprocess.PIPE)
    tit, fin, n, acc, previo = titulo(g["gancho"]), tarjeta(g["opcion_a"], g["opcion_b"]), 0, 0.0, None
    for ie, e in enumerate(esc):
        cs = cuadros(e) or previo; previo = cs; pal = tiempos(e); iw, sub = -1, None
        ult = None; total = int(round((acc + e["dur"])*FPS)) - n; t0 = n/FPS
        for k in range(total):
            t = n/FPS - t0
            # velocidad natural (24 cuadros/s); si la frase dura más que el clip, se estira para que nunca quede congelado
            pos = k/max(1, total-1)*(len(cs)-1) if total/FPS > len(cs)/24 else k/FPS*24
            i = min(len(cs)-1, int(pos)); z = 1.0 + (.10*k/max(1, total-1) if len(cs) < 20 else 0) + .06*max(0, 1 - t/.15)*bool(ie)
            if ult is None or ult[0] != (i, round(z, 4)):
                ult = ((i, round(z, 4)), llena(cs[i], z))
            fr = ult[1].copy()
            while iw+1 < len(pal) and pal[iw+1][0] <= t + 1e-6:
                iw += 1; sub = subtitulo(pal[iw][1], pal[iw][2])
            if n/FPS < max(3.5, esc[0]["dur"]):
                pega(fr, tit, 190)
            if ie == len(esc)-1:
                pega(fr, fin, 420)
            pega(fr, sub, SUB_Y)
            ff.stdin.write(fr.tobytes()); n += 1
        acc += e["dur"]
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg falló")
    os.unlink(wav)
    return dur
