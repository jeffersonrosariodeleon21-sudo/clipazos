# Prueba en Kaggle: copia la voz de la grabación privada con Qwen3-TTS (Apache 2.0) y lee un pedazo de guion.
import glob, json, subprocess, sys, time, traceback
OUT = "/kaggle/working"
def p(*a): print(*a, flush=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "qwen-tts", "soundfile"])
import numpy as np, soundfile as sf, torch
ref0 = glob.glob("/kaggle/input/**/voz.ogg", recursive=True)[0]
refs = {"natural": "highpass=f=70,loudnorm=I=-18", "limpia": "highpass=f=70,afftdn=nr=14:nf=-45,loudnorm=I=-18"}
for k, f in refs.items():
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ref0, "-af", f, "-ar", "24000", "-ac", "1", f"/tmp/{k}.wav"], check=True)
from transformers import pipeline
asr = pipeline("automatic-speech-recognition", "openai/whisper-large-v3-turbo", device=0, torch_dtype=torch.float16)
x, sr = sf.read("/tmp/limpia.wav", dtype="float32")
dicho = asr({"raw": x, "sampling_rate": sr}, generate_kwargs={"language": "es"})["text"].strip()
open(f"{OUT}/dicho.txt", "w").write(dicho); del asr; torch.cuda.empty_cache()
TEXTO = ("Una mujer sale a la calle... y empieza a bailar. Tres días después, ¡todavía no ha parado! "
         "Y lo peor: ya son cuatrocientas personas bailando contigo. ¿Y sabes qué hicieron los médicos? ¡Les pusieron música!")
from qwen_tts import Qwen3TTSModel
m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cuda:0", dtype=torch.float32)
for nombre, ref, solo in (("a_natural", "natural", False), ("b_limpia", "limpia", False), ("c_timbre", "limpia", True)):
    for toma in (1, 2):
        try:
            torch.manual_seed(10 + toma); t = time.time()
            w, sr = m.generate_voice_clone(text=TEXTO, language="Spanish", ref_audio=f"/tmp/{ref}.wav",
                                           ref_text=None if solo else dicho, x_vector_only_mode=solo)
            sf.write(f"{OUT}/{nombre}{toma}.wav", w[0], sr); p(nombre, toma, f"{len(w[0])/sr:.1f}s de audio en {time.time()-t:.0f}s")
        except Exception:
            p("ERROR", nombre, traceback.format_exc()[-1200:])
