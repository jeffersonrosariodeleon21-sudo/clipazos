"""Socio - borrador del mensaje para pedir una reseña en Google al entregar una web.

Escribe clientes/RESENAS.md con el mensaje listo (inglés y español) para copiar.
NUNCA envía nada: solo Jeff decide si lo manda, y a quién (solo clientes que ya recibieron su web).
Variables: NEGOCIO, LINK_RESENA (link de reseñas de Google del negocio, opcional), NTFY_TOPIC.
"""
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "clientes" / "RESENAS.md"


def mensajes(negocio, link):
    en_link = f" Here is the link: {link}" if link else ""
    es_link = f" Aquí está el link: {link}" if link else ""
    en = (f"Hi {negocio}! It's Jefferson from JR Web Studio. Your new website is live, and I hope you love it. "
          f"If you're happy with it, would you mind leaving a short Google review about your experience? "
          f"It takes 1 minute and helps a lot.{en_link} Thank you!")
    es = (f"¡Hola, {negocio}! Soy Jefferson de JR Web Studio. Su nueva página web ya está lista y espero que les encante. "
          f"Si quedaron contentos, ¿me regalarían una reseña corta en Google sobre su experiencia? "
          f"Toma 1 minuto y ayuda muchísimo.{es_link} ¡Gracias!")
    return en, es


def main():
    negocio = os.environ.get("NEGOCIO", "").strip() or "[nombre del negocio]"
    link = os.environ.get("LINK_RESENA", "").strip()
    if link and not link.startswith("https://"):
        print("[aviso] el link no empieza con https://, se deja fuera")
        link = ""
    en, es = mensajes(negocio, link)
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    bloque = (f"## {negocio} — {hoy}\n"
              f"- **Link de reseñas:** {link or 'falta (en Google Maps: tu negocio > Pedir reseñas > copiar link)'}\n\n"
              f"**Mensaje en inglés:**\n\n> {en}\n\n**Mensaje en español:**\n\n> {es}\n\n")
    cab = ("# Pedir reseñas — borradores\n\nMensajes listos para clientes a los que ya les entregaste su web. "
           "**Socio nunca los envía:** tú decides si lo mandas, copiando y pegando.\n\n")
    previo = SALIDA.read_text(encoding="utf-8") if SALIDA.exists() else ""
    cuerpo = previo.split("\n\n", 2)[2] if previo.startswith("# Pedir reseñas") and previo.count("\n\n") >= 2 else ""
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(cab + bloque + cuerpo, encoding="utf-8")
    print("Listo:", SALIDA)
    tema = os.environ.get("NTFY_TOPIC", "").strip()
    if tema:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{tema}", data=f"Mensaje de reseña listo para {negocio} (clientes/RESENAS.md). Tú decides si lo mandas.".encode(),
                                         headers={"Title": urllib.parse.quote("Socio: pedir reseña")})
            urllib.request.urlopen(req, timeout=20)
        except Exception as e:
            print("[aviso] ntfy:", e)


if __name__ == "__main__":
    main()
