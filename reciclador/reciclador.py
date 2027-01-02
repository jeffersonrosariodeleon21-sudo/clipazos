"""Reciclador de contenido - convierte el mejor video del Promotor en un carrusel y en historias de Instagram.

Una vez por semana:
  1. Elige el video del Promotor con más vistas (si no hay medidas, el más reciente) que aún no se haya reciclado.
  2. Gemini (gratis) lo reescribe como 5 láminas de carrusel y 3 historias (mismo tema e idioma).
  3. Dibuja las imágenes con el mismo estilo futurista del Promotor (promotor/video.py).
  4. Según RECICLAR: "no" = solo deja las imágenes de prueba; "borrador" = borradores en Buffer; "si" = las programa.
Publica solo en el Instagram de JR Web Studio (la cuenta de Jeff). No escribe a nadie. No usa Claude.

Variables: GEMINI_API_KEY, BUFFER_API_KEY_JR, NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY, RECICLAR (no/borrador/si; default no).
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "promotor"))
import diario as P  # noqa: E402  (Gemini, Buffer, avisos del Promotor)
import video as V  # noqa: E402  (dibujo con cairo, fondo futurista)
import cv2  # noqa: E402

ESTADO = RAIZ / "estado" / "reciclador.json"
SALIDA = RAIZ / "salida_reciclador"
MODO = os.environ.get("RECICLAR", "no").strip().lower()
CW, CH = 1080, 1350  # carrusel 4:5


def leer(p, vacio):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return vacio


def elegir(hechos, hechos_rec):
    ya = {h["video_fecha_nicho"] for h in hechos_rec}
    cand = [h for h in hechos if h.get("modo") in ("si", "borrador") or h.get("video")]
    cand = [h for h in (cand or hechos) if f"{h['fecha']}|{h['nicho']}|{h['idioma']}" not in ya]
    if not cand:
        return None
    return max(cand, key=lambda h: (h.get("vistas") or 0, h["fecha"]))


def textos(h):
    lang = h["idioma"]
    nicho = next((n for n in P.NICHOS if n["id"] == h["nicho"]), P.NICHOS[0])
    tipo, nombre, hero, sub, boton, servicios = nicho[lang]
    idioma = "español latino" if lang == "es" else "American English"
    p = (f"Eres director creativo de JR Web Studio, agencia que crea páginas web de alta conversión para negocios locales. "
         f"Diseña contenido visual de impacto para carruseles e historias de Instagram dirigidos a dueños de negocios locales (barberías, talleres, salones, restaurantes), destacando la oferta de maquetas visuales gratuitas en 24 horas. "
         f"Idioma: {idioma}. Nicho: {tipo}. Gancho original: {h.get('gancho')}. Servicios: {servicios}. Oferta estrella: maquetas web gratuitas en 24h.\n"
         'Devuelve SOLO JSON: {"carrusel":[{"titulo":"...","texto":"..."} x5],"historias":[{"titulo":"...","texto":"..."} x3],"caption":"...","hashtags":"#... (8 máx)"}.\n'
         "Reglas estrictas para el carrusel de 5 láminas:\n"
         "- Lámina 1 (Gancho de Alerta): Título llamativo dirigido a dueños de negocios sobre errores web que hacen perder clientes (máx 8 palabras, resalta 1-2 palabras clave con *asteriscos*).\n"
         "- Lámina 2 (El Costo Real): Explica por qué ese error espanta clientes diarios en su negocio local (texto corto de impacto, máx 18 palabras).\n"
         "- Lámina 3 (Solución Rápida): Cómo una web optimizada con maquetas visuales en 24h puede ayudarte a recibir más reservas y llamadas (máx 18 palabras).\n"
         "- Lámina 4 (Oferta JR): Maqueta web visual 100% gratuita entregada en 24 horas para dueños de negocios locales (sin costo ni compromiso).\n"
         "- Lámina 5 (Llamado a la Acción): Escribe 'MAQUETA' por Mensaje Directo para recibir tu maqueta gratis.\n"
         "Reglas estrictas para las 3 historias de Instagram (contraste Antes vs Después de la ficha local):\n"
         "- Historia 1 (ANTES - Ficha sin web): Problema real de tener solo ficha de Google sin página web (desconfianza, clientes que van a competidores con web, sin menú ni precios claros).\n"
         "- Historia 2 (DESPUÉS - Con web moderna): Transformación con página web moderna optimizada para móvil (más reservas directas, botón de WhatsApp, imagen profesional 24/7).\n"
         "- Historia 3 (OFERTA / ACCIÓN): Maqueta web personalizada 100% gratuita en 24 horas para su negocio. Llamar a escribir 'MAQUETA' por DM.\n"
         "Sin precios inventados, sin falsas promesas, sin inventar clientes o resultados." + P.sugerencias_virales("promotor"))
    try:
        j = json.loads(re.sub(r"^```(?:json)?|```$", "", (P.gemini(p) or "").strip()))
        if len(j["carrusel"]) >= 5 and len(j["historias"]) >= 3:
            return j
    except Exception as e:  # noqa
        P.log("gemini:", str(e)[:150])
    cta = "Diagnóstico visual gratis en 24h" if lang == "es" else "Free visual diagnosis in 24h"
    gancho = h.get("gancho") or hero
    return {"carrusel": [{"titulo": gancho, "texto": "Dueño de negocio: un error web te hace perder clientes"},
                         {"titulo": hero, "texto": sub},
                         {"titulo": "Diagnóstico visual gratis en 24h", "texto": "Recibe un diagnóstico visual de tu página sin costo ni compromiso"},
                         {"titulo": boton, "texto": "Diseño optimizado para captar clientes desde el celular"},
                         {"titulo": cta, "texto": "Escribe 'DIAGNÓSTICO' por Mensaje Directo"}],
            "historias": [
                {"titulo": "ANTES: Ficha local sin web" if lang == "es" else "BEFORE: Listing with no website",
                 "texto": "Pierdes clientes que buscan precios, servicios y reservas directas desde el celular" if lang == "es"
                 else "Losing daily customers searching for pricing, services and direct mobile booking"},
                {"titulo": "DESPUÉS: Web moderna JR" if lang == "es" else "AFTER: Modern JR website",
                 "texto": "Diseño rápido para celular, botón de WhatsApp y reservas automáticas 24/7" if lang == "es"
                 else "Fast mobile design, instant WhatsApp button and 24/7 automated booking"},
                {"titulo": cta,
                 "texto": "Escribe 'DIAGNÓSTICO' por DM para recibir tu diagnóstico gratis en 24h" if lang == "es"
                 else "DM 'DIAGNOSIS' to get your free diagnosis in 24h"}
            ],
            "caption": f"{gancho}\n\n{cta}\n\nEscribe 'DIAGNÓSTICO' por Mensaje Directo para recibir tu diagnóstico.", "hashtags": "#paginaweb #negociolocal #jrwebstudio #diagnosticovisual"}


def lamina(fondo, ancho, alto, titulo, texto, n, total, ultima, lang):
    """Una plantilla visual mejorada para carruseles e historias de JR Web Studio. Devuelve BGR."""
    s, c = V.superficie(ancho, alto)
    c.set_source_rgba(0, 0, 0, 0)
    c.paint()
    
    # Marca superior elegante
    V.t(c, V.MARCA, ancho / 2, 100, 34, V.CIAN, 1, True, "c", V.TITULO)
    
    # Badge / Número de lámina estilo tarjeta moderna si no es la última
    if not ultima and total > 1:
        badge_w = 160
        badge_h = 48
        V.rrect(c, (ancho - badge_w) / 2, 150, badge_w, badge_h, 24)
        c.set_source(V.degradado(c, (ancho - badge_w) / 2, 0, (ancho + badge_w) / 2, 0, [(0, V.CIAN, 0.2), (1, V.VIOLETA, 0.2)]))
        c.fill()
        V.t(c, f"PASO 0{n}" if n <= 4 else f"LÁMINA {n}", ancho / 2, 174, 26, V.CIAN, 1, True, "c", V.UI)

    tam = 78 if len(titulo) < 45 else 60
    lineas = V.envolver(c, titulo, ancho - 180, tam, V.TITULO)
    y = alto * (0.36 if texto else 0.44)
    
    for ln in lineas:
        partes = re.split(r"(\*[^*]+\*)", ln)
        V.fuente(c, V.TITULO, tam)
        total_w = sum(c.text_extents(p.replace("*", ""))[4] for p in partes if p)
        x = (ancho - total_w) / 2
        for p in partes:
            if not p:
                continue
            p2 = p.replace("*", "")
            c.set_source(V.degradado(c, x, 0, x + c.text_extents(p2)[4], 0, [(0, V.CIAN, 1), (1, V.ROSA, 1)]) if p.startswith("*")
                         else V.cairo.SolidPattern(1, 1, 1, 1))
            c.move_to(x, y)
            c.show_text(p2)
            x += c.text_extents(p2)[4]
        y += tam * 1.25

    if texto and not (ultima and texto == V.HANDLE):
        y += 40
        for ln in V.envolver(c, texto, ancho - 220, 40, V.UI):
            V.t(c, ln.replace("*", ""), ancho / 2, y, 40, (0.95, 0.95, 0.98), 0.9, False, "c", V.UI)
            y += 56

    if ultima:
        bw = 800
        V.rrect(c, (ancho - bw) / 2, alto - 340, bw, 120, 60)
        c.set_source(V.degradado(c, (ancho - bw) / 2, 0, (ancho + bw) / 2, 0, [(0, V.CIAN, 1), (1, V.ROSA, 1)]))
        c.fill()
        V.t(c, V.HANDLE, ancho / 2, alto - 268, 50, (0.02, 0.02, 0.08), 1, True, "c", V.TITULO)
        V.t(c, "¡Auditoría web gratis por mensaje directo!" if lang == "es" else "Free web audit via direct message!", ancho / 2, alto - 170, 32, V.CIAN, 0.9, True, "c", V.UI)
    elif total > 1:
        V.t(c, f"{n}/{total}  " + ("desliza para ver más →" if lang == "es" else "swipe for more →"), ancho / 2, alto - 85, 32, (1, 1, 1), 0.65, False, "c", V.UI)

    capa = V.resplandor(V.a_np(s), 22, 0.65)
    a = capa[:, :, 3:4].astype("float32") / 255.0  # BGRA premultiplicado: fondo*(1-a)+color
    base = fondo.copy().astype("float32")
    return (base * (1 - a) + capa[:, :, :3]).clip(0, 255).astype("uint8")


# Paleta de color para contraste visual de historias
COLOR_ROJO = (0.95, 0.28, 0.35)
COLOR_VERDE = (0.22, 0.88, 0.55)
COLOR_BLANCO = (0.96, 0.96, 0.98)
COLOR_GRIS = (0.75, 0.78, 0.85)


def lamina_historia(fondo, ancho, alto, titulo, texto, n, total, lang):
    """Plantilla de historia promocional con contraste visual Antes vs Después de la ficha local."""
    s, c = V.superficie(ancho, alto)
    c.set_source_rgba(0, 0, 0, 0)
    c.paint()

    # Marca superior elegante
    V.t(c, V.MARCA, ancho / 2, 95, 34, V.CIAN, 1, True, "c", V.TITULO)

    # Configuración de contraste según historia: 1=Antes sin web, 2=Después con web moderna, 3=Oferta maqueta
    if n == 1:
        badge_txt = "ANTES • FICHA LOCAL SIN WEB" if lang == "es" else "BEFORE • LISTING WITHOUT WEBSITE"
        tag_txt = "PERFIL BÁSICO LIMITADO" if lang == "es" else "BASIC LIMITED PROFILE"
        color_acento = COLOR_ROJO
        color_fondo_tarjeta = (0.07, 0.02, 0.04)
        grad_tit = lambda x1, x2: V.degradado(c, x1, 0, x2, 0, [(0, (1.0, 0.45, 0.45), 1), (1, (1.0, 0.2, 0.35), 1)])
        puntos = [
            ("SIN WEB", "Pierdes clientes que buscan precios, servicios y menú en Google" if lang == "es" else "Losing customers searching Google for prices, menu & services"),
            ("DESCONFIANZA", "El cliente duda al no ver fotos reales ni página oficial" if lang == "es" else "Clients hesitate without seeing real photos or an official site"),
            ("FUGA", "Se van directo a la competencia que sí tiene web moderna" if lang == "es" else "They go straight to local competitors who have a modern website"),
        ]
        pie_txt = "¿Tu negocio sigue perdiendo clientes así?" if lang == "es" else "Is your business still losing clients like this?"
        subpie_txt = "Desliza para ver la solución moderna →" if lang == "es" else "Swipe to see the modern solution →"
    elif n == 2:
        badge_txt = "DESPUÉS • CON WEB MODERNA" if lang == "es" else "AFTER • WITH MODERN WEBSITE"
        tag_txt = "WEB DE ALTA CONVERSIÓN" if lang == "es" else "HIGH CONVERSION WEBSITE"
        color_acento = V.CIAN
        color_fondo_tarjeta = (0.02, 0.06, 0.10)
        grad_tit = lambda x1, x2: V.degradado(c, x1, 0, x2, 0, [(0, V.CIAN, 1), (1, COLOR_VERDE, 1)])
        puntos = [
            ("WHATSAPP", "Botón directo de contacto y llamada con un solo toque" if lang == "es" else "Direct 1-tap WhatsApp and instant call buttons"),
            ("CATÁLOGO", "Diseño visual optimizado para celular que enamora en 3 seg" if lang == "es" else "Mobile-first visual showcase that captivates in 3 seconds"),
            ("RESERVAS 24/7", "Tu negocio captando clientes y citas en piloto automático" if lang == "es" else "Your business booking local clients on complete autopilot"),
        ]
        pie_txt = "Así luce un negocio listo para vender más" if lang == "es" else "This is how a business ready to scale looks"
        subpie_txt = "Desliza para reclamar tu maqueta gratis →" if lang == "es" else "Swipe to claim your free mockup →"
    else:
        badge_txt = "OFERTA EXCLUSIVA 24H" if lang == "es" else "EXCLUSIVE 24H OFFER"
        tag_txt = "DIAGNÓSTICO VISUAL GRATUITO" if lang == "es" else "FREE VISUAL DIAGNOSIS"
        color_acento = V.ROSA
        color_fondo_tarjeta = (0.04, 0.03, 0.09)
        grad_tit = lambda x1, x2: V.degradado(c, x1, 0, x2, 0, [(0, V.CIAN, 1), (1, V.ROSA, 1)])
        puntos = [
            ("PERSONALIZADO", "Diagnóstico visual adaptado al 100% a tu negocio local" if lang == "es" else "Visual diagnosis 100% tailored to your local business"),
            ("EN 24 HORAS", "Entrega express de tu diagnóstico sin demoras" if lang == "es" else "Express delivery of your diagnosis in 24 hours"),
            ("SIN COSTO", "Totalmente gratis, sin compromiso y sin tarjeta" if lang == "es" else "Completely free, zero commitment, no credit card needed"),
        ]
        pie_txt = "Escribe 'DIAGNÓSTICO' por DM" if lang == "es" else "DM us 'DIAGNOSIS'"
        subpie_txt = "¡Te damos tu diagnóstico hoy mismo!" if lang == "es" else "We give you your diagnosis today!"

    # Insignia superior de etapa
    badge_w = 620
    badge_h = 52
    V.rrect(c, (ancho - badge_w) / 2, 145, badge_w, badge_h, 26)
    c.set_source(V.degradado(c, (ancho - badge_w) / 2, 0, (ancho + badge_w) / 2, 0, [(0, color_acento, 0.25), (1, color_acento, 0.08)]))
    c.fill_preserve()
    c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.7)
    c.set_line_width(1.5)
    c.stroke()
    V.t(c, badge_txt, ancho / 2, 180, 26, color_acento, 1, True, "c", V.UI)

    # Tarjeta central contenedora con borde y fondo translúcido
    card_w = ancho - 160
    card_h = 1210
    card_x = 80
    card_y = 230
    V.rrect(c, card_x, card_y, card_w, card_h, 36)
    c.set_source_rgba(color_fondo_tarjeta[0], color_fondo_tarjeta[1], color_fondo_tarjeta[2], 0.90)
    c.fill_preserve()
    c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.5)
    c.set_line_width(2)
    c.stroke()

    # Etiqueta interna de la tarjeta
    tag_w = 430
    tag_h = 42
    V.rrect(c, (ancho - tag_w) / 2, card_y + 36, tag_w, tag_h, 21)
    c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.18)
    c.fill()
    V.t(c, tag_txt, ancho / 2, card_y + 65, 22, color_acento, 1, True, "c", V.UI)

    # Título principal de la historia
    tam = 56 if len(titulo) < 45 else 44
    lineas = V.envolver(c, titulo, card_w - 120, tam, V.TITULO)
    y_tit = card_y + 140
    for ln in lineas[:3]:
        partes = re.split(r"(\*[^*]+\*)", ln)
        V.fuente(c, V.TITULO, tam)
        total_w = sum(c.text_extents(p.replace("*", ""))[4] for p in partes if p)
        x = (ancho - total_w) / 2
        for p in partes:
            if not p:
                continue
            p2 = p.replace("*", "")
            if p.startswith("*"):
                c.set_source(grad_tit(x, x + c.text_extents(p2)[4]))
            else:
                c.set_source(V.cairo.SolidPattern(1, 1, 1, 1))
            c.move_to(x, y_tit)
            c.show_text(p2)
            x += c.text_extents(p2)[4]
        y_tit += tam * 1.2

    # Texto explicativo
    y_sub = y_tit + 10
    for ln in V.envolver(c, texto.replace("*", ""), card_w - 140, 30, V.UI)[:2]:
        V.t(c, ln, ancho / 2, y_sub, 30, COLOR_GRIS, 0.95, False, "c", V.UI)
        y_sub += 40

    # Bloques con los puntos de contraste
    y_puntos = max(y_sub + 25, card_y + 440)
    for k, (etiqueta, desc) in enumerate(puntos):
        by = y_puntos + k * 122
        V.rrect(c, 120, by, ancho - 240, 108, 18)
        c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.12)
        c.fill_preserve()
        c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.35)
        c.set_line_width(1.5)
        c.stroke()

        V.t(c, etiqueta, 150, by + 34, 22, color_acento, 1, True, "i", V.UI)
        lineas_desc = V.envolver(c, desc, ancho - 300, 26, V.UI)
        yd = by + 68
        for ld in lineas_desc[:2]:
            V.t(c, ld, 150, yd, 26, COLOR_BLANCO, 0.95, False, "i", V.UI)
            yd += 30

    # Bloque inferior de llamado a la acción
    if n == 3:
        bw = 760
        bh = 110
        by_cta = card_y + card_h - 160
        V.rrect(c, (ancho - bw) / 2, by_cta, bw, bh, 28)
        c.set_source(V.degradado(c, (ancho - bw) / 2, 0, (ancho + bw) / 2, 0, [(0, V.CIAN, 1), (1, V.ROSA, 1)]))
        c.fill()
        V.t(c, pie_txt, ancho / 2, by_cta + 68, 40, (0.02, 0.02, 0.08), 1, True, "c", V.TITULO)
        V.t(c, subpie_txt, ancho / 2, by_cta + 140, 26, V.CIAN, 0.95, True, "c", V.UI)
    else:
        by_pie = card_y + card_h - 140
        V.rrect(c, 140, by_pie, ancho - 280, 85, 20)
        c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.14)
        c.fill_preserve()
        c.set_source_rgba(color_acento[0], color_acento[1], color_acento[2], 0.4)
        c.set_line_width(1.5)
        c.stroke()
        V.t(c, pie_txt, ancho / 2, by_pie + 36, 26, color_acento, 1, True, "c", V.UI)
        V.t(c, subpie_txt, ancho / 2, by_pie + 68, 24, COLOR_BLANCO, 0.9, False, "c", V.UI)

    # Pie exterior con marca y numeración
    V.t(c, V.HANDLE, ancho / 2, card_y + card_h + 70, 36, V.CIAN, 1, True, "c", V.TITULO)
    V.t(c, f"Historia {n} de {total}", ancho / 2, card_y + card_h + 120, 24, COLOR_GRIS, 0.7, False, "c", V.UI)

    capa = V.resplandor(V.a_np(s), 22, 0.65)
    a = capa[:, :, 3:4].astype("float32") / 255.0
    base = fondo.copy().astype("float32")
    return (base * (1 - a) + capa[:, :, :3]).clip(0, 255).astype("uint8")


def subir(archivos, tag):
    return [P.subir_publico(f, tag) for f in archivos]


def programar(urls, tipo, texto, cuando, borrador):
    canal = P.canal_instagram()
    if not canal:
        raise RuntimeError("no hay Instagram conectado en el Buffer de JR Web Studio")
    inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"image": {"url": u}} for u in urls], "metadata": {"instagram": {"type": tipo, "shouldShareToFeed": True}}}
    if texto:
        inp["text"] = texto[:2100]
    if borrador:
        inp["saveToDraft"] = True
    r = P.gql("""mutation($input: CreatePostInput!) { createPost(input: $input) { __typename
      ... on PostActionSuccess { post { id } } ... on MutationError { message } } }""", {"input": inp})["createPost"]
    if r.get("__typename") != "PostActionSuccess":
        raise RuntimeError(r.get("message") or str(r))
    return (r.get("post") or {}).get("id")


def main():
    est = leer(ESTADO, {"reciclados": []})
    prom = leer(RAIZ / "estado" / "promotor.json", {"hechos": []})
    h = elegir(prom["hechos"], est["reciclados"])
    if not h:
        P.log("No hay videos nuevos para reciclar.")
        return
    lang = h["idioma"]
    j = textos(h)
    SALIDA.mkdir(exist_ok=True)
    fondo = V.fondo_base()
    car = [lamina(fondo[(V.H - CH) // 2:(V.H - CH) // 2 + CH], CW, CH, d["titulo"], d.get("texto", ""), i + 1, 5, i == 4, lang)
           for i, d in enumerate(j["carrusel"][:5])]
    his = [lamina_historia(fondo, V.W, V.H, d["titulo"], d.get("texto", ""), i + 1, 3, lang)
           for i, d in enumerate(j["historias"][:3])]
    arc_c, arc_h = [], []
    for i, im in enumerate(car, 1):
        f = SALIDA / f"carrusel-{i}.jpg"
        cv2.imwrite(str(f), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        arc_c.append(f)
    for i, im in enumerate(his, 1):
        f = SALIDA / f"historia-{i}.jpg"
        cv2.imwrite(str(f), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        arc_h.append(f)
    (SALIDA / "textos.txt").write_text(f"{j.get('caption', '')}\n\n{j.get('hashtags', '')}\n", encoding="utf-8")

    hoy = dt.datetime.now(P.NY)
    post_ids = []
    if MODO in ("si", "borrador") and os.environ.get("BUFFER_API_KEY_JR"):
        tag = f"reciclador-{hoy:%Y%m%d-%H%M}"
        borr = MODO == "borrador"
        cuando = hoy.replace(hour=18, minute=30, second=0, microsecond=0)
        if cuando < hoy + dt.timedelta(minutes=20):
            cuando += dt.timedelta(days=1)
        try:
            post_ids.append(programar(subir(arc_c, tag), "post", f"{j.get('caption', '')}\n\n{j.get('hashtags', '')}", cuando, borr))
        except Exception as e:  # noqa
            P.log("carrusel:", str(e)[:300])
        urls_h = subir(arc_h, tag)
        for k, u in enumerate(urls_h):  # cada historia sale a su hora, con 1 h de diferencia
            try:
                post_ids.append(programar([u], "story", "", cuando + dt.timedelta(days=1, hours=k), borr))
            except Exception as e:  # noqa
                P.log("historia:", str(e)[:300])
        P.avisar("Reciclador: carrusel e historias listos",
                 f"{'Programados' if MODO == 'si' else 'Borradores'} en Instagram ({len([x for x in post_ids if x])} piezas). Tema: {h['nicho']}.")
    else:
        P.avisar("Reciclador: imágenes de prueba listas", f"No se publicó (modo {MODO}). Tema: {h['nicho']}. Mira los archivos de la corrida en GitHub.")
    est["reciclados"].append({"fecha": f"{hoy:%Y-%m-%d}", "video_fecha_nicho": f"{h['fecha']}|{h['nicho']}|{h['idioma']}",
                              "modo": MODO, "piezas": len([x for x in post_ids if x])})
    est["reciclados"] = est["reciclados"][-60:]
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
