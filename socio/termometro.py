"""Socio - Termómetro de ventas.

Cuenta el camino de cada negocio: encontrado -> contactado -> respondió -> compró,
y dice qué mensaje (inglés o español) funciona mejor. Guarda todo en estado/termometro.json
(la Torre lo lee para mostrarlo en el piso de Socio).

Solo anota lo que Jeff le dice (no envía nada a nadie, no usa Claude ni APIs de pago).
Variables (opcionales; sin ellas solo recalcula los números):
  NEGOCIO  nombre del negocio      EVENTO  contactado | respondio | compro | descartado
  IDIOMA   en | es (idioma del mensaje que mandaste)      NTFY_TOPIC  aviso al teléfono
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CLIENTES = RAIZ / "estado" / "clientes.json"
VENTAS = RAIZ / "estado" / "ventas.json"
SALIDA = RAIZ / "estado" / "termometro.json"
TORRE = RAIZ / "estado" / "ventas_torre.json"
EVENTOS = ("contactado", "respondio", "compro", "descartado")
LIMITE_DIARIO = 6  # Límite de negocios a contactar por día


def leer(ruta, defecto):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def registrar(ventas, negocio, evento, idioma, hoy):
    clave = " ".join(negocio.lower().split())
    n = ventas.setdefault("negocios", {}).setdefault(clave, {"nombre": negocio.strip()})
    if idioma in ("en", "es"):
        n["idioma"] = idioma
    # Un paso adelante implica los anteriores (si compró, es que respondió y lo contactaron).
    cadena = {"contactado": ["contactado"], "respondio": ["contactado", "respondio"],
              "compro": ["contactado", "respondio", "compro"], "descartado": ["descartado"]}[evento]
    for e in cadena:
        n.setdefault(e, hoy)
    return n


def tasa(a, b):
    return round(100 * a / b) if b else 0


def calcular(clientes, ventas, hoy):
    encontrados = len(clientes.get("vistos", {}))
    negocios = ventas.get("negocios", {}).values()
    cont = [n for n in negocios if "contactado" in n]
    resp = [n for n in cont if "respondio" in n]
    comp = [n for n in cont if "compro" in n]
    por_idioma = {}
    for idi in ("en", "es"):
        c = [n for n in cont if n.get("idioma") == idi]
        por_idioma[idi] = {"contactados": len(c), "respondieron": sum(1 for n in c if "respondio" in n),
                           "compraron": sum(1 for n in c if "compro" in n)}
        por_idioma[idi]["pct_respuesta"] = tasa(por_idioma[idi]["respondieron"], len(c))
    en, es = por_idioma["en"], por_idioma["es"]
    if min(en["contactados"], es["contactados"]) < 5:
        mejor = "pocos datos todavía (hacen falta al menos 5 contactos por idioma)"
    elif en["pct_respuesta"] == es["pct_respuesta"]:
        mejor = "empate entre inglés y español"
    else:
        mejor = "inglés" if en["pct_respuesta"] > es["pct_respuesta"] else "español"

    # Clasificar y priorizar prospectos con mayores posibilidades de conversión inmediata:
    # Alta prioridad: respondieron pero aún no compran ni están descartados.
    inmediatos = [
        {"nombre": n.get("nombre", ""), "prioridad": "alta", "etapa": "respondio",
         "fecha": n.get("respondio", ""), "idioma": n.get("idioma", "")}
        for n in negocios
        if "respondio" in n and "compro" not in n and "descartado" not in n
    ]
    # Se priorizan ordenando por fecha de respuesta más reciente
    inmediatos.sort(key=lambda x: str(x.get("fecha", "")), reverse=True)

    # Media prioridad: contactados en espera de respuesta
    en_espera = [
        {"nombre": n.get("nombre", ""), "prioridad": "media", "etapa": "contactado",
         "fecha": n.get("contactado", ""), "idioma": n.get("idioma", "")}
        for n in negocios
        if "contactado" in n and "respondio" not in n and "compro" not in n and "descartado" not in n
    ]
    en_espera.sort(key=lambda x: str(x.get("fecha", "")), reverse=True)

    # Prospectos encontrados pendientes de contactar (para completar el cupo de 6 diarios)
    ventas_negocios = ventas.get("negocios", {})
    vistos = clientes.get("vistos", {})
    sin_contactar = []
    items_vistos = vistos.items() if isinstance(vistos, dict) else enumerate(vistos)
    for k, v in items_vistos:
        if isinstance(v, dict):
            nom = str(v.get("nombre") or k).strip()
            idi = str(v.get("idioma") or "").strip()
            fec = str(v.get("fecha") or "")[:10]
        else:
            nom = str(k if isinstance(vistos, dict) else v).strip()
            idi = ""
            fec = str(v)[:10] if isinstance(v, str) else ""
        if not nom:
            continue
        clave = " ".join(nom.lower().split())
        info_venta = ventas_negocios.get(clave, {})
        if "contactado" not in info_venta and "descartado" not in info_venta:
            sin_contactar.append({
                "nombre": nom, "prioridad": "media", "etapa": "por_contactar",
                "fecha": fec, "idioma": idi
            })

    # Si un idioma tiene menos contactos, priorizamos prospectos de ese idioma
    idioma_rezagado = "en" if en["contactados"] < es["contactados"] else ("es" if es["contactados"] < en["contactados"] else "")
    sin_contactar.sort(
        key=lambda x: (1 if idioma_rezagado and x.get("idioma") == idioma_rezagado else 0, str(x.get("fecha", ""))),
        reverse=True
    )

    # Mantenemos los mejores prospectos primero (inmediatos) y completamos hasta 6 con los pendientes
    prioritarios = (inmediatos + sin_contactar + en_espera)[:LIMITE_DIARIO]

    return {"actualizado": hoy, "encontrados": encontrados, "contactados": len(cont), "respondieron": len(resp),
            "compraron": len(comp), "descartados": sum(1 for n in ventas.get("negocios", {}).values() if "descartado" in n),
            "pct_contacto": tasa(len(cont), encontrados), "pct_respuesta": tasa(len(resp), len(cont)),
            "pct_compra": tasa(len(comp), len(cont)), "por_idioma": por_idioma, "mejor_mensaje": mejor,
            "limite_diario": LIMITE_DIARIO,
            "prioritarios": prioritarios, "conversion_inmediata": inmediatos,
            "clasificacion": {"alta_prioridad": len(inmediatos), "media_prioridad": len(en_espera)}}


def main():
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ventas = leer(VENTAS, {"negocios": {}})
    negocio = os.environ.get("NEGOCIO", "").strip()
    evento = os.environ.get("EVENTO", "").strip().lower()
    idioma = os.environ.get("IDIOMA", "").strip().lower()
    # Lo que Jeff anotó con los botones de la Torre (estado/ventas_torre.json); cada evento se anota una sola vez
    hechos = set(ventas.setdefault("torre_hechos", []))
    for e in leer(TORRE, {}).get("eventos", []):
        if e.get("id") in hechos or e.get("evento") not in EVENTOS or not str(e.get("negocio", "")).strip():
            continue
        registrar(ventas, str(e["negocio"])[:120], e["evento"], str(e.get("idioma", "")), str(e.get("fecha") or hoy)[:10])
        hechos.add(e["id"])
    ventas["torre_hechos"] = sorted(hechos)[-500:]
    VENTAS.write_text(json.dumps(ventas, ensure_ascii=False, indent=1), encoding="utf-8")
    if negocio and evento:
        if evento not in EVENTOS:
            raise SystemExit(f"Evento no válido: {evento}. Usa: {', '.join(EVENTOS)}")
        registrar(ventas, negocio[:120], evento, idioma, hoy)
        VENTAS.write_text(json.dumps(ventas, ensure_ascii=False, indent=1), encoding="utf-8")
    r = calcular(leer(CLIENTES, {}), ventas, hoy)
    SALIDA.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = (f"Encontrados {r['encontrados']} · contactados {r['contactados']} · respondieron {r['respondieron']} "
             f"· compraron {r['compraron']}. Mejor mensaje: {r['mejor_mensaje']}.")
    print(texto)
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    if tema and negocio and evento:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{tema}", data=texto.encode(),
                                         headers={"Title": urllib.parse.quote("Socio: termómetro de ventas")})
            urllib.request.urlopen(req, timeout=20)
        except Exception as e:
            print("[aviso] ntfy:", e)


if __name__ == "__main__":
    main()
