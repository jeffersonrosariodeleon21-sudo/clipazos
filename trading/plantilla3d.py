#!/usr/bin/env python3
"""Plantilla 3D cinematográfica para videos de trading (estilo oscuro profesional con variaciones aleatorias).
Uso: python3 plantilla3d.py guion.json salida.mp4
Escenas: monitor, tunel, versus, servidor, orden, grande.  *palabra* = resaltada.
"""
import json, sys, math, re, random, subprocess, os
import numpy as np, cv2, soundfile as sf, cairocffi as cairo
from kokoro_onnx import Kokoro

S = 1.5
W, H, FPS = 1080, 1920, 30
F, CY, FLOOR, RS = 1000.0, 700.0, 330.0, 2.6   # cámara, horizonte, piso, escala de render
FONT, HANDLE = "Inter", "@themarketrecap0"
PRON = {"spread": "espred", "trading": "tréidin", "Candle King": "Kándol King", "Nasdaq": "Násdak",
        "Nvidia": "Envídia", "Apple": "Ápol", "DoorDash": "Dor Dash", "S&P 500": "ese and pi quinientos",
        "S&P": "ese and pi", "EUR/USD": "euro dólar", "SpaceX": "Spéis Ex", "Dow Jones": "Dau Yons", "%": " por ciento"}
MODELO = os.environ.get("KOKORO_DIR", "/home/claude/kk")
ease = lambda t: 1 - (1 - max(0., min(1., t))) ** 3

# Paletas de colores oscuros profesionales (variaciones)
PALETAS = [
    {"bg": (.035, .035, .04), "glass_bg": (.13, .14, .18), "glass_edge": (.55, .65, 1), "accent": (.2, .45, .95), "bull": (.03, .6, .51), "bear": (.95, .21, .27)},
    {"bg": (.03, .035, .05), "glass_bg": (.11, .13, .19), "glass_edge": (.3, .75, .9), "accent": (.1, .6, .85), "bull": (.05, .65, .55), "bear": (.92, .25, .3)},
    {"bg": (.035, .03, .04), "glass_bg": (.16, .12, .18), "glass_edge": (.8, .5, .9), "accent": (.7, .25, .85), "bull": (.04, .6, .45), "bear": (.98, .22, .28)},
    {"bg": (.03, .04, .035), "glass_bg": (.11, .17, .13), "glass_edge": (.4, .85, .5), "accent": (.2, .7, .45), "bull": (.02, .7, .5), "bear": (.96, .2, .25)},
    {"bg": (.04, .035, .03), "glass_bg": (.18, .14, .11), "glass_edge": (.9, .65, .3), "accent": (.9, .5, .15), "bull": (.03, .6, .51), "bear": (.95, .21, .27)},
]

# Estilos de gráficos / visuales en monitor
TIPOS_GRAFICO = ["velas", "linea", "area"]

PAL = PALETAS[0]
ESTILO_GRAF = "velas"
ANGULO_CAM = 0
TRANSICION_TIPO = "fade"

# ---------------- utilidades de dibujo ----------------
def rrect(c, x, y, w, h, r):
    c.new_sub_path(); c.arc(x+w-r, y+r, r, -math.pi/2, 0); c.arc(x+w-r, y+h-r, r, 0, math.pi/2)
    c.arc(x+r, y+h-r, r, math.pi/2, math.pi); c.arc(x+r, y+r, r, math.pi, 3*math.pi/2); c.close_path()

def txt(c, s, x, y, size, rgb=(1,1,1), bold=False, align="l", a=1):
    c.select_font_face(FONT, 0, 1 if bold else 0); c.set_font_size(size)
    e = c.text_extents(s); xx = x - (e[4]/2 if align == "c" else e[4] if align == "r" else 0)
    c.set_source_rgba(*rgb, a); c.move_to(xx, y); c.show_text(s); return e[4]

def capa(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w*RS), int(h*RS)); c = cairo.Context(s); c.scale(RS, RS); return s, c

def a_np(s):
    s.flush(); return np.ndarray((s.get_height(), s.get_width(), 4), np.uint8, s.get_data()).copy()

# ---------------- pantallas (estilo programa real) ----------------
def velas(c, x, y, w, h, n=56, seed=3, tend=0.05, vol=True, ohlc=None):
    rnd = random.Random(seed); p = 100; vs = []
    if ohlc:  # velas reales: [[o,h,l,c,vol_normalizado],...]
        vs = [tuple(v[:4]) + ((v[4] if len(v) > 4 else .5),) for v in ohlc[-70:]]; n = len(vs)
    for i in range(0 if ohlc else n):
        o = p; p += rnd.gauss(tend, 1.2); vs.append((o, max(o, p)+abs(rnd.gauss(0, .7)), min(o, p)-abs(rnd.gauss(0, .7)), p, rnd.random()))
    mn = min(v[2] for v in vs); mx = max(v[1] for v in vs); sx = w/n
    Y = lambda v: y + h*.82 - (v-mn)/(mx-mn)*h*.8
    
    bull_col, bear_col = PAL["bull"], PAL["bear"]
    if ESTILO_GRAF == "linea":
        c.set_source_rgb(*PAL["accent"]); c.set_line_width(2.5)
        for i, (o, hi, lo, cl, vv) in enumerate(vs):
            cx = x + i*sx + sx/2; cy = Y(cl)
            if i == 0: c.move_to(cx, cy)
            else: c.line_to(cx, cy)
        c.stroke()
    elif ESTILO_GRAF == "area":
        c.set_source_rgba(*PAL["accent"], .25)
        c.move_to(x + sx/2, y + h); c.line_to(x + sx/2, Y(vs[0][3]))
        for i, (o, hi, lo, cl, vv) in enumerate(vs):
            cx = x + i*sx + sx/2; c.line_to(cx, Y(cl))
        c.line_to(x + (n-1)*sx + sx/2, y + h); c.close_path(); c.fill()
        c.set_source_rgb(*PAL["accent"]); c.set_line_width(2)
        for i, (o, hi, lo, cl, vv) in enumerate(vs):
            cx = x + i*sx + sx/2; cy = Y(cl)
            if i == 0: c.move_to(cx, cy)
            else: c.line_to(cx, cy)
        c.stroke()
    else: # velas tradicionales
        for i, (o, hi, lo, cl, vv) in enumerate(vs):
            col = bull_col if cl >= o else bear_col; cx = x + i*sx + sx/2
            if vol:
                c.set_source_rgba(*col, .35); c.rectangle(cx-sx*.35, y+h-vv*h*.14, sx*.7, vv*h*.14); c.fill()
            c.set_source_rgb(*col); c.set_line_width(1); c.move_to(cx, Y(hi)); c.line_to(cx, Y(lo)); c.stroke()
            c.rectangle(cx-sx*.33, Y(max(o, cl)), sx*.66, max(1.2, abs(Y(o)-Y(cl)))); c.fill()
    return Y(vs[-1][3])

def pantalla_tv(c, x, y, w, h, e):
    """Ventana tipo TradingView, tema oscuro."""
    c.set_source_rgb(.075, .086, .11); c.rectangle(x, y, w, h); c.fill()
    c.set_source_rgb(.11, .12, .15); c.rectangle(x, y, w, 30); c.fill(); c.rectangle(x, y+30, 34, h-30); c.fill()
    txt(c, e.get("simbolo", "EURUSD"), x+46, y+20, 13, (1, 1, 1), True)
    for i, t in enumerate(["1H", "4H", "D", "Indicadores", "Alertas"]): txt(c, t, x+150+i*58, y+20, 11, (.65, .67, .72))
    for i in range(7):
        rrect(c, x+9, y+44+i*34, 16, 16, 3); c.set_source_rgba(.6, .62, .68, .5); c.set_line_width(1.2); c.stroke()
    c.set_source_rgba(1, 1, 1, .05); c.set_line_width(1)
    for k in range(1, 8): c.move_to(x+34, y+30+k*(h-50)/8); c.line_to(x+w-60, y+30+k*(h-50)/8); c.stroke()
    for k in range(1, 9): c.move_to(x+34+k*(w-94)/9, y+30); c.line_to(x+34+k*(w-94)/9, y+h-20); c.stroke()
    yl = velas(c, x+44, y+40, w-114, h-70, seed=e.get("seed", 3), tend=e.get("tendencia", 0.05), ohlc=e.get("ohlc"))
    c.set_source_rgba(*PAL["accent"], .7); c.set_dash([3, 3]); c.move_to(x+34, yl); c.line_to(x+w-60, yl); c.stroke(); c.set_dash([])
    if e.get("ohlc"):
        mx = max(v[1] for v in e["ohlc"][-70:]); mn = min(v[2] for v in e["ohlc"][-70:])
        for k in range(8): txt(c, fmt(mx-(mx-mn)*k/7), x+w-54, y+46+k*(h-60)/8, 9.5, (.6, .62, .68))
    else:
        for k in range(8): txt(c, f"{1.1450-k*0.0012:.4f}", x+w-54, y+46+k*(h-60)/8, 9.5, (.6, .62, .68))
    rrect(c, x+w-58, yl-9, 54, 18, 2); c.set_source_rgb(*PAL["accent"]); c.fill()
    txt(c, e.get("precio", "1.1400"), x+w-31, yl+4, 10, (1, 1, 1), True, "c")

def ventana_orden(c, x, y, e, glow=None):
    """Ventana de orden tipo MetaTrader (clara, como en el video de referencia)."""
    w, h = 460, 330
    rrect(c, x, y, w, h, 8); c.set_source_rgb(.97, .97, .98); c.fill()
    c.set_source_rgb(.92, .92, .94); rrect(c, x, y, w, 30, 8); c.fill()
    txt(c, "Orden: " + e.get("simbolo", "EURUSD") + ", Euro vs Dólar", x+14, y+20, 12, (.2, .2, .25))
    c.set_source_rgb(.94, .94, .96); c.rectangle(x, y+30, 130, h-30); c.fill()
    for i, t in enumerate(["Ejecución", "Orden límite", "Stop", "Un clic", "Gráfico", "Profundidad"]):
        txt(c, t, x+16, y+58+i*26, 11.5, (.3, .3, .36) if i else (.1, .3, .8), i == 0)
    for i, (k, v) in enumerate([("Símbolo", e.get("simbolo", "EURUSD")), ("Volumen", e.get("volumen", "0.10")),
                                ("Stop Loss", "0.00000"), ("Take Profit", "0.00000")]):
        txt(c, k, x+146, y+60+i*28, 11.5, (.45, .45, .5))
        rrect(c, x+236, y+46+i*28, 200, 20, 3); c.set_source_rgb(1, 1, 1); c.fill_preserve(); c.set_source_rgb(.82, .82, .86); c.set_line_width(1); c.stroke()
        txt(c, v, x+244, y+60+i*28, 11.5, (.15, .15, .2))
    bid, ask = e.get("bid", "1.1395"), e.get("ask", "1.1400")
    txt(c, bid + " / " + ask, x+295, y+218, 30, (.08, .08, .12), True, "c")
    for j, (lab, col) in enumerate([("Vender", PAL["bear"]), ("Comprar", PAL["accent"])]):
        bx = x+146 + j*152; rrect(c, bx, y+262, 142, 38, 5); c.set_source_rgb(*col); c.fill()
        txt(c, lab, bx+71, y+286, 15, (1, 1, 1), True, "c")
        if glow == lab:
            rrect(c, bx-5, y+257, 152, 48, 8); c.set_source_rgba(*col, 1); c.set_line_width(3); c.stroke()
    if e.get("spread"):
        c.set_source_rgb(1, .78, .15); c.set_line_width(2.5)
        c.move_to(x+190, y+232); c.line_to(x+190, y+242); c.line_to(x+400, y+242); c.line_to(x+400, y+232); c.stroke()
    return w, h

def fmt(v):
    return f"{v:.4f}" if v < 10 else f"{v:.2f}" if v < 10000 else f"{v:,.0f}"

def envolver(c, s, size, ancho, bold=True):
    c.select_font_face(FONT, 0, 1 if bold else 0); c.set_font_size(size); lineas, cur = [], ""
    for w in s.split():
        t = (cur + " " + w).strip()
        if c.text_extents(t)[4] > ancho and cur: lineas.append(cur); cur = w
        else: cur = t
    return lineas + ([cur] if cur else [])

def vidrio(c, w, h, col=None):
    if col is None: col = PAL["glass_edge"]
    rrect(c, 0, 0, w, h, 18); g = cairo.LinearGradient(0, 0, 0, h)
    gb = PAL["glass_bg"]
    g.add_color_stop_rgba(0, gb[0]*1.1, gb[1]*1.1, gb[2]*1.1, .96); g.add_color_stop_rgba(1, gb[0], gb[1], gb[2], .96); c.set_source(g); c.fill()
    rrect(c, 1, 1, w-2, h-2, 18); c.set_source_rgba(*col, .45); c.set_line_width(1.6); c.stroke()

def o_barras(e):
    bs = e.get("barras", [])[:7]; h = 110 + 74*len(bs); s, c = capa(620, h); vidrio(c, 620, h)
    txt(c, e.get("titulo", "La semana"), 32, 58, 26, (1, 1, 1), True)
    mx = max([abs(b["cambio"]) for b in bs] + [.5])
    for i, b in enumerate(bs):
        y = 100 + i*74; v = b["cambio"]; col = PAL["bull"] if v >= 0 else PAL["bear"]
        txt(c, b["nombre"], 32, y+30, 19, (.88, .9, .95), True)
        rrect(c, 230, y+10, 270, 28, 6); c.set_source_rgba(1, 1, 1, .05); c.fill()
        rrect(c, 230, y+10, max(8, 270*abs(v)/mx), 28, 6); c.set_source_rgb(*col); c.fill()
        txt(c, f"{'+' if v >= 0 else ''}{v:.1f}%", 590, y+31, 19, col, True, "r")
    return s

def o_calendario(e):
    fs = e.get("filas", [])[:4]; h = 110 + 96*len(fs); s, c = capa(620, h); vidrio(c, 620, h, (1, .78, .2))
    txt(c, e.get("titulo", "Esta semana"), 32, 58, 26, (1, 1, 1), True)
    for i, f in enumerate(fs):
        y = 92 + i*96; rrect(c, 24, y, 572, 82, 12); c.set_source_rgba(1, 1, 1, .05); c.fill()
        rrect(c, 36, y+12, 110, 58, 10); c.set_source_rgba(1, .78, .2, .18); c.fill()
        txt(c, f.get("dia", ""), 91, y+38, 18, (1, .82, .3), True, "c"); txt(c, f.get("hora", ""), 91, y+60, 13, (.85, .85, .9), False, "c")
        ls = envolver(c, f.get("evento", ""), 19, 420)[:2]
        for k, l in enumerate(ls): txt(c, l, 166, y+(36 if len(ls) > 1 else 48)+k*26, 19, (1, 1, 1), True)
    return s

def o_titular(e):
    s0, c0 = capa(10, 10); ls = envolver(c0, e.get("titular", ""), 34, 540)[:5]
    h = 150 + 46*len(ls) + 40; s, c = capa(620, h); vidrio(c, 620, h, (.95, .3, .35))
    rrect(c, 32, 30, 150, 34, 17); c.set_source_rgb(.93, .2, .26); c.fill()
    txt(c, e.get("etiqueta", "ÚLTIMA HORA"), 107, 53, 14, (1, 1, 1), True, "c")
    for k, l in enumerate(ls): txt(c, l, 32, 120+k*46, 34, (1, 1, 1), True)
    if e.get("fuente"): txt(c, "Fuente: " + e["fuente"], 32, h-34, 15, (.65, .67, .72))
    return s

# ---------------- objetos de cada escena ----------------
def o_monitor(e):
    s, c = capa(640, 430)
    rrect(c, 0, 0, 640, 400, 10); c.set_source_rgb(.06, .06, .07); c.fill()
    g = cairo.LinearGradient(0, 0, 640, 400); g.add_color_stop_rgba(0, 1, 1, 1, .1); g.add_color_stop_rgba(1, 1, 1, 1, 0)
    rrect(c, 0, 0, 640, 400, 10); c.set_source(g); c.set_line_width(2); c.stroke()
    pantalla_tv(c, 14, 14, 612, 372, e)
    g = cairo.LinearGradient(0, 0, 640, 400); g.add_color_stop_rgba(0, 1, 1, 1, .07); g.add_color_stop_rgba(.4, 1, 1, 1, 0)
    c.set_source(g); c.rectangle(14, 14, 612, 372); c.fill()   # brillo del vidrio
    return s, 18

def o_orden(e):
    s, c = capa(480, 350); ventana_orden(c, 10, 10, e, e.get("brillo")); return s, 0

def o_tarjeta(quien, accion, col, pie=""):
    s, c = capa(300, 360)
    rrect(c, 0, 0, 300, 360, 16); c.set_source_rgba(*[v*.25 for v in col], .95); c.fill()
    rrect(c, 1, 1, 298, 358, 16); c.set_source_rgba(*col, .9); c.set_line_width(2); c.stroke()
    txt(c, quien, 150, 120, 44, (1, 1, 1), True, "c")
    rrect(c, 30, 160, 240, 2, 1); c.set_source_rgba(1, 1, 1, .15); c.fill()
    txt(c, accion, 150, 205, 22, col, True, "c")
    if pie: txt(c, pie, 150, 300, 14, (.7, .72, .78), False, "c")
    return s

def o_servidor(e):
    s, c = capa(380, 560)
    rrect(c, 0, 0, 380, 560, 6); c.set_source_rgb(.09, .09, .1); c.fill()
    rnd = random.Random(7)
    for i in range(10):
        y = 18 + i*53; rrect(c, 14, y, 352, 45, 3); c.set_source_rgb(.15, .15, .17); c.fill()
        for k in range(12):
            c.set_source_rgb(.06, .06, .07); c.rectangle(80+k*22, y+12, 16, 12); c.fill()
        for k in range(3):
            on = rnd.random() > .3; c.set_source_rgb(*((.2, .9, .4) if on else (1, .6, .1)))
            c.arc(30+k*14, y+22, 3, 0, 2*math.pi); c.fill()
    txt(c, e.get("etiqueta", "BRÓKER"), 190, 548, 12, (.8, .8, .85), True, "c")
    return s, 60

def o_grande(e):
    s, c = capa(680, 260)
    txt(c, e.get("grande", "SPREAD"), 340, 150, e.get("tam", 120), (1, 1, 1), True, "c")
    if e.get("sub"): txt(c, e["sub"], 340, 215, 30, PAL["accent"], True, "c")
    return s

# ---------------- motor 3D ----------------
def proy(P):
    return (W/2 + S*F*P[0]/P[2], S*CY + S*F*P[1]/P[2])

def esquinas(w, h, pose, z_extra=0.0, refl=False):
    x, y, z, ry, rx = pose; ry, rx = math.radians(ry + ANGULO_CAM), math.radians(rx)
    out = []
    for (u, v) in [(-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)]:
        X, Y, Z = u, v, z_extra
        Y, Z = Y*math.cos(rx) - Z*math.sin(rx), Y*math.sin(rx) + Z*math.cos(rx)
        X, Z = X*math.cos(ry) + Z*math.sin(ry), -X*math.sin(ry) + Z*math.cos(ry)
        P = [X+x, Y+y, Z+z]
        if refl: P[1] = 2*FLOOR - P[1]
        out.append(P)
    return out

def compone(dst, src, pts):
    if min(p[2] for p in pts) < 60: return
    sh, sw = src.shape[:2]; dp = np.float32([proy(p) for p in pts])
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [sw, 0], [sw, sh], [0, sh]]), dp)
    wp = cv2.warpPerspective(src, M, (W, H), flags=cv2.INTER_LINEAR)
    inv = cv2.merge([255 - wp[:, :, 3]]*4)
    np.copyto(dst, cv2.add(wp, cv2.multiply(dst, inv, scale=1/255)))

class Obj:
    def __init__(self, surf, grosor=0, refl=.28):
        self.img = a_np(surf); h, w = self.img.shape[:2]; self.w, self.h = w/RS, h/RS; self.grosor = grosor
        fade = (np.linspace(0, 1, h)**2.2 * refl)[:, None, None]
        self.ref = (self.img * fade).astype(np.uint8)
    def dibuja(self, dst, pose, sombra=True):
        if sombra:
            cx, cy = proy((pose[0], FLOOR, pose[2])); r = S*F*self.w*.55/pose[2]
            sh = np.zeros_like(dst); cv2.ellipse(sh, (int(cx), int(cy)), (int(r), int(r*.12)), 0, 0, 360, (0, 0, 0, 150), -1, cv2.LINE_AA)
            sh = cv2.GaussianBlur(sh, (0, 0), 21); inv = cv2.merge([255 - sh[:, :, 3]]*4)
            np.copyto(dst, cv2.multiply(dst, inv, scale=1/255))
        compone(dst, self.ref, esquinas(self.w, self.h, pose, refl=True))
        if self.grosor:   # lados del bloque (le da volumen real)
            fr = esquinas(self.w, self.h, pose); bk = esquinas(self.w, self.h, pose, self.grosor)
            for i, tono in [(1, 34), (0, 46), (2, 22), (3, 30)]:
                j = (i+1) % 4; poly = np.int32([proy(fr[i]), proy(fr[j]), proy(bk[j]), proy(bk[i])])
                cv2.fillConvexPoly(dst, poly, (tono, tono, tono+4, 255), cv2.LINE_AA)
        compone(dst, self.img, esquinas(self.w, self.h, pose))

# ---------------- fondos ----------------
def piso(camz=0.0, carretera=False, luz=(1.0, 1.0, 1.0)):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s)
    bg = PAL["bg"]
    c.set_source_rgb(*bg); c.paint()
    g = cairo.RadialGradient(W/2, S*(CY-120), 45, W/2, S*(CY-120), 960)
    ac = PAL["accent"]
    g.add_color_stop_rgba(0, ac[0]*.7, ac[1]*.7, ac[2]*.7, 1); g.add_color_stop_rgba(1, *bg, 0); c.set_source(g); c.paint()
    hy = S*CY  # horizonte
    fl = cairo.LinearGradient(0, hy, 0, H); fl.add_color_stop_rgba(0, bg[0]*1.5, bg[1]*1.5, bg[2]*1.5, 1); fl.add_color_stop_rgba(1, bg[0]*.7, bg[1]*.7, bg[2]*.7, 1)
    c.set_source(fl); c.rectangle(0, hy + S*F*FLOOR/9000, W, H); c.fill()
    c.set_line_width(1.5)
    for i in range(-10, 11):
        x = i*140; p1 = proy((x, FLOOR, 9000)); p2 = proy((x, FLOOR, 150))
        c.set_source_rgba(1, 1, 1, .05); c.move_to(*p1); c.line_to(*p2); c.stroke()
    for n in range(40):
        z = 150 + n*250 - (camz % 250)
        if z < 150: continue
        y = proy((0, FLOOR, z))[1]; c.set_source_rgba(1, 1, 1, .035*min(1, 1800/z)); c.move_to(0, y); c.line_to(W, y); c.stroke()
    if carretera:
        for side in (-1, 1):
            c.set_source_rgba(*ac, .6); c.set_line_width(3)
            c.move_to(*proy((side*420, FLOOR, 9000))); c.line_to(*proy((side*420, FLOOR, 150))); c.stroke()
        for n in range(30):
            z0 = 200 + n*500 - (camz % 500)
            if z0 < 160: continue
            pts = [proy((-14, FLOOR, z0)), proy((14, FLOOR, z0)), proy((14, FLOOR, z0+220)), proy((-14, FLOOR, z0+220))]
            c.set_source_rgba(*ac, .85*min(1, 2500/z0)); c.move_to(*pts[0])
            for p in pts[1:]: c.line_to(*p)
            c.close_path(); c.fill()
    s.flush(); return np.ndarray((H, W, 4), np.uint8, s.get_data()).copy()

def vineta():
    yy, xx = np.mgrid[0:H, 0:W]; d = np.sqrt(((xx-W/2)/(W*.75))**2 + ((yy-H*.5)/(H*.62))**2)
    v = np.clip(1.15 - d**2*.75, .25, 1)
    return cv2.merge([(v*255).astype(np.uint8)]*3 + [np.full((H, W), 255, np.uint8)])

def brillo(fr):
    """Resplandor suave en lo más claro (como luz de pantalla)."""
    p = cv2.resize(fr, (W//4, H//4), interpolation=cv2.INTER_AREA)
    p = cv2.subtract(p, (215, 215, 215, 0)); p = cv2.GaussianBlur(p, (0, 0), 10)
    p = cv2.resize(p, (W, H), interpolation=cv2.INTER_LINEAR); p[:, :, 3] = 0
    return cv2.add(fr, cv2.multiply(p, (1.6, 1.6, 1.6, 0)))

# ---------------- subtítulos ----------------
def trozos(texto):
    out, cur = [], []
    for p in texto.split():
        cur.append(p)
        if len(cur) == 3 or re.search(r"[,.?!:;]$", p.strip("*")): out.append(cur); cur = []
    if cur: out.append(cur)
    return out

def pinta_sub(dst, palabras, t_in, cabecera=""):
    s = cairo.ImageSurface.create_for_data(memoryview(dst).cast("B"), cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s); c.scale(S, S)
    c.set_font_size(44); gap = 13; limp = [p.replace("*", "") for p in palabras]; ws = []
    for p, l in zip(palabras, limp): c.select_font_face(FONT, 0, 1 if p.startswith("*") else 0); ws.append(c.text_extents(l)[4])
    tot = sum(ws) + gap*(len(ws)-1); x = 360 - tot/2; y = 215; a = ease(t_in/.12)
    for p, l, w in zip(palabras, limp, ws):
        key = p.startswith("*")
        if key:
            rrect(c, x-9, y-40, w+18, 56, 3); c.set_source_rgba(*PAL["accent"], .85*a); c.set_line_width(1.6); c.stroke()
            for dx, dy in [(-9, -40), (w+9, 16)]:
                c.arc(x+dx, y+dy, 4.5, 0, 2*math.pi); c.set_source_rgba(1, 1, 1, a); c.fill_preserve()
                c.set_source_rgba(*PAL["accent"], a); c.set_line_width(1.5); c.stroke()
        c.select_font_face(FONT, 0, 1 if key else 0); c.set_font_size(44)
        c.set_source_rgba(1, 1, 1, a) if key else c.set_source_rgba(.6, .6, .64, a)
        c.move_to(x, y + (1-a)*12); c.show_text(l); x += w + gap
    txt(c, HANDLE, 684, 300, 14, (.9, .9, .95), True, "r")
    if cabecera:
        c.select_font_face(FONT, 0, 1); c.set_font_size(15); cw = c.text_extents(cabecera)[4]
        rrect(c, 360-cw/2-16, 92, cw+32, 32, 16); c.set_source_rgba(1, 1, 1, .1); c.fill()
        txt(c, cabecera, 360, 114, 15, (1, 1, 1), True, "c")
    s.flush()

# ---------------- escenas animadas ----------------
def lerp(a, b, t): return [x + (y-x)*t for x, y in zip(a, b)]

def escena(e):
    v = e["visual"]
    if v == "monitor":
        o = Obj(o_monitor(e)[0], 22)
        def f(t, d, dst): o.dibuja(dst, mov(t, d, [60, -20, 2600, -40, 6], [0, -40, 1350, -18, 3], [0, -40, 1200, -8, 2]))
        return f, None
    if v == "tunel":
        o = Obj(o_orden(e)[0], 0)
        def f(t, d, dst):
            k = t/d; o.dibuja(dst, [0, 90 - 40*ease(k), 950 + 4200*k**1.6, -6*math.sin(t*2), 28], sombra=False)
        return f, lambda t, d: piso(camz=t*1400, carretera=True)
    if v == "versus":
        a = Obj(o_tarjeta(e.get("izq", "TÚ"), e.get("izq2", "Compras"), PAL["accent"]), 12)
        b = Obj(o_tarjeta(e.get("der", "BRÓKER"), e.get("der2", "Te vende"), PAL["bear"]), 12)
        def f(t, d, dst):
            k = ease(t/.6); s = t/d
            b.dibuja(dst, [lerp([600], [175], k)[0], 0, 1150 - 60*s, -28 - 6*s, 0])
            a.dibuja(dst, [lerp([-600], [-175], k)[0], 0, 1150 - 60*s, 28 + 6*s, 0])
        return f, None
    if v == "servidor":
        o = Obj(o_servidor(e)[0], 90)
        def f(t, d, dst): o.dibuja(dst, mov(t, d, [-40, 10, 2400, 55, 0], [0, 40, 1250, 32, 0], [0, 40, 1120, 22, 0]))
        return f, None
    if v == "orden":
        o = Obj(o_orden(e)[0], 8)
        def f(t, d, dst): o.dibuja(dst, mov(t, d, [0, 0, 2000, 30, 10], [0, -10, 1000, 12, 4], [0, -10, 900, 4, 2]))
        return f, None
    if v == "grande":
        o = Obj(o_grande(e), 0, .35); img = o.img.copy(); sombra = (img * np.array([.25, .22, .2, 1])).astype(np.uint8)
        def f(t, d, dst):
            p = mov(t, d, [0, 40, 2600, -30, 0], [0, 20, 1050, -14, 0], [0, 20, 980, 10, 0])
            compone(dst, o.ref, esquinas(o.w, o.h, p, refl=True))
            for i in range(14, 0, -1): compone(dst, sombra, esquinas(o.w, o.h, p, i*3.0))  # letras con volumen
            compone(dst, img, esquinas(o.w, o.h, p))
        return f, None
    if v in ("barras", "calendario", "titular"):
        o = Obj({"barras": o_barras, "calendario": o_calendario, "titular": o_titular}[v](e), 10)
        def f(t, d, dst): o.dibuja(dst, mov(t, d, [0, 30, 2300, 28, 8], [0, -10, 1060, 10, 3], [0, -10, 990, 3, 2]))
        return f, None
    raise ValueError(v)

def mov(t, d, A, B, C):
    k = ease(t/.7)
    return lerp(A, B, k) if t < .7 else lerp(B, C, (t-.7)/max(.1, d-.7))

# ---------------- principal ----------------
def main(guion, salida, voz="em_alex"):
    global PAL, ESTILO_GRAF, ANGULO_CAM, TRANSICION_TIPO
    g = json.load(open(guion)); esc = g["escenas"] if isinstance(g, dict) else g
    
    # Cargar historial y elegir estilo no repetido en los últimos 5 videos
    historial_estilos = []
    try:
        est_path = os.path.join(os.path.dirname(guion), "..", "estado", "trading.json")
        if os.path.exists(est_path):
            jdata = json.loads(open(est_path, encoding="utf-8").read())
            historial_estilos = jdata.get("estilos_recientes", [])
    except Exception:
        pass

    # Filtrar paletas, gráficos, ángulos y transiciones para evitar repetición
    pal_idx_disp = [i for i in range(len(PALETAS)) if i not in [h.get("pal") for h in historial_estilos]] or list(range(len(PALETAS)))
    graf_disp = [g for g in TIPOS_GRAFICO if g not in [h.get("graf") for h in historial_estilos]] or TIPOS_GRAFICO
    ang_disp = [a for a in [-15, -8, 0, 8, 15] if a not in [h.get("ang") for h in historial_estilos]] or [-15, -8, 0, 8, 15]
    trans_disp = [tr for tr in ["fade", "blur", "slide"] if tr not in [h.get("trans") for h in historial_estilos]] or ["fade", "blur", "slide"]

    pal_idx = random.choice(pal_idx_disp)
    PAL = PALETAS[pal_idx]
    ESTILO_GRAF = random.choice(graf_disp)
    ANGULO_CAM = random.choice(ang_disp)
    TRANSICION_TIPO = random.choice(trans_disp)

    # OJO: nunca cambiar el orden de las escenas. El guion es una explicación seguida: si se revuelve,
    # el video no se entiende y la gente se va (pasó del 19 al 28 dic 2026). La variedad va en el estilo.

    # Guardar nuevo estilo en historial (máximo 5)
    try:
        if os.path.exists(est_path):
            jdata = json.loads(open(est_path, encoding="utf-8").read())
            rec = jdata.get("estilos_recientes", [])
            rec.append({"pal": pal_idx, "graf": ESTILO_GRAF, "ang": ANGULO_CAM, "trans": TRANSICION_TIPO})
            jdata["estilos_recientes"] = rec[-5:]
            open(est_path, "w", encoding="utf-8").write(json.dumps(jdata, ensure_ascii=False, indent=1))
    except Exception:
        pass

    cab = g.get("cabecera", "") if isinstance(g, dict) else ""; tts = Kokoro(f"{MODELO}/kokoro.onnx", f"{MODELO}/voices.bin")
    audios, sr = [], 24000
    for e in esc:
        dicho = e["texto"].replace("*", "")
        for k, v in PRON.items(): dicho = dicho.replace(k, v)
        a, sr = tts.create(dicho, voice=voz, speed=e.get("vel", 1.1), lang="es")
        a = np.concatenate([a, np.zeros(int(sr*.2), np.float32)]); audios.append(a); e["dur"] = len(a)/sr
        tr = trozos(e["texto"]); pz = [sum(len(p) for p in t)+4 for t in tr]; acc = 0; e["tr"] = []
        for t, p in zip(tr, pz): e["tr"].append((acc, t)); acc += p/sum(pz)*(e["dur"]-.2)
    sf.write("/tmp/voz.wav", np.concatenate(audios), sr)
    base, vin = piso(), vineta(); rnd = np.random.default_rng(1)
    grano = [cv2.merge([rnd.integers(0, 5, (H, W), dtype=np.uint8)]*3 + [np.zeros((H, W), np.uint8)]) for _ in range(4)]
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-i", "/tmp/voz.wav", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-maxrate", "9M", "-bufsize", "18M",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", salida], stdin=subprocess.PIPE)
    n = 0
    for ie, e in enumerate(esc):
        dibuja, fondo = escena(e); d = e["dur"]
        for f in range(int(d*FPS)):
            t = f/FPS; fr = fondo(t, d) if fondo else base.copy()
            dibuja(t, d, fr)
            if f < 7 and ie:   # (la primera escena entra directo: sin cuadro negro de portada) transición de entrada según tipo aleatorio
                if TRANSICION_TIPO == "blur":
                    k = int(60*(1-f/7)) | 1; fr = cv2.blur(fr, (k, 1))
                elif TRANSICION_TIPO == "slide":
                    shift = int((1 - f/7) * W * 0.15)
                    fr = np.roll(fr, shift, axis=1)
                else: # fade
                    alpha = f / 7.0
                    fr = (fr.astype(np.float32) * alpha).astype(np.uint8)
            fr = brillo(fr)
            fr = cv2.multiply(fr, vin, scale=1/255); fr = cv2.add(fr, grano[n % 4]); fr = np.ascontiguousarray(fr)
            cur = [x for x in e["tr"] if x[0] <= t][-1]; pinta_sub(fr, cur[1], t - cur[0], cab)
            ff.stdin.write(fr.tobytes()); n += 1
    ff.stdin.close(); ff.wait()

if __name__ == "__main__": main(sys.argv[1], sys.argv[2])
