#!/usr/bin/env python3
"""Guardián de webs: revisa que las webs de los clientes de JR Web Studio funcionen.

Cada 2 horas abre cada web de guardian/webs.json y mira que responda, que diga lo que debe decir, que sea rápida y que su
candado (https) no esté por vencer. Si algo falla 3 veces seguidas, le avisa a Jeff al teléfono; cuando vuelve, también.
Guarda los números del mes en estado/guardian.json: con eso la Torre arma el reporte mensual. Nunca le escribe al cliente.
Este repositorio es público: aquí no van datos privados de los clientes. No usa IA ni Claude. Gratis."""
import json
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
WEBS = Path(__file__).resolve().parent / "webs.json"
ESTADO = RAIZ / "estado" / "guardian.json"
NY = ZoneInfo("America/New_York")
TEMA = os.environ.get("NTFY_TOPIC", "").strip()
LENTA_MS = 4000


def avisar(titulo, texto, prioridad=4, tag="shield"):
    print(f"AVISO [{titulo}]: {texto}")
    if not TEMA:
        return
    msg = {"topic": TEMA, "title": titulo, "message": texto[:1500], "priority": prioridad, "tags": [tag]}
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode(),
                                                      headers={"Content-Type": "application/json"}), timeout=20)
    except Exception as e:  # noqa
        print("[aviso] ntfy:", type(e).__name__)


def abrir(web):
    """(milisegundos, problema). problema = None si todo está bien."""
    t = time.monotonic()
    try:
        r = urllib.request.urlopen(urllib.request.Request(web["url"], headers={"User-Agent": "GuardianJRWebStudio/1.0 (monitor bot)",
                                                                                "Cache-Control": "no-cache"}), timeout=20)
        cuerpo = r.read(600000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return None, f"contestó con error {e.code}"
    except Exception as e:  # noqa
        return None, "no contesta" + (" a tiempo" if "timed out" in str(e) else "")
    ms = int((time.monotonic() - t) * 1000)
    if web.get("debe_decir") and web["debe_decir"] not in cuerpo:
        return ms, "abre, pero no muestra lo que debe"
    return ms, None


def dias_candado(url):
    p = urlsplit(url)
    if p.scheme != "https":
        return None
    try:
        with socket.create_connection((p.hostname, 443), timeout=15) as s, \
                ssl.create_default_context().wrap_socket(s, server_hostname=p.hostname) as c:
            fin = ssl.cert_time_to_seconds(c.getpeercert()["notAfter"])
        return int((fin - time.time()) // 86400)
    except Exception:
        return None


def revisar(web, espera=20):
    for intento in range(3):
        ms, mal = abrir(web)
        if not mal:
            return ms, None
        if intento < 2:
            time.sleep(espera)
    return ms, mal


def main(espera=20):
    try:
        est = json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        est = {}
    ahora = datetime.now(timezone.utc)
    ny = ahora.astimezone(NY)
    mes, webs = f"{ny:%Y-%m}", json.loads(WEBS.read_text(encoding="utf-8"))
    guarda = est.setdefault("webs", {})
    for w in webs:
        g = guarda.setdefault(w["id"], {})
        ms, mal = revisar(w, espera)
        m = g.setdefault("meses", {}).setdefault(mes, {"revisiones": 0, "bien": 0, "ms": 0, "caidas": 0})
        m["revisiones"] += 1
        if not mal:
            m["ms"] = round((m["ms"] * m["bien"] + ms) / (m["bien"] + 1))
            m["bien"] += 1
        candado = dias_candado(w["url"])
        if mal and not g.get("caida"):
            g["caida"] = ahora.isoformat(timespec="minutes")
            m["caidas"] += 1
            avisar(f"Web caída: {w['nombre']}", f"La web de {w['nombre']} {mal}. La probé 3 veces. Ábrela para confirmar y avísale a Claude.\n{w['url']}", 5, "rotating_light")
        elif not mal and g.get("caida"):
            minutos = int((ahora - datetime.fromisoformat(g.pop("caida"))).total_seconds() // 60)
            avisar(f"Ya volvió: {w['nombre']}", f"La web de {w['nombre']} funciona otra vez. Estuvo mal unos {minutos} minutos.", 3, "white_check_mark")
        hoy = f"{ny:%Y-%m-%d}"
        if candado is not None and candado <= 10 and g.get("aviso_candado") != hoy:
            g["aviso_candado"] = hoy
            avisar(f"Candado por vencer: {w['nombre']}", f"El candado https vence en {candado} días. Cloudflare lo renueva solo; si baja de 5, avísale a Claude.")
        g["ultima"] = {"t": int(ahora.timestamp()), "ok": not mal, "ms": ms, "problema": mal or "", "candado_dias": candado}
        g["meses"] = dict(sorted(g["meses"].items())[-13:])
        print(f"{w['nombre']}: {'BIEN' if not mal else mal} · {ms} ms · candado {candado} días" + (" · LENTA" if ms and ms > LENTA_MS else ""))
    if ny.day == 1 and ny.hour >= 9 and est.get("reporte_avisado") != mes:
        est["reporte_avisado"] = mes
        avisar("Reportes del mes listos", "Ya puedes mandarles el reporte a tus clientes: Torre, MÁS, CLIENTES JR, y toca Reporte del mes.", 3, "bar_chart")
    est["actualizado"] = int(ahora.timestamp())
    ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
