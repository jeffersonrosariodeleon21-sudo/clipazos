#!/usr/bin/env python3
"""
Probador de estrategias de trading (Idea 26)

Este script permite probar rápidamente una estrategia sencilla sobre datos
históricos guardados en CSV. No modifica ningún otro bot del repositorio y
no requiere dependencias externas más allá de la biblioteca estándar.

Uso:
    python probador.py --data datos.csv --strategy "row['close'] > row['open']"

Donde:
* --data      Ruta al archivo CSV con datos históricos. El CSV debe contener
              al menos las columnas: open, high, low, close, volume (cualquier
              nombre adicional se ignora).
* --strategy  Expresión Python que recibe un diccionario `row` con los datos
              de cada fila y devuelve True (señal) o False (no señal).

Ejemplo de salida:
    Total de filas: 1234
    Señales generadas: 57
    Porcentaje de señales: 4.62%
"""

import argparse
import csv
import sys
from typing import List, Dict, Callable


def cargar_csv(ruta: str) -> List[Dict[str, str]]:
    """
    Lee un archivo CSV y devuelve una lista de diccionarios, una por fila.
    Los valores se devuelven como strings; la estrategia puede convertirlos
    al tipo que necesite (float, int, etc.).
    """
    try:
        with open(ruta, newline="", encoding="utf-8") as f:
            lector = csv.DictReader(f)
            filas = [fila for fila in lector]
        return filas
    except FileNotFoundError:
        sys.stderr.write(f"Error: No se encontró el archivo {ruta}\\n")
        sys.exit(1)
    except Exception as e:
        sys.stderr.write(f"Error al leer {ruta}: {e}\\n")
        sys.exit(1)


def compilar_estrategia(expr: str) -> Callable[[Dict[str, str]], bool]:
    """
    Compila la expresión de la estrategia en una función segura.
    Sólo se permite el uso de los nombres `row` y funciones de Python
    incorporadas que no son peligrosas (float, int, len, etc.).
    """
    # Definir un entorno limitado
    entorno_seguro = {
        "float": float,
        "int": int,
        "len": len,
        "abs": abs,
        "min": min,
        "max": max,
        "sum": sum,
        # Puedes añadir más funciones seguras si fuera necesario
    }

    # La expresión se evalúa con `row` en el locals
    def estrategia(row: Dict[str, str]) -> bool:
        try:
            return bool(eval(expr, entorno_seguro, {"row": row}))
        except Exception as e:
            raise ValueError(f"Error al evaluar la estrategia en la fila {row}: {e}")

    return estrategia


def probar_estrategia(
    datos: List[Dict[str, str]], estrategia: Callable[[Dict[str, str]], bool]
) -> int:
    """
    Aplica la estrategia a cada fila y cuenta cuántas veces devuelve True.
    """
    contador = 0
    for fila in datos:
        try:
            if estrategia(fila):
                contador += 1
        except Exception as e:
            sys.stderr.write(f"Advertencia: {e}\\n")
    return contador


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Probador de estrategias de trading con datos históricos."
    )
    parser.add_argument(
        "--data",
        required=True,
        help="Ruta al archivo CSV con datos históricos (open, high, low, close, ...).",
    )
    parser.add_argument(
        "--strategy",
        required=True,
        help=(
            "Expresión Python que recibe `row` (diccionario con los campos del CSV) "
            "y devuelve True/False. Ejemplo: \"float(row['close']) > float(row['open'])\""
        ),
    )
    args = parser.parse_args()

    filas = cargar_csv(args.data)
    if not filas:
        sys.stderr.write("El archivo CSV está vacío o no contiene filas válidas.\\n")
        sys.exit(1)

    estrategia_fn = compilar_estrategia(args.strategy)

    total_señales = probar_estrategia(filas, estrategia_fn)

    total_filas = len(filas)
    porcentaje = (total_señales / total_filas) * 100 if total_filas else 0.0

    print(f"Total de filas: {total_filas}")
    print(f"Señales generadas: {total_señales}")
    print(f"Porcentaje de señales: {porcentaje:.2f}%")
    

if __name__ == "__main__":
    main()
