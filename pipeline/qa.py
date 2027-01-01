"""Quality checks: technical (ffmpeg) + layout/fonts (from the renderer) + visual review (Gemini looks at frames)."""
import json, os, re, subprocess, io
from pathlib import Path
from PIL import Image
from . import config, gemini

C = config


def _ff(args, timeout=300):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True,
                          timeout=timeout).stderr


def technical(video):
    issues = []
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                         "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", str(video)],
                        capture_output=True, text=True)
    j = json.loads(pr.stdout or "{}")
    streams = j.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float(j.get("format", {}).get("duration", 0))
    if (v.get("width"), v.get("height")) != (C.W, C.H):
        issues.append(f"resolution is {v.get('width')}x{v.get('height')}, expected {C.W}x{C.H}")
    if not a:
        issues.append("no audio track")
    if not 20 <= dur <= 80:
        issues.append(f"length {dur:.1f}s outside 20–80s")
    log = _ff(["-i", str(video), "-vf", "blackdetect=d=0.3:pix_th=0.08", "-an", "-f", "null", "-"])
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)
    for s, e in blacks:
        issues.append(f"black frames {float(s):.1f}s–{float(e):.1f}s")
    vol = _ff(["-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-"])
    m = re.search(r"mean_volume: (-?[\d.]+) dB", vol)
    mean = float(m.group(1)) if m else -99
    if mean < -32:
        issues.append(f"audio too quiet (mean {mean} dB)")
    return {"duration": dur, "mean_volume_db": mean, "issues": issues}


def layout(scene):
    """Every text box inside the safe zone; headline and subtitle never overlap; credit present."""
    issues = []
    s = C.SAFE
    boxes = scene.get("boxes", [])
    for name, (x0, y0, x1, y1) in boxes:
        if x0 < s["left"] - 1 or y0 < s["top"] - 1 or x1 > s["right"] + 1 or y1 > s["bottom"] + 1:
            issues.append(f"{name} goes outside the safe area")
    d = dict(boxes)
    if "headline" in d and "subtitle" in d:
        a, b = d["headline"], d["subtitle"]
        if not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]):
            issues.append("headline overlaps subtitle")
    used_creator = any(sh.get("type") in ("video", "image") for sh in scene.get("shots", [])[:1])
    if used_creator and "credit" not in d:
        issues.append("creator footage used but credit label missing")
    return issues


def shots(scene):
    """Guard for the late credit problem: the shots fill the scene exactly, and no clip is asked for more than it has."""
    used = scene.get("used") or []
    if not used:
        return []
    issues = []
    shown = sum(u.get("shown", u["dur"]) for u in used)                 # a slowed shot is on screen longer than the clip it uses
    if abs(shown - scene["dur"]) > 0.05:
        issues.append(f"shots cover {shown:.2f}s of a {scene['dur']:.2f}s scene")
    for i, u in enumerate(used, 1):
        if u["dur"] > u.get("room", 9999) + 0.01:
            issues.append(f"shot {i} needs {u['dur']:.2f}s but its clip has {u['room']:.2f}s, so a credit would show late")
    return issues


def frame_at(video, t):
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                          "-vf", "scale=540:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                         capture_output=True).stdout
    return out


VISUAL_PROMPT = f"""You are the QA editor for "{config.PAGE_NAME}" reels (brand: {config.BRAND_NOTE}).
For each numbered frame, check against its scene:
1. footage_match: does the footage really show what the scene describes (right place/thing)?
2. text_ok: is all on-screen Urdu text readable, correctly joined (not broken letters or boxes), not cut off, not covering the main subject badly?
3. clean: footage is upright (not sideways or upside down), no other page's big logo/watermark, no person talking to camera filling the frame, not blurry/dark.
Return JSON {{"scenes":[{{"n":int,"footage_match":bool,"text_ok":bool,"clean":bool,"notes":str}}]}}
SCENES:
"""


def visual(script):
    imgs, desc = [], []
    for sc in script["scenes"]:
        data = frame_at(sc["file"], sc["dur"] * 0.55)
        if data:
            imgs.append((data, "image/jpeg"))
            desc.append(f"frame {len(imgs)} = scene {sc['n']}: {sc['visual']} | headline: {sc.get('on_screen','')}")
    try:
        res = gemini.ask_json(VISUAL_PROMPT + "\n".join(desc), images=imgs, temperature=0.1,
                              model=config.GEMINI_VISION_MODEL)
        return {int(s["n"]): s for s in res.get("scenes", [])}
    except Exception as e:
        print("[qa] visual review unavailable:", e)
        return {}


def words(script, audio):
    """Nobody hears a hand-made recording before the reel is made: have it written down, without showing the script, and compare."""
    import difflib
    ask = lambda f: gemini.ask_json(
        'Listen to this Urdu narration. Write down exactly what is said, word for word, in Urdu letters (the Arabic alphabet, never Devanagari), '
        'with every number and year in words as it is spoken, never in digits. Do not correct or complete anything. Reply in JSON: '
        '{"text": "...", "flaws": ["anything wrong in the reading, such as a word cut off, repeated, garbled or read in another language, with its second"]}',
        images=[(open(f, "rb").read(), "audio/mpeg")], temperature=0.0)
    try:
        got = ask(audio)
    except Exception as e:
        print("[qa] the words were not checked:", e)
        return {"checked": False}
    if len(re.findall(r"[\u0600-\u06ff]", got.get("text", ""))) < 40:           # it answered in other letters: read this one yourself
        print("[qa] the recording was written down in other letters, so read it against the script:", got.get("text", ""))
        return {"checked": False, "flaws": got.get("flaws") or [], "heard": got.get("text", "")}
    norm = lambda t: re.sub(r"[^\w\s]", " ", re.sub(r"[\u064b-\u0652\u0670]", "", t).replace("ي", "ی").replace("ك", "ک").replace("ئ", "ی")).split()
    a, b = norm(" ".join(s["vo"] for s in script["scenes"])), norm(got.get("text", ""))
    of = [s for s in script["scenes"] for _ in norm(s["vo"])]                     # which scene each word belongs to
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    diff = [f"{' '.join(a[i:j]) or '-'} -> {' '.join(b[k:n]) or '-'}" for op, i, j, k, n in m.get_opcodes() if op != "equal"]
    again = {}
    for sc in {id(s): s for op, i, j, k, n in m.get_opcodes() if op != "equal" for s in of[i:max(j, i + 1)]}.values():
        if len(again) < 5 and sc.get("audio") and os.path.exists(sc["audio"]):    # listen once more, to that scene alone
            try:
                again[str(sc["n"])] = ask(sc["audio"]).get("text", "")
            except Exception:
                break
    return {"checked": True, "same": round(m.ratio(), 3), "different": diff, "flaws": got.get("flaws") or [], "heard": got.get("text", ""), "again": again}


def contact_sheet(script, path):
    """One image with a frame from every scene: handy for a quick human glance."""
    thumbs = []
    for sc in script["scenes"]:
        data = frame_at(sc["file"], sc["dur"] * 0.55)
        if data:
            thumbs.append(Image.open(io.BytesIO(data)).convert("RGB").resize((270, 480)))
    if not thumbs:
        return None
    cols = min(4, len(thumbs))
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 280 + 10, rows * 490 + 10), (240, 235, 225))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (10 + (i % cols) * 280, 10 + (i // cols) * 490))
    sheet.save(path, quality=88)
    return path
