"""Socio - web de ejemplo a pedido.

Jeff toca "Hacer su web de ejemplo" en la Torre cuando un negocio está interesado. La Torre escribe
estado/demos_pedidos.json y este robot crea la web (GitHub Pages, gratis), pone el link en clientes/lista.json
y le avisa a Jeff al teléfono. Nunca envía nada al negocio: el link lo manda Jeff. No usa Claude.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "socio"))
import demo  # noqa: E402
import maqueta  # noqa: E402

LISTA = RAIZ / "clientes" / "lista.json"
PEDIDOS = RAIZ / "estado" / "demos_pedidos.json"
DEMOS = RAIZ / "clientes" / "demos"
REPO = os.environ.get("GITHUB_REPOSITORY", "jeffersonrosariodeleon21-sudo/clipazos")
_DUENO, _NOMBRE = REPO.split("/")
URL_DEMOS = f"https://{_DUENO}.github.io/{_NOMBRE}/clientes/demos/"


def leer(ruta, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def avisar(texto, url):
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    print("AVISO:", texto, url)
    if not tema:
        return
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{tema}", data=texto.encode(), headers={
            "Title": urllib.parse.quote("Socio: web de ejemplo lista"), "Click": url, "Tags": "globe_with_meridians"})
        urllib.request.urlopen(req, timeout=20)
    except Exception as e:  # noqa
        print("[aviso] ntfy:", e)


def main():
    lista = leer(LISTA, [])
    hechos = 0
    datos_pedidos = leer(PEDIDOS, {})
    pedidos = datos_pedidos.get("pedidos", [])
    todos = os.environ.get("TODOS") == "si" or bool(datos_pedidos.get("todos"))
    if todos:  # Jeff lo activa a mano: webs de ejemplo para toda la lista que aún no tiene
        pedidos = pedidos + [{"id": x.get("id")} for x in lista if x.get("id") and not x.get("demo")]
    for p in pedidos:
        c = next((x for x in lista if x.get("id") == p.get("id")), None)
        if not c or c.get("demo"):
            continue  # ya tiene su web de ejemplo o no está en la lista
        datos = {"id": c["id"], "nombre": c["nombre"], "tipo": c.get("tipo_osm", ""), "tipo_es": c.get("tipo", "negocio"),
                 "pueblo": c.get("pueblo", ""), "direccion": c.get("calle") or c.get("direccion", ""), "telefono": c.get("telefono", "")}
        c["demo"] = URL_DEMOS + demo.crear(datos, DEMOS)
        c["maqueta"] = URL_DEMOS + maqueta.crear(datos, DEMOS)  # imagen para adjuntar en el primer contacto
        hechos += 1
        if not todos:
            avisar(f"Ya está la web de ejemplo de {c['nombre']}. Tarda 1-2 minutos en abrir. Mándale el link cuando quieras.", c["demo"])
    if hechos:
        LISTA.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    if hechos and todos:
        avisar(f"Ya están listas {hechos} webs de ejemplo. Los links están en la lista de clientes. No se envió nada a nadie.", URL_DEMOS)
    print(f"Webs de ejemplo nuevas: {hechos}")


if __name__ == "__main__":
    main()
