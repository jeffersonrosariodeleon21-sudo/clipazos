"""Vigilante de los bots.

Cada hora revisa:
  - Bot de noticias (workflow noticias.yml): que haya corrido bien en la ultima hora y media.
  - Cazaclips (workflow clipazos.yml): que su ultima corrida haya salido bien y sea de las ultimas 30 horas.
  - Trading Master (MetaTrader): que haya mandado su "latido" a ntfy en los ultimos 75 minutos
    mientras el mercado del oro esta abierto, y que el Algo Trading este encendido.

Solo avisa cuando algo CAMBIA (se cae o se recupera), por Discord y por ntfy al celular.
Guarda el estado en estado/vigilante.json (lo puede leer la Torre).

Variables de entorno:
    GITHUB_TOKEN, GITHUB_REPOSITORY   (las pone GitHub Actions)
    DISCORD_WEBHOOK                   webhook de Discord para los avisos (opcional)
    AVISAR_USUARIOS                   ids de Discord a mencionar (opcional)
    NTFY_TOPIC                        tema secreto de ntfy (latido de Trading Master y avisos al celular)
"""
import json
import re
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

AQUI = Path(__file__).parent
ESTADO = AQUI.parent / "estado" / "vigilante.json"
NY = ZoneInfo("America/New_York")
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
WEBHOOK = os.environ.get("DISCORD_WEBHOOK", "").strip()
USUARIOS = [x for x in os.environ.get("AVISAR_USUARIOS", "").replace(",", " ").split() if x]


def ultima_corrida(archivo):
    """Devuelve (conclusion, fecha) de la ultima corrida terminada y la fecha del ultimo exito."""
    url = f"https://api.github.com/repos/{REPO}/actions/workflows/{archivo}/runs"
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    r = requests.get(url, headers=h, params={"per_page": 20, "status": "completed"}, timeout=20)
    r.raise_for_status()
    runs = r.json().get("workflow_runs", [])
    if not runs:
        return None, None, None
    fecha = lambda x: datetime.fromisoformat(x["updated_at"].replace("Z", "+00:00"))
    ult = runs[0]
    exitos = [fecha(x) for x in runs if x.get("conclusion") == "success"]
    return ult.get("conclusion"), fecha(ult), (max(exitos) if exitos else None)


# Tuercas (el mecánico): si un robot falló, vuelve a lanzar su corrida UNA vez (sin Claude).
TUERCAS_WF = {"noticias.yml": "Radar (noticias)", "clipazos.yml": "Cazaclips", "frutinovela.yml": "Mango (Frutinovela)",
              "trading.yml": "Director (videos de trading)", "analista.yml": "Lentes (analista)",
              "general.yml": "El General", "socio.yml": "Socio (clientes)", "socio-demo.yml": "Socio (web de ejemplo)", 
              "promotor.yml": "Promotor (videos JR)",
              "semanal.yml": "Semanal", "virales.yml": "Copiador de virales",
              "reciclador.yml": "Reciclador de contenido", "tendencias.yml": "Tendencias del día",
              "calendario.yml": "Calendario de contenido", "guia.yml": "Vendedor de la guía", "libros.yml": "Fábrica de libros",
              "kdp.yml": "Investigador de KDP", "gastos.yml": "Detector de gastos",
              "seguimiento.yml": "Seguimiento y Cotizador", "plantillas.yml": "Plantillas de webs",
              "guardian.yml": "Guardián de webs", "resumen_voz.yml": "Resumen por voz"}


def tuercas(ahora):
    if not TOKEN:
        return []
    h = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {TOKEN}"}
    hechos = []
    for wf, nombre in TUERCAS_WF.items():
        try:
            r = requests.get(f"https://api.github.com/repos/{REPO}/actions/workflows/{wf}/runs", headers=h,
                             params={"per_page": 1, "status": "completed"}, timeout=20)
            runs = r.json().get("workflow_runs", [])
            if not runs:
                continue
            x = runs[0]
            cuando = datetime.fromisoformat(x["updated_at"].replace("Z", "+00:00"))
            if x.get("conclusion") != "failure" or x.get("run_attempt", 1) > 1 or ahora - cuando > timedelta(hours=12):
                continue
            rr = requests.post(f"https://api.github.com/repos/{REPO}/actions/runs/{x['id']}/rerun-failed-jobs", headers=h, timeout=20)
            ok = rr.status_code in (201, 204)
            print(f"Tuercas: {'reintenté' if ok else 'no pude reintentar'} {nombre} (corrida {x['id']}, HTTP {rr.status_code})")
            if ok:
                hechos.append(nombre)
        except Exception as e:  # noqa
            print(f"Tuercas: error revisando {wf}: {type(e).__name__}")
    if hechos:
        avisar("🔧 Tuercas volvió a lanzar: " + ", ".join(hechos) + ". Si falla otra vez, te aviso.", False)
    return hechos


def hace(d, ahora):
    m = int((ahora - d).total_seconds() // 60)
    return f"hace {m} min" if m < 120 else f"hace {m // 60} h"


def revisar_noticias(ahora):
    # El bot de noticias trabaja en corridas largas (~6 h): si hay una en marcha, esta vivo.
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    r = requests.get(f"https://api.github.com/repos/{REPO}/actions/workflows/noticias.yml/runs",
                     headers=h, params={"per_page": 5}, timeout=20)
    r.raise_for_status()
    for x in r.json().get("workflow_runs", []):
        if x.get("status") == "in_progress":
            inicio = datetime.fromisoformat(x["run_started_at"].replace("Z", "+00:00"))
            if ahora - inicio < timedelta(hours=6, minutes=30):
                return "ok", f"Trabajando (empezo {hace(inicio, ahora)})"
    concl, fecha, exito = ultima_corrida("noticias.yml")
    if not fecha:
        return "falla", "Nunca ha corrido"
    if not exito or ahora - exito > timedelta(minutes=30):
        return "falla", f"No esta trabajando (ultima corrida: {concl or 'ninguna'}, {hace(fecha, ahora)})"
    return "ok", f"Corrio bien {hace(exito, ahora)}"


def revisar_cazaclips(ahora):
    concl, fecha, exito = ultima_corrida("clipazos.yml")
    if not fecha:
        return "falla", "Nunca ha corrido"
    if concl != "success":
        return "falla", f"La ultima corrida fallo ({hace(fecha, ahora)})"
    if ahora - fecha > timedelta(hours=30):
        return "falla", f"No corre desde {hace(fecha, ahora)}"
    return "ok", f"Corrio bien {hace(fecha, ahora)}"


def revisar_workflow(archivo, horas):
    def fn(ahora):
        concl, fecha, exito = ultima_corrida(archivo)
        if not fecha:
            return "falla", "Nunca ha corrido"
        if concl != "success":
            return "falla", f"La ultima corrida fallo ({hace(fecha, ahora)})"
        if ahora - fecha > timedelta(hours=horas):
            return "falla", f"No corre desde {hace(fecha, ahora)}"
        return "ok", f"Corrio bien {hace(fecha, ahora)}"
    return fn


def mercado_oro_abierto(ahora):
    """El oro abre domingo 6 pm y cierra viernes 5 pm (NY), con pausa diaria de 5 a 6 pm."""
    ny = ahora.astimezone(NY)
    d, h = ny.weekday(), ny.hour  # lunes=0 ... domingo=6
    if d == 5 or (d == 6 and h < 18) or (d == 4 and h >= 17):
        return False
    return h != 17


RE_LATIDO = re.compile(r"saldo \$([\d.]+) \| equity \$([\d.]+) \| abiertas (\d+)")
ULTIMO_LATIDO = {}


def leer_latido(ev):
    """Pasa el latido de Trading Master a datos (para el panel /bot de la Torre)."""
    msg = ev.get("message", "")
    m = RE_LATIDO.search(msg)
    if not m:
        return None
    return {"t": int(ev.get("time", 0)), "saldo": float(m[1]), "equity": float(m[2]), "abiertas": int(m[3]),
            "algo": "algo=OFF" not in msg, "panico": "panico=ON" in msg}


def latido_para_panel():
    """El ultimo latido conocido: el de ahora o, si la PC esta apagada, el que ya estaba guardado."""
    if ULTIMO_LATIDO:
        return dict(ULTIMO_LATIDO)
    try:
        r = requests.get(f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/estado-vivo/vigilante.json", timeout=15)
        previo = r.json().get("latido")
        if previo:
            return previo
    except Exception as e:
        print("[aviso] latido anterior:", type(e).__name__)
    try:
        return json.loads((AQUI.parent / "estado" / "latido.json").read_text())
    except Exception:
        return None


def revisar_trading_master(ahora):
    if not TEMA:
        return "sin_datos", "Falta el secreto NTFY_TOPIC en GitHub"
    r = requests.get(f"https://ntfy.sh/{TEMA}/json", params={"poll": "1", "since": "6h"}, timeout=20)
    r.raise_for_status()
    latidos = []
    for linea in r.text.splitlines():
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        if ev.get("event") == "message" and "latido" in (ev.get("tags") or []):
            latidos.append(ev)
    # el mercado debe llevar al menos 90 min abierto para exigir un latido
    abierto = mercado_oro_abierto(ahora) and mercado_oro_abierto(ahora - timedelta(minutes=90))
    if not latidos:
        if abierto:
            return "falla", "Sin latido en 6 h: la PC o MetaTrader parecen apagados"
        return "pausa", "Mercado cerrado"
    ult = max(latidos, key=lambda e: e.get("time", 0))
    cuando = datetime.fromtimestamp(ult.get("time", 0), timezone.utc)
    msg = ult.get("message", "")
    ULTIMO_LATIDO.update(leer_latido(ult) or {})
    if abierto and ahora - cuando > timedelta(minutes=75):
        return "falla", f"Ultimo latido {hace(cuando, ahora)}: la PC o MetaTrader parecen apagados"
    if "algo=OFF" in msg:
        return "falla", "MetaTrader abierto pero el Algo Trading esta APAGADO"
    return ("ok" if abierto else "pausa"), f"Vivo ({hace(cuando, ahora)}) · " + msg.replace("latido | ", "")[:120]


# Trabajos reales de las ultimas 24 h (para el Cerebro de la Torre)
TRABAJOS_WF = {
    "noticias.yml": ("noticias", "Leyó las noticias del mercado"),
    "clipazos.yml": ("clips", "Buscó y cortó clips de GTA 6"),
    "campanas.yml": ("clips", "Hizo clips para las campañas"),
    "frutinovela.yml": ("clips", "Hizo un episodio de Frutinovela"),
    "analista.yml": ("clips", "Analizó las vistas de los clips"),
    "vigilante.yml": ("vigilante", "Revisó a todos los bots"),
    "trading.yml": ("videos", "Hizo un video de trading"),
    "general.yml": ("general", "El General revisó y mejoró a los bots"),
    "socio.yml": ("socio", "Buscó clientes sin web para JR Web Studio"),
    "socio-demo.yml": ("socio", "Hizo una web de ejemplo para un negocio interesado"),
    "promotor.yml": ("promotor", "Hizo un video para el Instagram de JR Web Studio"),
    "virales.yml": ("general", "Investigó qué formatos pegan en TikTok/Instagram"),
    "tendencias.yml": ("general", "Buscó los temas y audios de moda de hoy"),
    "calendario.yml": ("general", "Armó el calendario de contenido de la semana"),
    "reciclador.yml": ("promotor", "Convirtió un video en carrusel e historias de Instagram"),
    "guia.yml": ("videos", "Hizo un reel para vender la guía de bots"),
    "libros.yml": ("general", "Hizo un libro nuevo para Amazon KDP"),
    "kdp.yml": ("general", "Investigó temas de libros con demanda para Amazon KDP"),
    "gastos.yml": ("general", "Revisó que los servicios sigan gratis y lejos del límite"),
    "seguimiento.yml": ("socio", "Revisó a quién toca darle seguimiento (y armó propuestas pedidas)"),
    "guardian.yml": ("web", "Revisó que las webs de los clientes funcionen"),
    "resumen_voz.yml": ("general", "Contó el día del General en 1 minuto de audio"),
    "plantillas.yml": ("general", "Hizo una plantilla de web para vender en Etsy/Gumroad"),
}


def trabajos_24h(ahora):
    desde = (ahora - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    out = []
    for wf, (bot, txt) in TRABAJOS_WF.items():
        try:
            r = requests.get(f"https://api.github.com/repos/{REPO}/actions/workflows/{wf}/runs", headers=h,
                             params={"per_page": 100, "created": f">={desde}", "status": "success"}, timeout=20)
            r.raise_for_status()
            for x in r.json().get("workflow_runs", []):
                t = datetime.fromisoformat(x["updated_at"].replace("Z", "+00:00"))
                out.append({"t": int(t.timestamp()), "bot": bot, "txt": txt})
        except Exception as e:
            print(f"[aviso] trabajos {wf}:", type(e).__name__)
    if TEMA:
        try:
            r = requests.get(f"https://ntfy.sh/{TEMA}/json", params={"poll": "1", "since": "24h"}, timeout=20)
            for linea in r.text.splitlines():
                try:
                    ev = json.loads(linea)
                except ValueError:
                    continue
                if ev.get("event") == "message" and "latido" in (ev.get("tags") or []):
                    m = ev.get("message", "")
                    abiertas = m.split("abiertas")[1].split("|")[0].strip() if "abiertas" in m else "?"
                    out.append({"t": int(ev.get("time", 0)), "bot": "trading", "txt": f"Revisó el oro · {abiertas} operación(es) abierta(s)"})
        except Exception as e:
            print("[aviso] latidos 24h:", type(e).__name__)
    out.sort(key=lambda x: x["t"])
    return out[-400:]


NOMBRES = {"noticias": "Bot de noticias", "cazaclips": "Cazaclips", "trading": "Trading Master", "campanas": "Campañas pagadas",
           "frutinovela": "Frutinovela", "videos": "Estudio TikTok (videos de trading)", "analista": "Analista de Cazaclips"}


def guardar_respuestas_general():
    """Guarda los botones Sí/No que Jeff toca en las preguntas del General (ntfy solo los guarda ~12 h)."""
    if not TEMA:
        return
    ruta = AQUI.parent / "estado" / "general_respuestas.json"
    try:
        resp = json.loads(ruta.read_text())
    except Exception:
        resp = {}
    antes = dict(resp)
    try:
        r = requests.get(f"https://ntfy.sh/{TEMA}/json", params={"poll": "1", "since": "12h"}, timeout=20)
        for linea in r.text.splitlines():
            try:
                ev = json.loads(linea)
            except ValueError:
                continue
            m = re.match(r"general-(si|no)\s+(\S+)", (ev.get("message") or "").strip())
            if ev.get("event") == "message" and m:
                resp[m[2]] = m[1]
    except Exception as e:
        print("[aviso] respuestas del General:", type(e).__name__)
    if resp != antes:
        ruta.write_text(json.dumps(dict(list(resp.items())[-200:]), indent=1))


def avisar(texto, urgente):
    print("AVISO:", texto)
    if TEMA:
        try:
            requests.post(f"https://ntfy.sh/{TEMA}", data=texto.encode(),
                          headers={"Title": "Vigilante de tus bots", "Priority": "high" if urgente else "default",
                                   "Tags": "rotating_light" if urgente else "white_check_mark"}, timeout=20)
        except Exception as e:
            print("[aviso] ntfy:", e)
    if WEBHOOK:
        menciones = " ".join(f"<@{u}>" for u in USUARIOS) if urgente else ""
        try:
            requests.post(WEBHOOK, json={"content": f"{menciones} 🛡️ **Vigilante:** {texto}".strip(),
                                         "allowed_mentions": {"users": USUARIOS}}, timeout=20)
        except Exception as e:
            print("[aviso] Discord:", e)


# Diario de Trading Master: guarda cada apertura y cierre que el robot anuncia en ntfy
DIARIO = AQUI.parent / "estado" / "operaciones.json"
RE_ABRE = re.compile(r"^(\S+) (COMPRA LIMITE|VENTA LIMITE|COMPRA|VENTA) \[([^\]]*)\] lotes ([\d.]+) entrada ([\d.]+) SL ([\d.]+) TP ([\d.]+) riesgo \$([\d.]+)")
RE_ABRE_SUELTA = re.compile(r"(\S+)\s+(COMPRA LIMITE|VENTA LIMITE|COMPRA|VENTA|BUY|SELL)\b", re.I)
RE_CIERRA = re.compile(r"^(\S+) CERRADA \(([^)]*)\): ([+-])\$([\d.]+) \| saldo \$([\d.]+)")


def diario_trading(ahora):
    try:
        diario = json.loads(DIARIO.read_text())
    except Exception:
        diario = {"ops": [], "resumen_semana": ""}
    if not TEMA:
        return diario, False
    vistos = {o["id"] for o in diario["ops"]}
    nuevos = 0
    r = requests.get(f"https://ntfy.sh/{TEMA}/json", params={"poll": "1", "since": "24h"}, timeout=20)
    for linea in r.text.splitlines():
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        if ev.get("event") != "message" or ev.get("id") in vistos or ev.get("title") != "Trading Master":
            continue
        msg, t = ev.get("message", ""), int(ev.get("time", 0))
        m = RE_ABRE.match(msg)
        if m:
            diario["ops"].append({"id": ev["id"], "t": t, "tipo": "abre", "simbolo": m[1], "lado": m[2], "estrategia": m[3].strip(),
                                  "lotes": float(m[4]), "entrada": float(m[5]), "sl": float(m[6]), "tp": float(m[7]), "riesgo": float(m[8])})
            nuevos += 1
            continue
        m = RE_CIERRA.match(msg)
        if m:
            diario["ops"].append({"id": ev["id"], "t": t, "tipo": "cierra", "simbolo": m[1], "estrategia": m[2].replace("Bot ", "").strip(),
                                  "resultado": round(float(m[4]) * (1 if m[3] == "+" else -1), 2), "saldo": float(m[5])})
            nuevos += 1
            continue
        # Formato que no reconocemos: se guarda igual para no perder ninguna operacion
        if "latido" not in (ev.get("tags") or []) and not msg.startswith("latido"):
            m2 = RE_ABRE_SUELTA.search(msg)
            diario["ops"].append({"id": ev["id"], "t": t, "tipo": "abre" if m2 else "aviso",
                                  "simbolo": m2[1] if m2 else "", "lado": m2[2] if m2 else "", "texto": msg[:300]})
            print("[diario] mensaje con formato nuevo guardado:", msg[:200])
            nuevos += 1
    # Cierres parciales: un "CERRADA" que llega junto a un aviso de "parcial" no cierra la operacion entera
    parciales = [o["t"] for o in diario["ops"] if o["tipo"] == "aviso" and "parcial" in o.get("texto", "").lower()]
    for o in diario["ops"]:
        if o["tipo"] == "cierra" and any(abs(o["t"] - tp) <= 120 for tp in parciales):
            o["parcial"] = True
    # Red de seguridad: si el latido dice que hay mas operaciones abiertas de las que el diario conoce, se anota
    try:
        abiertas_latido = None
        for linea in reversed(r.text.splitlines()):
            try:
                ev = json.loads(linea)
            except ValueError:
                continue
            mm = re.search(r"abiertas (\d+)", ev.get("message", ""))
            if ev.get("event") == "message" and mm:
                abiertas_latido, t_lat = int(mm[1]), int(ev.get("time", 0))
                break
        if abiertas_latido is not None:
            abiertas_diario = 0
            for o in diario["ops"]:
                if o["t"] > t_lat:
                    continue  # solo lo que ya habia pasado cuando llego ese latido
                if o["tipo"] == "abre":
                    abiertas_diario += 1
                elif o["tipo"] == "cierra" and not o.get("parcial"):
                    abiertas_diario = max(0, abiertas_diario - 1)
            if abiertas_latido > abiertas_diario:
                diario["ops"].append({"id": f"latido-{t_lat}", "t": t_lat, "tipo": "abre", "simbolo": "XAUUSD.sim",
                                      "lado": "?", "texto": f"Operacion detectada por el latido ({abiertas_latido} abierta(s)); el aviso de apertura no llego al diario"})
                print("[diario] operacion abierta detectada por el latido")
                nuevos += 1
    except Exception as e:
        print("[aviso] revision por latido:", type(e).__name__)
    diario["ops"] = sorted(diario["ops"], key=lambda o: o["t"])[-300:]
    # Resumen de la semana: viernes despues de las 5 pm (NY), una sola vez
    ny = ahora.astimezone(NY)
    semana = ny.strftime("%G-W%V")
    cambio = nuevos > 0
    if ny.weekday() == 4 and ny.hour >= 17 and diario.get("resumen_semana") != semana:
        lunes = (ny - timedelta(days=ny.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        cierres = [o for o in diario["ops"] if o["tipo"] == "cierra" and o["t"] >= lunes.timestamp()]
        neto = sum(o["resultado"] for o in cierres)
        ganadas = sum(1 for o in cierres if o["resultado"] > 0)
        por = {}
        for o in cierres:
            por[o["estrategia"]] = por.get(o["estrategia"], 0) + o["resultado"]
        mejor = max(por.items(), key=lambda kv: kv[1]) if por else None
        if cierres:
            texto = (f"📊 Semana de Trading Master: {len(cierres)} operaciones, {ganadas} ganadas, neto "
                     f"{'+' if neto >= 0 else '-'}${abs(neto):.2f}" + (f". Mejor estrategia: {mejor[0]} ({'+' if mejor[1] >= 0 else '-'}${abs(mejor[1]):.2f})" if mejor else "")
                     + f". Saldo ${cierres[-1]['saldo']:.2f}")
        else:
            texto = "📊 Semana de Trading Master: no cerró operaciones esta semana."
        avisar(texto, False)
        diario["resumen_semana"] = semana
        cambio = True
    if cambio or not DIARIO.exists():
        DIARIO.parent.mkdir(exist_ok=True)
        DIARIO.write_text(json.dumps(diario, ensure_ascii=False, indent=1) + "\n")
    print(f"Diario de trading: {nuevos} nuevas, {len(diario['ops'])} guardadas")
    return diario, cambio


def jefe_fuera(bots):
    """Si Jeff no entra a la Torre en 2 días, le manda un resumen al teléfono (una sola vez por ausencia)."""
    try:
        visita = json.loads((AQUI.parent / "estado" / "visita.json").read_text()).get("visita", 0)
    except Exception:
        return
    aviso_f = AQUI.parent / "estado" / "jefe_aviso.json"
    try:
        ya = json.loads(aviso_f.read_text()).get("visita")
    except Exception:
        ya = None
    if not visita or time.time() - visita < 48 * 3600 or ya == visita or not TEMA:
        return
    dias = int((time.time() - visita) // 86400)
    lineas = [f"{NOMBRES[k]}: {'bien' if v['estado'] == 'ok' else v['estado']} · {v['detalle']}" for k, v in bots.items()]
    try:
        requests.post(f"https://ntfy.sh/{TEMA}", data=("Hace %d días que no entras a la Torre. Así van tus bots:\n" % dias + "\n".join(lineas)).encode(),
                      headers={"Title": "Jefe fuera: resumen de tus bots", "Tags": "office", "Click": "https://torre-jr.pages.dev"}, timeout=20)
        aviso_f.write_text(json.dumps({"visita": visita, "avisado": int(time.time())}) + "\n")
        print("Jefe fuera: resumen enviado")
    except Exception as e:
        print("[aviso] jefe fuera:", e)


def main():
    ahora = datetime.now(timezone.utc)
    try:
        guardar_respuestas_general()
    except Exception as e:  # noqa
        print("[aviso] respuestas del General:", e)
    try:
        antes = json.loads(ESTADO.read_text()).get("bots", {})
    except Exception:
        antes = {}
    bots = {}
    try:
        en_pausa = bool(json.loads((AQUI.parent / "estado" / "pausa.json").read_text()).get("pausa"))
    except Exception:
        en_pausa = False
    for clave, fn in (("noticias", revisar_noticias), ("cazaclips", revisar_cazaclips), ("trading", revisar_trading_master),
                      ("frutinovela", revisar_workflow("frutinovela.yml", 30)),
                      ("videos", revisar_workflow("trading.yml", 36)),
                      ("analista", revisar_workflow("analista.yml", 8 * 24))):
        if en_pausa and clave != "trading":
            # Botón de pánico de la Torre: los robots de GitHub no corren a propósito.
            bots[clave] = {"estado": "pausa", "detalle": "En pausa desde la Torre (botón de pánico)"}
            print(f"{NOMBRES[clave]}: pausa (botón de pánico)")
            continue
        try:
            estado, detalle = fn(ahora)
        except Exception as e:
            estado, detalle = "sin_datos", f"No se pudo revisar ({type(e).__name__})"
        bots[clave] = {"estado": estado, "detalle": detalle}
        print(f"{NOMBRES[clave]}: {estado} · {detalle}")
        previo = antes.get(clave, {}).get("estado")
        if estado == "falla" and previo != "falla":
            avisar(f"🔴 {NOMBRES[clave]}: {detalle}", True)
        elif estado == "ok" and previo == "falla":
            avisar(f"🟢 {NOMBRES[clave]} volvio a funcionar", False)
    if not en_pausa:
        try:
            tuercas(ahora)
        except Exception as e:  # noqa
            print("Tuercas:", type(e).__name__)
    cambio = {k: v["estado"] for k, v in bots.items()} != {k: v.get("estado") for k, v in antes.items()}
    jefe_fuera(bots)
    try:
        diario_trading(ahora)
    except Exception as e:
        print("[aviso] diario de trading:", type(e).__name__, e)
    # Reporte "vivo": se escribe en CADA corrida (la Torre lo lee de la rama estado-vivo).
    vivo = os.environ.get("ESTADO_VIVO")
    if vivo:
        Path(vivo).parent.mkdir(parents=True, exist_ok=True)
        Path(vivo).write_text(json.dumps({"actualizado": int(time.time()), "bots": bots, "latido": latido_para_panel(), "trabajos": trabajos_24h(ahora)}, ensure_ascii=False, indent=1) + "\n")
    if cambio or not ESTADO.exists():
        ESTADO.parent.mkdir(exist_ok=True)
        ESTADO.write_text(json.dumps({"actualizado": int(time.time()), "bots": bots}, ensure_ascii=False, indent=1) + "\n")
        print("Estado guardado (hubo cambios)")


if __name__ == "__main__":
    main()
