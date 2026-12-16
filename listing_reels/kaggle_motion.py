"""Send hero photos to Kaggle (free GPU, ~30 h/week), wait for the AI motion clips, download them.
Needs KAGGLE_USERNAME and KAGGLE_KEY (Kaggle → Settings → API → Create New Token)."""
import base64, io, json, os, re, subprocess, time
from pathlib import Path
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
SLUG = "listing-hero-motion"


def _b64(path):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im.thumbnail((1400, 1400), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def kaggle(*args, check=True):
    r = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout + r.stderr


def _auth():
    """Accept either the old kaggle.json key or Kaggle's newer API token (starts with KG) in KAGGLE_KEY."""
    key = os.environ.get("KAGGLE_KEY", "").strip()
    if key.startswith("KG") and not os.environ.get("KAGGLE_API_TOKEN"):
        os.environ["KAGGLE_API_TOKEN"] = key
        os.environ.pop("KAGGLE_KEY", None)
    user = os.environ.get("KAGGLE_USERNAME", "").strip().lstrip("@").lower()
    if not user:
        out = kaggle("config", "view", check=False)
        m = re.search(r"username:\s*(\S+)", out)
        user = m.group(1) if m else ""
    if not user:
        raise RuntimeError("Kaggle username not found; add it as the KAGGLE_USERNAME secret")
    return user


def _explain(text):
    t = text.lower()
    if "too new" in t:
        return "Kaggle says the account is too new to run notebooks yet; it lifts this after a while (verifying your phone can help)."
    if "phone" in t or "verif" in t:
        return "Kaggle needs your phone verified before it lends a GPU (Kaggle > Settings > Phone verification)."
    if "401" in t or "unauthorized" in t or "invalid" in t:
        return "Kaggle didn't accept the key; check the KAGGLE_USERNAME and KAGGLE_KEY secrets."
    return ""


def run(jobs, outdir, wait_min=70, slug=SLUG):
    """jobs: {photo_index: (photo_path or https link, motion_prompt)} -> {photo_index: clip_path}. Never fails the reel."""
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    try:
        user = _auth()
    except Exception as e:
        print("[hero] AI motion skipped:", e, _explain(str(e)))
        return {}
    kdir = outdir / "kernel"; kdir.mkdir(exist_ok=True)
    payload = [{"index": k, "prompt": p, **({"url": f} if str(f).startswith("http") else {"image": _b64(f)})}
               for k, (f, p) in sorted(jobs.items())]
    code = (HERE / "kaggle" / "hero_motion.py").read_text().replace("JOBS = []  # __JOBS__", "JOBS = " + json.dumps(payload))
    (kdir / "hero_motion.py").write_text(code)
    (kdir / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/{slug}", "title": slug, "code_file": "hero_motion.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}))
    try:
        pushed = kaggle("kernels", "push", "-p", str(kdir)).strip()
        print("[hero] uploading to Kaggle:", pushed[-300:])
        if "error" in pushed.lower():
            raise RuntimeError(pushed[-300:])
        start = time.time()
        while time.time() - start < wait_min * 60:
            time.sleep(45)
            st = kaggle("kernels", "status", f"{user}/{slug}", check=False).lower()
            print(f"[hero] {int((time.time() - start) / 60)} min: {st.strip()[-120:]}")
            if "complete" in st:
                break
            if "error" in st or "cancel" in st:
                log = kaggle("kernels", "output", f"{user}/{slug}", "-p", str(outdir), check=False)
                print(log[-2000:])
                raise RuntimeError("Kaggle run failed; see its log on kaggle.com/code. " + st[-300:] + log[-300:])
        else:
            raise RuntimeError("Kaggle took too long")
        kaggle("kernels", "output", f"{user}/{slug}", "-p", str(outdir))
    except Exception as e:
        print("[hero] AI motion skipped, using camera moves instead:", e)
        why = _explain(str(e) + kaggle("kernels", "status", f"{user}/{slug}", check=False))
        if why:
            print("[hero] REASON:", why)
        return {}
    clips = {k: outdir / f"hero_{k}.mp4" for k in jobs if (outdir / f"hero_{k}.mp4").exists()}
    print(f"[hero] got {len(clips)} AI clip(s)")
    return clips
