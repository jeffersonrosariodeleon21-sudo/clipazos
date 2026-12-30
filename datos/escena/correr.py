"""Corre una etapa de datos/kaggle/pov.py (imagenes o clips) con los planos de datos/escena/planos.json."""
import base64, json, subprocess, sys
from pathlib import Path
etapa, salida = sys.argv[1], sys.argv[2]
planos = json.loads(Path("datos/escena/planos.json").read_text())[etapa]
codigo = Path("datos/kaggle/pov.py").read_text().replace("__PLANOS__", base64.b64encode(json.dumps(planos).encode()).decode())
k = Path("/tmp/k"); k.mkdir(exist_ok=True)
(k / "pov.py").write_text(f'''import base64, subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers", "accelerate", "peft", "ftfy", "imageio-ffmpeg", "sentencepiece"])
open("/tmp/pov.py", "wb").write(base64.b64decode("{base64.b64encode(codigo.encode()).decode()}"))
subprocess.run([sys.executable, "/tmp/pov.py", "{etapa}"], check=True)
''')
n = "curioso-escena-" + etapa
(k / "kernel-metadata.json").write_text(json.dumps({"id": "jeffersonencarnacion/" + n, "title": n, "code_file": "pov.py", "language": "python", "kernel_type": "script",
    "is_private": True, "enable_gpu": True, "enable_internet": True, "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}))
subprocess.run([sys.executable, "frutinovela/kaggle/correr.py", str(k), salida, "150"])
