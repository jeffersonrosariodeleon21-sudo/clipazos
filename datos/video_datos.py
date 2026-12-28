# -*- coding: utf-8 -*-
"""Video vertical de datos curiosos: fotos reales con movimiento, voz gratis (Kokoro), subtítulos y música suave.
Uso: python3 video_datos.py guion.json salida.mp4  (las escenas llevan "texto", "rutas" y "grande")"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import cairocffi as cairo
import cv2
import numpy as np
import soundfile as sf

W, H, FPS = 1080, 1920, 30
CX, CY, CW, CH = 40, 330, 1000, 1010          # marco de la foto
SUB_Y = 1440                                   # subtítulos, por encima de los botones de TikTok
FONT, AMARILLO = "Inter", (1.0, .82, .12)
MODELO = os.environ.get("KOKORO_DIR", "/root/kokoro")


def rrect(c, x, y, w, h, r):
    c.new_sub_path()
    for cx, cy, a in ((x+w-r, y+r, -90), (x+w-r, y+h-r, 0), (x+r, y+h-r, 90), (x+r, y+r, 180)):
        c.arc(cx, cy, r, math.radians(a), math.radians(a+90))
    c.close_path()


def fuente(c, size):
    c.select_font_face(FONT, 0, 1)
    c.set_font_size(size)


def lineas(c, palabras, ancho, esp):
    out, cur, w = [], [], 0
    for p in palabras:
        a = c.text_extents(p)[4]
        if cur and w + esp + a > ancho:
            out.append(cur); cur, w = [], 0
        w += (esp if cur else 0) + a
        cur.append(p)
    return out + ([cur] if cur else [])


def capa(alto, pinta):
    """Dibuja una vez en una capa transparente; devuelve (bgr, alfa) para mezclarla rápido en cada cuadro."""
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, alto)
    pinta(cairo.Context(s)); s.flush()
    a = np.ndarray((alto, W, 4), np.uint8, s.get_data()).copy()
    return a[:, :, :3], cv2.merge([255 - a[:, :, 3]]*3)


def pega(fr, cp, y):
    bgr, inv = cp
    z = fr[y:y+bgr.shape[0]]
    cv2.add(cv2.multiply(z, inv, scale=1/255), bgr, dst=z)


def texto_borde(c, s, x, y, col, borde=12):
    c.move_to(x, y); c.text_path(s)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_source_rgba(0, 0, 0, .92); c.set_line_width(borde); c.stroke_preserve()
    c.set_source_rgb(*col); c.fill()


def subtitulo(grupo, activa):
    def p(c):
        fuente(c, 74); esp = 22
        limp = [x.replace("*", "") for x in grupo]
        ls, k = lineas(c, limp, 960, esp), 0
        for i, l in enumerate(ls):
            tot = sum(c.text_extents(q)[4] for q in l) + esp*(len(l)-1)
            x = W/2 - tot/2
            for q in l:
                texto_borde(c, q, x, 86 + i*92, AMARILLO if k == activa or grupo[k].startswith("*") else (1, 1, 1))
                x += c.text_extents(q)[4] + esp; k += 1
    return capa(210, p)


def cartel(texto):
    def p(c):
        fuente(c, 62)
        ls = lineas(c, texto.upper().split(), 900, 18)[:2]
        for i, l in enumerate(ls):
            s = " ".join(l); a = c.text_extents(s)[4]
            rrect(c, W/2 - a/2 - 30, 6 + i*94, a + 60, 88, 14); c.set_source_rgb(*AMARILLO); c.fill()
            c.set_source_rgb(.06, .06, .08); c.move_to(W/2 - a/2, 72 + i*94); c.show_text(s)
    return capa(200, p)


def gigante(texto):
    def p(c):
        size = 230; fuente(c, size)
        a = c.text_extents(texto)[4]
        if a > 900:
            size = size*900/a; fuente(c, size); a = 900
        texto_borde(c, texto, W/2 - a/2, 240, (1, 1, 1), 22)
    return capa(320, p)


MARCO = None


def marco():
    global MARCO
    if MARCO is None:
        s = cairo.ImageSurface(cairo.FORMAT_A8, CW, CH); c = cairo.Context(s)
        rrect(c, 0, 0, CW, CH, 36); c.set_source_rgba(1, 1, 1, 1); c.fill(); s.flush()
        m = np.ndarray((CH, s.get_stride()), np.uint8, s.get_data())[:, :CW].copy()
        MARCO = (cv2.merge([m]*3), cv2.merge([255-m]*3))
    return MARCO


class Foto:
    def __init__(self, ruta, n):
        im = cv2.imread(ruta, cv2.IMREAD_COLOR)
        if im is None:
            raise ValueError(f"no pude abrir {ruta}")
        h, w = im.shape[:2]; self.n = n
        k = max(W/w, H/h); peq = cv2.resize(im, (int(w*k/4)+2, int(h*k/4)+2), interpolation=cv2.INTER_AREA)
        y0, x0 = (peq.shape[0]-H//4)//2, (peq.shape[1]-W//4)//2
        f = cv2.GaussianBlur(peq[y0:y0+H//4, x0:x0+W//4], (0, 0), 14)
        self.fondo = cv2.convertScaleAbs(cv2.resize(f, (W, H), interpolation=cv2.INTER_LINEAR), alpha=.42)
        # se guarda la foto a 1.3x del marco para que el zoom no la pixele
        k = max(CW/w, CH/h)*1.3
        self.im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)

    def cuadro(self, s, golpe):
        """s: avance 0-1. Alterna acercar, alejar y recorrer la foto a lo ancho."""
        h, w = self.im.shape[:2]; m = self.n % 3
        z = (1.02 + .14*s) if m == 0 else (1.16 - .14*s) if m == 1 else 1.08
        z = (z + .10*golpe)/1.3
        libre = max(0, w*z - CW)
        dx = {0: 0, 1: 0, 2: (s-.5)*.7}[m]*libre
        x = CW/2 - w*z/2 - dx; y = CH*.5 - h*z*.5
        if h*z > CH*1.05:                       # fotos altas: un poco más arriba (ahí suelen estar las caras)
            y = max(CH - h*z, min(0, CH*.5 - h*z*.42))
        fr = self.fondo.copy()
        t = cv2.warpAffine(self.im, np.float32([[z, 0, x], [0, z, y]]), (CW, CH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        a, inv = marco(); r = fr[CY:CY+CH, CX:CX+CW]
        cv2.add(cv2.multiply(t, a, scale=1/255), cv2.multiply(r, inv, scale=1/255), dst=r)
        return fr


def grupos(texto):
    out, cur = [], []
    for p in texto.split():
        cur.append(p)
        if len(cur) == 4 or re.search(r"[,.?!:;…]$", p.strip("*")):
            out.append(cur); cur = []
    return out + ([cur] if cur else [])


def voz(escenas):
    from kokoro_onnx import Kokoro
    tts = Kokoro(f"{MODELO}/kokoro.onnx", f"{MODELO}/voices.bin"); partes, sr = [], 24000
    for e in escenas:
        a, sr = tts.create(e["texto"].replace("*", ""), voice="em_alex", speed=1.12, lang="es")
        fuerte = np.where(np.abs(a) > .01)[0]
        if len(fuerte):
            a = a[max(0, fuerte[0]-int(.03*sr)):fuerte[-1]+int(.08*sr)]
        e["habla"] = len(a)/sr
        a = np.concatenate([a, np.zeros(int(sr*.14), np.float32)])
        partes.append(a); e["dur"] = len(a)/sr
    return np.concatenate(partes), sr


def tiempos(e):
    """Momento de cada palabra: proporcional a sus letras, con pausa en los signos."""
    gs = grupos(e["texto"]); peso = [[len(p.strip("*,.")) + 2 + (4 if re.search(r"[,.?!:;…]\*?$", p) else 0) for p in g] for g in gs]
    tot, acc, out = sum(map(sum, peso)), 0, []
    for g, ps in zip(gs, peso):
        for i, p in enumerate(ps):
            out.append((acc/tot*e["habla"], g, i)); acc += p
    return out


def main(g, salida):
    esc = g["escenas"]; audio, sr = voz(esc)
    dur = len(audio)/sr
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "promotor"))
    import video as V
    mus = np.asarray(V.musica(dur, sr), np.float32)[:len(audio)]
    mus = np.pad(mus, (0, len(audio)-len(mus))) * (.10/max(1e-6, float(np.abs(mus).max())))
    mezcla = audio*(.85/max(1e-6, float(np.abs(audio).max()))) + mus
    wav = tempfile.mktemp(suffix=".wav"); sf.write(wav, np.clip(mezcla, -.98, .98), sr)
    # planos: cada foto dura como mucho media escena, así la imagen cambia cada 2-3 segundos
    planos, t0, previa = [], 0.0, None
    todas = [r for e in esc for r in e.get("rutas", [])]
    for e in esc:
        rs = e.get("rutas") or [next((r for r in todas if r != previa), todas[0])]
        if len(rs) == 1 and e["dur"] > 3.6:
            rs = rs*2
        for i, r in enumerate(rs):
            planos.append((t0 + e["dur"]*i/len(rs), r)); previa = r
        t0 += e["dur"]
    pal, acc = [], 0.0
    for e in esc:
        pal += [(acc+t, gr, i) for t, gr, i in tiempos(e)]; e["t0"] = acc; acc += e["dur"]
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", wav, "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", salida], stdin=subprocess.PIPE)
    gancho, foto, ip, iw, ie, sub, big = cartel(g.get("gancho") or g["titulo"]), None, -1, -1, -1, None, None
    for n in range(int(dur*FPS)):
        t = n/FPS
        while ip+1 < len(planos) and planos[ip+1][0] <= t + 1e-6:
            ip += 1; foto = Foto(planos[ip][1], ip)
        while iw+1 < len(pal) and pal[iw+1][0] <= t + 1e-6:
            iw += 1; sub = subtitulo(pal[iw][1], pal[iw][2])
        while ie+1 < len(esc) and esc[ie+1]["t0"] <= t + 1e-6:
            ie += 1; big = gigante(str(esc[ie]["grande"])) if esc[ie].get("grande") else None
        ini = planos[ip][0]; fin = planos[ip+1][0] if ip+1 < len(planos) else dur
        fr = foto.cuadro((t-ini)/max(.1, fin-ini), max(0, 1-(t-ini)/.18) if ip else 0)
        if big and t - esc[ie]["t0"] > .25:
            pega(fr, big, CY + 640)
        if t < max(3.2, esc[0]["dur"]):
            pega(fr, gancho, 130)
        pega(fr, sub, SUB_Y - 60)
        ff.stdin.write(fr.tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg falló")
    os.unlink(wav)
    return dur


if __name__ == "__main__":
    print(main(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]))
