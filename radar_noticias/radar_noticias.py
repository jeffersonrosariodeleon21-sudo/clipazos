#!/usr/bin/env python3
"""
Radar de noticias económicas fuertes.

Detecta eventos del calendario económico que pueden impactar los mercados
(inflación, decisiones del Fed, datos de empleo, etc.) y avisa si es
necesario pausar el bot Trading Master.

Este script se ejecuta de forma independiente; la integración con el
General y el Vigilante debe hacerse manualmente por Jeff añadiendo la
llamada a `main()` donde corresponda.
"""

import datetime
import sys
from pathlib import Path

# Importamos la lógica del calendario económico.
# Se asume que `calendario.calendario.base` devuelve una lista de
# diccionarios con al menos las claves `titulo` (str) y `fecha` (date).
try:
    from calendario.calendario import base
except Exception as e:
    print(f"Error al importar calendario: {e}", file=sys.stderr)
    sys.exit(1)


# Palabras clave que identifican una noticia "roja".
PALABRAS_CLAVE = [
    "inflación",
    "inflation",
    "fed",
    "federal reserve",
    "empleo",
    "employment",
    "jobs",
    "tasa",
    "rate",
    "cpi",
    "pmi",
    "desempleo",
    "unemployment",
]


def _es_noticia_fuerte(titulo: str) -> bool:
    """Devuelve True si el título contiene alguna palabra clave."""
    titulo_lc = titulo.lower()
    return any(palabra in titulo_lc for palabra in PALABRAS_CLAVE)


def obtener_eventos_futuros(lunes: datetime.date) -> list[dict]:
    """
    Obtiene los eventos del calendario a partir del lunes indicado.
    Se delega a `calendario.calendario.base`, que debe devolver una lista
    de diccionarios con al menos `titulo` y `fecha`.
    """
    try:
        eventos = base(lunes)
        if not isinstance(eventos, list):
            raise ValueError("`base` debe devolver una lista")
        return eventos
    except Exception as e:
        print(f"Error al obtener eventos del calendario: {e}", file=sys.stderr)
        return []


def eventos_fuerte_proximos(horas_anticipacion: int = 6) -> list[dict]:
    """
    Filtra los eventos fuertes que ocurrirán dentro de `horas_anticipacion`
    horas a partir de ahora.
    """
    ahora = datetime.datetime.now()
    hoy = ahora.date()
    lunes = hoy - datetime.timedelta(days=hoy.weekday())  # lunes de la semana actual
    eventos = obtener_eventos_futuros(lunes)

    proximos = []
    for ev in eventos:
        titulo = ev.get("titulo", "")
        fecha = ev.get("fecha")
        if not titulo or not fecha:
            continue
        if not _es_noticia_fuerte(titulo):
            continue

        # Convertimos la fecha a datetime (asumimos medianoche si no hay hora)
        if isinstance(fecha, datetime.datetime):
            fecha_dt = fecha
        else:
            # `fecha` es probablemente un `datetime.date`
            fecha_dt = datetime.datetime.combine(fecha, datetime.time())

        delta = fecha_dt - ahora
        if datetime.timedelta(0) < delta <= datetime.timedelta(hours=horas_anticipacion):
            proximos.append(
                {
                    "titulo": titulo,
                    "fecha": fecha_dt,
                    "delta_horas": delta.total_seconds() / 3600,
                }
            )
    # Ordenamos por proximidad
    proximos.sort(key=lambda x: x["delta_horas"])
    return proximos


def main() -> None:
    """Ejecuta el radar y muestra por stdout los eventos detectados."""
    proximos = eventos_fuerte_proximos()
    if proximos:
        print("⚠️  Noticias económicas fuertes próximas detectadas:")
        for ev in proximos:
            fecha_str = ev["fecha"].strftime("%Y-%m-%d %H:%M")
            print(f"- {fecha_str} → {ev['titulo']} (en {ev['delta_horas']:.1f} h)")
        print(
            "\nSe recomienda pausar el bot Trading Master hasta que pase el evento."
        )
    else:
        print("✅ No hay noticias económicas fuertes próximas en las próximas 6 horas.")


if __name__ == "__main__":
    main()
