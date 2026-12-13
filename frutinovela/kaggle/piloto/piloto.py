# Prueba en la GPU gratis de Kaggle: 1 imagen 3D de la Pina + 1 clip imagen-a-video.
import gc, json, os, subprocess, sys, time, traceback
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
T0 = time.time()
OUT = "/kaggle/working"
log = open(f"{OUT}/registro.txt", "w")
def p(*a):
    s = f"[{time.time()-T0:7.0f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True); log.write(s + "\n"); log.flush()

p(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers>=0.35", "transformers", "accelerate",
                "ftfy", "imageio-ffmpeg", "sentencepiece"], check=False)
import torch
from diffusers import StableDiffusionXLPipeline
p("torch", torch.__version__, "cuda", torch.cuda.is_available())

# 1) imagen del personaje
try:
    pipe = StableDiffusionXLPipeline.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0",
                                                     torch_dtype=torch.float16, variant="fp16").to("cuda")
    prompt = ("Pixar style 3D render of an anthropomorphic pineapple gangster character with black sunglasses "
              "and a gold chain, expressive face, standing on a neon-lit rooftop in a tropical city at sunset, "
              "cinematic lighting, vertical shot, highly detailed, soft shadows")
    img = pipe(prompt, negative_prompt="blurry, deformed, text, watermark, human",
               height=1344, width=768, num_inference_steps=28, guidance_scale=6.5).images[0]
    img.save(f"{OUT}/pina.png"); p("imagen lista")
    del pipe; gc.collect(); torch.cuda.empty_cache()
except Exception:
    p("ERROR imagen:", traceback.format_exc()); raise

# 2) clip imagen-a-video con Wan 2.2 TI2V-5B
try:
    from diffusers import WanImageToVideoPipeline, AutoencoderKLWan
    from diffusers.utils import export_to_video
    mid = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
    vae = AutoencoderKLWan.from_pretrained(mid, subfolder="vae", torch_dtype=torch.float32)
    vp = WanImageToVideoPipeline.from_pretrained(mid, vae=vae, torch_dtype=torch.float16)
    # La T4 tiene 15 GB: se carga una capa a la vez para no quedarse sin memoria.
    vp.enable_sequential_cpu_offload()
    try:
        vp.vae.enable_tiling()
    except Exception:
        pass
    p("memoria GPU libre (GB):", round(torch.cuda.mem_get_info()[0]/1e9, 1))
    p("Wan cargado")
    im = img.resize((480, 832))
    t = time.time()
    frames = vp(image=im, prompt="the pineapple gangster talks angrily to the camera, moves his head, "
                                 "sunglasses shine, neon city behind, smooth natural motion",
                negative_prompt="static, blurry, deformed, low quality",
                height=832, width=480, num_frames=49, num_inference_steps=24, guidance_scale=5.0).frames[0]
    export_to_video(frames, f"{OUT}/clip.mp4", fps=24)
    p(f"clip listo en {time.time()-t:.0f} s")
except Exception:
    p("ERROR video:", traceback.format_exc())
p("FIN")
