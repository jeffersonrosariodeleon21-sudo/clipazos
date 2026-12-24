"""Robot de noticias del mercado para Discord.

Lee varios sitios de noticias (RSS), quita las repetidas (aunque vengan de
sitios distintos), les da una nota segun el impacto en Nasdaq, oro, EURUSD y
Tesla, y las publica en un canal de Discord con un webhook:

    🔴 alta   🟡 media   ⚪ normal

Variables de entorno:
    DISCORD_WEBHOOK   webhook del canal (si falta, solo imprime: modo prueba)
    AVISAR_USUARIOS   ids de usuarios a mencionar en las 🔴 (separados por coma)
    AVISAR_ROLES      ids de roles a mencionar en las 🔴 (separados por coma)
    MIN_NIVEL         alta | media | normal  (que publicar; por defecto normal)
    MAX_POR_VUELTA    maximo de noticias por vuelta (por defecto 8)
    HORAS             solo noticias de las ultimas N horas (por defecto 3)
    PAUSA_MIN         minutos que Trading Master no abre tras una noticia roja (por defecto 60)

Ademas guarda en estado/alerta.json la ultima noticia roja. Trading Master
(MetaTrader) lee ese archivo y no abre operaciones hasta "pausa_hasta".
"""
import calendar
import json
import os
import re
import signal
import time
import unicodedata
from pathlib import Path

import feedparser
import requests

AQUI = Path(__file__).parent
ESTADO = AQUI / "vistas.json"
ALERTA = AQUI.parent / "estado" / "alerta.json"
UA = {"User-Agent": "Mozilla/5.0 (noticias-bot; +https://github.com)"}

FUENTES = {
    "Investing.com": "https://es.investing.com/rss/news.rss",
    "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "CNBC Economía": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
    "investingLive": "https://investinglive.com/feed/",
    "Oro (Google News)": "https://news.google.com/rss/search?q=precio+del+oro+OR+gold+price&hl=es-419&gl=US&ceid=US:es-419",
    "Tesla (Google News)": "https://news.google.com/rss/search?q=Tesla+stock+OR+acciones+Tesla&hl=es-419&gl=US&ceid=US:es-419",
}

# Palabras de ALTO impacto (bancos centrales, datos clave, crisis)
ALTO = [
    "fed", "fomc", "powell", "federal reserve", "reserva federal", "rate decision",
    "rate cut", "rate hike", "recorte de tasas", "subida de tasas", "tasas de interes",
    "tipos de interes", "interest rate", "cpi", "ipc", "inflation", "inflacion", "pce",
    "nonfarm", "non-farm", "nfp", "payrolls", "nominas", "jobs report", "informe de empleo",
    "unemployment rate", "tasa de desempleo", "gdp", "pib", "ecb", "bce", "lagarde",
    "tariff", "tariffs", "arancel", "aranceles", "recession", "recesion", "war", "guerra",
    "invasion", "missile", "misil", "sanctions", "sanciones", "default", "shutdown",
    "cierre del gobierno", "crash", "desplome", "emergency", "emergencia",
]
# Palabras de impacto MEDIO
MEDIO = [
    "pmi", "ism", "retail sales", "ventas minoristas", "jobless claims",
    "solicitudes de desempleo", "treasury", "yields", "bonos", "rendimiento", "dollar",
    "dolar", "oil", "petroleo", "opec", "opep", "earnings", "resultados", "beneficios",
    "guidance", "trump", "white house", "casa blanca", "china", "boj", "bank of japan",
    "boe", "bank of england", "minutes", "actas", "fed speaker", "waller", "williams",
    "vix", "selloff", "rally", "record high", "maximo historico", "nvidia", "apple",
    "microsoft", "geopolitic", "geopolitica",
]
# Tus mercados: suben la nota
MERCADOS = [
    "nasdaq", "nq", "us100", "tech stocks", "tecnologicas", "s&p", "sp500", "wall street",
    "gold", "oro", "xau", "xauusd", "eurusd", "eur/usd", "euro", "tesla", "tsla", "musk",
]


def limpio(txt):
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", txt.lower())


def tiene(texto, palabras):
    return [p for p in palabras if re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", texto)]


def nota(titulo, resumen):
    t = limpio(titulo)
    r = limpio(resumen)
    puntos = 3 * len(tiene(t, ALTO)) + len(tiene(r, ALTO))
    puntos += 1.5 * len(tiene(t, MEDIO)) + 0.5 * len(tiene(r, MEDIO))
    mercados = tiene(t + " " + r, MERCADOS)
    if mercados:
        puntos += 2.5
    if puntos >= 5:
        return "alta", puntos
    if puntos >= 2.5:
        return "media", puntos
    return "normal", puntos


STOP = set("the a an of to in on for and or is are at by with from as de la el los las y en del un una por con para que se al su lo".split())


def huella(titulo):
    return {w for w in re.findall(r"[a-z0-9]+", limpio(titulo)) if w not in STOP and len(w) > 2}


def parecida(h, vistas):
    for otra in vistas:
        if not h or not otra:
            continue
        comun = len(h & otra) / max(1, min(len(h), len(otra)))
        if comun >= 0.7:
            return True
    return False


def cargar_estado():
    try:
        return json.loads(ESTADO.read_text())
    except Exception:
        return {"links": {}, "titulos": []}


def guardar_estado(est):
    ahora = time.time()
    est["links"] = {k: v for k, v in est["links"].items() if ahora - v < 4 * 86400}
    est["titulos"] = [x for x in est["titulos"] if ahora - x[0] < 2 * 86400][-1500:]
    ESTADO.write_text(json.dumps(est))


def leer_fuentes(horas):
    limite = time.time() - horas * 3600
    noticias = []
    for nombre, url in FUENTES.items():
        feed = None
        for intento in range(3):
            try:
                # Timeout ajustado y reintentos con backoff exponencial para reconexión rápida sin congelar la ejecución
                r = requests.get(url, headers=UA, timeout=(3, 10))
                r.raise_for_status()
                feed = feedparser.parse(r.content)
                break
            except Exception as e:
                if intento < 2:
                    # Espera exponencial (1, 2, 4 segundos) limitada a 5 segundos
                    time.sleep(min(2 ** intento, 5))
                    continue
                print(f"[aviso] {nombre}: no se pudo leer ({e})")
        if feed is None:
            continue
        n = 0
        for e in feed.entries:
            fecha = e.get("published_parsed") or e.get("updated_parsed")
            ts = calendar.timegm(fecha) if fecha else time.time()
            if ts < limite:
                continue
            titulo = (e.get("title") or "").strip()
            if " - " in titulo and "Google News" in nombre:
                titulo = titulo.rsplit(" - ", 1)[0]
            resumen = re.sub(r"<[^>]+>", " ", e.get("summary") or "")
            resumen = re.sub(r"\s+", " ", resumen).strip()
            noticias.append({"fuente": nombre, "titulo": titulo, "link": e.get("link", ""),
                             "resumen": resumen, "ts": ts})
            n += 1
        print(f"[ok] {nombre}: {n} noticias recientes")
    return noticias


COLORES = {"alta": 0xE53935, "media": 0xFDD835, "normal": 0xB0BEC5}
ICONO = {"alta": "🔴", "media": "🟡", "normal": "⚪"}
ORDEN = {"normal": 0, "media": 1, "alta": 2}


USUARIOS = [x for x in os.environ.get("AVISAR_USUARIOS", "").replace(",", " ").split() if x]
ROLES = [x for x in os.environ.get("AVISAR_ROLES", "").replace(",", " ").split() if x]


def publicar(webhook, n, rol=None):
    contenido = ""
    if n["nivel"] == "alta":
        avisos = [f"<@{u}>" for u in USUARIOS] + [f"<@&{r}>" for r in ROLES]
        contenido = "🔴 **NOTICIA IMPORTANTE** " + " ".join(avisos)
    embed = {
        "title": f"{ICONO[n['nivel']]} {n['titulo']}"[:256],
        "url": n["link"] or None,
        "description": (n["resumen"][:300] + ("…" if len(n["resumen"]) > 300 else "")) or None,
        "color": COLORES[n["nivel"]],
        "footer": {"text": f"{n['fuente']} · impacto {n['nivel']}"},
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(n["ts"])),
    }
    datos = {"content": contenido.strip(), "embeds": [embed],
             "allowed_mentions": {"users": USUARIOS, "roles": ROLES}}
    for _ in range(3):
        # Timeout de conexión (10s) y lectura (30s) para evitar cancelaciones
        r = requests.post(webhook, json=datos, timeout=(10, 30))
        if r.status_code == 429:
            time.sleep(float(r.json().get("retry_after", 2)) + 0.5)
            continue
        r.raise_for_status()
        time.sleep(1.2)
        return


# Solo estas pausan a Trading Master (no basta con que la noticia sea roja en Discord)
PAUSA_DATOS = ["fomc", "rate decision", "decision de tasas", "decision de tipos", "cpi", "ipc", "nonfarm", "non-farm",
               "nfp", "payrolls", "nominas no agricolas", "pce", "powell", "jobs report", "informe de empleo", "gdp", "pib"]
PAUSA_CRISIS = ["war", "guerra", "invasion", "missile", "misil", "attack", "ataque", "strike", "bombardeo", "offensive", "ofensiva"]
ORO = ["gold", "oro", "xau", "xauusd", "bullion"]
NO_PAUSA = ["bitcoin", "btc", "crypto", "cripto", "ethereum", "zcash", "solana", "xrp", "la bolsa hoy", "wrap", "resumen",
            "week ahead", "semana que viene", "preview", "what to watch", "que vigilar", "rebotan", "en foco"]


def pausa_trading(n):
    t = limpio(n["titulo"])
    if tiene(t, NO_PAUSA):
        return False
    if tiene(t, PAUSA_DATOS):
        return True
    return bool(tiene(t, PAUSA_CRISIS) and tiene(t, ORO))


def actualizar_alerta(nuevas):
    """Guarda la noticia roja mas reciente para que Trading Master haga una pausa."""
    pausa = int(os.environ.get("PAUSA_MIN", "60") or 60) * 60
    ahora = time.time()
    rojas = [n for n in nuevas if n["nivel"] == "alta" and pausa_trading(n) and n["ts"] + pausa > ahora]
    if not rojas:
        print("Alerta para Trading Master: ninguna noticia roja nueva")
        return
    try:
        actual = json.loads(ALERTA.read_text())
    except Exception:
        actual = {"pausa_hasta": 0}
    n = max(rojas, key=lambda x: x["ts"])
    hasta = int(min(n["ts"], ahora) + pausa)
    if hasta <= int(actual.get("pausa_hasta", 0)):
        return
    ALERTA.parent.mkdir(exist_ok=True)
    ALERTA.write_text(json.dumps({"pausa_hasta": hasta, "motivo": n["titulo"][:140],
                                  "fuente": n["fuente"], "actualizado": int(ahora)},
                                 ensure_ascii=False) + "\n")
    print(f"Alerta para Trading Master: pausa hasta {time.strftime('%H:%M UTC', time.gmtime(hasta))} por: {n['titulo'][:80]}")


# Tiempo límite máximo de ejecución en segundos (3 horas)
# Se incrementa para permitir ejecuciones prolongadas sin interrupciones inesperadas.
TIMEOUT_MAX = 3 * 60 * 60

def timeout_handler(signum, frame):
    """Maneja la señal de timeout para cortar la ejecución."""
    raise TimeoutError("Tiempo máximo de ejecución alcanzado")

def main():
    webhook = os.environ.get("DISCORD_WEBHOOK", "").strip()
    rol = None
    min_nivel = os.environ.get("MIN_NIVEL", "normal").strip() or "normal"
    maximo = int(os.environ.get("MAX_POR_VUELTA", "8") or 8)
    horas = float(os.environ.get("HORAS", "3") or 3)

    # Configurar el manejador de señal para el timeout
    signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(TIMEOUT_MAX)

    try:
        est = cargar_estado()
        primera_vez = not est["links"]
        vistas = [set(x[1]) for x in est["titulos"]]

        nuevas = []
        for n in sorted(leer_fuentes(horas), key=lambda x: x["ts"]):
            h = huella(n["titulo"])
            if not n["titulo"] or n["link"] in est["links"] or parecida(h, vistas):
                continue
            vistas.append(h)
            est["links"][n["link"]] = time.time()
            est["titulos"].append([time.time(), sorted(h)])
            n["nivel"], n["puntos"] = nota(n["titulo"], n["resumen"])
            nuevas.append(n)

        elegidas = [n for n in nuevas if ORDEN[n["nivel"]] >= ORDEN.get(min_nivel, 0)]
        if primera_vez:
            # La primera vez no inundamos el canal: solo las mas importantes.
            elegidas = sorted(elegidas, key=lambda x: -x["puntos"])[:3]
        if len(elegidas) > maximo:
            elegidas = sorted(elegidas, key=lambda x: -x["puntos"])[:maximo]
        elegidas.sort(key=lambda x: x["ts"])

        print(f"Nuevas sin repetir: {len(nuevas)} · a publicar: {len(elegidas)}")
        for n in elegidas:
            print(f"  {ICONO[n['nivel']]} ({n['puntos']:.1f}) [{n['fuente']}] {n['titulo']}")
            if webhook:
                try:
                    publicar(webhook, n, rol)
                except Exception as e:
                    print(f"[error] no se pudo publicar: {e}")
        if not webhook:
            print("Modo prueba: falta DISCORD_WEBHOOK, no se publico nada.")
        actualizar_alerta(nuevas)
        guardar_estado(est)
    except TimeoutError:
        print(f"[error] Tiempo máximo de {TIMEOUT_MAX} segundos alcanzado. Cancelando ejecución.")
        signal.alarm(0)
        raise
    finally:
        # Desactivar la alarma al finalizar
        signal.alarm(0)


if __name__ == "__main__":
    main()
