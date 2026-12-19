"""Semanal - el lunes por la mañana, un informe del negocio de Jeff (ideas 19, 21, 22 y 25 del plan de 30).

  19. Reporte semanal en PDF: cómo creció cada cuenta y cada bot.
  21. Revisor de claves: avisa si una clave dejó de funcionar o está por vencer.
  22. Copia de seguridad: guarda la carpeta estado/ en un release de GitHub (se quedan las 8 últimas).
  25. Diario de Trading Master: qué estrategia ganó y cuál perdió en la semana.
No usa Claude. Variables: GEMINI_API_KEY, BUFFER_API_KEY, BUFFER_API_KEY_JR, NTFY_TOPIC, GH_TOKEN, GITHUB_REPOSITORY.
"""
import datetime as dt
import json
import os
import subprocess
import tarfile
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
NY = ZoneInfo("America/New_York")
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
HOY = dt.datetime.now(NY)
# Fechas en que vencen las claves que se conocen (la de Buffer JR se creó el 18 dic 2026 por 1 año)
VENCE = {"BUFFER_API_KEY_JR": dt.date(2027, 12, 18)}


def log(*a):
    print(*a, flush=True)


def leer(nombre):
    try:
        return json.loads((RAIZ / "estado" / nombre).read_text())
    except Exception:
        return {}


def avisar(titulo, msg, link=None, urgente=False):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    log(f"AVISO [{titulo}]: {msg}")
    if not tema:
        return
    h = {"Title": titulo.encode("latin-1", "ignore").decode("latin-1"), "Tags": "bar_chart",
         "Priority": "high" if urgente else "default"}
    if link:
        h["Click"] = link
        h["Actions"] = f"view, Ver el PDF, {link}"
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + tema, data=msg[:3900].encode(), headers=h), timeout=20)
    except Exception as e:  # noqa
        log("ntfy:", e)


# ---------------------------------------------------------------- 25. Trading Master
def semana_trading():
    ops = leer("operaciones.json").get("ops", [])
    desde = (HOY - dt.timedelta(days=7)).timestamp()
    cierres = [o for o in ops if o.get("tipo") == "cierra" and o.get("t", 0) >= desde]
    por = {}
    for o in cierres:
        r = por.setdefault(o.get("estrategia") or "?", {"n": 0, "ganadas": 0, "total": 0.0})
        r["n"] += 1
        r["total"] += o.get("resultado", 0)
        r["ganadas"] += o.get("resultado", 0) > 0
    total = round(sum(r["total"] for r in por.values()), 2)
    saldo = cierres[-1].get("saldo") if cierres else None
    lineas = [f"Resultado de la semana: ${total:+.2f}" + (f" · saldo ${saldo:,.2f}" if saldo else ""), f"Operaciones cerradas: {len(cierres)}"]
    for k, r in sorted(por.items(), key=lambda x: -x[1]["total"]):
        lineas.append(f"Estrategia {k}: {r['n']} cierres, {r['ganadas']} ganadas, ${r['total']:+.2f}")
    if len(por) >= 2:
        mejor = max(por.items(), key=lambda x: x[1]["total"])
        peor = min(por.items(), key=lambda x: x[1]["total"])
        lineas.append(f"La que más ganó: {mejor[0]}. La que más perdió: {peor[0]}.")
    if not cierres:
        lineas = ["Sin operaciones cerradas esta semana."]
    return lineas, total


# ---------------------------------------------------------------- 19. Crecimiento
def crecimiento():
    l = []
    an = leer("analista.json")
    if an:
        v = an.get("vistas_promedio_por_red", {})
        l.append(f"Cazaclips: {an.get('posts', 0)} clips en {an.get('dias', '?')} días · vistas promedio TikTok {v.get('tiktok', 0)}, "
                 f"Instagram {v.get('instagram', 0)}")
    tr = leer("trading.json")
    if tr:
        posts = [p for p in tr.get("posts", []) if p.get("fecha", "") >= f"{HOY - dt.timedelta(days=7):%Y-%m-%d}"]
        l.append(f"Director (videos de trading): {len(posts)} videos esta semana")
    pr = leer("promotor.json").get("hechos", [])
    sem = [h for h in pr if h.get("fecha", "") >= f"{HOY - dt.timedelta(days=7):%Y-%m-%d}"]
    l.append(f"Promotor (@jr_webstudio): {len(sem)} videos esta semana, {sum(1 for h in sem if h.get('modo') == 'si')} publicados")
    cl = leer("clientes.json")
    dias = [d for d in cl.get("dias", []) if d.get("fecha", "") >= f"{HOY - dt.timedelta(days=7):%Y-%m-%d}"]
    l.append(f"Socio: {sum(d.get('propuestos', 0) for d in dias)} negocios sin web encontrados esta semana")
    fr = leer("frutinovela.json")
    if fr:
        l.append(f"Mango (Frutinovela): {len(fr.get('publicados', []))} capítulos publicados en total")
    ge = leer("general.json")
    cambios = [c for c in ge.get("cambios", []) if c.get("fecha", "") >= f"{HOY - dt.timedelta(days=7):%Y-%m-%d}"]
    if ge:
        l.append(f"El General: {len(cambios)} mejoras esta semana ({sum(1 for c in cambios if c.get('estado') == 'confirmado')} confirmadas, "
                 f"{sum(1 for c in cambios if c.get('estado') == 'deshecho')} deshechas)")
    return l


# ---------------------------------------------------------------- 21. Claves
def probar_claves():
    l, malas = [], []
    g = os.environ.get("GEMINI_API_KEY", "").strip()
    if g:
        try:
            urllib.request.urlopen(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=1&key={g}", timeout=20)
            l.append("Gemini: funciona")
        except Exception as e:  # noqa
            malas.append("Gemini")
            l.append(f"Gemini: NO funciona ({str(e)[:60]})")
    for nombre in ("BUFFER_API_KEY", "BUFFER_API_KEY_JR"):
        k = os.environ.get(nombre, "").strip()
        if not k:
            continue
        try:
            req = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": "query { account { id } }"}).encode(),
                                         headers={"Content-Type": "application/json", "Authorization": f"Bearer {k}", "User-Agent": "semanal"})
            d = json.loads(urllib.request.urlopen(req, timeout=30).read())
            if d.get("errors"):
                raise RuntimeError(str(d["errors"])[:60])
            txt = f"{nombre}: funciona"
        except Exception as e:  # noqa
            malas.append(nombre)
            txt = f"{nombre}: NO funciona ({str(e)[:60]})"
        if nombre in VENCE:
            faltan = (VENCE[nombre] - HOY.date()).days
            txt += f" · vence en {faltan} días"
            if faltan <= 30:
                malas.append(f"{nombre} (vence pronto)")
        l.append(txt)
    return l, malas


# ---------------------------------------------------------------- 22. Copia de seguridad
def respaldo():
    tag = f"respaldo-{HOY:%G-W%V}"
    f = Path(f"/tmp/{tag}.tar.gz")
    with tarfile.open(f, "w:gz") as t:
        t.add(RAIZ / "estado", arcname="estado")
        for extra in ("streamers.json", "publicados.txt"):
            if (RAIZ / extra).exists():
                t.add(RAIZ / extra, arcname=extra)
    subprocess.run(["gh", "release", "create", tag, "--repo", REPO, "--title", tag, "--notes", "Copia de seguridad semanal de los bots"],
                   capture_output=True)
    r = subprocess.run(["gh", "release", "upload", tag, str(f), "--repo", REPO, "--clobber"], capture_output=True, text=True)
    ok = r.returncode == 0
    # se quedan las 8 copias más nuevas (solo borra copias que creó este bot)
    lst = subprocess.run(["gh", "release", "list", "--repo", REPO, "--limit", "100", "--json", "tagName,createdAt"], capture_output=True, text=True)
    try:
        viejas = sorted((x for x in json.loads(lst.stdout or "[]") if x["tagName"].startswith("respaldo-")),
                        key=lambda x: x["createdAt"], reverse=True)[8:]
        for x in viejas:
            subprocess.run(["gh", "release", "delete", x["tagName"], "--repo", REPO, "--yes", "--cleanup-tag"], capture_output=True)
    except Exception:
        pass
    return ok, tag


# ---------------------------------------------------------------- PDF
def hacer_pdf(secciones, ruta):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(ruta), pagesize=letter)
    w, h = letter
    c.setFillColor(HexColor("#0B0F24"))
    c.rect(0, h - 110, w, 110, fill=1, stroke=0)
    c.setFillColor(HexColor("#22D3EE"))
    c.setFont("Helvetica-Bold", 24)
    c.drawString(40, h - 60, "Informe semanal de tus bots")
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica", 12)
    c.drawString(40, h - 85, f"Semana del {HOY - dt.timedelta(days=7):%d %b} al {HOY:%d %b %Y}")
    y = h - 140
    for titulo, lineas in secciones:
        if y < 120:
            c.showPage()
            y = h - 60
        c.setFillColor(HexColor("#7C3AED"))
        c.setFont("Helvetica-Bold", 15)
        c.drawString(40, y, titulo)
        y -= 22
        c.setFillColor(HexColor("#111111"))
        c.setFont("Helvetica", 11)
        for ln in lineas:
            for j, trozo in enumerate([ln[i:i + 95] for i in range(0, len(ln), 95)] or [""]):
                if y < 60:
                    c.showPage()
                    y = h - 60
                    c.setFont("Helvetica", 11)
                c.drawString(52, y, ("• " if j == 0 else "  ") + trozo)
                y -= 16
        y -= 12
    c.save()


def main():
    trading, total = semana_trading()
    crec = crecimiento()
    claves, malas = probar_claves()
    for x in claves:
        log("CLAVE:", x)
    ok, tag = respaldo()
    secciones = [("Crecimiento", crec), ("Trading Master", trading), ("Claves", claves),
                 ("Copia de seguridad", [f"Guardada en {tag}" if ok else "No se pudo guardar esta semana"])]
    pdf = RAIZ / f"informe-semanal-{HOY:%Y-%m-%d}.pdf"
    link = None
    try:
        hacer_pdf(secciones, pdf)
        subprocess.run(["gh", "release", "upload", tag, str(pdf), "--repo", REPO, "--clobber"], capture_output=True)
        link = f"https://github.com/{REPO}/releases/download/{tag}/{pdf.name}"
    except Exception as e:  # noqa
        log("PDF:", e)
    resumen = "\n".join(crec[:5] + [trading[0]] + ([f"⚠️ Revisa: {', '.join(malas)}"] if malas else ["Claves: todas bien"]))
    avisar("Informe semanal de tus bots", resumen, link)
    if malas:
        avisar("Una clave necesita atención", "Revisa: " + ", ".join(malas), urgente=True)


if __name__ == "__main__":
    main()
