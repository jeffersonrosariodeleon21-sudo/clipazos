"""Socio - mini-auditoría en PDF (1 página) por negocio.

Crea clientes/auditorias/<nombre>-en.pdf y -es.pdf: qué le pasa a un negocio local sin web propia
(sin reservas en línea, sin horario ni fotos propias en Google, etc.).
Solo dice cosas ciertas por lo que sabemos del negocio. NO inventa números ni estadísticas.
No usa librerías extra (el PDF se escribe a mano) y nunca se envía solo: el link va en clientes/HOY.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo  # noqa: E402  (para usar el mismo nombre de archivo)

TEXTOS = {
    "en": {
        "titulo": "Quick Online Presence Check",
        "para": "Prepared for",
        "por": "by Jefferson, JR Web Studio",
        "hallazgo_si": "What we found: we could not find a website of its own for this business.",
        "hallazgo_no": "What we found: we could not find a website of its own for this business (to be double-checked).",
        "revisado": "What we saw that could work better",
        "sub": "What clients cannot do today without their own website",
        "puntos": [
            ("Cannot check services, hours or prices easily at night.", "Clients cannot check your full service list, exact hours or request a quote outside business hours when phone calls are missed."),
            ("No online booking or appointment scheduling.", "Potential customers looking to book or schedule an appointment online cannot do so directly."),
            ("Hours, prices and services depend on third parties.", "Information lives on Google Maps, Yelp or social media, where it can be outdated or edited by others."),
            ("No place that is 100% yours.", "Social media accounts can change their rules or disappear; a website with your own name is yours."),
            ("Harder to trust at first glance.", "Many people look for a website before calling or visiting a new place."),
        ],
        "tienes": "What we do see",
        "tel": "Phone listed", "redes": "Social media", "dir": "Address",
        "prop": "What we propose",
        "prop_t": "A simple, mobile-friendly website with your name, services, hours, photos, a call/WhatsApp button and a map. "
                  "We can prepare a free sample first, with no commitment.",
        "demo": "Free sample", "contacto": "Contact: Jefferson - JR Web Studio",
        "nota": "This check is based only on public information and may not be complete.",
    },
    "es": {
        "titulo": "Mini-auditoría de presencia en internet",
        "para": "Preparada para",
        "por": "por Jefferson, JR Web Studio",
        "hallazgo_si": "Lo que encontramos: no encontramos una página web propia de este negocio.",
        "hallazgo_no": "Lo que encontramos: no encontramos una página web propia de este negocio (por confirmar).",
        "revisado": "Lo que vimos que puede funcionar mejor",
        "sub": "Lo que los clientes no pueden hacer hoy sin una web propia",
        "puntos": [
            ("No pueden ver servicios, horario o precios de noche.", "Los clientes no pueden consultar con calma tus servicios, horario exacto o pedir una cotización fuera del horario de oficina cuando nadie responde el teléfono."),
            ("Sin reservas ni citas en línea.", "Las personas que prefieren agendar una cita o reservar por internet no tienen dónde hacerlo directamente."),
            ("Horario, precios y servicios dependen de terceros.", "La información vive en Google Maps, Yelp o redes, donde puede estar desactualizada o ser editada por otros."),
            ("Sin un lugar 100% tuyo.", "Las redes sociales pueden cambiar sus reglas o desaparecer; una web con tu nombre es tuya."),
            ("Cuesta más generar confianza.", "Mucha gente busca una página web antes de llamar o visitar un lugar nuevo."),
        ],
        "tienes": "Lo que sí vemos",
        "tel": "Teléfono", "redes": "Redes", "dir": "Dirección",
        "prop": "Lo que proponemos",
        "prop_t": "Una web sencilla, que se vea bien en el celular, con tu nombre, servicios, horario, fotos, botón de llamar/WhatsApp y mapa. "
                  "Primero podemos prepararte un ejemplo gratis, sin compromiso.",
        "demo": "Ejemplo gratis", "contacto": "Contacto: Jefferson - JR Web Studio",
        "nota": "Esta revisión usa solo información pública y puede no estar completa.",
    },
}


def _limpia(t):
    """Deja solo letras que el PDF básico entiende y protege los símbolos especiales del PDF."""
    t = str(t).replace("’", "'").replace("—", "-").replace("–", "-").replace("“", '"').replace("”", '"')
    t = t.encode("cp1252", "replace").decode("cp1252")
    return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _lineas(texto, tam, ancho):
    """Parte un texto en líneas (cálculo aproximado del ancho de Helvetica)."""
    maxc = max(10, int(ancho / (tam * 0.5)))
    out, act = [], ""
    for p in str(texto).split():
        if len(act) + len(p) + 1 > maxc and act:
            out.append(act)
            act = p
        else:
            act = (act + " " + p).strip()
    if act:
        out.append(act)
    return out


def hacer_pdf(c, idioma="en"):
    """Devuelve los bytes del PDF de 1 página."""
    T = TEXTOS[idioma]
    ops = []  # comandos de dibujo
    y = [740]

    def texto(s, tam=11, negrita=False, x=50, color=(0.1, 0.1, 0.1), ancho=495, sube=None):
        for linea in _lineas(s, tam, ancho):
            ops.append(f"BT /{'F2' if negrita else 'F1'} {tam} Tf {color[0]} {color[1]} {color[2]} rg {x} {y[0]:.1f} Td ({_limpia(linea)}) Tj ET")
            y[0] -= sube or tam * 1.35

    ops.append("0.36 0.24 0.77 rg 0 842 595 -70 re f")  # franja de color arriba
    ops.append(f"BT /F2 20 Tf 1 1 1 rg 50 805 Td ({_limpia(T['titulo'])}) Tj ET")
    ops.append(f"BT /F1 10 Tf 1 1 1 rg 50 788 Td ({_limpia(T['por'])}) Tj ET")
    texto(f"{T['para']}: {c['nombre']}", 15, True, sube=22)
    sub = " - ".join(x for x in (c.get("tipo_es"), c.get("pueblo")) if x)
    if sub:
        texto(sub, 10.5, color=(0.35, 0.35, 0.35), sube=20)
    encontrado = [h[idioma] for h in c.get("hallazgos") or []]
    if not encontrado:
        texto(T["hallazgo_si"] if c.get("confirmado") else T["hallazgo_no"], 11.5, True, sube=26)
    texto(T["revisado"] if encontrado else T["sub"], 13, True, color=(0.36, 0.24, 0.77), sube=20)
    tipo_osm = str(c.get("tipo", "")).lower()
    tipo_es = str(c.get("tipo_es", "")).lower()
    if "dentist" in tipo_osm or "dental" in tipo_es or "clínica dental" in tipo_es:
        puntos_a_usar = T.get("puntos_dental", T["puntos"])
    elif any(k in tipo_osm or k in tipo_es for k in ("workshop", "taller", "mechanic", "auto", "carpenter", "cabinet", "upholsterer", "blacksmith", "metal", "joinery", "chapistería")):
        puntos_a_usar = T.get("puntos_taller", T["puntos"])
    else:
        puntos_a_usar = T["puntos"]

    for h in encontrado[:7]:  # lo que Socio vio de verdad en este negocio
        texto("- " + h, 11, sube=20)
    for tit, det in puntos_a_usar if not encontrado else []:
        texto("- " + tit, 11, True, sube=15)
        texto(det, 10.5, x=62, ancho=480, sube=20)
    datos = [(T["dir"], " ".join(x for x in (c.get("direccion"), c.get("pueblo")) if x)),
             (T["tel"], c.get("telefono")), (T["redes"], c.get("redes"))]
    datos = [(k, v) for k, v in datos if v]
    if datos:
        y[0] -= 4
        texto(T["tienes"], 13, True, color=(0.36, 0.24, 0.77), sube=20)
        for k, v in datos:
            texto(f"{k}: {v}", 10.5, sube=16)
    y[0] -= 8
    texto(T["prop"], 13, True, color=(0.36, 0.24, 0.77), sube=20)
    texto(T["prop_t"], 11, sube=20)
    if c.get("demo"):
        texto(f"{T['demo']}: {c['demo']}", 10.5, True, sube=20)
    texto(T["contacto"], 11, True, sube=20)
    ops.append(f"BT /F1 8.5 Tf 0.45 0.45 0.45 rg 50 40 Td ({_limpia(T['nota'])}) Tj ET")

    flujo = "\n".join(ops).encode("cp1252", "replace")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(flujo) + flujo + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    pdf = bytearray(b"%PDF-1.4\n")
    pos = []
    for i, o in enumerate(objs, 1):
        pos.append(len(pdf))
        pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for p in pos:
        pdf += b"%010d 00000 n \n" % p
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(pdf)


def crear(c, carpeta):
    """Escribe los PDF (inglés y español). Devuelve {'en': nombre.pdf, 'es': nombre.pdf}."""
    carpeta.mkdir(parents=True, exist_ok=True)
    base = demo.slug(c)
    out = {}
    for idioma in ("en", "es"):
        nombre = f"{base}-{idioma}.pdf"
        (carpeta / nombre).write_bytes(hacer_pdf(c, idioma))
        out[idioma] = nombre
    return out
