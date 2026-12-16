# Runs on Kaggle's free GPU. Turns 1-3 listing photos into short portrait (9:16) clips using the open-source
# LTX-Video model. Camera moves only by default: the room and everything in it must stay as it is.
# JOBS is filled in automatically by listing_reels/kaggle_motion.py before upload.
import base64, io, json, os, subprocess, sys, urllib.request
JOBS = []  # __JOBS__
MODEL = os.getenv("LTX_MODEL", "Lightricks/LTX-Video")
W, H, FRAMES, FPS, STEPS = 512, 896, 97, 24, 40   # 9:16, about 4 seconds

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers", "accelerate",
                "sentencepiece", "imageio", "imageio-ffmpeg"], check=True)
import torch
from PIL import Image, ImageOps
from diffusers import LTXImageToVideoPipeline
from diffusers.utils import export_to_video


def portrait(img):
    img = ImageOps.exif_transpose(img).convert("RGB")
    return ImageOps.fit(img, (W, H), Image.LANCZOS, centering=(0.5, 0.5))


def load_pipe(dtype):
    pipe = LTXImageToVideoPipeline.from_pretrained(MODEL, torch_dtype=dtype)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    return pipe


NEG = ("worst quality, blurry, jittery, shaky, distorted, warped walls, morphing furniture, objects changing, "
       "new objects, moving objects, people, animals, text, watermark")
dtype = torch.bfloat16
try:
    pipe = load_pipe(dtype)
except Exception as e:
    print("bf16 failed, trying fp16:", e)
    dtype = torch.float16
    pipe = load_pipe(dtype)

os.makedirs("/kaggle/working", exist_ok=True)
def load(job):
    if job.get("url"):
        req = urllib.request.Request(job["url"], headers={"User-Agent": "Mozilla/5.0"})
        return Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=60).read()))
    return Image.open(io.BytesIO(base64.b64decode(job["image"])))


for job in JOBS:
    try:
        img = portrait(load(job))
    except Exception as e:
        print("Skipping", job["index"], "- could not load photo:", e, flush=True)
        continue
    prompt = (f"{job['prompt']}. Real estate listing video of this exact room. Only the camera moves; every wall, "
              f"window, piece of furniture and object stays exactly the same, nothing appears, disappears or changes. "
              f"Photorealistic, natural light, sharp detail, steady smooth motion.")
    print("Generating", job["index"], "-", job["prompt"], flush=True)
    frames = pipe(image=img, prompt=prompt, negative_prompt=NEG, width=W, height=H, num_frames=FRAMES,
                  num_inference_steps=STEPS, guidance_scale=3.0,
                  generator=torch.Generator("cpu").manual_seed(42)).frames[0]
    export_to_video(frames, f"/kaggle/working/hero_{job['index']}.mp4", fps=FPS)
    torch.cuda.empty_cache()
print("done")
