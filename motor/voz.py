import re, numpy as np, soundfile as sf
from kokoro_onnx import Kokoro
k = Kokoro("/home/claude/kokoro/kokoro-v1.0.onnx", "/home/claude/kokoro/voices-v1.0.bin")
def phon(text):
    out=[]
    for p in re.split(r"(\[\[.*?\]\])", text):
        if not p.strip(): continue
        out.append(k.tokenizer.phonemize(p[2:-2], "en-us") if p.startswith("[[") else k.tokenizer.phonemize(p, "es"))
    return " ".join(out)
def tts(who, text):
    ph = phon(text)
    if who == "K": a, sr = k.create(ph, voice="em_santa", speed=1.0, is_phonemes=True)
    else: a, sr = k.create(ph, voice="em_alex", speed=1.12, is_phonemes=True)
    return a, sr
if __name__=="__main__":
    a,sr=tts("K","Hijo, yo soy el [[Candle King]]. Y tú, [[Wick]], hoy aprendes."); sf.write("/home/claude/tv/t.wav",a,sr); print(len(a)/sr, sr)
