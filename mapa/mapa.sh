#!/usr/bin/env bash
# Hace el mapa del proyecto con Graphify (gratis, sin IA) para que Claude y Gemini no lean archivos enteros.
# Uso:  bash mapa/mapa.sh           -> instala Graphify (versión fija, con huellas) si falta y hace el mapa
#       .mapa/bin/graphify --help   -> todos los comandos
# El mapa queda en graphify-out/ y no se sube al repositorio: se hace fresco cada vez (unos segundos).
set -euo pipefail
cd "$(dirname "$0")/.."
G=.mapa/bin/graphify
VERSION=$(sed -n 's/^graphifyy==\([0-9.]*\).*/\1/p' mapa/requisitos.txt)
if [ "$($G --version 2>/dev/null || true)" != "graphify $VERSION" ]; then
  python3 -m venv .mapa
  .mapa/bin/pip install -q --disable-pip-version-check --require-hashes --only-binary :all: -r mapa/requisitos.txt
fi
# Sin ninguna llave: el mapa nunca llama a una IA
env -i PATH="$PATH" HOME="$HOME" LANG="${LANG:-C.UTF-8}" $G update . >/dev/null
echo "Mapa listo. Úsalo así: $G outline ARCHIVO | $G callers FUNCION | $G query \"pregunta\""
