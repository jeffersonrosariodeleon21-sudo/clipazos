# Voces para escoger: Tato el gallo y Don Pato. Tres voces inventadas con Qwen3-TTS (Apache 2.0) y la copia de Jeff (con su permiso, grabación privada).
import gc, glob, json, subprocess, sys, time, traceback
OUT = "/kaggle/working"
def p(*a): print(*a, flush=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "qwen-tts", "soundfile"])
import soundfile as sf, torch
ref0 = glob.glob("/kaggle/input/**/voz.ogg", recursive=True)[0]
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "9.0", "-t", "10.2", "-i", ref0, "-af", "highpass=f=70,loudnorm=I=-18", "-ar", "24000", "-ac", "1", "/tmp/jeff.wav"], check=True)
from transformers import pipeline
def oidor(): return pipeline("automatic-speech-recognition", "openai/whisper-large-v3-turbo", device=0, torch_dtype=torch.float16)
def oir(asr, f):  # Whisper necesita 16 kHz exactos
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-ar", "16000", "-ac", "1", "/tmp/oir.wav"], check=True)
    return asr(sf.read("/tmp/oir.wav", dtype="float32")[0], generate_kwargs={"language": "es"}, return_timestamps=True)["text"].strip()
def limpia(): gc.collect(); torch.cuda.empty_cache()
asr = oidor(); dicho = oir(asr, "/tmp/jeff.wav"); del asr; limpia()
from qwen_tts import Qwen3TTSModel
def cargar(n): return Qwen3TTSModel.from_pretrained("Qwen/" + n, device_map="cuda:0", dtype=torch.float32)
RD = "Acento dominicano de barrio de Santo Domingo muy marcado, caribeño, se come las eses. Personaje de película animada de comedia. "
FR = "¡Oye, dímelo! Mira, yo no sé quién fue que te dijo eso, pero aquí el que manda soy yo, ¿tú me entiende?"
VOCES = {  # voz: (frase de muestra, cómo suena)
 "ronco": (FR, "Hombre de 40 años, voz ronca, rasposa y gruesa. " + RD + "Habla presumido, relajado y burlón, como un tíguere que se las sabe todas, muy gracioso y expresivo."),
 "gallito": (FR, "Hombre de 30 años, voz nasal, media aguda y chillona, como un gallo que habla. " + RD + "Habla rápido, exagerado, presumido y escandaloso, muy gracioso y expresivo."),
 "galan": (FR, "Hombre de 35 años, voz grave, suave y con mucho sabor. " + RD + "Habla despacio, arrastrando las palabras, creyéndose el más lindo del barrio, muy gracioso y expresivo."),
 "pato": ("¡Pero ven acá, muchacho! ¿Tú te va a quedar ahí sentado el día entero? ¡Este negocio no se atiende solo!", "Hombre de 65 años, voz de viejo cascarrabias, áspera y cansada. " + RD + "Habla fuerte, molesto y sin paciencia, dueño de un colmado, muy gracioso."),
}
m = cargar("Qwen3-TTS-12Hz-1.7B-VoiceDesign")
for k, (frase, idea) in VOCES.items():
    for s in (1, 2):
        torch.manual_seed(20 + s); w, sr = m.generate_voice_design(text=frase, language="Spanish", instruct=idea, max_new_tokens=250)
        sf.write(f"{OUT}/ref_{k}{s}.wav", w[0], sr); p("voz", k, s, f"{len(w[0])/sr:.1f}s")
del m; limpia()
T = [
 ("01", "Yo no busco trabajo. ¡El trabajo que me busque a mí!"),
 ("03", "¿Motor? ¡Papá, yo nací arriba de un motor!"),
 ("04", "Don Pato... ¿y por dónde se prende esto?"),
 ("06", "¡Ay, ay, ay! ¡Párenme, párenme, que esto no tiene freno!"),
]
LINEAS = [(f"{v}_{n}", v, x) for v in ("ronco", "gallito", "galan", "jeff") for n, x in T]
LINEAS += [("pato_02", "pato", "¡Tato! Necesito un delíveri. ¿Tú sabe manejar motor?"), ("pato_05", "pato", "¡Ay, mi madre!")]
m = cargar("Qwen3-TTS-12Hz-1.7B-Base"); guias = {}
def guia(voz, s):
    if (voz, s) not in guias:
        r = ("/tmp/jeff.wav", dicho) if voz == "jeff" else (f"{OUT}/ref_{voz}{s}.wav", VOCES[voz][0])
        guias[voz, s] = m.create_voice_clone_prompt(ref_audio=r[0], ref_text=r[1])
    return guias[voz, s]
for num, voz, texto in LINEAS:
    for s in ((1,) if voz == "jeff" else (1, 2)):
        for toma in (1, 2):
            try:
                torch.manual_seed(100 * int(num[-2:]) + toma); t = time.time()
                w, sr = m.generate_voice_clone(text=texto, language="Spanish", voice_clone_prompt=guia(voz, s), max_new_tokens=180)
                sf.write(f"{OUT}/{num}_v{s}_{toma}.wav", w[0], sr); p(num, s, toma, f"{len(w[0])/sr:.1f}s en {time.time()-t:.0f}s")
            except Exception: p("ERROR", num, s, toma, traceback.format_exc()[-600:])
del m; limpia()
asr = oidor(); oido = {f.split("/")[-1]: oir(asr, f) for f in sorted(glob.glob(f"{OUT}/*.wav"))}
json.dump(oido, open(f"{OUT}/oido.json", "w"), ensure_ascii=False, indent=1)
