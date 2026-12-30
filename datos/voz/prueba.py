# Prueba en Kaggle: el tíguere de barrio con el guion escrito como se habla en la capital dominicana.
# Voces: la copia de Jeff (con su permiso, grabación privada) y dos voces inventadas con Qwen3-TTS (Apache 2.0).
import gc, glob, json, subprocess, sys, time, traceback
OUT = "/kaggle/working"
def p(*a): print(*a, flush=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "qwen-tts", "soundfile"])
import soundfile as sf, torch
ref0 = glob.glob("/kaggle/input/**/voz.ogg", recursive=True)[0]
F = "highpass=f=70,loudnorm=I=-18"
for k, corte in {"todo": [], "vivo": ["-ss", "9.0", "-t", "10.2"]}.items():
    subprocess.run(["ffmpeg", "-v", "error", "-y", *corte, "-i", ref0, "-af", F, "-ar", "24000", "-ac", "1", f"/tmp/{k}.wav"], check=True)
from transformers import pipeline
def oidor(): return pipeline("automatic-speech-recognition", "openai/whisper-large-v3-turbo", device=0, torch_dtype=torch.float16)
def oir(asr, f):  # Whisper necesita 16 kHz exactos
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-ar", "16000", "-ac", "1", "/tmp/oir.wav"], check=True)
    return asr(sf.read("/tmp/oir.wav", dtype="float32")[0], generate_kwargs={"language": "es"}, return_timestamps=True)["text"].strip()
def limpia(): gc.collect(); torch.cuda.empty_cache()
asr = oidor(); dicho = {k: oir(asr, f"/tmp/{k}.wav") for k in ("todo", "vivo")}; del asr; limpia()
json.dump(dicho, open(f"{OUT}/dicho.json", "w"), ensure_ascii=False)
PARTES = [
 "¡Qué lo qué, mi gente! ¡Dímelo, manito! Siéntense ahí, que les traigo una vaina seria.",
 "¿Tú sabe que el pulpo tiene tre corazone? ¡Tre, manito! Y yo con uno solo... y me lo tienen dañao.",
 "Y pérate, que la sangre e azul. ¡Azul! Ese tíguere e de la realeza... y vive en un hoyo, sin un chele.",
 "Ahora, óyeme eta: cuando se pone a nadal, el corazón principal se le apaga. ¡Diache! ¡Se fue la luz, igualito que en mi barrio!",
 "Por eso él no se mata nadando. Él se va a pie, suavecito... como el que debe en el colmao, y va pasando por el frente.",
 "Y oye lo má grande: el pulpo macho se enamora, y al poco tiempo se muere. ¡Tre corazone, manito, y como quiera lo mataron!",
 "Así que ya tú sabe: cógelo suave, y no te enamore. Sígueme, que mañana te traigo otro chisme. ¡Tató!",
]
from qwen_tts import Qwen3TTSModel
def cargar(n): return Qwen3TTSModel.from_pretrained("Qwen/" + n, device_map="cuda:0", dtype=torch.float32)
# 1) Inventar dos voces de personaje
FRASE = "¡Dímelo, manito! ¿Qué lo qué? Mira, deja que yo te cuente esta vaina, que tú no me lo va a creer. ¡Eso fue un lío, mi hermano!"
IDEAS = {
 "ronco": "Hombre dominicano de unos 30 años, tíguere de barrio de Santo Domingo. Voz natural, ronca y callejera, con mucha picardía. Habla rápido y relajado, con acento caribeño fuerte, como contando un chisme gracioso a sus amigos en la esquina, a punto de reírse.",
 "comico": "Comediante dominicano joven de Santo Domingo, personaje gracioso de dibujos animados. Voz masculina aguda, expresiva y juguetona, acento caribeño muy marcado, habla rápido, exagera las palabras y sube y baja la entonación con mucha energía.",
}
try:
    m = cargar("Qwen3-TTS-12Hz-1.7B-VoiceDesign")
    for k, idea in IDEAS.items():
        torch.manual_seed(7); w, sr = m.generate_voice_design(text=FRASE, language="Spanish", instruct=idea)
        sf.write(f"/tmp/{k}.wav", w[0], sr); sf.write(f"{OUT}/ref_{k}.wav", w[0], sr); p("voz inventada", k)
    del m; limpia()
except Exception: p("ERROR inventando", traceback.format_exc()[-1500:])
# 2) Cada voz dice el guion
m = cargar("Qwen3-TTS-12Hz-1.7B-Base")
for voz, ref, texto_ref, tomas in (("jeff", "vivo", dicho["vivo"], 4), ("jefflargo", "todo", dicho["todo"], 2), ("ronco", "ronco", FRASE, 3), ("comico", "comico", FRASE, 3)):
    try: guia = m.create_voice_clone_prompt(ref_audio=f"/tmp/{ref}.wav", ref_text=texto_ref)
    except Exception: p("ERROR", voz, traceback.format_exc()[-900:]); continue
    for i, texto in enumerate(PARTES, 1):
        for toma in range(1, tomas + 1):
            try:
                torch.manual_seed(100 * i + toma); t = time.time()
                w, sr = m.generate_voice_clone(text=texto, language="Spanish", voice_clone_prompt=guia, max_new_tokens=300)
                sf.write(f"{OUT}/{voz}_{i}_{toma}.wav", w[0], sr); p(voz, i, toma, f"{len(w[0])/sr:.1f}s en {time.time()-t:.0f}s")
            except Exception: p("ERROR", voz, i, toma, traceback.format_exc()[-600:])
del m; limpia()
asr = oidor(); oido = {f.split("/")[-1]: oir(asr, f) for f in sorted(glob.glob(f"{OUT}/*.wav"))}
json.dump(oido, open(f"{OUT}/oido.json", "w"), ensure_ascii=False, indent=1)
