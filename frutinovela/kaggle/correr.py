"""Sube un notebook a Kaggle (GPU gratis), espera a que termine y baja lo que genero.
Uso: python frutinovela/kaggle/correr.py <carpeta_del_notebook> <carpeta_salida> [minutos_max]"""
import json, subprocess, sys, time
from pathlib import Path

carpeta, salida = Path(sys.argv[1]), Path(sys.argv[2])
maximo = int(sys.argv[3]) if len(sys.argv) > 3 else 330
meta = json.loads((carpeta / "kernel-metadata.json").read_text())
kid = meta["id"]

def k(*a):
    r = subprocess.run(["kaggle", *a], capture_output=True, text=True)
    print("$ kaggle", *a, "\n", (r.stdout + r.stderr).strip()[-1500:], flush=True)
    return r

r = k("kernels", "push", "-p", str(carpeta))
if r.returncode != 0 or "error" in (r.stdout + r.stderr).lower():
    sys.exit("No pude subir el notebook a Kaggle: " + (r.stdout + r.stderr).strip()[-300:])
inicio, estado = time.time(), ""
while time.time() - inicio < maximo * 60:
    time.sleep(60)
    r = k("kernels", "status", kid)
    estado = (r.stdout + r.stderr).lower()
    if any(x in estado for x in ("complete", "error", "cancel")):
        break
salida.mkdir(parents=True, exist_ok=True)
k("kernels", "output", kid, "-p", str(salida))
print("ESTADO FINAL:", estado.strip(), flush=True)
if "complete" not in estado:
    sys.exit(1)
