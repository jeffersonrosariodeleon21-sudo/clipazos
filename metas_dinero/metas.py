#!/usr/bin/env python3
"""
Bot : metas_dinero
Descripción: Informa cada día si la meta mensual de dinero está en buen camino.

El bot lee:
- `estado/metas_dinero.json` (debe existir) con la forma:
  {
      "meta_mensual": 1000,          # objetivo en la moneda que use Jeff
      "acumulado_hoy": 250,          # cuánto se ha ganado hasta la fecha de hoy
      "fecha_inicio": "2024-12-01"   # primer día del mes (formato ISO)
  }

Calcula el porcentaje de avance esperado hasta el día actual y compara con el
acumulado real.  Imprime un mensaje sencillo que el General puede incluir en la
Torre y en el informe diario.

Si el archivo de estado no existe o está mal formado, el bot avisa pero no
falla, para que el flujo continúe sin interrupciones.
"""

import json
import os
import sys
from datetime import datetime, date
from pathlib import Path

ESTADO_RUTA = Path("estado") / "metas_dinero.json"


def cargar_estado() -> dict:
    """Carga el JSON de estado. Si falla devuelve un dict vacío."""
    if not ESTADO_RUTA.is_file():
        print(f"[metas_dinero] Aviso: {ESTADO_RUTA} no existe.", file=sys.stderr)
        return {}
    try:
        with ESTADO_RUTA.open(encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[metas_dinero] Error leyendo {ESTADO_RUTA}: {e}", file=sys.stderr)
        return {}


def porcentaje_esperado(hoy: date, inicio: date) -> float:
    """Porcentaje del mes que debería haberse completado hasta hoy (incluido)."""
    # Días totales del mes
    if inicio.month == 12:
        siguiente = date(inicio.year + 1, 1, 1)
    else:
        siguiente = date(inicio.year, inicio.month + 1, 1)
    dias_mes = (siguiente - inicio).days
    dias_transcurridos = (hoy - inicio).days + 1  # incluye el día de hoy
    return min(max(dias_transcurridos / dias_mes, 0.0), 1.0)


def generar_mensaje(estado: dict) -> str:
    """Construye el mensaje que el General mostrará."""
    if not estado:
        return "⚠️ No hay datos de metas de dinero para hoy."

    try:
        meta = float(estado["meta_mensual"])
        acumulado = float(estado["acumulado_hoy"])
        inicio = datetime.fromisoformat(estado["fecha_inicio"]).date()
    except (KeyError, ValueError) as e:
        return f"⚠️ Datos de metas incompletos o con formato incorrecto: {e}"

    hoy = date.today()
    if hoy < inicio:
        return "⚠️ La fecha de inicio de la meta está en el futuro."

    esperado = porcentaje_esperado(hoy, inicio) * meta
    diferencia = acumulado - esperado
    signo = "🔼" if diferencia >= 0 else "🔽"
    porcentaje_logrado = (acumulado / meta) * 100 if meta else 0

    mensaje = (
        f"{signo} Meta mensual: {meta:.2f}\n"
        f"💰 Acumulado hoy: {acumulado:.2f} ({porcentaje_logrado:.1f} %)\n"
        f"📅 Día {hoy.isoformat()} – progreso esperado: {esperado:.2f}\n"
        f"🟢 Diferencia respecto al plan: {diferencia:+.2f}"
    )
    return mensaje


def main() -> None:
    """Entrada del bot."""
    estado = cargar_estado()
    mensaje = generar_mensaje(estado)
    print(mensaje)


if __name__ == "__main__":
    main()
