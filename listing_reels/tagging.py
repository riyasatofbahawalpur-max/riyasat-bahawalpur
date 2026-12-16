"""Gemini looks at the listing photos once and returns: room type, a short on-screen label,
a quality score, the best photo for the hook, a hook line and the order to show them in.
Uses the free Gemini key the daily reel already uses. Falls back to the photos as given."""
import io, os
from PIL import Image

ORDER = ["exterior", "entry", "living", "kitchen", "dining", "office", "bedroom", "primary bedroom",
         "bathroom", "primary bathroom", "laundry", "garage", "backyard", "pool", "view", "other"]

PROMPT = """You are a real estate video editor. These are {n} listing photos, numbered 1 to {n} in the order given.
For each photo return:
- "i": its number
- "room": one of {rooms}
- "label": an on-screen caption of 2 to 4 words naming what is visible, like "Quartz island kitchen",
  "Vaulted living room", "Primary suite", "Covered patio". Describe only what you can see in the photo.
  Never mention people, who the home suits, schools, safety or the neighbourhood (US Fair Housing rules).
  No claims you cannot see (no "new", "renovated", "luxury" unless plainly visible). Title case is not needed.
- "score": 1 to 10, how attractive and well lit the photo is for a social reel
- "keep": false for floor plans, maps, blurry shots, near-duplicates of a better photo, or empty utility spaces
- "fill_ok": true only if a taller version of this photo could be made by extending ONLY plain ceiling,
  plain wall, plain floor, open sky, or lawn at the top and bottom (no furniture, fixtures, windows,
  doors, rooflines or people would need to be invented)
Also return:
- "hook": the number of the single most striking INTERIOR photo, to open the reel
- "hook_line": a short scroll-stopping line of 3 to 6 words for the first 2 seconds, about that room,
  with no price and no address, e.g. "Wait for this kitchen", "This living room though"
Return JSON: {{"photos": [...], "hook": 0, "hook_line": ""}}"""


def _thumb(path, side=640):
    im = Image.open(path).convert("RGB")
    im.thumbnail((side, side))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


def tag(files):
    n = len(files)
    plain = {"photos": [{"i": k + 1, "room": "other", "label": "", "score": 5, "keep": True, "fill_ok": False}
                        for k in range(n)], "hook": 1, "hook_line": "", "source": "none"}
    if not os.getenv("GEMINI_API_KEY"):
        print("[tags] GEMINI_API_KEY not set, so no room labels or hook line")
        return plain
    try:
        from pipeline import gemini, config
        import time
        args = dict(images=[(_thumb(f), "image/jpeg") for f in files], temperature=0.3, model=config.GEMINI_VISION_MODEL)
        try:
            r = gemini.ask_json(PROMPT.format(n=n, rooms=", ".join(ORDER)), **args)
        except Exception as e:                       # Gemini busy: one more try a minute later
            print(f"[tags] Gemini busy ({e!s:.60}), trying again in 60s")
            time.sleep(60)
            r = gemini.ask_json(PROMPT.format(n=n, rooms=", ".join(ORDER)), **args)
        by = {int(p.get("i", 0)): p for p in r.get("photos", []) if isinstance(p, dict)}
        out = []
        for k in range(n):
            p = by.get(k + 1, {})
            room = str(p.get("room", "other")).lower()
            out.append({"i": k + 1, "room": room if room in ORDER else "other",
                        "label": " ".join(str(p.get("label", "")).split()[:5]),
                        "score": int(p.get("score", 5) or 5), "keep": bool(p.get("keep", True)),
                        "fill_ok": bool(p.get("fill_ok", False))})
        hook = int(r.get("hook") or 1)
        if not 1 <= hook <= n:
            hook = 1
        print(f"[tags] {', '.join(p['room'] for p in out)}; hook photo {hook}: {r.get('hook_line', '')!r}")
        return {"photos": out, "hook": hook, "hook_line": str(r.get("hook_line", ""))[:48], "source": "gemini"}
    except Exception as e:
        print(f"[tags] Gemini tagging failed ({e!s:.120}); using photos as given")
        return plain


def sequence(tags, max_shots):
    """Hook photo first, then the rest in walkthrough order (exterior, living, kitchen ... outdoor)."""
    ph = tags["photos"]
    hook = tags["hook"] - 1
    rest = [p for p in ph if p["i"] - 1 != hook and p["keep"]]
    if len(rest) < 4:                                   # too few kept: keep everything
        rest = [p for p in ph if p["i"] - 1 != hook]
    # drop the weakest when there are more photos than slots, then order by room
    rest = sorted(rest, key=lambda p: -p["score"])[: max(0, max_shots - 1)]
    rank = {r: k for k, r in enumerate(ORDER)}
    rest.sort(key=lambda p: (rank.get(p["room"], 99), p["i"]))
    return [hook] + [p["i"] - 1 for p in rest]
