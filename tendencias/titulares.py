# -*- coding: utf-8 -*-
"""Titulares y búsquedas de moda por RSS (gratis, sin clave).

La búsqueda de Google dentro de Gemini responde 429 en el plan gratis, y por eso Tendencias y Virales
se quedaban vacíos. Aquí se leen fuentes públicas y Gemini solo las ordena (sin búsqueda).
"""
import datetime as dt
import email.utils
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

MODA = "https://trends.google.com/trending/rss?geo={}"
NOTICIAS = "https://news.google.com/rss/search?q={}&hl={}&gl={}&ceid={}"


def _raiz(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (clipazos)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return ET.fromstring(r.read())


def leer(consultas, dias, por_consulta=10, paises=("US", "MX")):
    """consultas: lista de (texto, "es"/"en"). Devuelve líneas con fecha y fuente; [] si todo falla."""
    out, vistos = [], set()
    for pais in paises:
        try:
            for it in list(_raiz(MODA.format(pais)).iter("item"))[:12]:
                t = (it.findtext("title") or "").strip()
                if t and t.lower() not in vistos:
                    vistos.add(t.lower())
                    out.append(f"- [lo más buscado hoy en Google, {pais}] {t}")
        except Exception as e:  # noqa
            print(f"rss moda {pais}:", str(e)[:120], flush=True)
    limite = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=dias)
    for q, idioma in consultas:
        loc = ("es-419", "US", "US:es-419") if idioma == "es" else ("en-US", "US", "US:en")
        try:
            raiz, n = _raiz(NOTICIAS.format(urllib.parse.quote(f"{q} when:{dias}d"), *loc)), 0
        except Exception as e:  # noqa
            print(f"rss {q}:", str(e)[:120], flush=True)
            continue
        for it in raiz.iter("item"):
            t = (it.findtext("title") or "").strip()
            try:
                cuando = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "")
            except Exception:  # noqa
                continue
            if not t or t.lower() in vistos or cuando < limite:
                continue
            vistos.add(t.lower())
            out.append(f"- [{cuando:%d %b}] {t}")
            n += 1
            if n >= por_consulta:
                break
    print(f"titulares: {len(out)}", flush=True)
    return out
