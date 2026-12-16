"""Make a wide listing photo portrait (9:16) without changing the property.

1. Keep the middle of the photo at full height (about 56% of a 3:2 photo's width).
2. Ask Gemini's image model (Nano Banana) to fill ONLY the empty bands above and below
   with plain ceiling, wall, floor, sky or lawn.
3. Paste the original pixels back over the real part, so the property itself is never altered.
4. Ask Gemini to check that the added bands are plain. If not, or if the image model is busy,
   not on the free tier, or over its free limit, use the plain photo with a pan instead.

Only free-tier calls: if Google answers that the free tier has no quota for the image model, the
step switches itself off for the rest of the run and says so in info.json. It never retries on a paid model.
"""
import io, os
from PIL import Image, ImageFilter
import numpy as np

CW, CH = 1152, 2048          # 9:16 canvas
BAND = 0.67                  # share of the canvas height that is the real photo
MODELS = [m for m in [os.getenv("GEMINI_IMAGE_MODEL"), "gemini-2.5-flash-image", "gemini-3.1-flash-image"] if m]
MAX_FILLS = int(os.getenv("LISTING_FILL_MAX", "8"))

state = {"off": "", "used": 0, "model": "", "dead": set()}

PROMPT = ("This is a real estate listing photo placed in the middle of a tall 9:16 canvas. The flat grey "
          "bands above and below it are empty. Fill ONLY the grey bands by naturally continuing what is at "
          "the photo's top edge (ceiling, plain wall, sky) and bottom edge (floor, rug, lawn, driveway). "
          "Do not change, move, restyle, relight or recolour anything in the photo. Do not add any new "
          "furniture, decor, fixtures, lights, windows, doors, rooflines, plants, people or text. "
          "Keep the same perspective, lens and lighting. Output the full 9:16 image.")

CHECK = ("The top {p}% and bottom {p}% of this real estate photo were added by AI; the middle is the real photo. "
         "Look closely at the added top and bottom areas. Answer JSON {{\"ok\": true/false, \"why\": \"\"}}. "
         "ok is true ONLY if those areas show nothing but a plain, believable continuation of ceiling, wall, "
         "floor, sky, ground or lawn, with no new or warped objects, furniture, fixtures, lights, vents, windows, "
         "doors, rooflines, plants, people, text, smears or visible seams.")


def needs_fill(im):
    return im.size[0] / im.size[1] > (CW / (CH * BAND)) * 1.02


def _layout(im):
    bh = round(CH * BAND)
    s = bh / im.size[1]
    sw = round(im.size[0] * s)
    band = im.resize((sw, bh), Image.LANCZOS)
    x = (sw - CW) // 2
    band = band.crop((x, 0, x + CW, bh))
    y0 = (CH - bh) // 2
    return band, y0


def _quota_free_off(msg):
    m = msg.lower()
    return ("limit: 0" in m or "free_tier" in m or "free tier" in m or "billing" in m
            or "permission_denied" in m or "quota" in m)


def _generate(canvas):
    from pipeline import gemini
    from google.genai import types
    buf = io.BytesIO(); canvas.save(buf, "JPEG", quality=92)
    try:
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE"],
                                          image_config=types.ImageConfig(aspect_ratio="9:16"))
    except Exception:
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE"])
    import time
    tries = [m for m in MODELS for _ in (0, 1)]          # each model may get one wait-and-retry on a per-minute limit
    waited = set()
    for m in tries:
        if m in state["dead"]:
            continue
        try:
            r = gemini.client().models.generate_content(
                model=m, contents=[PROMPT, types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")], config=cfg)
            for part in (r.candidates[0].content.parts or []):
                if getattr(part, "inline_data", None) and part.inline_data.data:
                    state["model"] = m
                    return Image.open(io.BytesIO(part.inline_data.data)).convert("RGB")
            return None                                    # answered with text only
        except Exception as e:
            msg = str(e)
            if "NOT_FOUND" in msg or "not found" in msg.lower():
                state["dead"].add(m); continue
            if ("PerMinute" in msg or "per minute" in msg.lower()) and "limit: 0" not in msg and m not in waited:
                waited.add(m); print(f"[portrait] {m} per-minute limit, waiting 45s"); time.sleep(45); continue
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "403" in msg or _quota_free_off(msg):
                state["off"] = f"{m}: no free-tier quota left or not on the free tier ({msg[:140]})"
                print(f"[portrait] stopping AI fill: {state['off']}")
                return None
            print(f"[portrait] {m} failed: {msg[:160]}")
            return None
    state["off"] = state["off"] or "no image model available on this key"
    return None


def _aligned(gen, band, y0):
    """The model must not have moved the photo. Compare the middle of its output with the original."""
    a = np.asarray(gen.crop((0, y0, CW, y0 + band.size[1])).convert("L").resize((96, 96)), dtype=float)
    b = np.asarray(band.convert("L").resize((96, 96)), dtype=float)
    return float(np.mean(np.abs(a - b)))


def _check(img):
    from pipeline import gemini, config
    b = io.BytesIO(); img.resize((576, 1024)).save(b, "JPEG", quality=85)
    p = round((1 - BAND) / 2 * 100)
    r = gemini.ask_json(CHECK.format(p=p), images=[(b.getvalue(), "image/jpeg")], temperature=0.0,
                        model=config.GEMINI_VISION_MODEL)
    return bool(r.get("ok")), str(r.get("why", ""))[:120]


def make_portrait(im, allowed=True):
    """Returns (image, note). image is a 9:16 PIL image, or None when the photo should be panned instead."""
    if not needs_fill(im):
        return None, "already tall enough"
    if not os.getenv("GEMINI_API_KEY"):
        return None, "no Gemini key"
    if not allowed:
        return None, "Gemini said the edges are not plain, so no AI fill"
    if state["off"]:
        return None, "AI fill off: " + state["off"][:80]
    if state["used"] >= MAX_FILLS:
        return None, f"AI fill limit of {MAX_FILLS} photos per reel reached"
    band, y0 = _layout(im)
    canvas = Image.new("RGB", (CW, CH), (128, 128, 128))
    canvas.paste(band, (0, y0))
    state["used"] += 1
    gen = _generate(canvas)
    if gen is None:
        return None, "image model gave no picture" if not state["off"] else "AI fill off: " + state["off"][:80]
    gen = gen.resize((CW, CH), Image.LANCZOS)
    diff = _aligned(gen, band, y0)
    if diff > 22:
        return None, f"AI moved the photo (difference {diff:.0f}), used a pan instead"
    # real pixels back on top, with a soft 36 px blend into the added bands
    mask = Image.new("L", band.size, 255)
    ramp = 36
    arr = np.asarray(mask, dtype=np.uint8).copy()
    for k in range(ramp):
        v = int(255 * (k + 1) / (ramp + 1))
        arr[k, :] = np.minimum(arr[k, :], v)
        arr[-1 - k, :] = np.minimum(arr[-1 - k, :], v)
    out = gen.copy()
    out.paste(band, (0, y0), Image.fromarray(arr))
    try:
        ok, why = _check(out)
    except Exception as e:
        return None, f"could not check the AI fill ({e!s:.60}), used a pan instead"
    if not ok:
        return None, f"AI fill added something ({why}), used a pan instead"
    return out, f"AI filled top and bottom with {state['model']}"
