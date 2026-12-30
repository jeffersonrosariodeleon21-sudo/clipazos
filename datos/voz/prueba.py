# Escena de humor "El perezoso y la basura": cada línea con la voz y el ánimo que le toca.
# Mamá y perezoso son voces inventadas con Qwen3-TTS (Apache 2.0); el narrador es la copia de Jeff (con su permiso, grabación privada).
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
MAMA = "Señora dominicana de 50 años, mamá de barrio de Santo Domingo, voz de mujer madura, acento caribeño muy marcado. "
LENTO = "Hombre dominicano de 25 años, voz grave y masculina, personaje de dibujos animados perezoso y soñoliento. "
VOCES = {  # voz: (frase de muestra, cómo suena)
 "mamagrito": ("¡Ay, Dios mío, este muchacho me va a matar! ¡Levántate de ahí, vago, que tú no sirve pa ná!", MAMA + "Regaña a gritos desde la cocina, molesta, rápida, muy expresiva y graciosa."),
 "mamabajo": ("Ven acá. No me haga repetirlo. Tú me conoce a mí, y tú sabe lo que te va a pasar.", MAMA + "Habla bajito, lento y seco, con una calma que da miedo, amenazante."),
 "perezoso": ("Ay... mai... déjame dormir... un chin más... que yo toy cansao.", LENTO + "Habla extremadamente lento, arrastra las palabras, con pausas largas y bostezos, sin ninguna prisa."),
 "perezosorapido": ("¡No, mai, no, no, no, yo lo hago ahora mismo, espérese, espérese, ya voy corriendo!", LENTO + "Ahora está asustado y habla rapidísimo, atropellado, desesperado y en pánico."),
}
m = cargar("Qwen3-TTS-12Hz-1.7B-VoiceDesign")
for k, (frase, idea) in VOCES.items():
    for s in (1, 2):
        torch.manual_seed(20 + s); w, sr = m.generate_voice_design(text=frase, language="Spanish", instruct=idea, max_new_tokens=250)
        sf.write(f"{OUT}/ref_{k}{s}.wav", w[0], sr); p("voz", k, s, f"{len(w[0])/sr:.1f}s")
del m; limpia()
LINEAS = [
 ("01", "mamagrito", "¡Muchacho! ¡Baja a botar la basura, que eso jiede!"),
 ("02", "perezoso", "Ya... voy... mai."),
 ("03", "jeff", "Tres días después."),
 ("04", "mamagrito", "¿Y la basura?"),
 ("05", "perezoso", "Toy... bajando... mai."),
 ("06", "mamagrito", "¡Pero tú baja de esa mata una vez a la semana, y es a hacer pupú!"),
 ("07", "perezoso", "Y eso... cansa... mai."),
 ("08", "jeff", "Dos años después."),
 ("09", "mamagrito", "¡El camión se fue! ¡El chofer te esperó tanto, que se casó y tuvo dos muchachos!"),
 ("10", "perezoso", "Felicidades."),
 ("11", "mamabajo", "Deja que yo me quite la chancla."),
 ("12", "perezosorapido", "¡Ya la boté, mai, ya la boté, ya la boté! ¡Bendición, mai!"),
]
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
                torch.manual_seed(100 * int(num) + toma); t = time.time()
                w, sr = m.generate_voice_clone(text=texto, language="Spanish", voice_clone_prompt=guia(voz, s), max_new_tokens=180)
                sf.write(f"{OUT}/{num}_v{s}_{toma}.wav", w[0], sr); p(num, s, toma, f"{len(w[0])/sr:.1f}s en {time.time()-t:.0f}s")
            except Exception: p("ERROR", num, s, toma, traceback.format_exc()[-600:])
del m; limpia()
asr = oidor(); oido = {f.split("/")[-1]: oir(asr, f) for f in sorted(glob.glob(f"{OUT}/*.wav"))}
json.dump(oido, open(f"{OUT}/oido.json", "w"), ensure_ascii=False, indent=1)
