#!/usr/bin/env python3
"""Freno de textos públicos (lo pidió Jeff el 22 dic 2026).

Mira un cambio de Gemini y dice si toca textos que se publican o se envían a nombre de Jeff.
Si imprime algo, el cambio no sube a main: espera en una rama a que Claude lo revise.
En la duda, frena. Uso: git diff ... -U0 | python3 textos_publicos.py
"""
import re
import sys

# Bots que publican, escriben mensajes o hacen documentos y páginas a nombre de Jeff
PUBLICAN = re.compile(r"^(datos|guia|promotor|reciclador|frutinovela|trading|noticias|radar_noticias|comentarios_responder|socio|"
                      r"seguimiento|cotizador|plantillas|libros|clientes|campanas)/|^(clipazos|publicar|campana)\.py$")
# Una frase: comillas (o texto suelto dentro de un texto de varias líneas) con 3 palabras seguidas o más
PALABRAS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ¿¡]{2,}[,.:;*]?(\s+[\w*#'¿¡ÁÉÍÓÚÜÑáéíóúüñ]+[,.:;!?*]*){2,}")
CODIGO = re.compile(r"^\s*(#|import |from |def |class |return$|if .*:$|for .*:$|while .*:$|with .*:$|try:|except.*:$|else:|elif .*:$|log\(|print\()")


def frenar(diff):
    archivo, hallados = "", {}
    for linea in diff.splitlines():
        if linea.startswith("diff --git "):
            archivo = linea.split(" b/", 1)[-1]
        elif linea.startswith(("+++", "---", "@@", "index ")):
            continue
        elif linea[:1] in "+-" and linea[1:].strip() and PUBLICAN.search(archivo):
            t = re.sub(r"\s{2,}# .*$", "", linea[1:])  # sin el comentario del final
            if re.match(r'^\s*""".*"""\s*$', t):  # nota interna de una función
                continue
            if archivo.endswith(".py"):
                t = re.sub(r"""\br(["']).*?\1""", "", t)  # patrones de búsqueda, no son textos
                if '"' not in t and "'" not in t and re.match(r"^\s*(return|raise|assert)\b|^\s*[\w.,\[\] ]+\s*[-+]?=[^=]", t):
                    continue
            if archivo.endswith((".md", ".txt", ".html", ".json")) or (not CODIGO.search(t) and PALABRAS.search(t)):
                hallados.setdefault(archivo, t.strip()[:140])
    return hallados


if __name__ == "__main__":
    for ruta, ejemplo in frenar(sys.stdin.read()).items():
        print(f"{ruta}: {ejemplo}")
