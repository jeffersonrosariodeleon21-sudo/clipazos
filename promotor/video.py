#!/usr/bin/env python3
"""Promotor - videos futuristas para JR Web Studio (Instagram @jr_webstudio).

Uso: python3 promotor/video.py guion.json salida.mp4
Estilo: fondo oscuro con rejilla neón, webs de ejemplo flotando en 3D que se "construyen" con un escáner de luz,
teléfono con reservas, lista con checks y cierre con el logo. Voz gratis (Kokoro) en español latino o inglés,
música y efectos hechos con código. No usa Claude.
"""
import json
import math
import os
import random
import re
import subprocess
import sys

import cairocffi as cairo
import cv2
import numpy as np
import soundfile as sf

W, H, FPS = 1080, 1920, 30
MODELO = os.environ.get("KOKORO_DIR", os.path.expanduser("~/kokoro"))
TITULO = "Poppins"      # titulares
UI = "Inter"            # textos de las webs de ejemplo
HANDLE = "@jr_webstudio"
MARCA = "JR WEB STUDIO"
CIAN, VIOLETA, ROSA, VERDE = (0.13, 0.83, 0.93), (0.66, 0.33, 0.97), (0.93, 0.28, 0.60), (0.20, 0.90, 0.55)

# Cómo se debe pronunciar cada cosa (la voz lee esto, la pantalla muestra lo original)
PRON = {
    "es": [(r"JR Web Studio", "Yei Ar Web Estudio"), (r"\bJR\b", "Yei Ar"), (r"WhatsApp", "guatsap"),
           (r"Google", "Gúgol"), (r"Instagram", "Ínstagram"), (r"New Jersey|Nueva Jersey", "Nueva Yérsi"),
           (r"\bDM\b", "mensaje directo"), (r"24/7", "veinticuatro siete"), (r"\bonline\b", "en línea"),
           (r"\bweb\b", "web"), (r"\bapp\b", "ap"), (r"\bSEO\b", "ese e o"), (r"%", " por ciento"),
           (r"@jr_webstudio", "Yei Ar Web Estudio")],
    "en": [(r"24/7", "twenty four seven"), (r"\bDM\b", "D M"), (r"\bSEO\b", "S E O"), (r"%", " percent"),
           (r"@jr_webstudio", "J R Web Studio")],
}
VOCES = {"es": os.environ.get("VOZ_ES", "em_alex"), "en": os.environ.get("VOZ_EN", "am_michael")}
LANG_TTS = {"es": "es-419", "en": "en-us"}   # es-419 = acento latino (sin la "z" de España)

ease = lambda t: 1 - (1 - max(0.0, min(1.0, t))) ** 3
eio = lambda t: 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t)))
lerp = lambda a, b, k: a + (b - a) * k


# ============================================================== dibujo con cairo
def superficie(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w), int(h))
    return s, cairo.Context(s)


def a_np(s):
    s.flush()
    return np.ndarray((s.get_height(), s.get_width(), 4), np.uint8, s.get_data()).copy()  # BGRA premultiplicado


def rrect(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    c.close_path()


def fuente(c, nombre, size, bold=True):
    c.select_font_face(nombre, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)


def t(c, s, x, y, size, rgb=(1, 1, 1), a=1.0, bold=True, align="l", nombre=UI):
    fuente(c, nombre, size, bold)
    e = c.text_extents(s)
    xx = x - (e[4] / 2 if align == "c" else e[4] if align == "r" else 0)
    c.set_source_rgba(*rgb, a)
    c.move_to(xx, y)
    c.show_text(s)
    return e[4]


def degradado(c, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for p, rgb, a in stops:
        g.add_color_stop_rgba(p, *rgb, a)
    return g


def envolver(c, texto, ancho, size, nombre):
    fuente(c, nombre, size)
    lineas, actual = [], ""
    for p in texto.split():
        prueba = (actual + " " + p).strip()
        if c.text_extents(prueba.replace("*", ""))[4] > ancho and actual:
            lineas.append(actual)
            actual = p
        else:
            actual = prueba
    if actual:
        lineas.append(actual)
    return lineas


def resplandor(img, radio=18, fuerza=1.0):
    """Agrega un brillo neón alrededor de lo dibujado (se calcula a 1/4 de tamaño)."""
    h, w = img.shape[:2]
    p = cv2.resize(img, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    p = cv2.GaussianBlur(p, (0, 0), radio / 4)
    g = cv2.resize(p, (w, h), interpolation=cv2.INTER_LINEAR)
    return cv2.addWeighted(img, 1.0, g, fuerza, 0)


def capa_titular(texto, size=96, ancho=940, color=CIAN):
    """Titular con *palabras* resaltadas en neón. Devuelve BGRA premultiplicado."""
    s0, c0 = superficie(10, 10)
    lineas = envolver(c0, texto, ancho, size, TITULO)
    alto = int(len(lineas) * size * 1.18 + 80)
    s, c = superficie(W, alto)
    y = size + 30
    for ln in lineas:
        partes = re.split(r"(\*[^*]+\*)", ln)
        fuente(c, TITULO, size)
        total = sum(c.text_extents(p.replace("*", ""))[4] for p in partes if p)
        x = (W - total) / 2
        for p in partes:
            if not p:
                continue
            res = p.startswith("*")
            p2 = p.replace("*", "")
            if res:
                c.set_source(degradado(c, x, 0, x + c.text_extents(p2)[4], 0, [(0, color, 1), (1, VIOLETA, 1)]))
            else:
                c.set_source_rgba(1, 1, 1, 1)
            c.move_to(x, y)
            c.show_text(p2)
            x += c.text_extents(p2)[4]
        y += size * 1.18
    return resplandor(a_np(s), 22, 0.55)


# ============================================================== webs de ejemplo
def iniciales(nombre):
    return "".join(w[0] for w in nombre.split()[:2]).upper()


def mock_web(neg, lang, ancho=880, alto=1300):
    """Web moderna de ejemplo (ficticia) con estilo futurista."""
    s, c = superficie(ancho, alto)
    col, col2 = neg["color"], neg["color2"]
    rrect(c, 0, 0, ancho, alto, 38)
    c.set_source_rgba(0.04, 0.05, 0.10, 0.97)
    c.fill_preserve()
    c.set_source(degradado(c, 0, 0, ancho, alto, [(0, col, 0.9), (0.5, VIOLETA, 0.5), (1, col2, 0.9)]))
    c.set_line_width(4)
    c.stroke()
    # barra del navegador
    for i, rgb in enumerate([(1, .36, .36), (1, .78, .2), (.3, .85, .4)]):
        c.arc(42 + i * 34, 44, 10, 0, 2 * math.pi)
        c.set_source_rgb(*rgb)
        c.fill()
    rrect(c, 160, 24, ancho - 200, 40, 20)
    c.set_source_rgba(1, 1, 1, 0.08)
    c.fill()
    t(c, neg["dominio"], 186, 52, 22, (1, 1, 1), 0.7, False)
    # menú
    c.arc(70, 130, 28, 0, 2 * math.pi)
    c.set_source(degradado(c, 42, 102, 98, 158, [(0, col, 1), (1, col2, 1)]))
    c.fill()
    t(c, iniciales(neg["nombre"]), 70, 140, 26, (0.02, 0.02, 0.06), 1, True, "c")
    menu = ["Inicio", "Servicios", "Reservar"] if lang == "es" else ["Home", "Services", "Book"]
    if neg.get("real") or len(neg["nombre"]) > 18:  # nombre largo: menú corto para que no se encimen
        menu = menu[1:2]
    t(c, neg["nombre"], 114, 141, 32 if len(neg["nombre"]) <= 18 else 28, (1, 1, 1))
    x = ancho - 40
    for m in reversed(menu):
        x -= t(c, m, -1000, -1000, 22, bold=False) + 26
        t(c, m, x, 140, 22, (1, 1, 1), 0.65, False)
    # hero
    rrect(c, 32, 190, ancho - 64, 470, 30)
    c.set_source(degradado(c, 32, 190, ancho - 32, 660, [(0, col, 0.35), (0.6, VIOLETA, 0.25), (1, col2, 0.35)]))
    c.fill()
    for i in range(7):  # círculos decorativos
        c.arc(ancho - 150 + i * 6, 300 + i * 18, 160 - i * 18, 0, 2 * math.pi)
        c.set_source_rgba(*col2, 0.06)
        c.fill()
    lineas = envolver(c, neg["hero"], ancho - 160, 58, TITULO)
    y = 300
    for ln in lineas[:3]:
        fuente(c, TITULO, 58)
        c.set_source_rgba(1, 1, 1, 1)
        c.move_to(70, y)
        c.show_text(ln)
        y += 68
    t(c, neg["sub"], 70, y + 16, 26, (1, 1, 1), 0.75, False)
    bx, by = 70, y + 54
    boton = neg["boton"]
    bw = t(c, boton, -1000, -1000, 28) + 80
    rrect(c, bx, by, bw, 72, 36)
    c.set_source(degradado(c, bx, by, bx + bw, by, [(0, col, 1), (1, col2, 1)]))
    c.fill()
    t(c, boton, bx + bw / 2, by + 46, 28, (0.02, 0.02, 0.06), 1, True, "c")
    # servicios
    t(c, "Servicios" if lang == "es" else "Services", 40, 730, 34, (1, 1, 1))
    cw = (ancho - 40 * 2 - 30 * 2) / 3
    for i, sv in enumerate(neg["servicios"][:3]):
        x = 40 + i * (cw + 30)
        rrect(c, x, 760, cw, 230, 24)
        c.set_source_rgba(1, 1, 1, 0.06)
        c.fill_preserve()
        c.set_source_rgba(*col, 0.35)
        c.set_line_width(2)
        c.stroke()
        c.arc(x + 50, 820, 30, 0, 2 * math.pi)
        c.set_source(degradado(c, x + 20, 790, x + 80, 850, [(0, col, 1), (1, col2, 1)]))
        c.fill()
        t(c, sv[0].upper(), x + 50, 831, 28, (0.02, 0.02, 0.06), 1, True, "c")
        for j, ln in enumerate(envolver(c, sv, cw - 40, 26, UI)[:2]):
            t(c, ln, x + 22, 900 + j * 32, 26, (1, 1, 1), 0.9)
        rrect(c, x + 22, 958, cw * 0.45, 8, 4)
        c.set_source_rgba(*col2, 0.7)
        c.fill()
    # mapa / horario / whatsapp
    rrect(c, 40, 1030, ancho - 80, 220, 24)
    c.set_source_rgba(1, 1, 1, 0.05)
    c.fill()
    for i in range(9):
        c.move_to(60 + i * 45, 1050)
        c.line_to(40 + i * 60, 1230)
        c.set_source_rgba(*col, 0.12)
        c.set_line_width(2)
        c.stroke()
    c.arc(230, 1130, 18, 0, 2 * math.pi)
    c.set_source_rgb(*ROSA)
    c.fill()
    t(c, ("Contáctanos" if lang == "es" else "Contact us") if neg.get("real") else ("Abierto hoy" if lang == "es" else "Open today"),
      420, 1110, 28, (1, 1, 1))
    t(c, neg["horario"], 420, 1150, 24, (1, 1, 1), 0.7, False)
    rrect(c, 420, 1172, 300, 56, 28)
    c.set_source_rgb(*VERDE)
    c.fill()
    t(c, "WhatsApp", 570, 1209, 24, (0.02, 0.06, 0.03), 1, True, "c")
    return a_np(s)


def mock_viejo(neg, lang, ancho=820, alto=980):
    """Lo de antes: solo una ficha gris sin web, aburrida."""
    s, c = superficie(ancho, alto)
    rrect(c, 0, 0, ancho, alto, 26)
    c.set_source_rgb(0.86, 0.86, 0.86)
    c.fill()
    c.set_source_rgb(0.75, 0.75, 0.75)
    c.rectangle(0, 0, ancho, 90)
    c.fill()
    # Si es un negocio real (caso de éxito), el "antes" no lleva su nombre ni estrellas: nunca lo hacemos ver mal
    viejo = ("Tu negocio" if lang == "es" else "Your business") if neg.get("real") else neg["nombre"]
    t(c, viejo, 40, 60, 40, (0.25, 0.25, 0.25), 1, True, nombre="DejaVu Serif")
    if not neg.get("real"):
        t(c, "★★★☆☆", 40, 150, 40, (0.55, 0.55, 0.55), 1, False, nombre="DejaVu Sans")
    filas = [("Sitio web", "— no disponible —"), ("Reservas", "llame al teléfono"), ("Horario", "¿?"), ("Fotos", "0")] if lang == "es" \
        else [("Website", "— not available —"), ("Booking", "call us"), ("Hours", "?"), ("Photos", "0")]
    y = 260
    for k, v in filas:
        t(c, k, 40, y, 34, (0.35, 0.35, 0.35), 1, True, nombre="DejaVu Serif")
        t(c, v, 360, y, 34, (0.45, 0.45, 0.45), 1, False, nombre="DejaVu Serif")
        c.set_source_rgb(0.78, 0.78, 0.78)
        c.rectangle(40, y + 30, ancho - 80, 2)
        c.fill()
        y += 120
    c.set_source_rgb(0.7, 0.7, 0.7)
    c.rectangle(40, 760, ancho - 80, 170)
    c.fill()
    t(c, "⚠  En construcción  ⚠" if lang == "es" else "⚠  Under construction  ⚠", ancho / 2, 860, 36, (0.4, 0.4, 0.4), 1, True,
      "c", "DejaVu Sans")
    return a_np(s)


def mock_telefono(neg, lang, paso):
    """Teléfono con la pantalla de reservas. paso 0=elegir, 1=hora tocada, 2=confirmado."""
    ancho, alto = 520, 1040
    s, c = superficie(ancho, alto)
    rrect(c, 0, 0, ancho, alto, 70)
    c.set_source_rgb(0.08, 0.09, 0.14)
    c.fill()
    rrect(c, 16, 16, ancho - 32, alto - 32, 58)
    c.set_source_rgb(0.03, 0.04, 0.08)
    c.fill()
    rrect(c, ancho / 2 - 70, 34, 140, 32, 16)
    c.set_source_rgb(0, 0, 0)
    c.fill()
    col, col2 = neg["color"], neg["color2"]
    t(c, neg["nombre"], 50, 140, 32, (1, 1, 1))
    t(c, "Reserva tu cita" if lang == "es" else "Book your visit", 50, 186, 26, (1, 1, 1), 0.6, False)
    dias = ["L", "M", "M", "J", "V", "S", "D"] if lang == "es" else ["M", "T", "W", "T", "F", "S", "S"]
    for i, d in enumerate(dias):
        x = 50 + i * 62
        sel = i == 3
        rrect(c, x, 230, 52, 90, 18)
        if sel:
            c.set_source(degradado(c, x, 230, x + 52, 320, [(0, col, 1), (1, col2, 1)]))
        else:
            c.set_source_rgba(1, 1, 1, 0.07)
        c.fill()
        t(c, d, x + 26, 266, 22, (0.02, 0.02, 0.06) if sel else (1, 1, 1), 1 if sel else 0.6, True, "c")
        t(c, str(14 + i), x + 26, 302, 26, (0.02, 0.02, 0.06) if sel else (1, 1, 1), 1, True, "c")
    horas = ["9:00", "10:30", "12:00", "1:30", "3:00", "4:30"]
    for i, h in enumerate(horas):
        x, y = 50 + (i % 3) * 145, 370 + (i // 3) * 92
        sel = paso >= 1 and i == 4
        rrect(c, x, y, 130, 70, 22)
        if sel:
            c.set_source(degradado(c, x, y, x + 130, y + 70, [(0, col, 1), (1, col2, 1)]))
        else:
            c.set_source_rgba(1, 1, 1, 0.07)
        c.fill()
        t(c, h, x + 65, y + 46, 28, (0.02, 0.02, 0.06) if sel else (1, 1, 1), 1, True, "c")
    for i, sv in enumerate(neg["servicios"][:2]):
        y = 590 + i * 96
        rrect(c, 50, y, ancho - 100, 80, 22)
        c.set_source_rgba(1, 1, 1, 0.06)
        c.fill()
        t(c, sv[:22], 80, y + 50, 26, (1, 1, 1), 0.9)
        c.arc(ancho - 90, y + 40, 14, 0, 2 * math.pi)
        c.set_source_rgba(*col, 1 if i == 0 else 0.3)
        c.fill()
    rrect(c, 50, 830, ancho - 100, 96, 48)
    if paso >= 2:
        c.set_source_rgb(*VERDE)
        c.fill()
        t(c, "✓ " + ("¡Cita confirmada!" if lang == "es" else "Booked!"), ancho / 2, 892, 32, (0.02, 0.06, 0.03), 1, True, "c",
          "DejaVu Sans")
    else:
        c.set_source(degradado(c, 50, 830, ancho - 50, 926, [(0, col, 1), (1, col2, 1)]))
        c.fill()
        t(c, "Confirmar" if lang == "es" else "Confirm", ancho / 2, 892, 32, (0.02, 0.02, 0.06), 1, True, "c")
    return a_np(s)


def pastilla(texto, i):
    """Elemento de la lista con check neón."""
    s, c = superficie(900, 150)
    rrect(c, 6, 6, 888, 138, 69)
    c.set_source_rgba(1, 1, 1, 0.07)
    c.fill_preserve()
    c.set_source(degradado(c, 0, 0, 900, 0, [(0, CIAN, 0.9), (1, VIOLETA, 0.9)]))
    c.set_line_width(3)
    c.stroke()
    c.arc(80, 75, 44, 0, 2 * math.pi)
    c.set_source(degradado(c, 36, 31, 124, 119, [(0, CIAN, 1), (1, VERDE, 1)]))
    c.fill()
    c.set_source_rgb(0.02, 0.04, 0.08)
    c.set_line_width(9)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(60, 76)
    c.line_to(76, 92)
    c.line_to(102, 60)
    c.stroke()
    lineas = envolver(c, texto, 720, 44, TITULO)
    if len(lineas) > 1:
        lineas = envolver(c, texto, 720, 36, TITULO)
        for j, ln in enumerate(lineas[:2]):
            t(c, ln, 150, 66 + j * 42, 36, (1, 1, 1), 1, True, nombre=TITULO)
    else:
        t(c, texto, 150, 92, 44, (1, 1, 1), 1, True, nombre=TITULO)
    return resplandor(a_np(s), 14, 0.35)


def logo(lang):
    s, c = superficie(W, 760)
    fuente(c, TITULO, 128)
    for i, (pal, y) in enumerate([("JR", 200), ("WEB STUDIO", 340)]):
        size = 190 if i == 0 else 112
        fuente(c, TITULO, size)
        e = c.text_extents(pal)
        x = (W - e[4]) / 2
        c.set_source(degradado(c, x, 0, x + e[4], 0, [(0, CIAN, 1), (0.5, VIOLETA, 1), (1, ROSA, 1)]))
        c.move_to(x, y)
        c.show_text(pal)
    rrect(c, 290, 390, 500, 8, 4)
    c.set_source(degradado(c, 290, 0, 790, 0, [(0, CIAN, 1), (1, ROSA, 1)]))
    c.fill()
    t(c, HANDLE, W / 2, 490, 54, (1, 1, 1), 1, True, "c", TITULO)
    texto = "Escríbenos por DM · ejemplo GRATIS" if lang == "es" else "DM us · FREE sample"
    fuente(c, TITULO, 40)
    bw = c.text_extents(texto)[4] + 100
    rrect(c, (W - bw) / 2, 560, bw, 100, 50)
    c.set_source(degradado(c, 0, 560, 0, 660, [(0, (1, 1, 1), 0.12), (1, (1, 1, 1), 0.05)]))
    c.fill_preserve()
    c.set_source(degradado(c, (W - bw) / 2, 0, (W + bw) / 2, 0, [(0, CIAN, 1), (1, ROSA, 1)]))
    c.set_line_width(3)
    c.stroke()
    t(c, texto, W / 2, 624, 40, (1, 1, 1), 1, True, "c", TITULO)
    return resplandor(a_np(s), 26, 0.7)


# ============================================================== composición
def pegar(fr, capa, x, y, alfa=1.0):
    """Pega una capa BGRA premultiplicada sobre el cuadro BGR (recortando bordes)."""
    h, w = capa.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1 or alfa <= 0.01:
        return
    sub = capa[y0 - y:y1 - y, x0 - x:x1 - x]
    roi = fr[y0:y1, x0:x1]
    if alfa < 0.999:
        sub = cv2.convertScaleAbs(sub, alpha=alfa)
    a = sub[:, :, 3]
    inv = cv2.merge([255 - a] * 3)
    fr[y0:y1, x0:x1] = cv2.add(cv2.multiply(roi, inv, scale=1 / 255), sub[:, :, :3])


def en_3d(capa, cx, cy, escala=1.0, ry=0.0, rx=0.0, rz=0.0, f=1700.0):
    """Gira la capa en 3D (grados) y la proyecta. Devuelve (imagen, x, y)."""
    h, w = capa.shape[:2]
    ry, rx, rz = map(math.radians, (ry, rx, rz))
    pts = []
    for px, py in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        x, y, z = px * escala, py * escala, 0.0
        x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
        x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
        y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
        k = f / (f + z)
        pts.append((cx + x * k, cy + y * k))
    pts = np.float32(pts)
    x0, y0 = np.floor(pts.min(0)).astype(int)
    x1, y1 = np.ceil(pts.max(0)).astype(int)
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), (pts - np.float32([x0, y0])).astype(np.float32))
    out = cv2.warpPerspective(capa, M, (max(1, x1 - x0), max(1, y1 - y0)), flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    return out, x0, y0


def fondo_base():
    s, c = superficie(W, H)
    c.set_source(degradado(c, 0, 0, 0, H, [(0, (0.02, 0.02, 0.06), 1), (1, (0.03, 0.02, 0.09), 1)]))
    c.paint()
    for (x, y, r, col, a) in ((200, 380, 700, VIOLETA, 0.22), (900, 1100, 800, CIAN, 0.16), (500, 1750, 600, ROSA, 0.14)):
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        g.add_color_stop_rgba(0, *col, a)
        g.add_color_stop_rgba(1, *col, 0)
        c.set_source(g)
        c.paint()
    return cv2.cvtColor(a_np(s), cv2.COLOR_BGRA2BGR)


class Fondo:
    def __init__(self, semilla=1):
        self.base = fondo_base()
        rnd = random.Random(semilla)
        self.part = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(1, 3.2), rnd.uniform(10, 45), rnd.random())
                     for _ in range(70)]

    def cuadro(self, tiempo):
        fr = self.base.copy()
        hz = 1180  # horizonte de la rejilla
        capa = np.zeros_like(fr)
        for i in range(-14, 15):  # líneas que van al horizonte
            cv2.line(capa, (W // 2 + i * 26, hz), (W // 2 + i * 260, H), (180, 90, 160), 2, cv2.LINE_AA)
        off = (tiempo * 0.55) % 1.0
        for j in range(14):  # líneas horizontales que se acercan
            z = (j + off) / 14
            y = int(hz + (H - hz) * z ** 2.2)
            cv2.line(capa, (0, y), (W, y), (200, 140, 60), 2, cv2.LINE_AA)
        mascara = np.linspace(0, 1, H - hz, dtype=np.float32) ** 1.4
        capa[hz:] = (capa[hz:] * mascara[:, None, None]).astype(np.uint8)
        capa[:hz] = 0
        fr = cv2.add(fr, cv2.addWeighted(capa, 0.55, cv2.GaussianBlur(capa, (0, 0), 6), 0.8, 0))
        for (x, y, r, v, fase) in self.part:
            yy = (y - tiempo * v) % H
            br = int(120 + 100 * math.sin(tiempo * 2 + fase * 6))
            cv2.circle(fr, (int(x), int(yy)), int(r), (br, br, int(br * 0.8)), -1, cv2.LINE_AA)
        return fr


def vineta():
    y, x = np.ogrid[:H, :W]
    d = np.sqrt(((x - W / 2) / (W * 0.75)) ** 2 + ((y - H / 2) / (H * 0.7)) ** 2)
    v = np.clip(1.15 - d ** 2 * 0.55, 0.45, 1.0)
    return cv2.merge([(v * 255).astype(np.uint8)] * 3)


# ============================================================== subtítulos
def trozos(texto, n=4):
    pal = texto.replace("*", "").split()
    return [" ".join(pal[i:i + n]) for i in range(0, len(pal), n)]


_CACHE = {}


def capa_sub(txt):
    if txt not in _CACHE:
        s, c = superficie(W, 170)
        fuente(c, TITULO, 52)
        e = c.text_extents(txt)
        bw = min(W - 60, e[4] + 70)
        rrect(c, (W - bw) / 2, 30, bw, 100, 26)
        c.set_source_rgba(0.02, 0.02, 0.08, 0.72)
        c.fill()
        size = 52 if e[4] < W - 130 else 52 * (W - 130) / e[4]
        t(c, txt, W / 2, 98, size, (1, 1, 1), 1, True, "c", TITULO)
        _CACHE[txt] = a_np(s)
    return _CACHE[txt]


# ============================================================== audio
def voz_y_tiempos(escenas, lang):
    from kokoro_onnx import Kokoro
    tts = Kokoro(f"{MODELO}/kokoro.onnx", f"{MODELO}/voices.bin")
    pistas, sr = [], 24000
    for e in escenas:
        dicho = e["voz"]
        for pat, rep in PRON[lang]:
            dicho = re.sub(pat, rep, dicho, flags=re.I if pat.startswith("\\b") else 0)
        a, sr = tts.create(dicho, voice=VOCES[lang], speed=float(e.get("vel", 1.05)), lang=LANG_TTS[lang])
        a = a.astype(np.float32)
        silencio = np.zeros(int(sr * 0.35), np.float32)
        a = np.concatenate([np.zeros(int(sr * 0.15), np.float32), a, silencio])
        e["dur"] = max(len(a) / sr, 2.2)
        if len(a) / sr < e["dur"]:
            a = np.concatenate([a, np.zeros(int(sr * e["dur"]) - len(a), np.float32)])
        pistas.append(a)
        tr = trozos(e["voz"])
        pesos = [len(x) + 3 for x in tr]
        acc, e["subs"] = 0.15, []
        hablado = max(0.5, e["dur"] - 0.5)
        for x, p in zip(tr, pesos):
            e["subs"].append((acc, x))
            acc += p / sum(pesos) * hablado
    return np.concatenate(pistas), sr


def musica(dur, sr=24000, semilla=3):
    """Música electrónica suave hecha con código (acordes + bajo + ritmo). Libre de derechos."""
    n = int(dur * sr)
    tt = np.arange(n) / sr
    bpm = 104
    beat = 60 / bpm
    acordes = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 52, 55, 59), (55, 59, 62, 65)]  # Am7 Fmaj7 Cmaj7 G7
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    out = np.zeros(n, np.float32)
    compas = beat * 4
    for k in range(int(dur / compas) + 1):
        a = acordes[k % 4]
        i0, i1 = int(k * compas * sr), min(n, int((k + 1) * compas * sr))
        if i0 >= n:
            break
        seg = tt[i0:i1] - k * compas
        env = np.minimum(1, seg / 0.4) * np.exp(-seg * 0.25)
        pad = sum(np.sin(2 * np.pi * hz(m) * seg) + 0.3 * np.sin(2 * np.pi * hz(m) * 2.003 * seg) for m in a)
        out[i0:i1] += 0.05 * pad * env
        bajo = np.sign(np.sin(2 * np.pi * hz(a[0] - 12) * seg)) * 0.5 + np.sin(2 * np.pi * hz(a[0] - 12) * seg)
        out[i0:i1] += 0.05 * bajo * np.exp(-((seg % beat) * 4))
    for b in range(int(dur / beat) + 1):  # bombo y hi-hat
        i = int(b * beat * sr)
        if i >= n:
            break
        L = min(n - i, int(0.25 * sr))
        s = np.arange(L) / sr
        out[i:i + L] += 0.35 * np.sin(2 * np.pi * (50 + 90 * np.exp(-s * 25)) * s) * np.exp(-s * 12)
        j = int((b + 0.5) * beat * sr)
        if j < n:
            L2 = min(n - j, int(0.05 * sr))
            out[j:j + L2] += 0.05 * np.random.default_rng(b).uniform(-1, 1, L2) * np.exp(-np.arange(L2) / sr * 90)
    fade = int(1.5 * sr)
    out[-fade:] *= np.linspace(1, 0, fade)
    out[:int(0.5 * sr)] *= np.linspace(0, 1, int(0.5 * sr))
    return out


def whoosh(sr=24000, dur=0.45):
    n = int(dur * sr)
    ruido = np.random.default_rng(7).uniform(-1, 1, n).astype(np.float32)
    k = np.linspace(0, 1, n)
    env = np.sin(np.pi * k) ** 2
    suave = np.convolve(ruido, np.ones(9) / 9, mode="same")
    return 0.22 * (ruido * k + suave * (1 - k)) * env


# ============================================================== escenas
class Video:
    def __init__(self, g):
        self.g = g
        self.lang = g.get("idioma", "es")
        self.neg = g["negocio"]
        self.fondo = Fondo(hash(self.neg["nombre"]) % 1000)
        self.vin = vineta()
        self.web = mock_web(self.neg, self.lang)
        self.web_glow = resplandor(self.web, 30, 0.4)
        self.viejo = mock_viejo(self.neg, self.lang)
        self.tel = [mock_telefono(self.neg, self.lang, p) for p in range(3)]
        self.logo = logo(self.lang)

    def titular(self, fr, cap, tl, y=150):
        k = ease(tl / 0.45)
        esc = 0.9 + 0.1 * k
        img = cv2.resize(cap, None, fx=esc, fy=esc, interpolation=cv2.INTER_LINEAR)
        pegar(fr, img, (W - img.shape[1]) / 2, y + (1 - k) * 60, k)

    def escena(self, e, cap, tl, d, tg):
        tipo = e.get("tipo")
        if tipo == "gancho":
            for i, (x, y, ry) in enumerate(((180, 1250, 35), (900, 1180, -35))):
                img, x0, y0 = en_3d(self.web, x, y + math.sin(tg + i) * 20, 0.42, ry, 8)
                pegar(self.fr, img, x0, y0, 0.35)
            k = ease(tl / 0.5)
            esc = 1.25 - 0.25 * k
            img = cv2.resize(cap, None, fx=esc, fy=esc)
            sacude = math.sin(tl * 40) * 6 * max(0, 1 - tl / 0.4)
            pegar(self.fr, img, (W - img.shape[1]) / 2 + sacude, 560 - img.shape[0] / 2, k)
        elif tipo == "antes":
            self.titular(self.fr, cap, tl)
            k = ease(tl / 0.6)
            img, x0, y0 = en_3d(self.viejo, W / 2, 1050 + (1 - k) * 300, 0.95, -8 + 4 * math.sin(tl), 4)
            if tl > d * 0.45:  # interferencia
                ch = list(cv2.split(img))
                off = int(10 + 8 * math.sin(tl * 30))
                ch[2] = np.roll(ch[2], off, axis=1)
                ch[0] = np.roll(ch[0], -off, axis=1)
                img = cv2.merge(ch)
            pegar(self.fr, img, x0, y0, k)
            if tl > d * 0.45:
                kk = ease((tl - d * 0.45) / 0.3)
                s, c = superficie(700, 200)
                rrect(c, 10, 10, 680, 180, 30)
                c.set_source_rgba(0.95, 0.15, 0.3, 0.9)
                c.set_line_width(10)
                c.stroke()
                t(c, e.get("sello") or ("SIN WEB" if self.lang == "es" else "NO WEBSITE"), 350, 130, 96, (0.95, 0.15, 0.3), 1,
                  True, "c", TITULO)
                sello = resplandor(a_np(s), 16, 0.6)
                img2, x0, y0 = en_3d(sello, W / 2, 1050, 1.6 - 0.6 * kk, 0, 0, -12)
                pegar(self.fr, img2, x0, y0, kk)
        elif tipo == "construye":
            self.titular(self.fr, cap, tl)
            prog = eio(tl / max(0.8, d * 0.7))
            h = self.web.shape[0]
            corte = int(h * prog)
            parcial = self.web_glow.copy()
            parcial[corte:] = 0
            if corte < h:  # rejilla de "planos" donde todavía no se construye
                plano = parcial[corte:]
                plano[::40, :] = (90, 60, 30, 120)
                plano[:, ::40] = (90, 60, 30, 120)
                linea = slice(max(0, corte - 6), min(h, corte + 6))
                parcial[linea] = (255, 230, 60, 255)
            ry = lerp(28, -10, eio(tl / d))
            img, x0, y0 = en_3d(parcial, W / 2, 1060 + math.sin(tg * 1.3) * 12, 0.98, ry, 6)
            pegar(self.fr, img, x0, y0, ease(tl / 0.3))
        elif tipo == "telefono":
            self.titular(self.fr, cap, tl)
            paso = 0 if tl < d * 0.35 else 1 if tl < d * 0.6 else 2
            k = ease(tl / 0.6)
            img, x0, y0 = en_3d(self.web, 330, 1080, 0.62, 22, 4)
            pegar(self.fr, img, x0, y0, 0.55 * k)
            img, x0, y0 = en_3d(self.tel[paso], 720 + (1 - k) * 400, 1120 + math.sin(tg) * 14, 1.05, -14, 3, 2)
            pegar(self.fr, img, x0, y0, k)
            if d * 0.35 <= tl < d * 0.6:  # toque en la hora
                kt = (tl - d * 0.35) / (d * 0.25)
                cv2.circle(self.fr, (790, 1020), int(30 + 70 * kt), (255, 230, 60), 4, cv2.LINE_AA)
        elif tipo == "lista":
            self.titular(self.fr, cap, tl)
            img, x0, y0 = en_3d(self.web, W / 2, 1150, 0.8, 0, 10)
            pegar(self.fr, cv2.GaussianBlur(img, (0, 0), 6), x0, y0, 0.25)
            items = e.get("items", [])[:4]
            paso = max(0.4, (d * 0.72 - 0.3) / max(1, len(items)))
            for i, it in enumerate(items):
                ti = tl - 0.3 - i * paso
                if ti <= 0:
                    continue
                k = ease(ti / 0.45)
                if it not in _CACHE:
                    _CACHE[it] = pastilla(it, i)
                pegar(self.fr, _CACHE[it], 90 + (1 - k) * -400, 640 + i * 190, k)
        elif tipo == "cta":
            k = ease(tl / 0.6)
            img, x0, y0 = en_3d(self.web, W / 2, 1420, 0.55, math.sin(tg * 0.8) * 18, 12)
            pegar(self.fr, img, x0, y0, 0.45 * k)
            pulso = 1 + 0.03 * math.sin(tl * 6)
            img = cv2.resize(self.logo, None, fx=pulso * (0.85 + 0.15 * k), fy=pulso * (0.85 + 0.15 * k))
            pegar(self.fr, img, (W - img.shape[1]) / 2, 300, k)
        else:
            self.titular(self.fr, cap, tl, 700)

    def hacer(self, salida):
        esc = self.g["escenas"]
        voz, sr = voz_y_tiempos(esc, self.lang)
        total = len(voz) / sr
        mus = musica(total + 0.2, sr)[:len(voz)]
        mezcla = voz * 1.0 + mus * 0.55
        sw = whoosh(sr)
        pos = 0
        for e in esc[1:]:
            pos += int(esc[esc.index(e) - 1]["dur"] * sr)
            i0 = max(0, pos - len(sw) // 2)
            L = min(len(sw), len(mezcla) - i0)
            mezcla[i0:i0 + L] += sw[:L]
        mezcla = mezcla / max(1.0, np.abs(mezcla).max() / 0.95)
        sf.write("/tmp/promotor_audio.wav", mezcla, sr)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                               "-i", "-", "-i", "/tmp/promotor_audio.wav", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", salida],
                              stdin=subprocess.PIPE)
        tg = 0.0
        for n_esc, e in enumerate(esc):
            cap = capa_titular(e.get("pantalla", ""), 92 if e.get("tipo") != "gancho" else 112)
            d = e["dur"]
            for f in range(int(round(d * FPS))):
                tl = f / FPS
                self.fr = self.fondo.cuadro(tg)
                self.escena(e, cap, tl, d, tg)
                if f < 6 and n_esc > 0:  # transición con desenfoque de movimiento
                    k = int(70 * (1 - f / 6)) | 1
                    self.fr = cv2.blur(self.fr, (k, 1))
                self.fr = cv2.multiply(self.fr, self.vin, scale=1 / 255)
                if e.get("tipo") != "cta":
                    actual = [x for x in e["subs"] if x[0] <= tl]
                    if actual:
                        ts, txt = actual[-1]
                        kk = ease((tl - ts) / 0.15)
                        pegar(self.fr, capa_sub(txt), 0, 1660 + (1 - kk) * 20, kk)
                if os.environ.get("FOTOS") and f == int(round(d * FPS * 0.7)):
                    cv2.imwrite(f"{os.environ['FOTOS']}/escena{n_esc}.jpg", self.fr)
                ff.stdin.write(np.ascontiguousarray(self.fr).tobytes())
                tg += 1 / FPS
        ff.stdin.close()
        ff.wait()
        return total


def main(guion, salida):
    g = json.load(open(guion, encoding="utf-8"))
    dur = Video(g).hacer(salida)
    print(f"Video listo: {salida} ({dur:.1f} s)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
