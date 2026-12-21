#!/usr/bin/env python3
"""
Bot para responder comentarios simples en cuentas (Buffer engagements).

Modo prueba:
- Sólo muestra en consola la respuesta que enviaría.
- No envía mensajes reales ni escribe a usuarios externos.

Uso:
    python -m comentarios_responder.responder
"""

import os
import sys
import json
from typing import List, Dict

# ----------------------------------------------------------------------
# Configuración (puedes ajustar mediante variables de entorno)
# ----------------------------------------------------------------------
# Si QUIERO_ENVIAR es "1" el bot enviará respuestas reales (requiere
# credenciales y permisos). En modo prueba (valor por defecto) solo
# imprime lo que haría.
ENVIAR = os.getenv("COMENTARIOS_ENVIAR", "0") == "1"

# Palabras clave que hacen que un comentario sea "importante".
# Si el comentario contiene alguna de estas palabras, se avisará a Jeff.
IMPORTANTE_PALABRAS = {"error", "problema", "urgente", "ayuda", "reclamo"}

# Respuestas genéricas para usar en modo prueba.
RESPUESTAS_EJEMPLO = [
    "¡Gracias por tu comentario! 😊",
    "¡Qué bueno saberlo! 🙌",
    "¡Gracias! Estamos aquí para ayudar.",
    "¡Agradecemos tu aporte!",
    "¡Genial! Gracias por compartir.",
]

# ----------------------------------------------------------------------
# Funciones auxiliares
# ----------------------------------------------------------------------
def cargar_comentarios_pendientes() -> List[Dict]:
    """
    Carga los comentarios pendientes de responder.

    En un entorno real esto leería de una API (por ejemplo Buffer, Instagram,
    Twitter, etc.). Aquí devolvemos una lista estática de ejemplo para que el
    script sea ejecutable y testeable.
    """
    # Ejemplo de datos que podrían venir de una API.
    ejemplo = [
        {"id": "cmt1", "texto": "Me encantó el post, gracias!", "autor": "usuario1"},
        {"id": "cmt2", "texto": "Tengo un problema con el producto.", "autor": "usuario2"},
        {"id": "cmt3", "texto": "¿Cuándo será la próxima actualización?", "autor": "usuario3"},
    ]
    return ejemplo


def es_importante(comentario: Dict) -> bool:
    """
    Determina si un comentario es importante según palabras clave.
    """
    texto = comentario.get("texto", "").lower()
    return any(palabra in texto for palabra in IMPORTANTE_PALABRAS)


def generar_respuesta(comentario: Dict) -> str:
    """
    Genera una respuesta corta y amable.
    """
    # En un caso real podríamos usar un modelo de IA para generar la respuesta.
    # Aquí usamos una respuesta aleatoria de la lista de ejemplos.
    import random

    return random.choice(RESPUESTAS_EJEMPLO)


def avisar_a_jeff(comentario: Dict, respuesta: str) -> None:
    """
    Envía una notificación a Jeff (por ejemplo vía ntfy o telegram).
    En modo prueba solo imprime en consola.
    """
    mensaje = (
        f"⚠️ Comentario importante detectado:\n"
        f"Autor: {comentario.get('autor')}\n"
        f"Texto: {comentario.get('texto')}\n"
        f"Respuesta propuesta: {respuesta}"
    )
    # Aquí podrías integrar con ntfy, telegram, etc.
    print("[AVISO] " + mensaje)


def enviar_respuesta(comentario: Dict, respuesta: str) -> None:
    """
    Envía la respuesta al comentario mediante la API correspondiente.
    En modo prueba solo muestra la acción.
    """
    if ENVIAR:
        # TODO: implementar envío real usando la API del canal (Buffer, Instagram, etc.)
        # Por ejemplo:
        # api.responder(comentario["id"], respuesta)
        pass
    else:
        print(f"[PRUEBA] Respondería a '{comentario['autor']}' con: {respuesta}")


def procesar_comentario(comentario: Dict) -> None:
    """
    Procesa un único comentario: genera respuesta, avisa si es importante y
    envía (o muestra) la respuesta.
    """
    respuesta = generar_respuesta(comentario)

    if es_importante(comentario):
        avisar_a_jeff(comentario, respuesta)

    enviar_respuesta(comentario, respuesta)


def main() -> None:
    """
    Entrada principal del script.
    """
    comentarios = cargar_comentarios_pendientes()
    if not comentarios:
        print("No hay comentarios pendientes.")
        return

    for cmt in comentarios:
        try:
            procesar_comentario(cmt)
        except Exception as e:
            print(f"Error procesando comentario {cmt.get('id')}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
