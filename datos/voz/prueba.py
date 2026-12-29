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
def oir(f):  # Whisper necesita 16 kHz exactos: si no, lee la voz a otra velocidad
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-ar", "16000", "-ac", "1", "/tmp/oir.wav"], check=True)
    return asr(sf.read("/tmp/oir.wav", dtype="float32")[0], generate_kwargs={"language": "es"}, return_timestamps=True)["text"].strip()
dicho = oir("/tmp/limpia.wav")
open(f"{OUT}/dicho.txt", "w").write(dicho); del asr; torch.cuda.empty_cache()
# Un episodio del tíguere, en pedazos cortos: así cada chiste sale con su propia energía y se escoge la mejor toma.
PARTES = [
 "¡Qué lo qué, mi gente! ¡Dímelo, tigueraje! Hoy vengo con una vaina que te va a dejar loco.",
 "¿Tú sabías que el pulpo tiene tres corazones? ¡Tres, manín! ¡Diache! Y yo con uno solo... y me lo tienen vuelto un desastre.",
 "Y pérate, pérate, que la sangre es azul. ¡Azul, montro! Ese tíguere es de la realeza... y vive en un hoyo, sin un chele.",
 "Ahora oye el bobo: cuando se pone a nadar, el corazón principal se le apaga. ¡Se le va la luz, igualito que en mi barrio! Por eso el pulpo coge lo suave, y se va a pie.",
 "¿Y tú sabes qué es lo más grande? Que el pulpo macho se enamora... y al poco tiempo se muere. ¡Ay, mi madre! Con tres corazones, y como quiera lo mataron.",
 "Así que ya tú sabes, mi loco: tranquilo, y sin enamorarse. Dale a seguir, que mañana te traigo otro chisme. ¡Tá tó!",
]
from qwen_tts import Qwen3TTSModel
m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cuda:0", dtype=torch.float32)
for i, texto in enumerate(PARTES, 1):
    for toma, (ref, solo) in enumerate((("natural", False), ("natural", False), ("limpia", False), ("limpia", False), ("natural", True)), 1):
        try:
            torch.manual_seed(100 * i + toma); t = time.time()
            w, sr = m.generate_voice_clone(text=texto, language="Spanish", ref_audio=f"/tmp/{ref}.wav",
                                           ref_text=None if solo else dicho, x_vector_only_mode=solo)
            sf.write(f"{OUT}/p{i}_t{toma}.wav", w[0], sr); p(i, toma, f"{len(w[0])/sr:.1f}s de audio en {time.time()-t:.0f}s")
        except Exception:
            p("ERROR", i, toma, traceback.format_exc()[-1200:])
# Lo que se entiende en cada toma, para poder escoger.
del m; torch.cuda.empty_cache()
asr = pipeline("automatic-speech-recognition", "openai/whisper-large-v3-turbo", device=0, torch_dtype=torch.float16)
oido = {}
for f in sorted(glob.glob(f"{OUT}/*.wav")):
    oido[f.split("/")[-1]] = oir(f)
json.dump(oido, open(f"{OUT}/oido.json", "w"), ensure_ascii=False, indent=1)
