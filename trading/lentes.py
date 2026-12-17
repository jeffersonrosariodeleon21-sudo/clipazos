# -*- coding: utf-8 -*-
"""
trading/lentes.py - Lentes mide el TikTok de trading (@themarketrecap0). Gratis, sin Claude.

Lee de Buffer las vistas de los videos publicados, las junta por tipo de video (concepto, mito,
error, noticia, resumen, guarda, viene) y por hora, y guarda el resultado en estado/trading.json.
Cuando hay datos suficientes, cambia el tipo educativo que peor funciona por el que mejor funciona
(nunca toca noticia, lo que viene ni el cierre de la semana, que dependen del calendario real).
"""
import datetime as dt
import json
import statistics
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import publicar  # noqa: E402

NY = ZoneInfo("America/New_York")
EDU = ("concepto", "mito", "error", "guarda")
MIN_POR_TIPO = 3


def log(*a):
    print(*a, flush=True)


def _metrica(n, *tipos):
    for m in n.get("metrics") or []:
        if (m.get("type") or "").lower() in tipos or (m.get("name") or "").lower() in tipos:
            try:
                return float(m.get("value") or 0)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def _posts_enviados(canal, dias=60):
    orgs = publicar.gql("query { account { organizations { id } } }")["account"]["organizations"]
    desde = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=dias)
    out = []
    for o in orgs:
        after = None
        for _ in range(6):
            a = f', after: {json.dumps(after)}' if after else ''
            q = ("query { posts(first: 50" + a + ", input: {organizationId: " + json.dumps(o["id"])
                 + ", filter: {status: [sent], channelIds: " + json.dumps([canal["id"]]) + "}}) {"
                 " edges { node { id text dueAt metrics { type name value } } } pageInfo { endCursor hasNextPage } } }")
            try:
                d = publicar.gql(q)["posts"]
            except Exception as ex:  # noqa
                log(f"   lentes: {ex}")
                break
            viejo = False
            for e in d["edges"]:
                n = e["node"]
                if not n.get("dueAt"):
                    continue
                cuando = dt.datetime.fromisoformat(n["dueAt"].replace("Z", "+00:00"))
                if cuando < desde:
                    viejo = True
                    continue
                n["cuando"] = cuando
                out.append(n)
            if viejo or not d["pageInfo"]["hasNextPage"]:
                break
            after = d["pageInfo"]["endCursor"]
    return out


def medir(est):
    """Actualiza est['lentes'] y est['reemplazo']. No rompe nada si Buffer no responde."""
    canal = publicar.canal_trading()
    if not canal:
        log("   lentes: no encuentro el TikTok de trading en Buffer")
        return
    tipo_de = {p["id"]: p["tipo"] for p in est.get("posts", []) if p.get("id")}
    gancho_de = {p["id"]: p.get("gancho") for p in est.get("posts", []) if p.get("id")}
    por_tipo, por_hora, por_gancho, filas = {}, {}, {}, []
    for n in _posts_enviados(canal):
        tipo = tipo_de.get(n["id"])
        if not tipo:
            continue
        v = _metrica(n, "views", "impressions", "reach")
        inter = _metrica(n, "likes", "reactions") + 2 * _metrica(n, "comments") + 3 * _metrica(n, "shares")
        por_tipo.setdefault(tipo, []).append(v)
        if gancho_de.get(n["id"]):
            por_gancho.setdefault(gancho_de[n["id"]], []).append(v)
        por_hora.setdefault(n["cuando"].astimezone(NY).hour, []).append(v)
        filas.append({"tipo": tipo, "vistas": int(v), "inter": int(inter), "fecha": n["cuando"].astimezone(NY).strftime("%Y-%m-%d")})
    resumen = {t: {"videos": len(vs), "vistas": int(statistics.median(vs))} for t, vs in por_tipo.items()}
    horas = {str(h): int(statistics.median(vs)) for h, vs in por_hora.items() if len(vs) >= 2}
    mejor_video = max(filas, key=lambda f: f["vistas"], default=None)
    est["lentes"] = {"fecha": dt.datetime.now(NY).strftime("%Y-%m-%d %H:%M"), "videos": len(filas),
                     "por_tipo": resumen, "por_hora": horas, "mejor": mejor_video,
                     "por_gancho": {g: {"videos": len(vs), "vistas": int(statistics.median(vs))} for g, vs in por_gancho.items()}}
    con_datos = {t: r["vistas"] for t, r in resumen.items() if t in EDU and r["videos"] >= MIN_POR_TIPO}
    if len(con_datos) >= 3:
        mejor = max(con_datos, key=con_datos.get)
        peor = min(con_datos, key=con_datos.get)
        if mejor != peor and con_datos[peor] < con_datos[mejor] * 0.6:
            est["reemplazo"] = {peor: mejor}
            log(f"   lentes: '{peor}' rinde poco ({con_datos[peor]} vistas); ese día sale '{mejor}' ({con_datos[mejor]})")
        else:
            est.pop("reemplazo", None)
    log(f"   lentes: {len(filas)} videos medidos · {resumen}")
