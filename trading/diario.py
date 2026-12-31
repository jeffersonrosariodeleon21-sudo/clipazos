# -*- coding: utf-8 -*-
"""
trading/diario.py - Video de trading del dia para @themarketrecap0. No usa Claude.

1. Busca datos reales gratis (Yahoo Finance) y, si hace falta, noticias con Gemini + Google.
2. Gemini (gratis) escribe el guion. 3. plantilla3d.py hace el video 3D.
4. Lo programa en Buffer (TikTok de trading) a las 10:07 am New York y avisa al celular.

Dias (New York): domingo = resumen de la semana, lunes = lo que viene,
miercoles = educativo, jueves = noticia del dia.

Variables: GEMINI_API_KEY (obligatoria), BUFFER_API_KEY, NTFY_TOPIC, TIPO (auto/resumen/viene/educativo/noticia),
PUBLICAR (si / borrador / no), HORA (default 10:07), GEMINI_MODELO.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

AQUI = Path(__file__).resolve().parent
BASE = AQUI.parent
sys.path.insert(0, str(BASE))
import publicar  # noqa: E402  (Buffer y releases, compartido con Cazaclips)

NY = ZoneInfo("America/New_York")
ESTADO = BASE / "estado" / "trading.json"
SALIDA = BASE / "salida"
MODELOS = []  # se llena solo con los modelos "flash" que Google tenga disponibles hoy (ver modelos())
# nombre en pantalla -> simbolo de Yahoo
ACTIVOS = {"S&P 500": "^GSPC", "Nasdaq": "^IXIC", "Tesla": "TSLA", "Nvidia": "NVDA", "Apple": "AAPL",
           "DoorDash": "DASH", "Oro": "GC=F", "EUR/USD": "EURUSD=X"}
# día (0 = lunes) -> tipo de video; hora de publicación en New York (según estudios de TikTok 2026)
# Fines de semana (5=sábado, 6=domingo): mercados cerrados, priorizamos conceptos educativos (gestión de riesgo y psicología)
# Se da prioridad a los videos de tipo 'noticia' y 'resumen' sobre 'mito' y 'serie' porque generan más vistas.
TIPOS = {6: "concepto", 0: "concepto", 1: "noticia", 2: "error", 3: "noticia", 4: "resumen", 5: "concepto"}
HORAS = {"serie": "13:00", "viene": "09:07", "concepto": "13:07", "mito": "18:07", "error": "18:07", "noticia": "13:07",
         "resumen": "18:07", "guarda": "11:07"}
CABECERA = {"resumen": "ASÍ CERRÓ LA SEMANA", "viene": "LO QUE VIENE", "concepto": "CONCEPTO EN 60 SEGUNDOS",
            "mito": "MITO VS REALIDAD", "error": "ERROR DE NOVATO", "guarda": "GUARDA ESTO",
            "noticia": "NOTICIA DEL DÍA", "serie": "APRENDE TRADING DESDE CERO"}
EDUCATIVOS = {
    "concepto": "CONCEPTO EN 60 SEGUNDOS: explica UN concepto de trading (qué es y un ejemplo con números simples "
                "inventados y redondos). Di el nombre del concepto en voz en la primera frase (lo que la gente busca).",
    "mito": "MITO VS REALIDAD: toma una creencia popular sobre el trading o invertir (p. ej. 'se puede vivir del "
            "trading con 100 dólares', 'el stop loss es para cobardes') y desmóntala con lógica y un ejemplo. "
            "Usa una escena 'versus' (MITO vs REALIDAD).",
    "error": "ERROR DE NOVATO: cuenta como una mini historia un error típico que vacía cuentas (sobreapalancarse, "
             "operar sin stop, vengarse del mercado...) y cómo evitarlo.",
    "guarda": "GUARDA ESTO: una lista práctica para guardar (checklist antes de entrar a una operación, 5 reglas de "
              "riesgo, 4 señales de...). Empieza diciendo 'Guarda este video'. Usa una escena 'calendario' como "
              "lista: 'filas' con 'dia' = número (1, 2, 3, 4), 'hora' = '' y 'evento' = el punto.",
}
VISUALES = {"monitor", "tunel", "versus", "servidor", "orden", "grande", "barras", "calendario", "titular"}
CIERRE = "Síguenos para más, que el mercado no espera."
# Estilos de gancho que Lentes compara (prueba A/B por turnos)
GANCHOS = {
    "pregunta": "Empieza con una pregunta directa que el espectador quiera responder.",
    "error": "Empieza señalando un error que comete casi todo el mundo (p. ej. 'Si haces esto, estás perdiendo dinero').",
    "promesa": "Empieza prometiendo lo que va a entender en segundos (p. ej. 'En 30 segundos vas a entender…').",
    "dato": "Empieza con un dato o un ejemplo con números que sorprenda (en educativos, ejemplo inventado y redondo, dicho como ejemplo).",
}
# Serie ordenada "Aprende trading desde cero" (lunes y miércoles hasta terminar)
SERIE = ["Qué es el trading y en qué se diferencia de invertir", "Qué es un mercado: acciones, Forex, índices y oro",
         "Por qué se mueve un precio: compradores y vendedores", "Las velas japonesas: cuerpo y mechas",
         "Las temporalidades: 1 minuto, 1 hora, 1 día", "Tendencia alcista, bajista y lateral", "Soporte y resistencia",
         "Qué es un bróker y cómo gana dinero", "El spread y las comisiones", "Orden de mercado y orden límite",
         "Comprar (en largo) y vender en corto", "Qué es un pip y qué es un lote", "El stop loss", "El take profit",
         "La relación riesgo/beneficio", "Cuánto arriesgar por operación: la regla del 1%", "Apalancamiento y margen",
         "Qué es el volumen", "Las medias móviles", "El RSI: sobrecompra y sobreventa", "Rupturas y falsas rupturas",
         "Las sesiones: Asia, Londres y Nueva York", "Las noticias que mueven el mercado (IPC, empleo, la Fed)",
         "Cómo leer el calendario económico", "Psicología: el miedo y la codicia", "El diario de trading",
         "Backtesting: probar antes de arriesgar", "Cuentas demo y cuentas de fondeo", "Los errores que vacían cuentas",
         "Tu primer plan de trading"]
HORAS_PRUEBA = [10, 12, 15, 17, 19, 20, 21]
GANCHO_HOY = ""
HORA_ELEGIDA = None
SERIE_N = 0
TIPO_HOY = ""


class SinDatos(Exception):
    pass


def log(*a):
    print(*a, flush=True)


# ---------------- avisos y estado ----------------
def avisar(titulo, msg, link=None):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    log(f"AVISO: {titulo} · {msg}")
    if not tema:
        return
    h = {"Title": titulo.encode("latin-1", "ignore").decode("latin-1").strip(), "Tags": "chart_with_upwards_trend"}
    if link:
        h["Click"] = link
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + tema, data=msg.encode("utf-8"), headers=h),
                               timeout=20)
    except Exception as ex:  # noqa
        log("ntfy:", ex)


def fallo(msg):
    avisar("Video de trading: no salió", msg)
    sys.exit(1)


def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:  # noqa
        return {"temas": [], "ultimo_dia": ""}


def guardar_estado(est, msg):
    ESTADO.parent.mkdir(exist_ok=True)
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in (["git", "config", "user.name", "Robot de trading"],
              ["git", "config", "user.email", "clipazos-bot@users.noreply.github.com"],
              ["git", "add", str(ESTADO)], ["git", "commit", "-qm", msg]):
        subprocess.run(c, cwd=BASE, capture_output=True)
    for _ in range(3):
        if subprocess.run(["git", "pull", "-q", "--rebase"], cwd=BASE).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=BASE).returncode == 0:
            return
        time.sleep(5)
    log("   ! no pude guardar el estado en GitHub")


# ---------------- datos reales (Yahoo Finance, gratis) ----------------
def historial(simbolo, periodo="6mo"):
    import yfinance as yf
    for intento in range(3):
        try:
            df = yf.Ticker(simbolo).history(period=periodo, interval="1d", auto_adjust=False)
            if len(df) > 5:
                return df
        except Exception as ex:  # noqa
            log(f"   yahoo {simbolo}: {ex}")
        time.sleep(4 + 4*intento)
    return None


def cambios_semana():
    """% de la ultima semana cerrada: ultimo cierre vs ultimo cierre de la semana anterior."""
    out = {}
    for nombre, sim in ACTIVOS.items():
        df = historial(sim, "2mo")
        if df is None:
            log(f"   sin datos de {nombre}")
            continue
        df = df.dropna(subset=["Close"])
        sem = df.index.tz_convert(NY).isocalendar().week if df.index.tz is not None else df.index.isocalendar().week
        ultima = sem.iloc[-1]
        prev = df[sem != ultima]
        if prev.empty:
            continue
        a, b = float(prev["Close"].iloc[-1]), float(df["Close"].iloc[-1])
        out[nombre] = {"cambio": round((b/a - 1)*100, 1), "cierre": round(b, 4 if b < 10 else 2),
                       "fecha": str(df.index[-1].date())}
    return out


def velas_reales(nombre):
    sim = ACTIVOS.get(nombre)
    df = historial(sim, "6mo") if sim else None
    if df is None:
        return None
    df = df.dropna().tail(60)
    vmax = float(df["Volume"].max() or 1)
    return [[float(r.Open), float(r.High), float(r.Low), float(r.Close),
             (float(r.Volume)/vmax if vmax else .5)] for r in df.itertuples()]


# ---------------- noticias y calendario gratis (sin búsqueda de pago) ----------------
RSS = [("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
       ("CNBC Mercados", "https://www.cnbc.com/id/15839069/device/rss/rss.html"),
       ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
       ("Google News", "https://news.google.com/rss/search?q=stock+market+OR+fed+OR+inflation+when:{dias}d&hl=en-US&gl=US&ceid=US:en")]


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (clipazos trading bot)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def titulares(dias=1, maximo=25):
    """Titulares reales de las últimas `dias` jornadas, de medios serios, por RSS (gratis)."""
    import email.utils
    import xml.etree.ElementTree as ET
    limite = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=dias, hours=6)
    out, vistos = [], set()
    for medio, url in RSS:
        try:
            root = ET.fromstring(_get(url.format(dias=dias)))
        except Exception as ex:  # noqa
            log(f"   rss {medio}: {ex}")
            continue
        for it in root.iter("item"):
            t = (it.findtext("title") or "").strip()
            f = it.findtext("pubDate") or ""
            fuente = (it.findtext("source") or medio).strip()
            try:
                cuando = email.utils.parsedate_to_datetime(f)
                if cuando.tzinfo is None:
                    cuando = cuando.replace(tzinfo=dt.timezone.utc)
            except Exception:  # noqa
                continue
            if not t or cuando < limite or t.lower() in vistos:
                continue
            vistos.add(t.lower())
            out.append((cuando, f"- [{cuando.astimezone(NY):%a %d %b %I:%M %p}] {t} ({fuente})", fuente))
    out.sort(key=lambda x: x[0], reverse=True)
    log(f"   titulares: {len(out)}")
    return [o[1] for o in out[:maximo]], sorted({o[2] for o in out[:maximo]})


def agenda_semana():
    """Calendario económico de EE. UU. de esta semana (Forex Factory, público y gratis)."""
    out = []
    try:
        datos = json.loads(_get("https://nfs.faireconomy.media/ff_calendar_thisweek.json"))
    except Exception as ex:  # noqa
        log(f"   calendario: {ex}")
        return out
    for ev in datos:
        if ev.get("country") != "USD" or ev.get("impact") not in ("High", "Medium"):
            continue
        try:
            cuando = dt.datetime.fromisoformat(ev["date"]).astimezone(NY)
        except Exception:  # noqa
            continue
        out.append(f"- {cuando:%a %d %b %I:%M %p} ET · {ev.get('title')} · impacto {ev.get('impact')}"
                   f"{' · previsión ' + ev['forecast'] if ev.get('forecast') else ''}"
                   f"{' · anterior ' + ev['previous'] if ev.get('previous') else ''}")
    log(f"   eventos de la semana: {len(out)}")
    return out


# ---------------- Gemini (gratis) ----------------
def _version(nombre):
    n = re.findall(r"(\d+(?:\.\d+)?)", nombre)
    return float(n[0]) if n else 0.0


def modelos(clave):
    """Pregunta a Google qué modelos hay y ordena los 'flash' de texto: el más nuevo primero, los 'lite' después."""
    if MODELOS:
        return MODELOS
    fijo = os.environ.get("GEMINI_MODELO", "").strip()
    hay = []
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={clave}"
        with urllib.request.urlopen(url, timeout=60) as r:
            for m in json.loads(r.read().decode()).get("models", []):
                nom = m["name"].split("/")[-1]
                if "generateContent" not in m.get("supportedGenerationMethods", []):
                    continue
                if "flash" not in nom or re.search(r"image|tts|audio|live|embed|thinking|exp|preview", nom):
                    continue
                hay.append(nom)
    except Exception as ex:  # noqa
        log(f"   no pude listar modelos: {ex}")
    hay.sort(key=lambda n: ("lite" in n, "latest" in n, -_version(n)))
    MODELOS.extend(([fijo] if fijo else []) + hay + ["gemini-flash-latest", "gemini-flash-lite-latest"])
    log("   modelos a probar: " + ", ".join(MODELOS[:6]))
    return MODELOS


def gemini(prompt, buscar=False, json_mode=False):
    clave = os.environ.get("GEMINI_API_KEY", "").strip()
    if not clave:
        fallo("Falta la clave GEMINI_API_KEY en los Secrets del repositorio.")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.8}}
    if buscar:
        body["tools"] = [{"google_search": {}}]
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    ultimo = ""
    # Vueltas: Google a veces está saturado (503) unos minutos. Se prueban todos los modelos, también los "lite"
    # de reserva, y si ninguno responde se espera y se da otra vuelta. Los que ya no existen se quitan de la lista.
    for espera in (0, 60, 180, 420):
        if espera:
            log(f"   Gemini saturado; espero {espera} s y reintento")
            time.sleep(espera)
        for m in list(modelos(clave))[:9]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={clave}"
            try:
                req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    d = json.loads(r.read().decode())
                partes = d["candidates"][0]["content"]["parts"]
                texto = "".join(p.get("text", "") for p in partes).strip()
                fuentes = []
                for ch in (d["candidates"][0].get("groundingMetadata") or {}).get("groundingChunks", []) or []:
                    w = ch.get("web") or {}
                    if w.get("title"):
                        fuentes.append(w["title"])
                if texto:
                    log(f"   gemini {m}: ok ({len(texto)} letras)")
                    return texto, fuentes
            except urllib.error.HTTPError as ex:
                ultimo = f"{m}: HTTP {ex.code} {' '.join(ex.read().decode().split())[:160]}"
                log("   " + ultimo)
                if ex.code == 404 and m in MODELOS:
                    MODELOS.remove(m)
            except Exception as ex:  # noqa
                ultimo = f"{m}: {ex}"
                log("   " + ultimo)
            time.sleep(4)
    fallo("Gemini no respondió: " + ultimo[:200])


def extraer_json(t):
    t = t.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    i, j = t.find("{"), t.rfind("}")
    return json.loads(t[i:j+1])


# ---------------- guion ----------------
REGLAS = f"""REGLA DE ORO: nunca afirmes un dato concreto que no esté en la información que te doy; copia quién hizo
qué tal cual (Cámara no es Senado, "propone" no es "aprobó"). Si dudas, explica sin el dato.

Eres el guionista de @themarketrecap0, un TikTok de trading en español latino (estilo oscuro, serio,
cinematográfico, tipo explicador). Un narrador habla; no hay personajes.
Devuelve SOLO un JSON así:
{{"titulo": "título corto para TikTok (máx. 60 letras)",
  "descripcion": "1-2 frases con gancho y una pregunta para comentar",
  "hashtags": ["#trading", "#fyp", ... 8 a 10 en total],
  "tema": "tema en 3-6 palabras",
  "escenas": [{{"visual": "...", "texto": "lo que dice el narrador", ...campos del visual}}]}}

Escenas: entre 7 y 11. Cada "texto" de 8 a 22 palabras, frases cortas y naturales para leer en voz alta.
Marca 1 o 2 palabras clave por escena entre asteriscos, p. ej. "el *spread* te cuesta".
La escena 1 es un gancho fuerte (pregunta o dato que sorprenda). La última escena termina con: "{CIERRE}"
Video total de 45 a 70 segundos. No des consejos de compra o venta ni digas "no es consejo financiero" en voz.
Escribe los números como cifras ("2,4%"), sin símbolos raros.

Visuales permitidos (campo "visual"):
- "monitor": gráfico de velas en un monitor 3D. Campo "simbolo": uno de {list(ACTIVOS)}.
- "titular": titular de noticia. Campos "titular" (máx. 14 palabras), "fuente" (medio) y "etiqueta" (p. ej. "ÚLTIMA HORA").
- "calendario": agenda. Campos "titulo" y "filas": máx. 4 [{{"dia": "Mar", "hora": "8:30 am", "evento": "máx. 6 palabras"}}].
- "grande": palabra o cifra gigante. Campos "grande" (máx. 10 letras) y "sub" (máx. 6 palabras).
- "orden": ventana de orden de compra/venta. Campos "simbolo" (p. ej. "EURUSD"), "brillo" ("Comprar"/"Vender"/null), "spread" (texto corto o null).
- "versus": dos tarjetas enfrentadas. Campos "izq", "izq2", "der", "der2" (máx. 2 palabras cada uno).
- "tunel": una orden viajando por una carretera oscura (para "tu orden viaja", "el dinero se mueve"...).
- "servidor": un rack de servidores (bróker, bancos, sistemas). Campo "etiqueta".
- "barras": SOLO en el resumen semanal. Campos "titulo" y "nombres" (lista de activos de arriba); los números los pone el sistema.
Varía los visuales; no repitas el mismo dos veces seguidas."""


def guion_resumen(datos):
    tabla = "\n".join(f"- {k}: {v['cambio']:+.1f}% en la semana (cierre {v['cierre']}, {v['fecha']})" for k, v in datos.items())
    tit, fuentes = titulares(dias=6)
    return REGLAS + f"""

TIPO DE VIDEO: ASÍ CERRÓ LA SEMANA (60-70 s, hoy viernes tras el cierre). Usa una escena "barras" con estos activos.
DATOS EXACTOS DE LA SEMANA (no uses otras cifras de precios):
{tabla}
TITULARES REALES DE LA SEMANA (elige 1-2 que expliquen el movimiento; no inventes nada que no esté aquí):
{chr(10).join(tit) or "(sin titulares hoy: habla solo de los números)"}
Invita al Discord: "Comenta DISCORD y te pasamos el link de nuestra comunidad Candle Kingdom".""", fuentes


def guion_viene():
    ag = agenda_semana()
    if len(ag) < 2:
        raise SinDatos("no conseguí el calendario de la semana")
    tit, fuentes = titulares(dias=2, maximo=12)
    return REGLAS + f"""

TIPO DE VIDEO: LO QUE VIENE ESTA SEMANA (50-65 s). Usa UNA escena "calendario" con los 3-4 eventos más
importantes (días y horas tal cual) y explica en palabras simples por qué importan, sin predecir precios.
CALENDARIO OFICIAL DE LA SEMANA (Forex Factory; usa SOLO estos eventos, días y horas):
{chr(10).join(ag)}
TITULARES RECIENTES (contexto, opcional):
{chr(10).join(tit)}""", ["Forex Factory"] + fuentes


def guion_serie(n):
    sig = f'Antes del cierre di: "En el próximo video, día {n + 1}: {SERIE[n]}."' if n < len(SERIE) else 'Antes del cierre di que la serie terminó y que sigan para más.'
    return REGLAS + f"""

TIPO DE VIDEO: SERIE "APRENDE TRADING DESDE CERO", DÍA {n} DE {len(SERIE)} (50-75 s).
El tema de hoy es EXACTAMENTE: "{SERIE[n - 1]}". La primera frase dice "Día {n} de {len(SERIE)}".
Explícalo para alguien que no sabe nada, con un ejemplo de números inventados y redondos. Si el día anterior
existe ({SERIE[n - 2] if n > 1 else "es el primero"}), menciónalo en una frase para conectar. {sig}
No uses fechas, precios actuales ni noticias.""", []


def guion_educativo(est, tipo):
    usados = ", ".join(est.get("temas", [])[-60:]) or "ninguno"
    return REGLAS + f"""

TIPO DE VIDEO: {EDUCATIVOS[tipo]} (45-75 s). Que enganche y se entienda sin saber nada; pensado para que lo
guarden y lo compartan. No uses fechas, precios actuales ni noticias. TEMAS YA HECHOS (no los repitas): {usados}""", []


def guion_noticia():
    tit, fuentes = titulares(dias=1)
    if len(tit) < 3:
        raise SinDatos("no conseguí titulares de hoy")
    return REGLAS + f"""

TIPO DE VIDEO: NOTICIA DEL DÍA (55-70 s). Elige la noticia MÁS importante de hoy para los mercados de EE. UU.
y explica qué pasó, por qué importa y a quién afecta. Usa una escena "titular" con el medio como "fuente".
TITULARES REALES DE LAS ÚLTIMAS 24 HORAS (usa SOLO esta información y sus cifras; no inventes datos):
{chr(10).join(tit)}""", fuentes


def revisar(g, tipo, datos):
    esc = g.get("escenas") or []
    if not 6 <= len(esc) <= 12:
        raise ValueError(f"{len(esc)} escenas")
    for e in esc:
        if e.get("visual") not in VISUALES:
            raise ValueError(f"visual raro: {e.get('visual')}")
        if not e.get("texto") or len(e["texto"].split()) > 32:
            raise ValueError("texto vacío o muy largo")
        if e["visual"] == "barras" and tipo != "resumen":
            raise ValueError("barras fuera del resumen")
        if e["visual"] == "calendario" and not e.get("filas"):
            raise ValueError("calendario sin filas")
        if e["visual"] == "titular" and not e.get("titular"):
            raise ValueError("titular vacío")
    if tipo == "resumen":  # cada porcentaje dicho tiene que salir de los datos reales
        reales = [abs(v["cambio"]) for v in datos.values()]
        for e in esc:
            for n in re.findall(r"(\d+[.,]\d+|\d+)\s*%", e["texto"]):
                x = float(n.replace(",", "."))
                if not any(abs(x - r) <= 0.15 for r in reales):
                    raise ValueError(f"cifra {x}% que no está en los datos")
    if CIERRE.lower()[:20] not in esc[-1]["texto"].replace("*", "").lower():  # sin asteriscos: si no, lo decía 2 veces
        esc[-1]["texto"] = esc[-1]["texto"].rstrip() + " " + CIERRE


def completar(g, tipo, datos):
    """Pone los datos reales en los visuales (los números nunca los inventa Gemini)."""
    for e in g["escenas"]:
        if e["visual"] == "barras":
            nombres = [n for n in (e.get("nombres") or list(datos)) if n in datos] or list(datos)
            e["barras"] = [{"nombre": n, "cambio": datos[n]["cambio"]} for n in nombres[:7]]
        if e["visual"] == "monitor":
            n = e.get("simbolo") if e.get("simbolo") in ACTIVOS else "S&P 500"
            e["ohlc"] = velas_reales(n)
            e["simbolo"] = n.upper()
            if e["ohlc"]:
                e["precio"] = f"{e['ohlc'][-1][3]:.4f}" if e["ohlc"][-1][3] < 10 else f"{e['ohlc'][-1][3]:.2f}"
        for k in ("brillo", "spread"):
            if e.get(k) in ("null", "", "None"):
                e[k] = None
    g["cabecera"] = f"DÍA {SERIE_N} DE {len(SERIE)}" if tipo == "serie" else CABECERA[tipo]


def verificar(g, hechos):
    """Segunda pasada: cada afirmación del guion tiene que estar en los hechos dados (titulares, calendario o datos)."""
    textos = "\n".join(f"{i+1}. {e['texto']}" + (f" [en pantalla: {e.get('titular') or e.get('grande') or ''} {e.get('sub') or ''}]"
                                                    if e.get('titular') or e.get('grande') else "")
                       for i, e in enumerate(g["escenas"]))
    t, _ = gemini(f"""Eres un verificador de datos muy estricto. HECHOS PERMITIDOS:
{hechos}

GUION:
{textos}

Revisa cada frase. Marca como problema cualquier dato concreto (quién hizo qué, institución, fecha, cifra, lugar,
resultado de una votación, nombre de empresa) que NO esté exactamente respaldado por los hechos permitidos, o que
los contradiga (p. ej. decir "el Senado aprobó" si el hecho dice "la Cámara aprobó"). Las explicaciones generales
sin datos concretos están bien. Responde SOLO JSON: {{"ok": true/false, "problemas": ["frase N: qué está mal y qué dice el hecho"]}}""",
                  json_mode=True)
    r = extraer_json(t)
    if not r.get("ok") and r.get("problemas"):
        raise ValueError("datos no respaldados: " + " | ".join(r["problemas"])[:400])


def hacer_guion(tipo, est):
    datos = {}
    if tipo == "resumen":
        datos = cambios_semana()
        if len(datos) < 5:
            fallo(f"Solo conseguí datos de {len(datos)} activos en Yahoo Finance; no publico un resumen incompleto.")
        prompt, fuentes = guion_resumen(datos)
    else:
        try:
            if tipo == "viene":
                prompt, fuentes = guion_viene()
            elif tipo == "noticia":
                prompt, fuentes = guion_noticia()
            elif tipo == "serie":
                prompt, fuentes = guion_serie(SERIE_N)
            else:
                prompt, fuentes = guion_educativo(est, tipo)
        except SinDatos as ex:  # sin datos fiables: mejor un educativo que un video con datos dudosos
            log(f"   {ex}: hoy sale un educativo")
            tipo = "concepto"
            prompt, fuentes = guion_educativo(est, tipo)
    if GANCHO_HOY:
        prompt += f"\n\nESTILO DEL GANCHO (escena 1): {GANCHOS[GANCHO_HOY]}"
    try:  # consejos de la semana del Copiador de virales
        v = json.loads((BASE / "estado" / "virales.json").read_text(encoding="utf-8")).get("director") or []
        if v:
            prompt += "\n\nTENDENCIAS DE ESTA SEMANA (úsalas solo si encajan con las reglas; no cambian el formato JSON): " + " | ".join(str(x)[:220] for x in v[:5])
    except Exception:  # noqa
        pass
    try:  # ideas de hoy del bot Tendencias (solo si son de hoy o ayer)
        from datetime import datetime as _dt, timezone as _tz
        j = json.loads((BASE / "estado" / "tendencias.json").read_text(encoding="utf-8"))
        if 0 <= (_dt.now(_tz.utc).date() - _dt.strptime(j.get("fecha", ""), "%Y-%m-%d").date()).days <= 1 and j.get("director"):
            prompt += "\n\nTENDENCIAS DE HOY (úsalas solo si encajan de verdad; no cambian el formato JSON): " + " | ".join(str(x)[:220] for x in j["director"][:4])
    except Exception:  # noqa
        pass
    error = ""
    for intento in range(4):
        texto, _ = gemini(prompt + (f"\n\nTU INTENTO ANTERIOR FALLÓ POR: {error}. Corrígelo." if error else ""),
                          json_mode=True)
        try:
            g = extraer_json(texto)
            revisar(g, tipo, datos)
            if tipo in ("noticia", "viene", "resumen"):
                verificar(g, prompt.split("TIPO DE VIDEO:", 1)[-1])
            completar(g, tipo, datos)
            g["fuentes"] = fuentes[:8]
            g["tipo"] = tipo
            return g
        except Exception as ex:  # noqa
            error = str(ex)[:200]
            log(f"   guion no válido ({error}), reintento")
    fallo("Gemini no logró un guion válido: " + error)


# ---------------- publicar ----------------
def hora_post():
    ahora = dt.datetime.now(NY)
    hh, mm = (os.environ.get("HORA") or (f"{HORA_ELEGIDA}:07" if HORA_ELEGIDA is not None else HORAS.get(TIPO_HOY, "13:07"))).split(":")
    cuando = ahora.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    return max(cuando, ahora + dt.timedelta(minutes=15))


def texto_post(g):
    tags = " ".join(t if t.startswith("#") else "#" + t for t in (g.get("hashtags") or [])[:10])
    extra = "\nComenta DISCORD y te pasamos el link de Candle Kingdom 👇" if g["cabecera"] == CABECERA["resumen"] else ""
    return publicar.limpio(f"{g.get('descripcion', '')}{extra}\n📚 Contenido educativo. No es consejo financiero.\n{tags}", 2000)


def elegir_gancho(est):
    """A/B por turnos: primero prueba cada estilo 3 veces; después usa el mejor 3 de cada 4 veces."""
    import random
    stats = (est.get("lentes") or {}).get("por_gancho", {})
    usados = {g: sum(1 for p in est.get("posts", []) if p.get("gancho") == g) for g in GANCHOS}
    pocos = [g for g in GANCHOS if usados[g] < 3]
    if pocos:
        return min(pocos, key=lambda g: usados[g])
    # promedio de vistas por video (no el total: si no, gana el que más se usó y no el que mejor funciona)
    con = {g: s["vistas"] / s["videos"] for g, s in stats.items() if g in GANCHOS and s.get("videos", 0) >= 3}
    if con and random.random() < 0.75:
        return max(con, key=con.get)
    return random.choice(list(GANCHOS))


def elegir_hora(est):
    """Usa la hora con más vistas; 1 de cada 4 veces prueba otra hora para seguir aprendiendo."""
    import random
    horas = {int(h): v for h, v in ((est.get("lentes") or {}).get("por_hora") or {}).items()}
    
    # Si es formato serie, forzar 13:00
    if TIPO_HOY == "serie":
        return "13:00"
    
    # Si no es serie, priorizar 13:00 si tiene datos estadísticos
    if "13" in horas:
        return "13:00"
    
    # Lógica original para elegir hora aleatoria si no hay datos o no es serie
    if len(horas) >= 3 and random.random() < 0.75:
        return max(horas, key=horas.get)
    if random.random() < 0.25 or len(horas) >= 3:
        return random.choice([h for h in HORAS_PRUEBA if h not in horas] or HORAS_PRUEBA)
    return None


def limpiar_releases(guardar=25):
    """Borra los videos viejos de trading en GitHub (los de TikTok ya están publicados)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    r = subprocess.run(["gh", "release", "list", "--repo", repo, "--limit", "200", "--json", "tagName,createdAt"],
                       capture_output=True, text=True)
    try:
        rels = sorted((x for x in json.loads(r.stdout or "[]") if x["tagName"].startswith("trading-")),
                      key=lambda x: x["createdAt"], reverse=True)
    except Exception:  # noqa
        return
    for x in rels[guardar:]:
        subprocess.run(["gh", "release", "delete", x["tagName"], "--repo", repo, "--yes", "--cleanup-tag"], capture_output=True)


def main():
    est = leer_estado()
    ahora = dt.datetime.now(NY)
    tipo = (os.environ.get("TIPO") or "auto").strip().lower()
    if tipo in ("", "auto"):
        tipo = TIPOS.get(ahora.weekday())
        if not tipo:
            log("Hoy no toca video de trading."); return
    modo = (os.environ.get("PUBLICAR") or "si").strip().lower()
    hoy = ahora.strftime("%Y-%m-%d")
    if est.get("ultimo_dia") == hoy and modo != "no" and not os.environ.get("TIPO"):
        log("Hoy ya se programó el video de trading."); return
    if os.environ.get("BUFFER_API_KEY"):
        try:
            import lentes
            lentes.medir(est)
        except Exception as ex:  # noqa  (medir nunca debe impedir el video)
            log(f"   lentes no pudo medir: {ex}")
    global GANCHO_HOY, HORA_ELEGIDA, SERIE_N
    if (os.environ.get("TIPO") in (None, "", "auto") and tipo in ("concepto", "error") and est.get("serie_dia", 1) <= len(SERIE)) \
            or os.environ.get("TIPO") == "serie":
        tipo, SERIE_N = "serie", min(est.get("serie_dia", 1), len(SERIE))
        log(f"   Serie: día {SERIE_N} — {SERIE[SERIE_N - 1]}")
    elif os.environ.get("TIPO") in (None, "", "auto") and tipo in est.get("reemplazo", {}):
        log(f"   Lentes cambió '{tipo}' por '{est['reemplazo'][tipo]}' (funciona mejor)")
        tipo = est["reemplazo"][tipo]
    GANCHO_HOY, HORA_ELEGIDA = elegir_gancho(est), (elegir_hora(est) if tipo in EDUCATIVOS or tipo == "serie" else None)
    log(f"   Gancho: {GANCHO_HOY} · hora: {HORA_ELEGIDA if HORA_ELEGIDA is not None else 'la de siempre'}")
    if tipo == "educativo":
        tipo = "concepto"
    global TIPO_HOY
    TIPO_HOY = tipo
    log(f"Video de hoy: {tipo}")

    g = hacer_guion(tipo, est)
    tipo = g.get("tipo", tipo)
    SALIDA.mkdir(exist_ok=True)
    (SALIDA / "guion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    video = SALIDA / f"trading-{tipo}-{ahora:%Y%m%d}.mp4"
    sys.path.insert(0, str(AQUI))
    import plantilla3d
    plantilla3d.main(str(SALIDA / "guion.json"), str(video))
    if not video.exists() or video.stat().st_size < 200_000:
        fallo("El video no se generó bien.")
    # la plantilla anota el estilo usado en el archivo: lo recogemos para que guardar_estado no lo borre
    est["estilos_recientes"] = leer_estado().get("estilos_recientes", est.get("estilos_recientes", []))
    (SALIDA / "textos.txt").write_text(f"{g.get('titulo')}\n\n{texto_post(g)}\n\nFuentes: {', '.join(g['fuentes'])}",
                                       encoding="utf-8")
    log(f"Video listo: {video.name} · tema: {g.get('tema')}")

    if modo in ("no", "0") or not os.environ.get("BUFFER_API_KEY"):
        log("No publico (PUBLICAR=no o sin BUFFER_API_KEY). El video queda en Artifacts.")
        return
    canal = publicar.canal_trading()
    if not canal:
        fallo("No encuentro el TikTok @themarketrecap0 en Buffer. Conéctalo en Buffer (sin él no se puede publicar).")
    tag = f"trading-{tipo}-{ahora:%Y%m%d-%H%M}"
    r = subprocess.run(["gh", "release", "create", tag, "--repo", os.environ["GITHUB_REPOSITORY"], "--title", tag,
                        "--notes", "Video de trading para Buffer."], capture_output=True, text=True)
    if r.returncode != 0:
        fallo("No pude crear el release: " + (r.stderr or r.stdout)[:200])
    publicar.RELEASE["tag"] = tag
    url = publicar.subir_publico(video)
    cuando = hora_post()
    inp = {"channelId": canal["id"], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"video": {"url": url}}], "text": texto_post(g)}
    if modo == "borrador":
        inp["saveToDraft"] = True
    res = publicar.gql(publicar.CREAR, {"input": inp})["createPost"]
    if res.get("__typename") != "PostActionSuccess":
        fallo("Buffer no aceptó el video: " + str(res.get("message") or res)[:200])
    est["ultimo_dia"] = hoy
    est["posts"] = (est.get("posts", []) + [{"id": res["post"]["id"], "tipo": tipo, "fecha": hoy, "titulo": g.get("titulo"),
                                              "gancho": GANCHO_HOY, "hora": cuando.hour}])[-150:]
    if tipo == "serie" and modo == "si":
        est["serie_dia"] = SERIE_N + 1
    est["ultimo_video"] = {"url": url, "titulo": g.get("titulo"), "tipo": tipo, "fecha": hoy,
                           "sale": cuando.isoformat(), "borrador": modo == "borrador"}
    limpiar_releases()
    if tipo in EDUCATIVOS and g.get("tema"):
        est["temas"] = (est.get("temas", []) + [g["tema"]])[-60:]
    guardar_estado(est, f"Trading: {tipo} programado")
    avisar(f"Video de trading listo ({CABECERA[tipo].title()})",
           f"{g.get('titulo')} · sale {cuando:%I:%M %p} en TikTok{' (borrador)' if modo == 'borrador' else ''}.", url)


if __name__ == "__main__":
    main()
