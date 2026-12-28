# -*- coding: utf-8 -*-
"""
analista.py - Analista de Cazaclips (gratis: corre en GitHub Actions, no gasta creditos de Claude).

Cada semana:
  1. Lee de Buffer las vistas, reacciones, comentarios y compartidos de los clips que ya se
     publicaron en TikTok, Instagram y YouTube.
  2. Calcula que streamers, que horas y que tipo de clip (gracioso o no) funcionan mejor.
  3. Ajusta el "peso" de cada streamer en streamers.json: los que pegan salen mas, los que no
     pegan salen menos. Nunca borra a nadie y los que tienen pocos datos se quedan en 1.
  4. Si hay datos suficientes, sugiere las mejores horas para publicar (publicar.py las usa).
  5. Guarda el informe en estado/analista.json (lo lee la Torre) y avisa por ntfy y Discord.

Variables de entorno:
  BUFFER_API_KEY   clave de la API de Buffer (obligatoria)
  NTFY_TOPIC       tema de ntfy para el aviso al celular (opcional)
  DISCORD_WEBHOOK  webhook de Discord para el aviso (opcional)
  DIAS             cuantos dias atras mirar (default 21)
"""
import datetime as dt
import json
import math
import os
import re
import statistics
import sys
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import publicar  # noqa: E402  (reusa la conexion con Buffer)

NY = ZoneInfo("America/New_York")
CONFIG = BASE / "streamers.json"
INFORME = BASE / "estado" / "analista.json"
DIAS = int(os.environ.get("DIAS", "21"))
MIN_OPS = 3            # posts minimos de un streamer para cambiar su peso
PESO_MIN, PESO_MAX = 0.4, 2.5
RISA = re.compile(r"jaja|jsjs|xd|risa|gracios|😂|🤣|lol|lmao|funny|laugh", re.I)


def log(*a):
    print(*a, flush=True)


def posts_q(org, chs, after):
    """Consulta armada a mano (como en los ejemplos de Buffer) para no depender de nombres de tipos."""
    a = f', after: {json.dumps(after)}' if after else ''
    return ("query { posts(first: 50" + a + ", input: {organizationId: " + json.dumps(org)
            + ", filter: {status: [sent], channelIds: " + json.dumps(chs) + "}}) {"
            " edges { node { id text dueAt channelId metrics { type name value } } }"
            " pageInfo { endCursor hasNextPage } } }")


def leer_posts():
    orgs = publicar.gql("query { account { organizations { id name } } }")["account"]["organizations"]
    desde = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DIAS)
    out = []
    for o in orgs:
        chs = publicar.gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service } }",
                           {"o": o["id"]})["channels"]
        redes = {c["id"]: c["service"] for c in chs if c["service"] in publicar.REDES and not publicar.es_reservado(c)}
        if not redes:
            continue
        after, paginas = None, 0
        while paginas < 12:
            paginas += 1
            d = publicar.gql(posts_q(o["id"], list(redes), after))["posts"]
            viejo = False
            for e in d["edges"]:
                n = e["node"]
                cuando = dt.datetime.fromisoformat((n.get("dueAt") or "").replace("Z", "+00:00")) if n.get("dueAt") else None
                if not cuando:
                    continue
                if cuando < desde:
                    viejo = True
                    continue
                n["red"] = redes.get(n["channelId"], "?")
                n["cuando"] = cuando
                out.append(n)
            if viejo or not d["pageInfo"]["hasNextPage"]:
                break
            after = d["pageInfo"]["endCursor"]
    return out


def metrica(n, *tipos):
    for m in n.get("metrics") or []:
        if (m.get("type") or "").lower() in tipos or (m.get("name") or "").lower() in tipos:
            try:
                return float(m.get("value") or 0)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def streamer_de(texto, nombres):
    m = re.search(r"Cr[eé]ditos:\s*([^#|\n]+?)\s*#", texto or "")
    if m:
        cand = m.group(1).strip()
        for nm in nombres:
            if nm.lower() == cand.lower():
                return nm
        return cand
    low = (texto or "").lower()
    for nm in nombres:
        if nm.lower() in low:
            return nm
    return None


def main():
    if not os.environ.get("BUFFER_API_KEY"):
        log("Falta BUFFER_API_KEY.")
        sys.exit(1)
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    nombres = [s["nombre"] for s in cfg.get("streamers", [])]
    posts = leer_posts()
    ahora = dt.datetime.now(dt.timezone.utc)
    # solo posts con al menos 24 h (las vistas ya se asentaron)
    posts = [p for p in posts if ahora - p["cuando"] >= dt.timedelta(hours=24)]
    log(f"Posts de los ultimos {DIAS} dias con mas de 24 h: {len(posts)}")
    # la frutinovela se mide aparte (no mezclar con los clips de streamers)
    fruti = [p for p in posts if "FRUTAS DEL CRIMEN" in (p.get("text") or "")]
    posts = [p for p in posts if p not in fruti]
    serie = analizar_serie(fruti)

    filas = []
    for p in posts:
        vistas = metrica(p, "views", "impressions", "reach")
        inter = metrica(p, "reactions", "likes") + 3 * metrica(p, "comments") + 5 * metrica(p, "shares", "reposts") \
            + 3 * metrica(p, "saves")
        filas.append(dict(red=p["red"], streamer=streamer_de(p.get("text"), nombres) or "?",
                          hora=p["cuando"].astimezone(NY).hour, vistas=vistas, inter=inter,
                          gracioso=bool(RISA.search(p.get("text") or "")),
                          texto=(p.get("text") or "").split(" | Créditos")[0][:120],
                          fecha=p["cuando"].astimezone(NY).strftime("%Y-%m-%d")))

    # puntaje normalizado por red (TikTok, Instagram y YouTube tienen escalas distintas)
    for red in {f["red"] for f in filas}:
        fr = [f for f in filas if f["red"] == red]
        med_v = statistics.median([f["vistas"] for f in fr]) or 1
        med_i = statistics.median([f["inter"] for f in fr]) or 1
        for f in fr:
            f["punt"] = min(6.0, 0.7 * (f["vistas"] / med_v) + 0.3 * (f["inter"] / med_i))  # tope: un viral suelto no manda solo

    por = {}
    for f in filas:
        por.setdefault(f["streamer"], []).append(f["punt"])
    resumen = {k: {"posts": len(v), "puntaje": round(sum(v) / len(v), 2)} for k, v in por.items()}

    # nuevos pesos (suaves: mezcla 50/50 con el peso anterior para no dar bandazos)
    cambios = []
    for st in cfg.get("streamers", []):
        r = resumen.get(st["nombre"])
        viejo = float(st.get("peso", 1))
        if not r or r["posts"] < MIN_OPS:
            continue
        objetivo = max(PESO_MIN, min(PESO_MAX, r["puntaje"] ** 0.8))
        nuevo = round(max(PESO_MIN, min(PESO_MAX, 0.5 * viejo + 0.5 * objetivo)), 2)
        if abs(nuevo - viejo) >= 0.05:
            st["peso"] = nuevo
            cambios.append((st["nombre"], viejo, nuevo))
    if cambios:
        CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # mejores horas (solo con datos suficientes)
    hs = {}
    for f in filas:
        hs.setdefault(f["hora"], []).append(f["punt"])
    horas_ok = {h: sum(v) / len(v) for h, v in hs.items() if len(v) >= 6 and 9 <= h <= 23}  # de 9 am a 11 pm
    sugeridas = sorted(sorted(horas_ok, key=lambda h: -horas_ok[h])[:4]) if len(horas_ok) >= 4 else []

    titulos = analizar_titulos(filas, nombres)

    gra = [f["punt"] for f in filas if f["gracioso"]]
    ser = [f["punt"] for f in filas if not f["gracioso"]]
    red_media = {r: round(sum(f["vistas"] for f in filas if f["red"] == r) / max(1, sum(1 for f in filas if f["red"] == r)))
                 for r in {f["red"] for f in filas}}
    top = sorted(filas, key=lambda f: -f["punt"])[:5]
    ranking = sorted(((k, v) for k, v in resumen.items() if v["posts"] >= MIN_OPS), key=lambda x: -x[1]["puntaje"])

    consejos = []
    if ranking:
        consejos.append("Más clips de " + ", ".join(k for k, _ in ranking[:3]))
        if len(ranking) > 3:
            consejos.append("Menos clips de " + ", ".join(k for k, _ in ranking[-2:]))
    if len(gra) >= 3 and len(ser) >= 3:
        mg, ms = sum(gra) / len(gra), sum(ser) / len(ser)
        consejos.append(f"Los clips graciosos rinden {'más' if mg >= ms else 'menos'} ({mg:.2f} contra {ms:.2f})")
    if sugeridas:
        consejos.append("Mejores horas para publicar: " + ", ".join(f"{h}:00" for h in sugeridas))
    if titulos.get("formato_ganador"):
        consejos.append("Títulos que pegan: " + titulos["formato_ganador_txt"])
    if titulos.get("palabras_buenas"):
        consejos.append("Palabras que traen vistas: " + ", ".join(titulos["palabras_buenas"][:5]))
    if not filas:
        consejos.append("Todavía no hay vistas que analizar en Buffer")
    if serie.get("consejo"):
        consejos.append(serie["consejo"])

    informe = {
        "fecha": dt.datetime.now(NY).strftime("%Y-%m-%d %H:%M"),
        "dias": DIAS, "posts": len(filas), "vistas_promedio_por_red": red_media,
        "streamers": dict(ranking), "cambios_peso": [{"streamer": a, "antes": b, "ahora": c} for a, b, c in cambios],
        "horas_sugeridas": sugeridas, "mejores": top, "consejos": consejos, "titulos": titulos,
        "frutinovela": serie,
    }
    INFORME.parent.mkdir(exist_ok=True)
    INFORME.write_text(json.dumps(informe, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")

    msg = f"Analista de Cazaclips: {len(filas)} clips analizados. " + " · ".join(consejos)
    if cambios:
        msg += " · Ajusté: " + ", ".join(f"{a} {b}→{c}" for a, b, c in cambios[:6])
    log(msg)
    avisar(msg)


def analizar_serie(posts):
    """Vistas e interaccion de Frutas del Crimen por capitulo y por red."""
    caps = {}
    for p in posts:
        m = re.search(r"Cap[ií]tulo (\d+)", p.get("text") or "")
        if not m:
            continue
        n = int(m.group(1))
        v = metrica(p, "views", "impressions", "reach")
        i = metrica(p, "reactions", "likes") + 3 * metrica(p, "comments") + 5 * metrica(p, "shares", "reposts") \
            + 3 * metrica(p, "saves")
        c = caps.setdefault(n, {"vistas": 0, "interaccion": 0, "por_red": {}})
        c["vistas"] += v; c["interaccion"] += i
        c["por_red"][p["red"]] = {"vistas": v, "interaccion": i}
    if not caps:
        return {"capitulos": {}, "consejo": ""}
    orden = sorted(caps, key=lambda n: -caps[n]["vistas"])
    mejor = orden[0]
    consejo = f"Frutinovela: el capítulo que más pega es el {mejor} ({int(caps[mejor]['vistas'])} vistas en total)"
    seguidos = sorted(caps)
    if len(seguidos) >= 3:
        ini, fin = caps[seguidos[0]]["vistas"], caps[seguidos[-1]]["vistas"]
        consejo += " · la serie va " + ("subiendo" if fin >= ini else "bajando") + f" ({int(ini)} → {int(fin)} vistas)"
    return {"capitulos": {str(k): caps[k] for k in seguidos}, "mejor": mejor, "consejo": consejo}


EMOJI_CAT = {"😂": "risa", "🚔": "policia", "😱": "sorpresa", "💀": "muerte", "🚗": "choque", "💰": "robo", "🤯": "reaccion"}
VACIAS = set("para pero como este esta esto todo todos nada cuando donde porque sobre entre desde hasta tiene tienen hace hizo "
             "that this with what from they have your just like when gta6 shorts streamers humor creditos".split())
FORMATOS = {"cita": "frase del streamer entre comillas", "original": "título del clip original", "plantilla": "títulos de plantilla"}


def analizar_titulos(filas, nombres):
    """Qué títulos funcionan: tipo de momento (por el emoji), formato y palabras."""
    nom = {n.lower() for n in nombres}
    if not filas:
        return {}
    media = sum(f["punt"] for f in filas) / len(filas) or 1
    por_cat, por_fmt, por_pal = {}, {}, {}
    for f in filas:
        t = f["texto"]
        cat = next((c for e, c in EMOJI_CAT.items() if t.startswith(e)), "otro")
        fmt = "cita" if re.search(r'"[^"]{4,}"', t) else ("original" if re.match(r"^\S+\s+[^:]{2,30}:", t) else "plantilla")
        por_cat.setdefault(cat, []).append(f["punt"])
        por_fmt.setdefault(fmt, []).append(f["punt"])
        cuerpo = re.split(r"[¿?]", t)[0]
        for w in set(re.findall(r"[a-záéíóúñü]{4,}", cuerpo.lower())):
            if w not in VACIAS and w not in nom:
                por_pal.setdefault(w, []).append(f["punt"])
    rel = lambda v: round(sum(v) / len(v) / media, 2)
    cats = {k: {"posts": len(v), "rinde": rel(v)} for k, v in por_cat.items() if len(v) >= 3}
    fmts = {k: {"posts": len(v), "rinde": rel(v)} for k, v in por_fmt.items() if len(v) >= 3}
    pals = sorted(((w, rel(v)) for w, v in por_pal.items() if len(v) >= 3), key=lambda x: -x[1])
    out = {"categorias": cats, "formatos": fmts,
           "palabras_buenas": [w for w, r in pals if r >= 1.25][:12],
           "palabras_malas": [w for w, r in reversed(pals) if r <= 0.7][:12]}
    if len(fmts) >= 2:
        g = max(fmts, key=lambda k: fmts[k]["rinde"])
        out["formato_ganador"] = g
        out["formato_ganador_txt"] = f'{FORMATOS[g]} ({fmts[g]["rinde"]}x el promedio)'
    return out


def avisar(msg):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    if tema:
        try:
            req = urllib.request.Request("https://ntfy.sh/" + tema, data=msg[:1000].encode("utf-8"),
                                         headers={"Title": "Analista de Cazaclips", "Tags": "bar_chart", "Priority": "default"})
            urllib.request.urlopen(req, timeout=20)
        except Exception as ex:  # noqa
            log("ntfy:", ex)
    hook = os.environ.get("DISCORD_WEBHOOK", "").strip()
    if hook:
        try:
            req = urllib.request.Request(hook, data=json.dumps({"content": "📊 " + msg[:1900]}).encode(),
                                         headers={"Content-Type": "application/json", "User-Agent": "clipazos/1.0"})
            urllib.request.urlopen(req, timeout=20)
        except Exception as ex:  # noqa
            log("discord:", ex)


if __name__ == "__main__":
    main()
