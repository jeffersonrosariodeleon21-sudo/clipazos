# Compara modelos gratis para el estilo POV animado de Curioso: 3 generadores de imagen y animación rápida (Wan 5B, 4 pasos).
import gc, os, subprocess, sys, time, traceback
os.environ["HF_HOME"] = "/tmp/hf"
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
T0, OUT = time.time(), "/kaggle/working"
log = open(f"{OUT}/registro.txt", "w")
def p(*a):
    s = f"[{time.time()-T0:6.0f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True); log.write(s + "\n"); log.flush()
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers", "accelerate", "peft", "ftfy",
                "imageio-ffmpeg", "sentencepiece"], check=False)
import torch, diffusers
from huggingface_hub import list_repo_files, hf_hub_download
p("diffusers", diffusers.__version__, "torch", torch.__version__, "gpus", torch.cuda.device_count(), subprocess.run(["df", "-h", "/tmp"], capture_output=True, text=True).stdout.split("\n")[1])
ESTILO = ("3D cartoon animation still, thick black outlines, cel shading, simple rounded characters with big round white eyes, "
          "vivid saturated colors, dramatic cinematic lighting. First-person view through the viewer's own eyes, strong fisheye barrel distortion. "
          "The viewer's own two hands in brown medieval sleeves are visible at the bottom of the frame. No text. ")
PL = [("hoy1", "A narrow medieval street in 1518 at sunrise, a woman in a blue medieval dress dances wildly alone toward the camera, arms in the air, desperate exhausted expression, townspeople staring behind her",
       "The woman dances frantically, spinning and stepping toward the camera, the crowd turns their heads, first-person camera sways slightly"),
      ("hoy2", "A crowded medieval town square, dozens of townspeople dancing out of control, exhausted faces, half-timbered houses and a cathedral behind, dust in the air",
       "The whole crowd jumps and dances chaotically, arms waving, first-person camera pushes forward through the crowd"),
      ("hoy3", "A medieval doctor in a dark robe and hat leans very close to the camera, pointing a finger at the viewer, candle-lit wooden room",
       "The doctor leans in and talks angrily, wagging his finger at the camera, candle flames flicker")]
def limpia():
    gc.collect(); torch.cuda.empty_cache()
IM = {}
def imagenes(nombre, carga, **kw):
    try:
        t = time.time(); pipe = carga(); p(nombre, f"cargado en {time.time()-t:.0f}s")
        for k, pr, _ in PL:
            t = time.time()
            im = pipe(prompt=ESTILO + pr, height=1344, width=768, generator=torch.Generator("cpu").manual_seed(7), **kw).images[0]
            im.convert("RGB").save(f"{OUT}/{nombre}_{k}.jpg", quality=90); IM[nombre, k] = im
            p(nombre, k, f"{time.time()-t:.0f}s")
        del pipe
    except Exception:
        p("ERROR", nombre, traceback.format_exc()[-1500:])
    limpia()
def klein():
    from diffusers import Flux2KleinPipeline
    x = Flux2KleinPipeline.from_pretrained("black-forest-labs/FLUX.2-klein-4B", torch_dtype=torch.bfloat16); x.enable_model_cpu_offload(); return x
def zimage():
    from diffusers import ZImagePipeline
    x = ZImagePipeline.from_pretrained("Tongyi-MAI/Z-Image-Turbo", torch_dtype=torch.bfloat16); x.enable_model_cpu_offload(); return x
def dream():
    from diffusers import AutoPipelineForText2Image, DPMSolverMultistepScheduler
    x = AutoPipelineForText2Image.from_pretrained("Lykon/dreamshaper-xl-lightning", torch_dtype=torch.float16, variant="fp16").to("cuda")
    x.scheduler = DPMSolverMultistepScheduler.from_config(x.scheduler.config); return x
imagenes("klein", klein, num_inference_steps=4, guidance_scale=1.0)
imagenes("zimage", zimage, num_inference_steps=9, guidance_scale=0.0)
imagenes("dream", dream, num_inference_steps=6, guidance_scale=2)
try:
    from diffusers import WanImageToVideoPipeline, AutoencoderKLWan, UniPCMultistepScheduler
    from diffusers.utils import export_to_video
    fs = [f for f in list_repo_files("Kijai/WanVideo_comfy") if "5b" in f.lower() and "lora" in f.lower() and f.endswith(".safetensors")]
    p("loras 5B:", fs)
    turbo = [f for f in fs if "turbo" in f.lower()] + [f for f in fs if "fastwan" in f.lower()]
    mid = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
    vae = AutoencoderKLWan.from_pretrained(mid, subfolder="vae", torch_dtype=torch.float16)
    vp = WanImageToVideoPipeline.from_pretrained(mid, vae=vae, torch_dtype=torch.float16)
    vp.load_lora_weights("Kijai/WanVideo_comfy", weight_name=turbo[0], adapter_name="t"); p("lora", turbo[0])
    vp.fuse_lora(); vp.unload_lora_weights()
    vp.scheduler = UniPCMultistepScheduler.from_config(vp.scheduler.config, flow_shift=5.0)
    vp.enable_model_cpu_offload(); vp.vae.enable_tiling(); p("Wan cargado")
    base = next(n for n in ("klein", "zimage", "dream") if (n, "hoy1") in IM)
    for k, _, mov in PL:
        for (w, h) in ([(480, 832), (704, 1280)] if k == "hoy1" else [(480, 832)]):
            t = time.time()
            fr = vp(image=IM[base, k].resize((w, h)), prompt=mov + ", 3D cartoon animation, smooth motion", height=h, width=w, num_frames=81,
                    num_inference_steps=4, guidance_scale=1.0, generator=torch.Generator("cpu").manual_seed(7)).frames[0]
            export_to_video(fr, f"{OUT}/clip_{k}_{w}.mp4", fps=24); p(f"clip {k} {w}: {time.time()-t:.0f}s, max GB {torch.cuda.max_memory_allocated()/1e9:.1f}")
except Exception:
    p("ERROR video", traceback.format_exc()[-2500:])
p("FIN")
