"""Fábrica de libros - 1 libro por semana para Amazon KDP (solo papel).

Cada semana (alternando):
  - "sopa": sopa de letras en español, letra grande (30 sopas + soluciones), o
  - "mandalas": libro de colorear con mandalas y flores dibujados con código (una cara por hoja).
Deja en la carpeta salida_libros/:
  interior.pdf (8.5x11 in, páginas pares, mínimo 24), portada.pdf (frente + lomo + contra con sangrado),
  ficha.txt (título, subtítulo, descripción y 7 palabras clave).
Luego lo sube a un release de GitHub y avisa al teléfono (ntfy). NUNCA publica en Amazon: Jeff lo sube él mismo.
Dibujos hechos con código (sin personajes con derechos de autor). No usa Claude; Gemini (gratis) solo escribe la ficha
y las listas de palabras; si falla, usa textos y listas propias.

Variables: GEMINI_API_KEY (opcional), NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY, TIPO (sopa/mandalas, vacío = alterna),
AUTOR (nombre en la portada, por defecto "Autor"), SUBIR (no = no crea release).
"""
import datetime as dt
import json
import math
import os
import random
import re
import subprocess
import urllib.request
from pathlib import Path

from reportlab.lib.colors import Color, black, white
from reportlab.pdfgen import canvas

RAIZ = Path(__file__).resolve().parent.parent
ESTADO = RAIZ / "estado" / "libros.json"
SALIDA = RAIZ / "salida_libros"
CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()
NTFY = os.environ.get("NTFY_TOPIC", "").strip()
AUTOR = os.environ.get("AUTOR", "").strip() or "Autor"
IN = 72.0
PW, PH = 8.5 * IN, 11 * IN
PAPEL_POR_PAGINA = 0.002252 * IN  # papel blanco KDP: pulgadas por página
SANGRE = 0.125 * IN
N_SOPAS = 30
N_MANDALAS = 25
MIN_PAGINAS = 24

# Respaldo si Gemini no responde (sin acentos ni ñ: así van las sopas de letras)
CATEGORIAS = {
    "Animales": "GATO PERRO CABALLO VACA OVEJA GALLINA CERDO PATO CONEJO BURRO TORO LEON TIGRE OSO MONO ZORRO".split(),
    "Frutas": "MANZANA PERA UVA MELON SANDIA FRESA CEREZA LIMON NARANJA BANANA MANGO PIÑA DURAZNO CIRUELA KIWI COCO".replace("PIÑA", "ANANA").split(),
    "Verduras": "TOMATE CEBOLLA AJO PAPA ZANAHORIA LECHUGA PEPINO CALABAZA MAIZ FRIJOL ESPINACA APIO BROCOLI COLIFLOR PIMIENTO REPOLLO".split(),
    "La casa": "MESA SILLA CAMA PUERTA VENTANA COCINA BAÑO SALA TECHO PARED JARDIN ESCALERA ALFOMBRA ESPEJO LAMPARA SOFA".replace("BAÑO", "BANO").split(),
    "Oficios": "MEDICO MAESTRO COCINERO PINTOR CARPINTERO ALBAÑIL CHOFER BOMBERO POLICIA ENFERMERO JUEZ SASTRE PANADERO PILOTO GRANJERO PESCADOR".replace("ALBAÑIL", "ALBANIL").split(),
    "El cuerpo": "CABEZA BRAZO MANO DEDO PIERNA PIE RODILLA CODO HOMBRO CUELLO ESPALDA OREJA NARIZ BOCA OJO CORAZON".split(),
    "La naturaleza": "RIO MONTAÑA BOSQUE LAGO MAR PLAYA ARBOL FLOR SELVA DESIERTO ISLA VALLE VOLCAN CASCADA PRADO NUBE".replace("MONTAÑA", "MONTANA").split(),
    "Paises": "MEXICO ESPAÑA PERU CHILE CUBA COLOMBIA ARGENTINA BOLIVIA PANAMA URUGUAY ECUADOR PARAGUAY HONDURAS VENEZUELA GUATEMALA BRASIL".replace("ESPAÑA", "ESPANA").split(),
}
TEMAS_MANDALA = ["Mandalas de flores", "Mandalas mágicos", "Mandalas de estrellas", "Mandalas relajantes", "Mandalas del jardín"]
PALETAS = [((0.10, 0.45, 0.55), (0.98, 0.85, 0.35)), ((0.55, 0.15, 0.40), (1.0, 0.80, 0.55)),
           ((0.12, 0.35, 0.25), (0.95, 0.90, 0.60)), ((0.20, 0.20, 0.50), (0.95, 0.65, 0.70))]


def log(*a):
    print(*a, flush=True)


def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:  # noqa
        return {"hechos": []}


def ideas_kdp(tipo, usados):
    """Temas que investigó el Investigador de KDP (estado/kdp.json), solo si son de los últimos 14 días."""
    try:
        d = json.loads((RAIZ / "estado" / "kdp.json").read_text(encoding="utf-8"))
        if (dt.date.today() - dt.date.fromisoformat(d["fecha"])).days > 14:
            return []
        return [t for t in d.get(tipo, []) if t and t not in usados]
    except Exception:  # noqa
        return []


def avisar(titulo, msg, link=None):
    log(f"AVISO: {titulo} · {msg}")
    if not NTFY:
        return
    h = {"Title": titulo.encode("latin-1", "ignore").decode("latin-1"), "Tags": "books"}
    if link:
        h["Click"] = link
        h["Actions"] = f"view, Ver el libro, {link}"
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + NTFY, data=msg.encode(), headers=h), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


def gemini(prompt):
    if not CLAVE:
        return None
    for m in ("gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash"):
        try:
            cuerpo = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                                 "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}).encode()
            r = urllib.request.urlopen(urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={CLAVE}",
                data=cuerpo, headers={"Content-Type": "application/json"}), timeout=120)
            j = json.loads(r.read())
            t = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
            return json.loads(re.sub(r"^```(?:json)?|```$", "", t.strip(), flags=re.M).strip())
        except Exception as e:  # noqa
            log(f"gemini {m}:", str(e)[:150])
    return None


# ---------------------------------------------------------------- sopa de letras
DIRS = [(1, 0), (0, 1), (1, 1), (1, -1)]  # fáciles: sin palabras al revés (letra grande, para adultos)


def limpiar(p):
    p = p.upper().strip()
    for a, b in zip("ÁÉÍÓÚÜÑ", "AEIOUUN"):
        p = p.replace(a, b)
    return re.sub(r"[^A-Z]", "", p)


def hacer_sopa(palabras, n, rnd):
    g = [[""] * n for _ in range(n)]
    puestas = {}
    for w in sorted(palabras, key=len, reverse=True):
        for _ in range(300):
            dx, dy = rnd.choice(DIRS)
            x, y = rnd.randrange(n), rnd.randrange(n)
            fx, fy = x + dx * (len(w) - 1), y + dy * (len(w) - 1)
            if not (0 <= fx < n and 0 <= fy < n):
                continue
            celdas = [(x + dx * i, y + dy * i) for i in range(len(w))]
            if all(g[cy][cx] in ("", w[i]) for i, (cx, cy) in enumerate(celdas)):
                for i, (cx, cy) in enumerate(celdas):
                    g[cy][cx] = w[i]
                puestas[w] = celdas
                break
    relleno = "AAAEEEIIOOUUBCDLMNPRRSSTV"
    for y in range(n):
        for x in range(n):
            if not g[y][x]:
                g[y][x] = rnd.choice(relleno)
    return g, puestas


def armar_puzzles(rnd, nombres_usados, sugeridos=()):
    """Devuelve (tema_libro, [ {titulo, palabras} ]) usando Gemini o las listas propias."""
    puzzles = []
    tema = None
    j = gemini(
        f"Eres editor de libros de sopas de letras en español para adultos mayores (letra grande). Evita estos temas ya usados: "
        f"{', '.join(nombres_usados[-10:]) or 'ninguno'}. {('Usa uno de estos temas investigados (con demanda): ' + ', '.join(sugeridos) + '. ') if sugeridos else ''}Inventa un tema general nuevo y {N_SOPAS} sopas pequeñas dentro de ese tema. "
        'Responde SOLO JSON: {"tema":"...","sopas":[{"titulo":"...","palabras":["12 palabras en español, MAYUSCULAS, '
        'sin acentos ni ñ, de 4 a 11 letras, una sola palabra cada una"]}]}')
    try:
        for s in j["sopas"]:
            ws = list(dict.fromkeys(limpiar(w) for w in s["palabras"] if 4 <= len(limpiar(w)) <= 11))
            if len(ws) >= 10:
                puzzles.append({"titulo": str(s["titulo"])[:40], "palabras": ws[:12]})
        tema = str(j["tema"])[:60]
    except Exception:  # noqa
        puzzles = []
    if len(puzzles) < N_SOPAS:
        log("Gemini no dio suficientes sopas: uso listas propias")
        puzzles, tema = [], None
        cats = list(CATEGORIAS)
        for i in range(N_SOPAS):
            c = cats[i % len(cats)]
            ws = [w for w in CATEGORIAS[c] if 4 <= len(w) <= 11] if False else [w for w in CATEGORIAS[c] if len(w) >= 3 and len(w) <= 11]
            rnd.shuffle(ws)
            puzzles.append({"titulo": c, "palabras": ws[:12]})
        tema = f"Sopa de letras clásica"
    return tema, puzzles[:N_SOPAS]


def pagina_sopa(c, i, pz, g):
    n = len(g)
    c.setFillColor(black)
    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(PW / 2, PH - 0.9 * IN, f"Sopa {i}: {pz['titulo']}")
    celda = 0.42 * IN
    ancho = celda * n
    x0, ytop = (PW - ancho) / 2 + 0.1 * IN, PH - 1.35 * IN
    c.setLineWidth(1.5)
    c.rect(x0 - 4, ytop - ancho - 4, ancho + 8, ancho + 8)
    c.setFont("Helvetica-Bold", 21)
    for y in range(n):
        for x in range(n):
            c.drawCentredString(x0 + x * celda + celda / 2, ytop - y * celda - celda / 2 - 7, g[y][x])
    c.setFont("Helvetica-Bold", 14)
    c.drawString(x0, ytop - ancho - 0.45 * IN, "Busca estas palabras (en horizontal, vertical o diagonal):")
    c.setFont("Helvetica", 17)
    for k, w in enumerate(pz["palabras"]):
        col, fila = k % 3, k // 3
        c.drawString(x0 + col * 2.15 * IN, ytop - ancho - 0.9 * IN - fila * 0.34 * IN, "□ " + w)


def pagina_soluciones(c, lote):
    c.setFillColor(black)
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(PW / 2, PH - 0.8 * IN, "Soluciones")
    celda = 0.185 * IN
    for k, (i, g, puestas) in enumerate(lote):
        n = len(g)
        col, fila = k % 2, k // 2
        x0 = 0.9 * IN + col * 3.7 * IN
        ytop = PH - 1.5 * IN - fila * 3.25 * IN
        c.setFont("Helvetica-Bold", 11)
        c.drawString(x0, ytop + 0.1 * IN, f"Sopa {i}")
        marcadas = {p for cel in puestas.values() for p in cel}
        for y in range(n):
            for x in range(n):
                c.setFont("Helvetica-Bold" if (x, y) in marcadas else "Helvetica", 9)
                c.setFillColor(black if (x, y) in marcadas else Color(0.72, 0.72, 0.72))
                c.drawCentredString(x0 + x * celda + celda / 2, ytop - y * celda - celda / 2 - 14, g[y][x])
    c.setFillColor(black)


def interior_sopa(ruta, tema, puzzles, rnd):
    c = canvas.Canvas(str(ruta), pagesize=(PW, PH))
    c.setTitle(tema)
    paginas = 0
    # 1 portadilla
    c.setFont("Helvetica-Bold", 34)
    c.drawCentredString(PW / 2, PH / 2 + 0.6 * IN, "Sopa de letras")
    c.setFont("Helvetica", 22)
    c.drawCentredString(PW / 2, PH / 2 - 0.1 * IN, tema)
    c.drawCentredString(PW / 2, PH / 2 - 0.7 * IN, "Letra grande · 30 sopas con soluciones")
    c.showPage(); paginas += 1
    # 2 instrucciones
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(PW / 2, PH - 1.3 * IN, "Cómo se juega")
    c.setFont("Helvetica", 18)
    for k, t in enumerate(["Cada página tiene una sopa de letras y una lista de palabras.",
                           "Las palabras están escondidas en horizontal, vertical",
                           "o en diagonal, siempre de izquierda a derecha o de arriba",
                           "hacia abajo (nunca al revés).",
                           "Márcalas con lápiz y tacha cada una en la lista.",
                           "Al final del libro están todas las soluciones.", "", "¡Que te diviertas!"]):
        c.drawString(1.2 * IN, PH - 2.2 * IN - k * 0.42 * IN, t)
    c.showPage(); paginas += 1
    sols = []
    for i, pz in enumerate(puzzles, 1):
        g, puestas = hacer_sopa(pz["palabras"], 15, rnd)
        pz["palabras"] = [w for w in pz["palabras"] if w in puestas]
        pagina_sopa(c, i, pz, g)
        c.showPage(); paginas += 1
        sols.append((i, g, puestas))
    for k in range(0, len(sols), 6):
        pagina_soluciones(c, sols[k:k + 6])
        c.showPage(); paginas += 1
    while paginas % 2 or paginas < MIN_PAGINAS:  # KDP: cantidad par
        c.showPage(); paginas += 1
    c.save()
    return paginas


# ---------------------------------------------------------------- mandalas
def pol(cx, cy, r, a):
    return cx + r * math.cos(a), cy + r * math.sin(a)


def mandala(c, cx, cy, R, rnd, peso, color=black, grosor=1.6):
    """Dibuja un mandala simétrico con anillos de pétalos, círculos, estrellas y arcos. peso = gusto por pétalos."""
    c.setStrokeColor(color)
    c.setLineWidth(grosor)
    n = rnd.choice([8, 10, 12, 16])
    k = rnd.randint(6, 8)
    cortes = sorted(rnd.uniform(0.08, 1) for _ in range(k - 1)) + [1]
    radios = [0.06 * R] + [max(0.1 * R, r * R) for r in cortes]
    for j in range(1, len(radios)):
        if radios[j] - radios[j - 1] < 0.07 * R:
            radios[j] = radios[j - 1] + 0.07 * R
    esc = R / radios[-1]
    radios = [r * esc for r in radios]
    c.circle(cx, cy, radios[0], stroke=1, fill=0)
    tipos = ["petalo", "petalo", "circulos", "estrella", "arcos", "puntos"] + ["petalo"] * int(peso * 3)
    for j in range(1, len(radios)):
        r0, r1 = radios[j - 1], radios[j]
        rm = (r0 + r1) / 2
        t = rnd.choice(tipos)
        m = n * rnd.choice([1, 1, 2]) if j > 2 else n
        paso = 2 * math.pi / m
        off = rnd.choice([0, paso / 2])
        if t == "petalo":
            for i in range(m):
                a = off + i * paso
                ax, ay = pol(cx, cy, r0, a)
                bx, by = pol(cx, cy, r1, a)
                w = paso * rnd.choice([0.35, 0.42, 0.5])
                p = c.beginPath()
                p.moveTo(ax, ay)
                p.curveTo(*pol(cx, cy, rm, a - w), *pol(cx, cy, rm + (r1 - r0) * .3, a - w * .5), bx, by)
                p.curveTo(*pol(cx, cy, rm + (r1 - r0) * .3, a + w * .5), *pol(cx, cy, rm, a + w), ax, ay)
                c.drawPath(p, stroke=1, fill=0)
        elif t == "circulos":
            rr = min((r1 - r0) * 0.42, rm * math.sin(paso / 2) * 0.92)
            for i in range(m):
                x, y = pol(cx, cy, rm, off + i * paso)
                c.circle(x, y, max(rr, 2), stroke=1, fill=0)
                c.circle(x, y, max(rr * 0.4, 1), stroke=1, fill=0)
        elif t == "estrella":
            p = c.beginPath()
            for i in range(2 * m):
                x, y = pol(cx, cy, r1 if i % 2 == 0 else r0, off + i * paso / 2)
                p.moveTo(x, y) if i == 0 else p.lineTo(x, y)
            p.close()
            c.drawPath(p, stroke=1, fill=0)
        elif t == "arcos":
            for i in range(m):
                a = off + i * paso
                ax, ay = pol(cx, cy, r0, a)
                bx, by = pol(cx, cy, r0, a + paso)
                p = c.beginPath()
                p.moveTo(ax, ay)
                p.curveTo(*pol(cx, cy, r1 * 1.05, a + paso * .15), *pol(cx, cy, r1 * 1.05, a + paso * .85), bx, by)
                c.drawPath(p, stroke=1, fill=0)
        else:
            for i in range(m):
                x, y = pol(cx, cy, rm, off + i * paso)
                c.circle(x, y, max(1.8, (r1 - r0) * 0.12), stroke=1, fill=1)
        c.circle(cx, cy, r1, stroke=1, fill=0)


def interior_mandalas(ruta, tema, rnd):
    c = canvas.Canvas(str(ruta), pagesize=(PW, PH))
    c.setTitle(tema)
    paginas = 0
    c.setFont("Helvetica-Bold", 36)
    c.drawCentredString(PW / 2, PH / 2 + 0.5 * IN, tema)
    c.setFont("Helvetica", 20)
    c.drawCentredString(PW / 2, PH / 2 - 0.2 * IN, f"{N_MANDALAS} dibujos para colorear")
    c.showPage(); paginas += 1
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(PW / 2, PH / 2 + 0.3 * IN, "Este libro es de:")
    c.line(2 * IN, PH / 2 - 0.3 * IN, PW - 2 * IN, PH / 2 - 0.3 * IN)
    c.showPage(); paginas += 1
    for i in range(N_MANDALAS):
        mandala(c, PW / 2, PH / 2, 3.45 * IN, random.Random(rnd.random()), peso=1 if "flor" in tema.lower() else 0.3)
        c.showPage(); paginas += 1  # dibujo
        c.showPage(); paginas += 1  # reverso en blanco (para que no se pase el color)
    while paginas % 2 or paginas < MIN_PAGINAS:
        c.showPage(); paginas += 1
    c.save()
    return paginas


# ---------------------------------------------------------------- portada
def portada(ruta, titulo, subtitulo, paginas, tipo, rnd):
    lomo = paginas * PAPEL_POR_PAGINA
    W, H = 2 * PW + lomo + 2 * SANGRE, PH + 2 * SANGRE
    c = canvas.Canvas(str(ruta), pagesize=(W, H))
    fondo, acento = rnd.choice(PALETAS)
    c.setFillColorRGB(*fondo)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    fx = SANGRE + PW + lomo  # inicio de la portada (frente)
    cxf = fx + PW / 2
    if tipo == "mandalas":
        mandala(c, cxf, 3.6 * IN, 2.3 * IN, rnd, 1, color=Color(*acento), grosor=2.2)
    else:
        c.setFillColor(Color(*acento, alpha=0.35))
        c.setFont("Helvetica-Bold", 30)
        for y in range(7):
            for x in range(9):
                c.drawCentredString(fx + 0.8 * IN + x * 0.8 * IN, 0.9 * IN + y * 0.62 * IN, rnd.choice("ABCDEFGHILMNOPRSTUV"))
    # franja con título (dentro de la zona segura: 0.25 in del borde)
    c.setFillColorRGB(*fondo)
    c.rect(fx + 0.4 * IN, H - 4.6 * IN, PW - 0.8 * IN, 3.8 * IN, stroke=0, fill=1)
    c.setFillColor(Color(*acento))
    lineas = envolver(titulo, 16)
    tam = 44 if len(lineas) <= 3 else 36
    y = H - 1.6 * IN
    c.setFont("Helvetica-Bold", tam)
    for ln in lineas:
        c.drawCentredString(cxf, y, ln)
        y -= tam * 1.15
    c.setFillColor(white)
    c.setFont("Helvetica", 20)
    for ln in envolver(subtitulo, 34)[:3]:
        c.drawCentredString(cxf, y - 0.15 * IN, ln)
        y -= 0.35 * IN
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(cxf, SANGRE + 0.7 * IN, AUTOR)
    # contraportada: texto y hueco del código de barras (Amazon lo pone solo)
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(SANGRE + PW / 2, H - 1.4 * IN, titulo[:40])
    c.setFont("Helvetica", 15)
    y = H - 2.1 * IN
    for ln in envolver(DESC_CORTA.get(tipo, ""), 42):
        c.drawCentredString(SANGRE + PW / 2, y, ln)
        y -= 0.3 * IN
    c.setFillColor(white)
    c.rect(SANGRE + PW - 2.6 * IN, SANGRE + 0.5 * IN, 2.0 * IN, 1.2 * IN, stroke=0, fill=1)
    # lomo: solo si hay espacio (KDP pide 79+ páginas para texto en el lomo)
    if paginas >= 100:
        c.saveState()
        c.translate(SANGRE + PW + lomo / 2, H / 2)
        c.rotate(-90)
        c.setFillColor(Color(*acento))
        c.setFont("Helvetica-Bold", 16)
        c.drawCentredString(0, -5, titulo[:45])
        c.restoreState()
    c.save()
    return round(W / IN, 3), round(H / IN, 3), round(lomo / IN, 3)


DESC_CORTA = {"sopa": "Sopas de letras en español con letra grande, fáciles de leer. Incluye soluciones.",
              "mandalas": "Dibujos para colorear y relajarse. Cada dibujo va en una sola hoja, con reverso en blanco."}


def envolver(t, ancho):
    out, ln = [], ""
    for w in t.split():
        if len(ln) + len(w) + 1 > ancho and ln:
            out.append(ln)
            ln = w
        else:
            ln = (ln + " " + w).strip()
    return out + ([ln] if ln else [])


# ---------------------------------------------------------------- ficha de Amazon
def ficha(tipo, tema, usados):
    base = {
        "sopa": ("Sopa de letras en español letra grande", "30 sopas con soluciones para adultos y abuelos",
                 ["sopa de letras", "letra grande", "pasatiempos en español", "libro para adultos mayores", "juegos de palabras",
                  "regalo para abuelos", "ejercicio mental"]),
        "mandalas": ("Mandalas para colorear", "25 dibujos relajantes en una sola cara, para niños y adultos",
                     ["mandalas para colorear", "libro de colorear", "relajación y calma", "regalo para niñas", "colorear adultos",
                      "antiestrés", "dibujos para colorear"]),
    }[tipo]
    j = gemini(f"Eres experto en listados de Amazon KDP en español. Libro de papel: "
               f"{'sopas de letras en español con letra grande (30 sopas con soluciones)' if tipo == 'sopa' else '25 mandalas para colorear en una sola cara'}. "
               f"Tema: {tema}. Títulos ya usados (no repetir): {', '.join(usados[-10:]) or 'ninguno'}. "
               'Responde SOLO JSON: {"titulo":"máx 60 caracteres","subtitulo":"máx 100 caracteres","descripcion":"120 a 180 palabras, '
               'texto plano, sin promesas de salud ni de dinero","palabras_clave":["exactamente 7, cada una máx 50 caracteres"]}')
    try:
        d = {"titulo": str(j["titulo"])[:60], "subtitulo": str(j["subtitulo"])[:100], "descripcion": str(j["descripcion"]),
             "palabras_clave": [str(k)[:50] for k in j["palabras_clave"]][:7]}
        if len(d["palabras_clave"]) == 7 and len(d["descripcion"]) > 100:
            return d
    except Exception:  # noqa
        pass
    t, s, k = base
    desc = {"sopa": "Un libro de sopas de letras en español hecho para disfrutar sin cansar la vista: letra grande, tablero de 15 por 15 y "
                    "listas de palabras claras. Incluye 30 sopas de temas cotidianos y todas las soluciones al final. Perfecto para "
                    "pasar el rato, ejercitar la mente y regalar.",
            "mandalas": "Un libro con 25 mandalas y flores para colorear a tu ritmo. Cada dibujo está en una sola cara de la hoja, "
                        "con el reverso en blanco para que los marcadores no manchen el siguiente dibujo. Ideal para niños, "
                        "adultos y ratos de calma. Formato grande de 8.5 x 11 pulgadas."}[tipo]
    return {"titulo": tema if tipo == "mandalas" else t, "subtitulo": s, "descripcion": desc, "palabras_clave": k}


# ---------------------------------------------------------------- principal
def main():
    est = leer_estado()
    hechos = est.get("hechos", [])
    usados = [h.get("tema", "") for h in hechos] + [h.get("titulo", "") for h in hechos]
    tipo = os.environ.get("TIPO", "").strip().lower()
    if tipo not in ("sopa", "mandalas"):
        tipo = ["sopa", "mandalas"][len(hechos) % 2]
    hoy = dt.date.today().isoformat()
    rnd = random.Random(f"{hoy}-{len(hechos)}")
    SALIDA.mkdir(exist_ok=True)
    if tipo == "sopa":
        tema, puzzles = armar_puzzles(rnd, usados, ideas_kdp("sopa", usados)[:4])
        paginas = interior_sopa(SALIDA / "interior.pdf", tema, puzzles, rnd)
    else:
        libres = ideas_kdp("mandalas", usados) or [t for t in TEMAS_MANDALA if t not in usados] or TEMAS_MANDALA
        tema = rnd.choice(libres)
        paginas = interior_mandalas(SALIDA / "interior.pdf", tema, rnd)
    f = ficha(tipo, tema, usados)
    w, h, lomo = portada(SALIDA / "portada.pdf", f["titulo"], f["subtitulo"], paginas, tipo, rnd)
    txt = (f"TÍTULO: {f['titulo']}\nSUBTÍTULO: {f['subtitulo']}\n\nDESCRIPCIÓN:\n{f['descripcion']}\n\nPALABRAS CLAVE (7):\n"
           + "\n".join(f"{i}. {k}" for i, k in enumerate(f["palabras_clave"], 1))
           + f"\n\nDATOS PARA KDP: tamaño 8.5 x 11 in · papel blanco · interior en blanco y negro · páginas: {paginas} · "
             f"lomo: {lomo} in · portada completa (frente+lomo+contra con sangrado): {w} x {h} in · acabado de portada: mate o brillante.\n"
             f"Solo papel (sin Kindle). Autor en la portada: {AUTOR}.\n")
    (SALIDA / "ficha.txt").write_text(txt, encoding="utf-8")
    log(txt)
    link = None
    tag = f"libro-{hoy}"
    if os.environ.get("SUBIR", "si").lower() != "no" and os.environ.get("GH_TOKEN"):
        try:
            subprocess.run(["gh", "release", "create", tag, str(SALIDA / "interior.pdf"), str(SALIDA / "portada.pdf"),
                            str(SALIDA / "ficha.txt"), "--title", f"Libro: {f['titulo']}", "--notes",
                            f"Libro listo para subir a Amazon KDP (tú lo subes).\n\n{txt}"], check=True, capture_output=True, text=True)
            link = f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', '')}/releases/tag/{tag}"
        except subprocess.CalledProcessError as e:
            log("release:", (e.stderr or "")[:300])
    hechos.append({"fecha": hoy, "tipo": tipo, "tema": tema, "titulo": f["titulo"], "paginas": paginas, "link": link})
    ESTADO.write_text(json.dumps({"hechos": hechos[-50:], "ultimo": hechos[-1]}, ensure_ascii=False, indent=1), encoding="utf-8")
    avisar("Libro nuevo listo", f"{f['titulo']} ({paginas} páginas). Súbelo tú a Amazon KDP." if link else
           f"{f['titulo']} está hecho, pero no se pudo crear el release (mira la corrida).", link)


if __name__ == "__main__":
    main()
