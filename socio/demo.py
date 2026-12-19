"""Socio - web de ejemplo para cada negocio (página estática, gratis, en GitHub Pages).

Crea clientes/demos/<nombre>.html con el nombre, tipo, pueblo y colores del negocio.
Nunca se envía sola: el link solo se pone en clientes/HOY.md para que Jeff decida.
"""
import hashlib
import html
import re
import unicodedata

# (color principal, color de fondo suave, frase, servicios) por tipo de negocio
PALETAS = {
    "hairdresser": ("#c2185b", "#fff0f6", "Tu estilo, nuestro arte", ["Cortes", "Color", "Peinados"]),
    "barber": ("#1f2a44", "#eef1f7", "Cortes y barba al estilo de siempre", ["Corte clásico", "Afeitado", "Barba"]),
    "beauty": ("#b83280", "#fff0f8", "Date un momento para ti", ["Faciales", "Cejas", "Maquillaje"]),
    "nails": ("#d6336c", "#fff0f5", "Uñas perfectas, siempre", ["Manicura", "Pedicura", "Diseños"]),
    "restaurant": ("#b3261e", "#fff4ee", "Sabor casero, hecho con cariño", ["Menú del día", "Para llevar", "Catering"]),
    "cafe": ("#6d4c41", "#f6efe9", "Tu café de cada mañana", ["Café", "Postres", "Desayunos"]),
    "fast_food": ("#e8590c", "#fff4e6", "Rápido, rico y caliente", ["Combos", "Para llevar", "Delivery"]),
    "bakery": ("#a1662f", "#fdf3e7", "Pan fresco todos los días", ["Pan", "Pasteles", "Pedidos especiales"]),
    "car_repair": ("#1c5d99", "#edf4fb", "Tu carro en buenas manos", ["Diagnóstico", "Frenos", "Aceite"]),
    "dentist": ("#0b7285", "#e9f7fa", "Sonrisas sanas para toda la familia", ["Limpieza", "Revisión", "Blanqueamiento"]),
    "plumber": ("#1864ab", "#edf3fc", "Soluciones rápidas, trabajo limpio", ["Reparaciones", "Instalación", "Emergencias"]),
    "electrician": ("#e67700", "#fff6e5", "Electricidad segura para tu casa", ["Instalación", "Reparación", "Emergencias"]),
    "cleaning": ("#2b8a3e", "#ebfbee", "Un espacio limpio, una mente tranquila", ["Casas", "Oficinas", "Mudanzas"]),
    "accountant": ("#2f4858", "#eef3f6", "Tus impuestos, sin dolores de cabeza", ["Impuestos", "Contabilidad", "Asesoría"]),
    "tax_advisor": ("#2f4858", "#eef3f6", "Tus impuestos, sin dolores de cabeza", ["Impuestos", "Contabilidad", "Asesoría"]),
}
POR_DEFECTO = ("#5f3dc4", "#f3f0ff", "Bienvenido, estamos para servirte", ["Servicios", "Precios", "Contacto"])


def slug(c):
    base = unicodedata.normalize("NFKD", c["nombre"]).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:40] or "negocio"
    return f"{base}-{hashlib.sha1(c['id'].encode()).hexdigest()[:5]}"


def pagina(c):
    color, fondo, frase, servicios = PALETAS.get(c["tipo"], POR_DEFECTO)
    e = html.escape
    lugar = ", ".join(x for x in (c.get("pueblo"), "New Jersey") if x)
    tel = e(c.get("telefono") or "")
    dir_ = e(c.get("direccion") or "")
    tarjetas = "".join(f"<div class=card><h3>{e(s)}</h3><p>Pregunta por nuestros precios y horarios.</p></div>" for s in servicios)
    contacto = ""
    if tel:
        contacto += f"<p>📞 <a href='tel:{tel}'>{tel}</a></p>"
    if dir_:
        contacto += f"<p>📍 {dir_}, {e(lugar)}</p>"
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>{e(c['nombre'])} — {e(c['tipo_es'])} en {e(lugar)}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;color:#222;background:{fondo}}}
header{{background:{color};color:#fff;padding:64px 20px;text-align:center}}
header h1{{margin:0 0 8px;font-size:2.2rem}}header p{{margin:0;font-size:1.15rem;opacity:.9}}
.btn{{display:inline-block;margin-top:22px;background:#fff;color:{color};padding:12px 26px;border-radius:30px;font-weight:700;text-decoration:none}}
main{{max-width:820px;margin:auto;padding:36px 20px}}h2{{color:{color}}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px}}
.card{{background:#fff;border-radius:14px;padding:18px;box-shadow:0 2px 8px #0001}}.card h3{{margin:0 0 6px;color:{color}}}
a{{color:{color}}}footer{{text-align:center;padding:24px;font-size:.85rem;color:#666}}
.aviso{{background:#222;color:#fff;text-align:center;padding:8px;font-size:.85rem}}
</style></head><body>
<div class=aviso>✨ Esto es un ejemplo gratis hecho por JR Web Studio para {e(c['nombre'])}. Sin compromiso.</div>
<header><h1>{e(c['nombre'])}</h1><p>{e(frase)}</p><a class=btn href="#contacto">Contáctanos</a></header>
<main><h2>Lo que hacemos</h2><div class=grid>{tarjetas}</div>
<h2 id=contacto>Visítanos</h2>{contacto or '<p>Escríbenos y te respondemos pronto.</p>'}</main>
<footer>Web de ejemplo · Diseñada por JR Web Studio, New Jersey</footer></body></html>
"""


def crear(c, carpeta):
    """Guarda la web de ejemplo y devuelve el nombre del archivo."""
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = slug(c) + ".html"
    (carpeta / nombre).write_text(pagina(c), encoding="utf-8")
    return nombre
