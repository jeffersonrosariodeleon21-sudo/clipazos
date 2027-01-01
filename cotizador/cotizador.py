"""Cotizador de JR Web Studio - propuesta en PDF para un negocio interesado.

Cuando un negocio pide precio, arma un PDF bonito con los paquetes y precios que Jeff puso en
estado/precios_jr.json. El PDF SOLO se le manda a Jeff (link al teléfono): él lo revisa y lo envía si quiere.
Si algún paquete todavía dice "PON TU PRECIO", NO arma nada y le recuerda a Jeff que ponga sus precios.
No usa Claude ni nada de pago.

Se usa de dos formas:
  - Desde seguimiento/seguimiento.py (botón "Pidió precio" en el teléfono).
  - A mano (workflow seguimiento.yml → "Run workflow" con el nombre del negocio): NEGOCIO, IDIOMA (es/en/vacío = los dos).
Variables: NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY, SUBIR (no = no sube el PDF, solo lo deja en salida_cotizaciones/).
"""
import json
import os
import re
import subprocess
import unicodedata
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

RAIZ = Path(__file__).resolve().parent.parent
PRECIOS = RAIZ / "estado" / "precios_jr.json"
SALIDA = RAIZ / "salida_cotizaciones"
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
NY = ZoneInfo("America/New_York")
TAG = "cotizaciones"  # un solo release donde se juntan todas las propuestas
AZUL, CLARO, GRIS = HexColor("#1f3a5f"), HexColor("#eef3f9"), HexColor("#555555")

T = {
    "es": {"titulo": "Propuesta de página web", "para": "Preparada para", "fecha": "Fecha", "valida": "Válida hasta",
           "intro": "Gracias por su interés. Oferta de lanzamiento: 40% de descuento para los primeros 3 clientes a cambio de su reseña honesta. "
                    "¿Hacemos una breve llamada gratis y sin compromiso para elegir su paquete?",
           "unico": "Instalación y creación (una vez)", "o_mes": "Después: {} al mes", "camb": "{} cambios gratis cada mes",
           "formas": "Cómo se paga",
           "forma": ["Instalación y creación: un solo pago, mitad para empezar y mitad antes de publicarla. Desde ese día la página es 100% suya.",
                     "Mensualidad: empieza cuando la página se publica. Incluye dominio, hosting, seguridad y los cambios de cada mes. Puede cancelarla cuando quiera.",
                     "Formas de pago: transferencia bancaria, Zelle o Cash App."],
           "dias": "Entrega en unos {} días", "mes": "/ mes", "pasos": "Próximos pasos",
           "paso": ["Elija el paquete que más le guste.", "Me manda fotos, logo y datos de su negocio.",
                    "Le muestro la página antes de publicarla y hacemos hasta dos rondas de cambios."],
           "contacto": "Contacto", "nota": "Precios en USD con 40% de descuento de lanzamiento aplicado (primeros 3 clientes). Sin compromiso hasta que usted apruebe."},
    "en": {"titulo": "Website proposal", "para": "Prepared for", "fecha": "Date", "valida": "Valid until",
           "intro": "Thanks for your interest. Launch offer: 40% off for the first 3 clients in exchange for an honest review. "
                    "Would you like a quick free diagnostic call to choose the best option?",
           "unico": "One-time: setup and creation", "o_mes": "Then: {} a month", "camb": "{} free changes every month",
           "formas": "How payment works",
           "forma": ["Setup and creation: one-time payment, half to start and half before it goes live. From that day the website is 100% yours.",
                     "Monthly plan: starts when the website goes live. Covers domain, hosting, security and the changes for each month. Cancel anytime.",
                     "Ways to pay: bank transfer, Zelle or Cash App."],
           "dias": "Delivered in about {} days", "mes": "/ month", "pasos": "Next steps",
           "paso": ["Pick the package you like best.", "Send me photos, logo and your business details.",
                    "I show you the website before it goes live and we do up to two rounds of changes."],
           "contacto": "Contact", "nota": "Prices in USD with 40% launch discount applied (first 3 clients). No commitment until you approve."},
}


def log(*a):
    print(*a, flush=True)


def leer_precios():
    return json.loads(PRECIOS.read_text(encoding="utf-8"))


def numero(v):
    try:
        n = float(v)
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def precios_listos(p=None):
    """True solo si TODOS los paquetes tienen un precio de verdad (Jeff los puso)."""
    p = p or leer_precios()
    paquetes = p.get("paquetes") or []
    return bool(paquetes) and all(numero(x.get("precio")) for x in paquetes)


def dinero(n):
    return f"${n:,.0f}" if float(n).is_integer() else f"${n:,.2f}"


def slug(texto):
    s = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "negocio"


def _fuente():
    """Una fuente con acentos y ñ (DejaVu viene en Ubuntu); si no está, Helvetica."""
    for ruta in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
        if Path(ruta).exists():
            try:
                pdfmetrics.registerFont(TTFont("Letra", ruta))
                pdfmetrics.registerFont(TTFont("LetraB", ruta.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")))
                return "Letra", "LetraB"
            except Exception:  # noqa
                pass
    return "Helvetica", "Helvetica-Bold"


def _lineas(c, texto, fuente, tam, ancho):
    palabras, linea, out = texto.split(), "", []
    for w in palabras:
        prueba = (linea + " " + w).strip()
        if c.stringWidth(prueba, fuente, tam) <= ancho:
            linea = prueba
        else:
            out.append(linea)
            linea = w
    if linea:
        out.append(linea)
    return out


def crear_pdf(negocio, idioma, p=None, carpeta=SALIDA):
    """Hace el PDF de la propuesta y devuelve su ruta. Lanza ValueError si faltan precios."""
    p = p or leer_precios()
    if not precios_listos(p):
        raise ValueError("faltan precios")
    t = T[idioma]
    
    fn, fb = _fuente()
    hoy = datetime.now(NY)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"propuesta-{slug(negocio)}-{idioma}-{hoy:%Y%m%d}.pdf"
    W, H = letter
    c = canvas.Canvas(str(ruta), pagesize=letter)
    c.setTitle(f"{t['titulo']} - {negocio}")
    # Encabezado
    c.setFillColor(AZUL)
    c.rect(0, H - 110, W, 110, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont(fb, 24)
    c.drawString(48, H - 58, "JR Web Studio")
    c.setFont(fn, 13)
    c.drawString(48, H - 82, t["titulo"])
    c.setFont(fn, 10)
    c.drawRightString(W - 48, H - 58, f"{t['fecha']}: {hoy:%m/%d/%Y}")
    c.drawRightString(W - 48, H - 74, f"{t['valida']}: {hoy + timedelta(days=int(p.get('validez_dias') or 15)):%m/%d/%Y}")
    y = H - 145
    c.setFillColor(GRIS)
    c.setFont(fn, 11)
    c.drawString(48, y, t["para"] + ":")
    c.setFillColor(AZUL)
    c.setFont(fb, 16)
    c.drawString(48, y - 20, negocio[:60])
    y -= 48
    c.setFillColor(GRIS)
    c.setFont(fn, 10.5)
    for ln in _lineas(c, t["intro"], fn, 10.5, W - 96):
        c.drawString(48, y, ln)
        y -= 15
    y -= 10
    # Paquetes en columnas
    paquetes = p["paquetes"][:3]
    n = len(paquetes)
    gap = 14
    ancho = (W - 96 - gap * (n - 1)) / n
    alto = 262
    for i, pq in enumerate(paquetes):
        x = 48 + i * (ancho + gap)
        c.setFillColor(CLARO)
        c.roundRect(x, y - alto, ancho, alto, 10, stroke=0, fill=1)
        c.setFillColor(AZUL)
        c.setFont(fb, 14)
        c.drawString(x + 12, y - 26, str(pq["nombre"].get(idioma) if isinstance(pq["nombre"], dict) else pq["nombre"])[:22])
        # Descuento de lanzamiento del 40% para los primeros 3 clientes
        precio_num = numero(pq["precio"])
        desc_pct = float(p.get("descuento_lanzamiento", 40) or 0)
        if desc_pct and precio_num:
            precio_desc = round(precio_num * (1 - desc_pct / 100))
            c.setFont(fb, 20)
            c.drawString(x + 12, y - 56, dinero(precio_desc))
            w_desc = c.stringWidth(dinero(precio_desc), fb, 20)
            # Mostrar precio regular tachado al lado
            c.setFont(fn, 8.5)
            c.setFillColor(GRIS)
            txt_antes = f"antes {dinero(precio_num)}" if idioma == "es" else f"was {dinero(precio_num)}"
            x_antes = x + 12 + w_desc + 5
            c.drawString(x_antes, y - 54, txt_antes)
            w_antes = c.stringWidth(txt_antes, fn, 8.5)
            c.setStrokeColor(GRIS)
            c.setLineWidth(0.8)
            c.line(x_antes, y - 51, x_antes + w_antes, y - 51)
        else:
            c.setFont(fb, 22)
            c.drawString(x + 12, y - 56, dinero(precio_num))
        c.setFillColor(GRIS)
        c.setFont(fn, 9)
        yy = y - 72
        if numero(pq.get("mes")):
            c.setFont(fn, 8.5)
            c.drawString(x + 12, yy, t["unico"])
            yy -= 17
            c.setFillColor(AZUL)
            c.setFont(fb, 11)
            c.drawString(x + 12, yy, t["o_mes"].format(dinero(numero(pq["mes"]))))
            yy -= 15
            c.setFillColor(GRIS)
            c.setFont(fn, 9)
        c.drawString(x + 12, yy, t["dias"].format(pq.get("dias", "")))
        yy -= 20
        incluye = pq.get("incluye", {})
        incluye = incluye.get(idioma, []) if isinstance(incluye, dict) else incluye
        c.setFont(fn, 9.5)
        if pq.get("cambios_mes"):
            incluye = [*incluye[:6], t["camb"].format(pq["cambios_mes"])]
        for item in incluye[:7]:
            for k, ln in enumerate(_lineas(c, item, fn, 9.5, ancho - 34)):
                if k == 0:
                    c.setFillColor(AZUL)
                    c.drawString(x + 12, yy, "✓" if fn == "Letra" else "-")
                    c.setFillColor(GRIS)
                c.drawString(x + 26, yy, ln)
                yy -= 13
            yy -= 3
    y -= alto + 22
    if any(numero(x.get("mes")) for x in paquetes):
        c.setFillColor(AZUL)
        c.setFont(fb, 13)
        c.drawString(48, y, t["formas"])
        y -= 17
        c.setFillColor(GRIS)
        c.setFont(fn, 10)
        for f in t["forma"]:
            for k, ln in enumerate(_lineas(c, f, fn, 10, W - 112)):
                c.drawString(56 if k == 0 else 66, y, ("• " if k == 0 else "") + ln)
                y -= 13.5
            y -= 2
        y -= 8
    mensual = p.get("mensual") or {}
    if numero(mensual.get("precio")):
        nombre = mensual.get("nombre", {})
        nombre = nombre.get(idioma, "") if isinstance(nombre, dict) else str(nombre)
        c.setFillColor(AZUL)
        c.setFont(fb, 10)
        c.drawString(48, y, f"+ {nombre}: {dinero(numero(mensual['precio']))} {t['mes']}")
        y -= 26
    c.setFillColor(AZUL)
    c.setFont(fb, 13)
    c.drawString(48, y, t["pasos"])
    y -= 18
    c.setFillColor(GRIS)
    c.setFont(fn, 10.5)
    for i, paso in enumerate(t["paso"], 1):
        c.drawString(56, y, f"{i}. {paso}")
        y -= 16
    y -= 10
    contacto = p.get("contacto") or {}
    datos = [v for k in ("nombre", "telefono", "email", "instagram", "web")
             if (v := str(contacto.get(k) or "").strip()) and "PON TU" not in v.upper()]
    if datos:
        c.setFillColor(AZUL)
        c.setFont(fb, 13)
        c.drawString(48, y, t["contacto"])
        y -= 18
        c.setFillColor(GRIS)
        c.setFont(fn, 10.5)
        c.drawString(56, y, "  ·  ".join(datos))
    c.setFont(fn, 8.5)
    c.setFillColor(GRIS)
    c.drawCentredString(W / 2, 36, t["nota"])
    c.showPage()
    c.save()
    return ruta


def subir(rutas):
    """Sube los PDF al release 'cotizaciones' y devuelve sus links. Si no se puede, devuelve []."""
    if os.environ.get("SUBIR", "").lower() == "no" or not os.environ.get("GH_TOKEN"):
        return []
    try:
        if subprocess.run(["gh", "release", "view", TAG, "-R", REPO], capture_output=True).returncode != 0:
            subprocess.run(["gh", "release", "create", TAG, "-R", REPO, "--title", "Cotizaciones de JR Web Studio",
                            "--notes", "Propuestas en PDF que arma el Cotizador. Solo para Jeff: él decide si las manda."],
                           check=True, capture_output=True, text=True)
        subprocess.run(["gh", "release", "upload", TAG, "-R", REPO, "--clobber", *map(str, rutas)],
                       check=True, capture_output=True, text=True)
        return [f"https://github.com/{REPO}/releases/download/{TAG}/{Path(r).name}" for r in rutas]
    except subprocess.CalledProcessError as e:
        log("[aviso] no pude subir la cotización:", (e.stderr or "")[:300])
        return []


def avisar(texto, url=None, titulo="Cotizador: propuesta lista"):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    log("AVISO:", texto, url or "")
    if not tema:
        return
    msg = {"topic": tema, "title": titulo, "message": texto[:3900], "tags": ["page_facing_up"]}
    if url:
        msg["click"] = url
        msg["actions"] = [{"action": "view", "label": "Ver la propuesta", "url": url}]
    try:
        req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20)
    except Exception as e:  # noqa
        log("[aviso] ntfy:", e)


def recordar_precios():
    url = f"https://github.com/{REPO}/edit/main/estado/precios_jr.json"
    avisar("Un negocio pidió precio, pero todavía no pusiste tus precios. Cambia cada 'PON TU PRECIO' por el número "
           "y yo armo la propuesta sola (la tengo en la lista de espera).", url, "Cotizador: faltan tus precios")


def cotizar(negocio, idiomas=("es", "en")):
    """Arma y sube la propuesta. Devuelve True si quedó hecha, False si faltan precios."""
    p = leer_precios()
    if not precios_listos(p):
        return False
    rutas = [crear_pdf(negocio, i, p) for i in idiomas]
    links = subir(rutas)
    if links:
        avisar(f"Propuesta para {negocio} lista con 40% descuento lanzamiento ({' y '.join('español' if i == 'es' else 'inglés' for i in idiomas)}). "
               "Revísala y mándasela tú si te gusta. Yo no le envío nada.", links[0])
    else:
        avisar(f"Propuesta para {negocio} hecha (con 40% descuento lanzamiento): " + ", ".join(r.name for r in rutas))
    return True


def main():
    negocio = os.environ.get("NEGOCIO", "").strip()
    if not negocio:
        log("Precios listos:", precios_listos())
        return
    idioma = os.environ.get("IDIOMA", "").strip().lower()
    if not cotizar(negocio, (idioma,) if idioma in ("es", "en") else ("es", "en")):
        recordar_precios()


if __name__ == "__main__":
    main()
