"""Plantillas de webs para vender (idea 18 del plan de 30).

Solo cuando Jeff la pide hace UNA plantilla de página web para un tipo de negocio (barbería, restaurante, plomero...):
  - index.html (una sola página, se ve bien en celular, colores y textos fáciles de cambiar),
  - LEEME/README y licencia, todo en un .zip listo para vender en Etsy o Gumroad,
  - preview.png (foto de la plantilla para la ficha) y ficha.txt (título, descripción y 13 etiquetas).
Lo deja en un release de GitHub y avisa al teléfono. NUNCA crea cuentas ni publica: eso lo hace Jeff.
Sin fotos ajenas (todo es diseño con código). Gemini (gratis) escribe los textos; si falla, usa textos propios.
No usa Claude.

Variables: GEMINI_API_KEY (opcional), NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY, NICHO (opcional), SUBIR (no = sin release).
"""
import html
import json
import os
import random
import re
import subprocess
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
ESTADO = RAIZ / "estado" / "plantillas.json"
SALIDA = RAIZ / "salida_plantillas"
NY = ZoneInfo("America/New_York")
CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()
NTFY = os.environ.get("NTFY_TOPIC", "").strip()
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")

# nicho: (nombre en inglés, nombre en español, color principal, color de acento, servicios de respaldo)
NICHOS = {
    "barber": ("Barber Shop", "barbería", "#1d2433", "#c8a15a", ["Classic Haircut", "Skin Fade", "Beard Trim", "Hot Towel Shave", "Kids Cut", "Line Up"]),
    "nails": ("Nail Salon", "salón de uñas", "#7a2e4f", "#f2b8c6", ["Manicure", "Pedicure", "Gel Nails", "Acrylics", "Nail Art", "Spa Treatment"]),
    "restaurant": ("Restaurant", "restaurante", "#5b1a12", "#e9a23b", ["Dine In", "Takeout", "Catering", "Private Events", "Lunch Specials", "Family Meals"]),
    "cleaning": ("Cleaning Service", "limpieza", "#0f5c4d", "#7fd6c2", ["Home Cleaning", "Deep Cleaning", "Move In / Move Out", "Office Cleaning", "Post-Construction", "Recurring Plans"]),
    "plumber": ("Plumbing Company", "plomería", "#123c69", "#f2a541", ["Leak Repair", "Drain Cleaning", "Water Heaters", "Bathroom Plumbing", "Kitchen Plumbing", "24/7 Emergencies"]),
    "landscaping": ("Landscaping", "jardinería", "#22472a", "#a7c957", ["Lawn Care", "Landscape Design", "Hedge Trimming", "Mulch & Planting", "Seasonal Cleanup", "Snow Removal"]),
    "auto": ("Auto Repair Shop", "taller mecánico", "#202326", "#e4572e", ["Diagnostics", "Brakes", "Oil Change", "Engine Repair", "Tires & Alignment", "AC Service"]),
    "trainer": ("Personal Trainer", "entrenador personal", "#141414", "#d7f75b", ["1-on-1 Training", "Weight Loss Plans", "Strength Programs", "Online Coaching", "Nutrition Guidance", "Group Classes"]),
    "bakery": ("Bakery", "panadería", "#6b3f23", "#f4c095", ["Fresh Bread", "Custom Cakes", "Pastries", "Cupcakes", "Wedding Cakes", "Catering Trays"]),
    "photographer": ("Photographer", "fotógrafo", "#1b1b1f", "#e0c3a0", ["Portraits", "Weddings", "Events", "Family Sessions", "Headshots", "Product Photos"]),
    "realtor": ("Real Estate Agent", "agente de bienes raíces", "#1f3b4d", "#d4af37", ["Buying a Home", "Selling a Home", "Free Home Valuation", "First-Time Buyers", "Rentals", "Investment Properties"]),
    "coffee": ("Coffee Shop", "cafetería", "#3e2a20", "#d9a066", ["Espresso Drinks", "Cold Brew", "Breakfast", "Pastries", "Catering", "Gift Cards"]),
    "roofing": ("Roofing Contractor", "techos", "#2b2d42", "#ef8354", ["Roof Repair", "Roof Replacement", "Inspections", "Gutters", "Storm Damage", "Free Estimates"]),
    "grooming": ("Dog Grooming", "peluquería de perros", "#2f4858", "#f6ae2d", ["Full Groom", "Bath & Brush", "Nail Trim", "Puppy Groom", "De-shedding", "Teeth Cleaning"]),
    "hvac": ("HVAC Company", "aire acondicionado y calefacción", "#0b3954", "#ff5a5f", ["AC Repair", "Heating Repair", "New Installations", "Maintenance Plans", "Duct Cleaning", "Emergency Service"]),
    "tax": ("Tax Preparer", "impuestos", "#1e3d59", "#17b890", ["Personal Taxes", "Business Taxes", "Bookkeeping", "ITIN Applications", "Tax Planning", "IRS Letters Help"]),
    "yoga": ("Yoga Studio", "estudio de yoga", "#3d405b", "#e07a5f", ["Beginner Yoga", "Vinyasa Flow", "Hot Yoga", "Meditation", "Private Sessions", "Workshops"]),
    "moving": ("Moving Company", "mudanzas", "#14213d", "#fca311", ["Local Moves", "Long Distance", "Packing", "Storage", "Office Moves", "Furniture Assembly"]),
}
ESTILOS = ["claro", "oscuro", "suave"]  # se van turnando para que cada plantilla se vea distinta


def log(*a):
    print(*a, flush=True)


def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {"hechas": []}


def gemini(prompt):
    if not CLAVE:
        return None
    for m in ("gemini-flash-latest", "gemini-flash-lite-latest"):
        try:
            cuerpo = {"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"temperature": 0.8, "responseMimeType": "application/json"}}
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={CLAVE}",
                                         data=json.dumps(cuerpo).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                t = json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(t[t.find("{"):t.rfind("}") + 1])
        except Exception as e:  # noqa
            log(f"[aviso] gemini {m}: {str(e)[:150]}")
    return None


def textos_respaldo(n):
    nombre, _, _, _, servicios = NICHOS[n]
    return {
        "business_name": f"Your {nombre}",
        "tagline": f"The {nombre.lower()} your neighborhood trusts",
        "hero_sub": "Friendly, reliable and local. Book today and see why customers keep coming back.",
        "services": [{"name": s, "desc": "Describe this service in one or two short sentences."} for s in servicios],
        "about": f"We are a local {nombre.lower()} that cares about quality, honest prices and great service. "
                 "Tell your story here: how you started, what makes you different and why customers love you.",
        "stats": [{"n": "10+", "label": "Years of experience"}, {"n": "500+", "label": "Happy customers"},
                  {"n": "5.0", "label": "Average rating"}],
        "testimonials": [{"text": "Write a real review from one of your customers here.", "name": "Customer Name"}] * 3,
        "pricing": [{"name": "Basic", "price": "$00", "features": ["Feature one", "Feature two", "Feature three"]},
                    {"name": "Popular", "price": "$00", "features": ["Everything in Basic", "Feature four", "Feature five"]},
                    {"name": "Premium", "price": "$00", "features": ["Everything in Popular", "Feature six", "Feature seven"]}],
        "faq": [{"q": "Do you offer free estimates?", "a": "Answer your customers' most common questions here."},
                {"q": "What areas do you serve?", "a": "List the towns or neighborhoods you cover."},
                {"q": "How can I book?", "a": "Call us, send a message or use the contact form below."},
                {"q": "What payment methods do you accept?", "a": "Cash, cards and the apps you accept."}],
        "cta": "Ready to get started? Contact us today.",
    }


def textos(n):
    nombre, _, _, _, servicios = NICHOS[n]
    j = gemini(f"""Write the website copy (in English) for a ONE-PAGE website TEMPLATE for a small local business: a {nombre}.
It is a template that a business owner will buy and edit, so use a made-up generic business name (no real brands),
no real addresses, no fake statistics presented as real (use round placeholder numbers like "10+").
Testimonials must be clearly placeholders (names like "Customer Name" or "Happy Client") because the buyer replaces them.
Prices in the pricing section must be "$00". Short, warm, professional, conversion-focused.
Answer ONLY with JSON: {{"business_name": "...", "tagline": "max 8 words", "hero_sub": "max 22 words",
"services": [6 items {{"name": "max 4 words", "desc": "max 18 words"}}] (ideas: {', '.join(servicios)}),
"about": "50-70 words", "stats": [3 items {{"n": "10+", "label": "max 3 words"}}],
"testimonials": [3 items {{"text": "max 25 words", "name": "placeholder name"}}],
"pricing": [3 items {{"name": "...", "price": "$00", "features": [3-4 short items]}}],
"faq": [4 items {{"q": "...", "a": "max 25 words"}}], "cta": "max 10 words"}}""")
    base = textos_respaldo(n)
    if not isinstance(j, dict):
        return base
    for k, v in base.items():  # si a Gemini le falta algo, se completa con el respaldo
        if not j.get(k) or (isinstance(v, list) and (not isinstance(j[k], list) or len(j[k]) < len(v) - 1)):
            j[k] = v
    for t in j["testimonials"]:  # nunca reseñas que parezcan reales
        t["name"] = "Customer Name"
    for p in j["pricing"]:
        p["price"] = "$00"
    return j


def pagina(n, t, estilo):
    nombre, _, color, acento, _ = NICHOS[n]
    e = lambda s: html.escape(str(s))  # noqa: E731
    fondo, texto, tarjeta, suave = {"claro": ("#ffffff", "#1d1d1f", "#f6f7f9", "#eef0f4"),
                                    "oscuro": ("#0f1115", "#f2f2f2", "#181b22", "#1f232c"),
                                    "suave": ("#fbf7f2", "#2a2522", "#ffffff", "#f3ece3")}[estilo]
    letra = {"claro": ("Poppins", "Inter"), "oscuro": ("Bebas Neue", "Inter"), "suave": ("Playfair Display", "Lato")}[estilo]
    servicios = "".join(f'<div class="card"><div class="ico">{i:02d}</div><h3>{e(s["name"])}</h3><p>{e(s["desc"])}</p></div>'
                        for i, s in enumerate(t["services"][:6], 1))
    stats = "".join(f'<div><b>{e(s["n"])}</b><span>{e(s["label"])}</span></div>' for s in t["stats"][:3])
    reseñas = "".join(f'<figure class="card"><div class="stars">★★★★★</div><blockquote>“{e(r["text"])}”</blockquote>'
                      f'<figcaption>— {e(r["name"])}</figcaption></figure>' for r in t["testimonials"][:3])
    precios = "".join(
        f'<div class="card plan{" top" if i == 1 else ""}"><h3>{e(p["name"])}</h3><div class="price">{e(p["price"])}</div>'
        f'<ul>{"".join(f"<li>{e(x)}</li>" for x in p["features"][:5])}</ul><a class="btn" href="#contact">Choose plan</a></div>'
        for i, p in enumerate(t["pricing"][:3]))
    faq = "".join(f'<details><summary>{e(q["q"])}</summary><p>{e(q["a"])}</p></details>' for q in t["faq"][:5])
    galeria = "".join(f'<div class="ph ph{i}"><span>Your photo {i}</span></div>' for i in range(1, 7))
    f1, f2 = letra
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(t["business_name"])} | {e(nombre)}</title>
<meta name="description" content="{e(t["hero_sub"])}">
<!-- ============================================================
  EASY EDITING GUIDE
  1) Colors: change the values in :root below (--main and --accent).
  2) Texts: search for any text on this page and replace it.
  3) Photos: replace each <div class="ph ..."> with <img src="your-photo.jpg" alt="...">.
  4) Contact form: see README.txt (free options to receive messages).
============================================================= -->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family={f1.replace(' ', '+')}:wght@400;600;700&family={f2.replace(' ', '+')}:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{{--main:{color};--accent:{acento};--bg:{fondo};--text:{texto};--card:{tarjeta};--soft:{suave};--radius:16px}}
*{{box-sizing:border-box;margin:0;padding:0}}html{{scroll-behavior:smooth}}
body{{font-family:'{f2}',system-ui,sans-serif;background:var(--bg);color:var(--text);line-height:1.6}}
h1,h2,h3{{font-family:'{f1}',Georgia,serif;line-height:1.15}}
a{{color:inherit;text-decoration:none}}
.wrap{{max-width:1120px;margin:auto;padding:0 20px}}
nav{{position:sticky;top:0;z-index:9;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--soft)}}
nav .wrap{{display:flex;align-items:center;justify-content:space-between;height:68px}}
.logo{{font-family:'{f1}',serif;font-weight:700;font-size:1.3rem}}.logo i{{color:var(--accent);font-style:normal}}
.links a{{margin-left:22px;font-size:.95rem;opacity:.8}}.links a:hover{{opacity:1;color:var(--accent)}}
.btn{{display:inline-block;background:var(--accent);color:#111;padding:13px 26px;border-radius:999px;font-weight:600;transition:transform .2s}}
.btn:hover{{transform:translateY(-2px)}}.btn.ghost{{background:transparent;border:2px solid currentColor;color:inherit}}
.hero{{background:linear-gradient(135deg,var(--main),color-mix(in srgb,var(--main) 70%,#000));color:#fff;padding:110px 0 120px;position:relative;overflow:hidden}}
.hero:after{{content:"";position:absolute;right:-120px;top:-120px;width:420px;height:420px;border-radius:50%;background:var(--accent);opacity:.18}}
.hero h1{{font-size:clamp(2.4rem,6vw,4.2rem);max-width:760px}}.hero p{{font-size:1.2rem;max-width:620px;margin:18px 0 30px;opacity:.9}}
.hero .btn{{margin-right:12px;margin-bottom:10px}}
section{{padding:90px 0}}.eyebrow{{color:var(--accent);font-weight:600;text-transform:uppercase;letter-spacing:.12em;font-size:.8rem}}
h2{{font-size:clamp(1.9rem,4vw,2.7rem);margin:8px 0 34px}}
.grid{{display:grid;gap:20px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}}
.card{{background:var(--card);border-radius:var(--radius);padding:28px;border:1px solid var(--soft)}}
.card h3{{margin:10px 0 8px;font-size:1.2rem}}.card p{{opacity:.8}}
.ico{{width:48px;height:48px;border-radius:12px;background:var(--main);color:var(--accent);display:grid;place-items:center;font-weight:700}}
.about{{display:grid;gap:40px;grid-template-columns:1.1fr 1fr;align-items:center}}
.stats{{display:flex;gap:30px;margin-top:28px;flex-wrap:wrap}}.stats b{{display:block;font-size:2rem;color:var(--accent);font-family:'{f1}',serif}}
.stats span{{font-size:.9rem;opacity:.75}}
.gallery{{display:grid;gap:14px;grid-template-columns:repeat(3,1fr)}}
.ph{{aspect-ratio:4/3;border-radius:var(--radius);display:grid;place-items:center;color:#fff;font-size:.9rem;opacity:.95;
background:linear-gradient(135deg,var(--main),var(--accent))}}.ph2,.ph5{{background:linear-gradient(135deg,var(--accent),var(--main))}}
.ph span{{background:#0006;padding:6px 12px;border-radius:999px}}
.soft{{background:var(--soft)}}.stars{{color:var(--accent);letter-spacing:3px}}blockquote{{margin:12px 0;font-size:1.05rem}}
figcaption{{opacity:.7;font-size:.9rem}}
.plan{{text-align:center}}.plan.top{{border:2px solid var(--accent);transform:scale(1.03)}}.price{{font-size:2.4rem;font-weight:700;margin:6px 0 14px;color:var(--accent)}}
.plan ul{{list-style:none;margin-bottom:22px}}.plan li{{padding:7px 0;border-bottom:1px dashed var(--soft)}}
details{{background:var(--card);border-radius:12px;padding:18px 22px;margin-bottom:12px;border:1px solid var(--soft)}}
summary{{cursor:pointer;font-weight:600}}details p{{margin-top:10px;opacity:.85}}
.contact{{display:grid;gap:30px;grid-template-columns:1fr 1.2fr}}
form{{display:grid;gap:12px}}input,textarea{{width:100%;padding:14px;border-radius:12px;border:1px solid var(--soft);background:var(--card);color:var(--text);font:inherit}}
textarea{{min-height:130px}}button.btn{{border:0;cursor:pointer;font:inherit;font-weight:600}}
.cta{{background:var(--main);color:#fff;text-align:center;border-radius:24px;padding:60px 24px;margin:0 20px}}
footer{{padding:40px 0;text-align:center;opacity:.7;font-size:.9rem}}
@media(max-width:820px){{.links{{display:none}}.about,.contact{{grid-template-columns:1fr}}.gallery{{grid-template-columns:repeat(2,1fr)}}.plan.top{{transform:none}}}}
</style>
</head>
<body>
<nav><div class="wrap"><a class="logo" href="#">{e(t["business_name"])}<i>.</i></a>
<div class="links"><a href="#services">Services</a><a href="#about">About</a><a href="#pricing">Pricing</a><a href="#faq">FAQ</a><a href="#contact">Contact</a></div>
<a class="btn" href="#contact">Book now</a></div></nav>

<header class="hero"><div class="wrap">
<p class="eyebrow" style="color:var(--accent)">{e(nombre)}</p>
<h1>{e(t["tagline"])}</h1><p>{e(t["hero_sub"])}</p>
<a class="btn" href="#contact">Get a free quote</a><a class="btn ghost" href="tel:+10000000000">Call (000) 000-0000</a>
</div></header>

<section id="services"><div class="wrap"><p class="eyebrow">What we do</p><h2>Our services</h2>
<div class="grid">{servicios}</div></div></section>

<section id="about" class="soft"><div class="wrap about"><div><p class="eyebrow">About us</p><h2>Why customers choose us</h2>
<p>{e(t["about"])}</p><div class="stats">{stats}</div></div>
<div class="ph ph1" style="aspect-ratio:1"><span>Your best photo here</span></div></div></section>

<section id="gallery"><div class="wrap"><p class="eyebrow">Our work</p><h2>Gallery</h2><div class="gallery">{galeria}</div></div></section>

<section class="soft"><div class="wrap"><p class="eyebrow">Reviews</p><h2>What customers say</h2>
<div class="grid">{reseñas}</div></div></section>

<section id="pricing"><div class="wrap"><p class="eyebrow">Pricing</p><h2>Simple, honest prices</h2>
<div class="grid">{precios}</div></div></section>

<section id="faq" class="soft"><div class="wrap"><p class="eyebrow">FAQ</p><h2>Questions? Answers.</h2>{faq}</div></section>

<section id="contact"><div class="wrap contact"><div><p class="eyebrow">Contact</p><h2>Let's talk</h2>
<p>📍 123 Main Street, Your City<br>📞 (000) 000-0000<br>✉️ hello@yourbusiness.com<br>🕘 Mon–Sat · 9am–6pm</p></div>
<form action="#" method="post" onsubmit="alert('Connect this form first: see README.txt');return false">
<input name="name" placeholder="Your name" required><input name="phone" placeholder="Phone number">
<input name="email" type="email" placeholder="Email"><textarea name="message" placeholder="How can we help?"></textarea>
<button class="btn" type="submit">Send message</button></form></div></section>

<div class="cta"><h2 style="margin:0 0 18px">{e(t["cta"])}</h2><a class="btn" href="#contact">Contact us</a></div>
<footer>© <span id="y"></span> {e(t["business_name"])} · All rights reserved</footer>
<script>document.getElementById('y').textContent=new Date().getFullYear()</script>
</body>
</html>
"""


LEEME = """HOW TO USE YOUR WEBSITE TEMPLATE
================================
1) Open index.html with any text editor (Notepad, TextEdit, VS Code).
2) Change the texts: search the sample texts and write your own (business name, services, phone, address).
3) Change the colors: at the top of the file, inside ":root", edit --main and --accent (any color code, e.g. #1d2433).
4) Add your photos: put your images next to index.html and replace each <div class="ph ..."> block with
   <img src="my-photo.jpg" alt="Describe the photo" style="width:100%;border-radius:16px">
5) Contact form: to receive messages by email for free, create a form at formspree.io (or similar) and paste
   its address in <form action="..."> (and remove the onsubmit="..." part).
6) Publish for free: drag the folder to app.netlify.com/drop, or use GitHub Pages / Cloudflare Pages.

The reviews and numbers in the template are SAMPLES: replace them with your real reviews and data.
"""

LICENCIA = """LICENSE
You may use this template for your own business or for ONE client project per purchase, and edit it as you like.
You may not resell or share this template (edited or not) as a template, theme or digital product.
Fonts are from Google Fonts (free, open license). No photos are included.
"""


def captura(html_ruta, png_ruta):
    """Foto de la plantilla para la ficha (si Playwright está instalado)."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1280, "height": 960}, device_scale_factor=2)
            pg.goto(html_ruta.resolve().as_uri(), wait_until="networkidle", timeout=60000)
            pg.screenshot(path=str(png_ruta))  # la portada (para la foto principal de la ficha)
            pg2 = b.new_page(viewport={"width": 1280, "height": 960}, device_scale_factor=1)
            pg2.goto(html_ruta.resolve().as_uri(), wait_until="networkidle", timeout=60000)
            pg2.screenshot(path=str(png_ruta.with_name("preview-completa.png")), full_page=True)
            b.close()
        return True
    except Exception as e:  # noqa
        log("[aviso] no pude sacar la foto:", type(e).__name__, str(e)[:200])
        return False


def ficha(n, t):
    nombre = NICHOS[n][0]
    etiquetas = [f"{nombre.lower()} website"[:20], "website template", "html template", "small business site",
                 "landing page", "one page website", f"{n} template"[:20], "editable website", "mobile responsive",
                 "business website", "web design", "diy website", "local business"]
    return (f"TÍTULO (Etsy/Gumroad):\n{nombre} Website Template | One Page HTML Site | Editable Small Business Website, Mobile Responsive\n\n"
            f"DESCRIPCIÓN:\nLaunch a professional website for your {nombre.lower()} today. This one-page template is clean, "
            "modern and fully responsive (looks great on phones). Easy to edit: change texts, colors and photos with any "
            "text editor, no coding experience needed.\n\nWHAT'S INCLUDED:\n• index.html (one-page website)\n"
            "• Sections: hero, services, about, gallery, reviews, pricing, FAQ, contact form\n• Easy color settings (2 colors)\n"
            "• Step-by-step README to edit and publish for free (Netlify, GitHub Pages, Cloudflare Pages)\n\n"
            "PLEASE NOTE: this is a digital download. No physical item will be shipped. Photos are not included "
            "(placeholders show where they go). Sample reviews and numbers are placeholders to replace with your own.\n\n"
            "ETIQUETAS (13, máx. 20 letras cada una):\n" + ", ".join(etiquetas) + "\n\n"
            "PRECIO: lo pones tú (Jeff). Archivo para subir: el .zip. Foto para la ficha: preview.png.\n")


def avisar(texto, url=None):
    log("AVISO:", texto, url or "")
    if not NTFY:
        return
    msg = {"topic": NTFY, "title": "Plantilla de web lista para vender", "message": texto, "tags": ["art"]}
    if url:
        msg["click"] = url
        msg["actions"] = [{"action": "view", "label": "Ver la plantilla", "url": url}]
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode(),
                                                      headers={"Content-Type": "application/json"}), timeout=20)
    except Exception as e:  # noqa
        log("[aviso] ntfy:", e)


def main():
    est = leer_estado()
    hechas = [h["nicho"] for h in est.get("hechas", [])]
    n = os.environ.get("NICHO", "").strip()
    if n not in NICHOS:
        libres = [k for k in NICHOS if k not in hechas] or list(NICHOS)
        n = libres[0] if libres else random.choice(list(NICHOS))
    estilo = ESTILOS[len(hechas) % len(ESTILOS)]
    log(f"Plantilla de esta semana: {NICHOS[n][0]} (estilo {estilo})")
    t = textos(n)
    SALIDA.mkdir(exist_ok=True)
    carpeta = SALIDA / f"{n}-website-template"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "index.html").write_text(pagina(n, t, estilo), encoding="utf-8")
    (carpeta / "README.txt").write_text(LEEME, encoding="utf-8")
    (carpeta / "LICENSE.txt").write_text(LICENCIA, encoding="utf-8")
    zip_ruta = SALIDA / f"{n}-website-template.zip"
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for f in carpeta.iterdir():
            z.write(f, f"{carpeta.name}/{f.name}")
    (SALIDA / "ficha.txt").write_text(ficha(n, t), encoding="utf-8")
    archivos = [zip_ruta, SALIDA / "ficha.txt"]
    if captura(carpeta / "index.html", SALIDA / "preview.png"):
        archivos += [SALIDA / "preview.png", SALIDA / "preview-completa.png"]
    hoy = f"{datetime.now(NY):%Y-%m-%d}"
    link = None
    if os.environ.get("SUBIR", "").lower() != "no" and os.environ.get("GH_TOKEN"):
        tag = f"plantilla-{hoy}-{n}"
        try:
            subprocess.run(["gh", "release", "create", tag, *map(str, archivos), "-R", REPO, "--title",
                            f"Plantilla web: {NICHOS[n][0]}", "--notes",
                            "Plantilla lista para vender en Etsy o Gumroad (tú creas la cuenta, pones el precio y la publicas).\n\n"
                            + (SALIDA / "ficha.txt").read_text(encoding="utf-8")], check=True, capture_output=True, text=True)
            link = f"https://github.com/{REPO}/releases/tag/{tag}"
        except subprocess.CalledProcessError as e:
            log("release:", (e.stderr or "")[:300])
    avisar(f"Hice la plantilla de web para {NICHOS[n][1]} ({NICHOS[n][0]}). Lleva el .zip para vender, la foto y la ficha "
           "con título, descripción y etiquetas. Tú decides si la subes a Etsy o Gumroad y a qué precio.", link)
    est.setdefault("hechas", []).append({"fecha": hoy, "nicho": n, "estilo": estilo, "link": link})
    est["hechas"] = est["hechas"][-100:]
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
