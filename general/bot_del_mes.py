"""Bot del mes (idea 23 del plan de 30).

Una vez al día el General arma la "carrera" de sus bots del mes:
  - salud: qué tanto le salieron bien sus corridas este mes (contra el mes pasado)
  - crecimiento: si el bot tiene números (vistas, negocios encontrados), cuánto subieron en las últimas 2 semanas
  - boleta: cuántos cambios del General le ayudaron (+) o le bajaron (-) este mes
El que más creció es el BOT DEL MES; al que va peor el General le da prioridad en sus mejoras.
Al cambiar de mes, avisa a Jeff quién ganó. Todo gratis: solo lee la API de GitHub y los archivos de estado.
Guarda estado/bot_del_mes.json (la Torre lo puede mostrar en la carrera).
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO = RAIZ / "estado" / "bot_del_mes.json"
NO_COMPITEN = ("Plantillas de webs", "Campañas pagadas", "Semanal")  # se lanzan a mano o casi nunca


def _leer():
    try:
        return json.loads(ARCHIVO.read_text())
    except Exception:
        return {}


def _salud(g, wf, desde, hasta):
    """(corridas bien, corridas totales) entre dos fechas."""
    try:
        runs = g.gh(f"actions/workflows/{wf}/runs?per_page=100&created={desde:%Y-%m-%d}..{hasta:%Y-%m-%d}").get("workflow_runs", [])
    except Exception:
        return None
    fin = [r for r in runs if r.get("conclusion") in ("success", "failure", "timed_out")]
    return sum(1 for r in fin if r["conclusion"] == "success"), len(fin)


def _crecimiento(ideas, bot, hoy):
    """% de cambio entre la primera y la segunda mitad de sus números de los últimos 28 días (None si hay pocos)."""
    filas = ideas._filas(bot)
    if not filas:
        return None
    puntos = []
    for f, v in filas:
        try:
            d, v = date.fromisoformat(str(f)[:10]), float(v)
        except (TypeError, ValueError):
            continue
        if hoy - timedelta(days=28) < d <= hoy:
            puntos.append((d, v))
    if len(puntos) < 4:
        return None
    puntos.sort()
    mitad = len(puntos) // 2
    antes, ahora = [v for _, v in puntos[:mitad]], [v for _, v in puntos[mitad:]]
    a, b = sum(antes) / len(antes), sum(ahora) / len(ahora)
    if a <= 0:
        return 100.0 if b > 0 else 0.0
    return max(-100.0, min(100.0, (b - a) / a * 100))


def calcular(estado, g, ideas):
    """Arma la tabla del mes. Devuelve (datos, aviso_de_ganador_o_None)."""
    ahora = datetime.now(timezone.utc)
    hoy = ahora.astimezone(g.NY).date()
    datos = _leer()
    if datos.get("fecha") == hoy.isoformat() and datos.get("tabla"):
        return datos, None  # ya se calculó hoy (ahorra llamadas a GitHub)
    mes = f"{hoy:%Y-%m}"
    ini_mes = hoy.replace(day=1)
    ini_antes = (ini_mes - timedelta(days=1)).replace(day=1)
    aviso = None
    # Cambió el mes: se corona al ganador del mes que terminó
    if datos.get("mes") and datos["mes"] != mes and datos.get("ganador"):
        hist = datos.setdefault("historial", [])
        if not any(h.get("mes") == datos["mes"] for h in hist):
            hist.append({"mes": datos["mes"], "ganador": datos["ganador"], "peor": datos.get("peor")})
            aviso = (f"🏆 Bot del mes ({datos['mes']}): {datos['ganador']['bot']} ({datos['ganador']['motivo']}). "
                     f"El que va peor: {(datos.get('peor') or {}).get('bot', '-')}: este mes le doy más mejoras.")
    tabla = []
    for nombre, b in g.BOTS.items():
        if nombre.startswith(NO_COMPITEN):
            continue
        s_ahora = _salud(g, b["wf"], ini_mes, hoy)
        s_antes = _salud(g, b["wf"], ini_antes, ini_mes - timedelta(days=1))
        if not s_ahora or not s_ahora[1]:
            continue  # no corrió este mes: no compite
        salud = s_ahora[0] / s_ahora[1]
        salud_antes = (s_antes[0] / s_antes[1]) if s_antes and s_antes[1] else salud
        crec = _crecimiento(ideas, nombre, hoy)
        bol = [c.get("boleta") for c in estado.get("cambios", [])
               if g.canon(c.get("bot")) == nombre and str(c.get("fecha", "")).startswith(mes)]
        ayudo, bajo = bol.count("ayudo"), sum(1 for x in bol if x in ("empeoro", "bajo_poco"))
        puntos = (crec or 0) + 20 * ayudo - 20 * bajo + 50 * (salud - salud_antes) - (40 if salud < 0.8 else 0)
        partes = [f"salud {salud:.0%} ({s_ahora[0]}/{s_ahora[1]} corridas bien)"]
        if crec is not None:
            partes.append(f"{'subió' if crec >= 0 else 'bajó'} {abs(crec):.0f}% en 2 semanas")
        if ayudo or bajo:
            partes.append(f"{ayudo} mejoras ayudaron, {bajo} bajaron")
        tabla.append({"bot": nombre.split(" (")[0], "nombre": nombre, "puntos": round(puntos, 1),
                      "salud": round(salud, 2), "corridas": s_ahora[1], "crecimiento": None if crec is None else round(crec, 1), "motivo": ", ".join(partes)})
    tabla.sort(key=lambda x: (x["puntos"], x["salud"], x["corridas"]), reverse=True)  # empate: el más sano y trabajador
    datos.update({"mes": mes, "fecha": hoy.isoformat(), "actualizado": int(ahora.timestamp()), "tabla": tabla,
                  "ganador": tabla[0] if tabla else None, "peor": tabla[-1] if len(tabla) > 1 else None,
                  "_explica": "Carrera de bots del mes. puntos = crecimiento % (2 semanas) + 20 por mejora que ayudó "
                              "- 20 por mejora que bajó + 50 x mejora de salud - 40 si falla mucho."})
    datos["historial"] = datos.get("historial", [])[-12:]
    return datos, aviso


def guardar(datos):
    ARCHIVO.write_text(json.dumps(datos, ensure_ascii=False, indent=1))


def para_informe(datos):
    """Texto para el informe del General: quién va ganando y a quién darle más mejoras."""
    if not datos or not datos.get("tabla"):
        return ""
    g, p = datos.get("ganador") or {}, datos.get("peor") or {}
    txt = (f"BOT DEL MES ({datos['mes']}): va ganando {g.get('bot')} ({g.get('motivo')}). "
           f"El que va PEOR es {p.get('bot')} ({p.get('motivo')}): dale prioridad, al menos 1 de tus decisiones "
           f"de hoy debe ayudarlo a crecer (si no hay nada útil que hacerle, no inventes).")
    return txt + "\nTabla: " + "; ".join(f"{x['bot']} {x['puntos']}" for x in datos["tabla"][:12])
