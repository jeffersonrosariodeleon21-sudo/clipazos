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
    p = (f"Eres creador de contenido para el Instagram de una agencia que hace páginas web para negocios pequeños (JR Web Studio). "
         f"Reescribe los guiones de carruseles e historias de JR Web Studio con ganchos de negocios locales que pierden llamadas por no tener botón de llamada ni web rápida, en rubros como barberías, talleres y restaurantes, sin inventar clientes ni resultados. "
         f"Idioma: {idioma}. Tema: {tipo}. Gancho del video original: {h.get('gancho')}. Servicios de ejemplo: {servicios}.\n"
         'Devuelve SOLO JSON: {"carrusel":[{"titulo":"...","texto":"..."} x5],"historias":[{"titulo":"...","texto":"..."} x3],"caption":"...","hashtags":"#... (8 máx)"}.\n'
         "Reglas: lámina 1 = el gancho de negocio local perdiendo llamadas (titulo máx 8 palabras, resalta 1-2 palabras con *asteriscos*); láminas 2-4 = un problema/beneficio cada una "
         "(texto máx 18 palabras); lámina 5 = llamado a escribir por DM para una auditoría GRATIS de su web (nunca digas que tiene costo). Historias: cortas, 1 idea cada una, la última con llamado a DM. "
         "Sin promesas falsas, sin precios inventados, sin inventar clientes ni resultados." + P.sugerencias_virales("promotor"))
    try:
        j = json.loads(re.sub(r"^```(?:json)?|```$", "", (P.gemini(p) or "").strip()))
        if len(j["carrusel"]) >= 5 and len(j["historias"]) >= 3:
            return j
    except Exception as e:  # noqa
        P.log("gemini:", str(e)[:150])
    cta = "Escríbenos por DM · ejemplo GRATIS" if lang == "es" else "DM us · FREE sample"
    gancho = h.get("gancho") or hero
    return {"carrusel": [{"titulo": gancho, "texto": ""},
                         {"titulo": hero, "texto": sub},
                         {"titulo": servicios if isinstance(servicios, str) else ", ".join(servicios), "texto": ""},
                         {"titulo": boton, "texto": ""},
                         {"titulo": cta, "texto": "@jr_webstudio"}],
            "historias": [{"titulo": gancho, "texto": ""}, {"titulo": hero, "texto": sub}, {"titulo": cta, "texto": "@jr_webstudio"}],
            "caption": f"{gancho}\n\n{cta}", "hashtags": "#paginaweb #negociolocal #jrwebstudio"}


def lamina(fondo, ancho, alto, titulo, texto, n, total, ultima, lang):
    """Una imagen con el fondo futurista, titular neón y texto. Devuelve BGR."""
    s, c = V.superficie(ancho, alto)
    c.set_source_rgba(0, 0, 0, 0)
    c.paint()
    V.t(c, V.MARCA, ancho / 2, 110, 36, V.CIAN, 1, True, "c", V.TITULO)
    tam = 84 if len(titulo) < 50 else 66
    lineas = V.envolver(c, titulo, ancho - 160, tam, V.TITULO)
    y = alto * (0.34 if texto else 0.42)
    for ln in lineas:
        partes = re.split(r"(\*[^*]+\*)", ln)
        V.fuente(c, V.TITULO, tam)
        total_w = sum(c.text_extents(p.replace("*", ""))[4] for p in partes if p)
        x = (ancho - total_w) / 2
        for p in partes:
            if not p:
                continue
            p2 = p.replace("*", "")
            c.set_source(V.degradado(c, x, 0, x + c.text_extents(p2)[4], 0, [(0, V.CIAN, 1), (1, V.VIOLETA, 1)]) if p.startswith("*")
                         else V.cairo.SolidPattern(1, 1, 1, 1))
            c.move_to(x, y)
            c.show_text(p2)
            x += c.text_extents(p2)[4]
        y += tam * 1.2
    if texto and not (ultima and texto == V.HANDLE):  # el botón ya muestra el @
        y += 30
        for ln in V.envolver(c, texto, ancho - 200, 44, V.UI):
            V.t(c, ln.replace("*", ""), ancho / 2, y, 44, (0.92, 0.92, 0.97), 1, False, "c", V.UI)
            y += 60
    if ultima:
        bw = 760
        V.rrect(c, (ancho - bw) / 2, alto - 330, bw, 110, 55)
        c.set_source(V.degradado(c, (ancho - bw) / 2, 0, (ancho + bw) / 2, 0, [(0, V.CIAN, 1), (1, V.ROSA, 1)]))
        c.fill()
        V.t(c, V.HANDLE, ancho / 2, alto - 258, 52, (0.02, 0.02, 0.08), 1, True, "c", V.TITULO)
    elif total > 1:
        V.t(c, f"{n}/{total}  " + ("desliza →" if lang == "es" else "swipe →"), ancho / 2, alto - 90, 34, (1, 1, 1), 0.7, False, "c", V.UI)
    capa = V.resplandor(V.a_np(s), 20, 0.6)
    a = capa[:, :, 3:4].astype("float32") / 255.0  # BGRA premultiplicado: fondo*(1-a)+color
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
    his = [lamina(fondo, V.W, V.H, d["titulo"], d.get("texto", ""), i + 1, 3, i == 2, lang)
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
