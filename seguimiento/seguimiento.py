"""Seguimiento de clientes de JR Web Studio (idea 2 del plan de 30).

Cada pocas horas:
  1. Lee los botones que Jeff tocó en el teléfono (ntfy): "Le escribí", "Ya respondió", "No insistir" y "Pidió precio".
     También usa lo que Jeff anota con los botones de la Torre (estado/ventas.json, del Termómetro).
  2. A los 3 días de escribirle a un negocio que no respondió, le manda a Jeff UN recordatorio con el mensaje de
     seguimiento ya escrito (español e inglés). Jeff decide si lo manda: este bot NUNCA le escribe a nadie.
  3. Si Jeff toca "Pidió precio", arma la propuesta en PDF con el Cotizador (si Jeff ya puso sus precios).
Solo guarda el nombre del negocio y fechas (datos públicos). No usa Claude ni nada de pago.

Variables: NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY, DIAS (default 3).
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "socio"))
sys.path.insert(0, str(RAIZ / "cotizador"))
import termometro  # noqa: E402

ESTADO = RAIZ / "estado" / "seguimiento.json"
VENTAS = RAIZ / "estado" / "ventas.json"
LISTA = RAIZ / "clientes" / "lista.json"
CLIENTES = RAIZ / "estado" / "clientes.json"
NY = ZoneInfo("America/New_York")
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
DIAS = int(os.environ.get("DIAS", "3") or 3)
DIAS_SEGUNDO_TOQUE = 5  # Segundo toque a los 5 días
BOTON = re.compile(r"socio-(escribi|respondio|descartado|cotizar)\s+(\S+)(?:\s+(es|en))?")
EVENTO = {"escribi": "contactado", "respondio": "respondio", "descartado": "descartado", "cotizar": "respondio"}


def log(*a):
    print(*a, flush=True)


def leer(ruta, defecto):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def tema_botones():
    """Los botones escriben en un tema aparte para que no le lleguen a Jeff como notificaciones."""
    return f"{TEMA}-botones" if TEMA else ""


def boton(label, accion, cid, idioma=""):
    """Botón de ntfy que, al tocarlo, deja 'socio-<accion> <id>' en el tema de botones."""
    return {"action": "http", "label": label, "url": f"https://ntfy.sh/{tema_botones()}", "method": "POST",
            "body": f"socio-{accion} {cid} {idioma}".strip(), "clear": True}


def whatsapp(telefono, texto):
    num = re.sub(r"\D", "", telefono or "")
    if len(num) == 10:
        num = "1" + num
    if len(num) < 11:
        return None
    return f"https://wa.me/{num}?text={urllib.parse.quote(texto, safe='')}"


def enviar(titulo, texto, acciones=None, prioridad=3, click=None):
    log(f"AVISO [{titulo}]:", texto.replace("\n", " | ")[:400])
    if not TEMA:
        return
    msg = {"topic": TEMA, "title": titulo, "message": texto[:3900], "priority": prioridad, "tags": ["moneybag"]}
    if acciones:
        msg["actions"] = acciones[:3]
    if click:
        msg["click"] = click
    try:
        req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20)
    except Exception as e:  # noqa
        log("[aviso] ntfy:", e)


def leer_botones(est):
    """Devuelve los botones nuevos [(accion, id, idioma)] (ntfy los guarda ~12 h; por eso corro seguido)."""
    if not TEMA:
        return []
    try:
        with urllib.request.urlopen(f"https://ntfy.sh/{tema_botones()}/json?poll=1&since=12h", timeout=30) as r:
            texto = r.read().decode("utf-8", "replace")
    except Exception as e:  # noqa
        log("[aviso] no pude leer los botones:", e)
        return []
    vistos = set(est.setdefault("ntfy_vistos", []))
    nuevos = []
    for linea in texto.splitlines():
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        m = BOTON.match((ev.get("message") or "").strip())
        if ev.get("event") == "message" and m and ev.get("id") not in vistos:
            vistos.add(ev["id"])
            nuevos.append((m[1], m[2], m[3] or ""))
    est["ntfy_vistos"] = sorted(vistos)[-300:]
    return nuevos


def buscar_cliente(cid=None, nombre=None):
    lista = leer(LISTA, [])
    clave = " ".join((nombre or "").lower().split())
    for c in lista:
        if (cid and c.get("id") == cid) or (clave and " ".join(c.get("nombre", "").lower().split()) == clave):
            return c
    if cid:
        v = leer(CLIENTES, {}).get("vistos", {}).get(cid)
        if v:
            return {"id": cid, "nombre": v.get("nombre", "")}
    return None


def mensajes_seguimiento(c):
    n = c.get("nombre", "")
    tipo = (c.get("tipo") or "").lower()
    
    if "barber" in tipo or "salon" in tipo or "peluquer" in tipo:
        es = f"¡Hola, {n}! Jefferson de JR Web Studio. Te preparé una vista previa visual del diseño web para tu barbería/salón; si aún no la viste, échale un vistazo sin compromiso. ¿Qué tal te parece? (Con solo 2 a 3 nuevos clientes al mes recuperas la inversión y multiplicas tus ganancias)."
        en = f"Hi {n}! Jefferson from JR Web Studio. I put together a direct visual design preview for your shop. If you haven't seen it yet, take a look, no commitment. What do you think? (With just 2-3 new clients a month, you cover the cost and multiply your revenue)."
    elif "taller" in tipo or "auto" in tipo or "repair" in tipo or "mechanic" in tipo or "mecanica" in tipo:
        es = f"¡Hola, {n}! Jefferson de JR Web Studio. Te armé una vista previa visual del diseño web para tu taller para que la evalúes sin compromiso. ¿Le echas un vistazo? (Un solo cliente de reparación extra al mes paga el sistema y el resto es ganancia pura)."
        en = f"Hi {n}! Jefferson from JR Web Studio. I prepared a visual design preview for your shop so you can review it with no commitment. Care to take a look? (Just one extra repair job a month pays for the website, the rest is pure profit)."
    elif "restaurant" in tipo or "food" in tipo or "comida" in tipo or "cafe" in tipo or "pizz" in tipo:
        es = f"¡Hola, {n}! Jefferson de JR Web Studio. Preparé una vista previa visual directa del diseño web para tu restaurante para que la veas sin compromiso. ¿Qué tal? (Atraer unos pocos clientes adicionales por delivery o mesa al mes cubre la inversión con creces)."
        en = f"Hi {n}! Jefferson from JR Web Studio. I prepared a direct visual design preview for your restaurant so you can check it out with zero commitment. What do you think? (Attracting just a few extra diners or orders a month comfortably covers the investment)."
    else:
        es = f"¡Hola, {n}! Jefferson de JR Web Studio por aquí. Te preparé una vista previa visual del diseño web; si aún no la viste, mírala sin compromiso en 1 minuto. ¿Qué opinas? (Invertir en tu presencia online se paga solo con captar 2 o 3 clientes nuevos al mes)."
        en = f"Hi {n}! Jefferson from JR Web Studio here. I put together a direct visual design preview. If you haven't seen it yet, take a look in 1 minute, no commitment. What do you think? (Investing in your online presence pays for itself by capturing just 2-3 new clients a month)."
    return es, en


def avisar_cliente_nuevo(c):
    """Notificación silenciosa por cada cliente nuevo de Socio, con los botones WhatsApp y 'Le escribí'."""
    acciones = []
    wa = whatsapp(c.get("telefono"), c.get("es", ""))
    if wa:
        acciones.append({"action": "view", "label": "WhatsApp (español)", "url": wa})
    num = re.sub(r"\D", "", c.get("telefono") or "")
    if len(num) in (10, 11):  # muchos no tienen WhatsApp: abre un mensaje de texto normal, ya escrito
        acciones.append({"action": "view", "label": "Texto (inglés)",
                         "url": f"sms:+{'1' if len(num) == 10 else ''}{num}?&body={urllib.parse.quote(c.get('en', ''), safe='')}"})
    acciones.append(boton("✅ Le escribí", "escribi", c["id"]))
    enviar(f"Cliente: {c.get('nombre', '')}"[:80],
           f"{c.get('tipo', '')} · {c.get('pueblo') or c.get('direccion', '')} · {c.get('telefono') or 'sin teléfono'}\n"
           "Cuando le escribas, toca \"Le escribí\" y en 3 días te recuerdo el seguimiento.",
           acciones, prioridad=2, click=c.get("mapa"))


def avisar_cobros(est, ahora):
    """Mensualidades: avisa el día que toca cobrar y, si siguen sin pagar, a los 3, 7 y 22 días.
    estado/cobros.json lo escribe la Torre y solo trae fechas (este repositorio es público): los nombres se ven allá."""
    hoy = ahora.date()
    if ahora.hour < 9 or est.get("cobros_avisado") == hoy.isoformat():
        return
    cuenta = {}
    for f, n in (leer(RAIZ / "estado" / "cobros.json", {}).get("fechas") or {}).items():
        try:
            d = (hoy - date.fromisoformat(f)).days
        except (TypeError, ValueError):
            continue
        if d in (0, 3, 7, 22):
            cuenta[d] = cuenta.get(d, 0) + int(n)
    est["cobros_avisado"] = hoy.isoformat()
    if not cuenta:
        return
    dice = {0: "vence hoy", 3: "lleva 3 días de atraso", 7: "lleva 7 días de atraso: toca el aviso de 15 días",
            22: "ya pasó los 15 días del aviso: decide si termina el servicio"}
    texto = "\n".join(f"{n} {'mensualidad' if n == 1 else 'mensualidades'}: {dice[d]}." for d, n in sorted(cuenta.items()))
    enviar("Toca cobrar", texto + "\nAbre la Torre, en COBRAR MENSUALIDADES. El mensaje ya está listo.", prioridad=4,
           click="https://torre-jr.pages.dev/#cobros")


def main():
    hoy = datetime.now(NY).date()
    est = leer(ESTADO, {})
    avisar_cobros(est, datetime.now(NY))
    est.setdefault("recordados", {})
    est.setdefault("cotizar", [])
    ventas = leer(VENTAS, {"negocios": {}})

    # 1) Botones del teléfono
    for accion, cid, idioma in leer_botones(est):
        c = buscar_cliente(cid)
        if not c or not c.get("nombre"):
            log(f"[aviso] botón {accion} de un cliente que no encuentro: {cid}")
            continue
        termometro.registrar(ventas, c["nombre"][:120], EVENTO[accion], idioma, hoy.isoformat())
        log(f"Botón: {accion} · {c['nombre']}")
        if accion == "cotizar" and c["nombre"] not in est["cotizar"]:
            est["cotizar"].append(c["nombre"])

    # 2) Propuestas pedidas (se quedan en espera hasta que Jeff ponga sus precios)
    if est["cotizar"]:
        try:
            import cotizador
            pendientes = []
            for nombre in est["cotizar"]:
                try:
                    if not cotizador.cotizar(nombre):
                        pendientes.append(nombre)
                except Exception as e:  # noqa
                    log(f"[aviso] cotización de {nombre}: {type(e).__name__} {e}")
                    pendientes.append(nombre)
            if pendientes and est.get("aviso_precios") != hoy.isoformat():
                cotizador.recordar_precios()
                est["aviso_precios"] = hoy.isoformat()
            est["cotizar"] = pendientes
        except ImportError as e:
            log("[aviso] el cotizador necesita reportlab:", e)

    # 3) Recordatorios de seguimiento (uno solo por negocio)
    hechos = 0
    for clave, n in ventas.get("negocios", {}).items():
        if not n.get("contactado") or any(k in n for k in ("respondio", "compro", "descartado")):
            continue
        if clave in est["recordados"]:
            continue
        try:
            dias = (hoy - date.fromisoformat(str(n["contactado"])[:10])).days
        except ValueError:
            continue
        if dias < DIAS:
            continue
        c = buscar_cliente(nombre=n.get("nombre")) or {"nombre": n.get("nombre", clave)}
        es, en = mensajes_seguimiento(c)
        idioma = n.get("idioma") or ""
        acciones = []
        wa = whatsapp(c.get("telefono"), en if idioma == "en" else es)
        if wa:
            # Botón principal para enviar el mensaje por WhatsApp
            acciones.append({"action": "view", "label": "Mandar por WhatsApp", "url": wa})
            # Botón urgente que llama a la acción inmediata
            acciones.append({"action": "view", "label": "⚡️ Responder ahora", "url": wa})
        if c.get("id"):
            acciones += [boton("Ya respondió", "respondio", c["id"]), boton("Pidió precio", "cotizar", c["id"])]
        texto = (f"⚡️ *¡Responde ahora!* ⚡️\n\n"
                 f"Hace {dias} días le escribiste a {c['nombre']} y no ha respondido.\n\n"
                 + (f"🇺🇸 {en}" if idioma == "en" else f"🇪🇸 {es}" if idioma == "es" else f"🇪🇸 {es}\n\n🇺🇸 {en}"))
        enviar("Seguimiento: " + c["nombre"][:60], texto, acciones, prioridad=3)
        est["recordados"][clave] = hoy.isoformat()
        hechos += 1
    log(f"Recordatorios enviados: {hechos}")

    VENTAS.write_text(json.dumps(ventas, ensure_ascii=False, indent=1), encoding="utf-8")
    t = termometro.calcular(leer(CLIENTES, {}), ventas, hoy.isoformat())
    (RAIZ / "estado" / "termometro.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    est["actualizado"] = datetime.now(NY).isoformat(timespec="minutes")
    est["recordados"] = dict(list(est["recordados"].items())[-300:])
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
