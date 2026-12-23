#!/usr/bin/env bash
# Dice cuál es el siguiente trabajo para Gemini: primero las ideas del plan de 30, luego los encargos "gemini"
# que quedaron abiertos (por ejemplo, porque se acabó la cuota gratis del día).
# Salta los ya intentados y los que esperan el Sí de Jeff.  Uso: bash mapa/siguiente.sh [issue_que_se_salta]
set -euo pipefail
R="${GITHUB_REPOSITORY:-jeffersonrosariodeleon21-sudo/clipazos}"
for etiqueta in plan-30 gemini; do
  sig=$(gh api "repos/$R/issues?labels=$etiqueta&state=open&per_page=100" | SALTA="${1:-}" python3 -c '
import json, os, sys
for i in sorted(json.load(sys.stdin), key=lambda x: x["number"]):
    nombres = {e["name"] for e in i["labels"]}
    if nombres & {"intentado", "espera-a-jeff", "revisar-claude"} or str(i["number"]) == os.environ["SALTA"] or "debes aprobarlo" in (i.get("body") or ""):
        continue
    print(i["number"]); break')
  if [ -n "$sig" ]; then echo "$sig"; exit 0; fi
done
