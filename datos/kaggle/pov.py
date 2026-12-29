# Se corre en la GPU gratis de Kaggle: 1 imagen por plano (FLUX.2 klein) y la anima (Wan 2.2 5B, 4 pasos).
# curioso.py pone los planos (base64 de una lista [{"n": 0, "imagen": "...", "semilla": 7}] o [{"n": 0, "de": "dibujos", "mov": "..."}]) y sube este archivo.
import base64, gc, glob, json, os, subprocess, sys, time, traceback, urllib.request
os.environ["HF_HOME"] = "/tmp/hf"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = os.environ["PYTORCH_ALLOC_CONF"] = "expandable_segments:True"
PLANOS = json.loads(base64.b64decode("__PLANOS__"))
T0, OUT = time.time(), "/kaggle/working"
log = open(f"{OUT}/registro_{sys.argv[1]}.txt", "w")
def p(*a):
    s = f"[{time.time()-T0:6.0f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True); log.write(s + "\n"); log.flush()

def limpia():
    import torch
    gc.collect()
    for i in range(torch.cuda.device_count()):
        with torch.cuda.device(i):
            torch.cuda.empty_cache()

def imagenes():
    import torch
    from diffusers import Flux2KleinPipeline
    pipe = Flux2KleinPipeline.from_pretrained("black-forest-labs/FLUX.2-klein-4B", torch_dtype=torch.bfloat16)
    otra = "cuda:1" if torch.cuda.device_count() > 1 else "cuda:0"
    emb = []
    pipe.text_encoder.to(otra)
    with torch.no_grad():
        for x in PLANOS:
            e = pipe.encode_prompt(prompt=x["imagen"], device=otra)
            emb.append((e[0] if isinstance(e, (tuple, list)) else e).cpu())
    pipe.text_encoder = None; limpia(); p("textos leídos")
    pipe.to("cuda:0")
    for i, e in enumerate(emb):
        t = time.time()
        im = pipe(prompt_embeds=e.to("cuda:0"), height=1280, width=704, num_inference_steps=4, guidance_scale=1.0,
                  generator=torch.Generator("cpu").manual_seed(PLANOS[i].get("semilla", 7 + i))).images[0]
        im.convert("RGB").save(f"{OUT}/plano_{PLANOS[i]['n']:02d}.jpg", quality=92); p(f"imagen {i}: {time.time()-t:.0f}s")

def clips():
    import numpy as np, torch
    from PIL import Image
    from transformers import AutoTokenizer, UMT5EncoderModel
    from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanImageToVideoPipeline, WanTransformer3DModel
    from diffusers.utils import export_to_video
    mid = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
    dos = torch.cuda.device_count() > 1
    te = UMT5EncoderModel.from_pretrained(mid, subfolder="text_encoder", torch_dtype=torch.bfloat16, device_map="cuda:1" if dos else "cuda:0")
    tok = AutoTokenizer.from_pretrained(mid, subfolder="tokenizer")
    vp = WanImageToVideoPipeline.from_pretrained(mid, text_encoder=te, tokenizer=tok, transformer=None, vae=None)
    with torch.no_grad():
        emb = [vp.encode_prompt(x["mov"], do_classifier_free_guidance=False, device=te.device)[0].cpu() for x in PLANOS]
    del vp, te; limpia(); p("movimientos leídos")
    tr = WanTransformer3DModel.from_pretrained(mid, subfolder="transformer", torch_dtype=torch.float16)
    # VAE completo en la segunda GPU: por eso ya no se queda sin memoria al armar el video
    vae = AutoencoderKLWan.from_pretrained(mid, subfolder="vae", torch_dtype=torch.float16)
    vp = WanImageToVideoPipeline.from_pretrained(mid, transformer=tr, vae=vae, text_encoder=None, tokenizer=None)
    vp.load_lora_weights("Kijai/WanVideo_comfy", weight_name="LoRAs/Wan22-Turbo/Wan22_TI2V_5B_Turbo_lora_rank_64_fp16.safetensors", adapter_name="t")
    vp.fuse_lora(); vp.unload_lora_weights()
    vp.scheduler = UniPCMultistepScheduler.from_config(vp.scheduler.config, flow_shift=5.0)
    vp.transformer.to("cuda:0"); vae.enable_tiling()
    med = torch.tensor(vae.config.latents_mean).view(1, -1, 1, 1, 1); des = torch.tensor(vae.config.latents_std).view(1, -1, 1, 1, 1)
    p("Wan listo")
    W, H, N = 576, 1024, 81   # a 704x1280 la T4 se queda sin memoria
    i = 0
    while i < len(PLANOS):
        t = time.time()
        try:
            n = PLANOS[i]["n"]   # el dibujo viene de la etapa anterior (salida de otro kernel)
            de = PLANOS[i]["de"]
            if de.startswith("https://"):
                f = f"/tmp/plano_{n:02d}.jpg"
                urllib.request.urlretrieve(de, f)
            else:
                f = next(x for x in glob.glob(f"/kaggle/input/**/plano_{n:02d}.jpg", recursive=True) if f"curioso-pov-{de}/" in x)
            im = Image.open(f).convert("RGB").resize((W, H), Image.LANCZOS)
            vae.to("cuda:0")   # solo para leer la imagen de inicio
            lat = vp(image=im, prompt_embeds=emb[i].to("cuda:0", torch.float16), height=H, width=W, num_frames=N, num_inference_steps=4,
                     guidance_scale=1.0, generator=torch.Generator("cpu").manual_seed(7 + i), output_type="latent").frames
            t1 = time.time() - t
            z = (lat.detach().float().cpu()*des + med); del lat
            d = "cuda:1" if dos else "cuda:0"; vae.to(d); limpia()
            with torch.no_grad():
                v = vae.decode(z.to(d, torch.float16), return_dict=False)[0][0].float().cpu()
            v = ((v.clamp(-1, 1) + 1)/2).permute(1, 2, 3, 0).numpy()
            export_to_video([f for f in v], f"{OUT}/clip_{n:02d}.mp4", fps=24, quality=8); del v, z; limpia()
            p(f"clip {i} {W}x{H}: {time.time()-t:.0f}s (dibujar {t1:.0f}s)"); i += 1
        except torch.OutOfMemoryError as ex:
            p("memoria:", str(ex)[:200]); vae.to("cpu"); limpia()
            if W == 480:
                raise
            W, H = (576, 1024) if W == 704 else (480, 832)

try:
    globals()[sys.argv[1]]()   # cada etapa corre en su propio proceso: al terminar suelta toda la memoria
except Exception:
    p("ERROR", sys.argv[1], traceback.format_exc()[-3000:]); sys.exit(1)
