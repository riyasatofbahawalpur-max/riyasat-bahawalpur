"""Find real footage of each scene in other creators' videos, pick the exact moments, and keep credits.

Order of sources: YouTube (yt-dlp) -> Instagram reels via Apify (if token) -> Wikimedia Commons photos -> branded text card.
A scene is never left empty.
"""
import json, subprocess, string, io, re
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont
from . import config, gemini, research

SAMPLE_EVERY = 2          # seconds between sampled frames
MAX_FRAMES_PER_VIDEO = 90
MAX_VIDEOS = 8
LETTERS = string.ascii_uppercase


def _run(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _yt_extra():
    """Optional: YouTube cookies (secret YT_COOKIES, Netscape cookies.txt text) if YouTube asks to sign in."""
    import os
    txt = os.getenv("YT_COOKIES", "").strip()
    if not txt:
        return []
    p = config.WORK / "yt_cookies.txt"
    p.write_text(txt + "\n")
    return ["--cookies", str(p)]


# ---------- 1. candidates ----------

def youtube_candidates(queries, per_query=6):
    found = {}
    for q in queries:
        r = _run(["yt-dlp", "--flat-playlist", "--no-warnings", "-J"] + _yt_extra() + [f"ytsearch{per_query}:{q}"], timeout=120)
        try:
            entries = json.loads(r.stdout).get("entries", [])
        except Exception:
            print(f"[footage] youtube search failed for '{q}': {r.stderr[-300:]}")
            continue
        for e in entries:
            dur = e.get("duration") or 0
            if not e.get("id") or not (15 <= dur <= 1800):
                continue
            c = found.setdefault(e["id"], {
                "platform": "youtube", "id": e["id"], "url": f"https://www.youtube.com/watch?v={e['id']}",
                "title": e.get("title", ""), "creator": e.get("channel") or e.get("uploader") or "YouTube creator",
                "duration": dur, "hits": 0})
            c["hits"] += 1
    return sorted(found.values(), key=lambda c: -c["hits"])


def _apify_ig(payload):
    url = ("https://api.apify.com/v2/acts/apify~instagram-hashtag-scraper/run-sync-get-dataset-items"
           f"?token={config.APIFY_TOKEN}&timeout=240")
    try:
        items = requests.post(url, json=payload, timeout=300).json()
        return items if isinstance(items, list) else []
    except Exception as e:
        print("[footage] apify instagram failed:", e)
        return []


def instagram_candidates(hashtags, keywords=(), per_tag=12):
    """Instagram reels by hashtag and by keyword search (Apify, no login needed)."""
    if not config.APIFY_TOKEN:
        return []
    items = []
    if hashtags:
        items += _apify_ig({"hashtags": hashtags[:3], "resultsType": "reels", "resultsLimit": per_tag})
    if keywords:
        items += _apify_ig({"hashtags": list(keywords)[:2], "keywordSearch": True,
                            "resultsType": "reels", "resultsLimit": per_tag})
    out, seen = [], set()
    for it in items:
        vid = it.get("shortCode") or it.get("id")
        if not it.get("videoUrl") or vid in seen:
            continue
        seen.add(vid)
        score = (it.get("videoViewCount") or it.get("videoPlayCount") or 0) + 20 * (it.get("likesCount") or 0)
        out.append({"platform": "instagram", "id": vid, "url": it.get("url"), "video_url": it["videoUrl"],
                    "title": (it.get("caption") or "")[:160], "creator": "@" + (it.get("ownerUsername") or "instagram"),
                    "hits": 1, "pop": score, "dur": it.get("videoDuration") or 0})
    # popular, longer reels first (more usable B-roll)
    out.sort(key=lambda c: -(c["pop"] + 2000 * min(c["dur"] or 0, 60)))
    return out


# ---------- 2. download ----------

def download(c, folder):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{c['platform']}_{re.sub(r'[^A-Za-z0-9_-]', '', str(c['id']))}.mp4"
    if dest.exists() and dest.stat().st_size > 50_000:
        return dest
    try:
        if c["platform"] == "youtube":
            r = _run(["yt-dlp", "--no-warnings"] + _yt_extra() + ["-f",
                      "bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/b",
                      "--download-sections", "*0-720", "--max-filesize", "300M",
                      "--remux-video", "mp4", "-o", str(dest), c["url"]], timeout=900)
            if r.returncode != 0:
                print(f"[footage] yt-dlp failed {c['url']}: {r.stderr[-400:]}")
        else:
            with requests.get(c["video_url"], stream=True, timeout=120) as resp:
                resp.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in resp.iter_content(1 << 16):
                        f.write(chunk)
    except Exception as e:
        print(f"[footage] download error {c.get('url')}: {e}")
    return dest if dest.exists() and dest.stat().st_size > 50_000 else None


def probe(path):
    r = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
              "stream=width,height:format=duration", "-of", "json", str(path)], timeout=60)
    j = json.loads(r.stdout or "{}")
    s = (j.get("streams") or [{}])[0]
    return float(j.get("format", {}).get("duration", 0)), s.get("width", 0), s.get("height", 0)


# ---------- 3. contact sheets ----------

def sample_frames(video, letter, folder):
    folder.mkdir(parents=True, exist_ok=True)
    dur, _, _ = probe(video)
    step = max(SAMPLE_EVERY, dur / MAX_FRAMES_PER_VIDEO)
    _run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-vf",
          f"fps=1/{step:.2f},scale=320:-2", "-q:v", "5", str(folder / f"{letter}_%04d.jpg")], timeout=600)
    frames = sorted(folder.glob(f"{letter}_*.jpg"))
    return [{"label": f"{letter}{i:03d}", "t": i * step + step / 2, "path": p} for i, p in enumerate(frames)]


def contact_sheets(frames, cols=5, rows=4):
    font = ImageFont.truetype(str(config.FONT_LATIN), 22)
    sheets = []
    for k in range(0, len(frames), cols * rows):
        batch = frames[k:k + cols * rows]
        tw, th = 320, 180
        sheet = Image.new("RGB", (cols * tw, rows * (th + 26)), (20, 20, 20))
        d = ImageDraw.Draw(sheet)
        for j, fr in enumerate(batch):
            im = Image.open(fr["path"]).convert("RGB")
            im.thumbnail((tw, th))
            x, y = (j % cols) * tw, (j // cols) * (th + 26)
            sheet.paste(im, (x + (tw - im.width) // 2, y + 26 + (th - im.height) // 2))
            d.text((x + 6, y + 2), fr["label"], font=font, fill=(255, 230, 120))
        buf = io.BytesIO()
        sheet.save(buf, "JPEG", quality=80)
        sheets.append(buf.getvalue())
    return sheets


PICK_PROMPT = """You are the footage editor for "Riyasat Bahawalpur" vertical reels.
The images are contact sheets of frames from real videos by other creators. Each frame has a yellow label (e.g. B017).
For each scene below, choose frames that show EXACTLY what the scene needs, in Bahawalpur.
Rules:
- Must clearly match the scene's visual (the right building/place/food). If unsure it is the right place, do not pick it.
- Avoid frames where a person talks to camera, frames with big burned-in text, logos/watermarks, black or blurry frames.
- Prefer steady, beautiful, well-lit shots. Use different frames for different scenes; do not reuse a frame.
- For each pick give focus_x (0..1): horizontal position of the main subject, used to crop to vertical.
- Score each pick 1-10 for (match x beauty). Only return picks scoring 6 or more.
Return JSON: {"scenes": [{"n": int, "picks": [{"label": str, "score": int, "focus_x": float, "why": str}]}]}
Give up to 5 picks per scene (different moments, ideally different videos), best first. Empty picks if nothing truly matches.
SCENES:
"""


def choose_moments(scenes, frames_by_label, sheets):
    desc = "\n".join(f"{s['n']}. {s['visual']}  (needs ~{s.get('audio_dur', 4):.0f}s)" for s in scenes)
    imgs = [(b, "image/jpeg") for b in sheets]
    res = gemini.ask_json(PICK_PROMPT + desc, images=imgs, temperature=0.2, model=config.GEMINI_VISION_MODEL)
    out = {}
    for sc in res.get("scenes", []):
        picks = [p for p in sc.get("picks", []) if p.get("label") in frames_by_label and (p.get("score") or 7) >= 6]
        out[int(sc["n"])] = picks
    return out


# ---------- 4. fallbacks ----------

def commons_fallback(scene, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for q in [scene["visual"]] + scene.get("search_queries", []):
        for img in research.commons_images(q + " Bahawalpur", limit=5):
            if not img.get("url"):
                continue
            try:
                data = requests.get(img["url"], timeout=60, headers=research.UA).content
                p = folder / f"commons_{scene['n']:02d}.jpg"
                Image.open(io.BytesIO(data)).convert("RGB").save(p, quality=92)
                return {"type": "image", "path": str(p),
                        "credit": {"platform": "wikimedia", "creator": img["author"], "url": img["page"],
                                   "license": img.get("license", "")}}
            except Exception:
                continue
    return None


# ---------- main ----------

def gather(script, workdir):
    scenes = script["scenes"]
    queries, tags = [], []
    for s in scenes:
        queries += s.get("search_queries", [])
        tags += s.get("instagram_hashtags", [])
    queries = list(dict.fromkeys(q for q in queries if q))[:8]
    tags = list(dict.fromkeys(t.strip("#").replace(" ", "") for t in tags if t))[:3]

    kw = [script.get("topic", "") + " Bahawalpur"] if script.get("topic") else []
    cands = instagram_candidates(tags, kw)[:10] + youtube_candidates(queries)[:MAX_VIDEOS]
    print(f"[footage] {len(cands)} candidate videos")
    vids, frames, pending = [], [], []
    yt_blocked = 0
    for c in cands:
        if c["platform"] == "youtube" and yt_blocked >= 2:
            pending.append(c)          # YouTube is blocking this server today; skip the rest quickly
            continue
        if len(vids) >= 12:
            break
        path = download(c, workdir / "src")
        if not path:
            pending.append(c)
            if c["platform"] == "youtube":
                yt_blocked += 1
            continue
        letter = LETTERS[len(vids)]
        c.update({"path": str(path), "letter": letter})
        c["dur"], c["w"], c["h"] = probe(path)
        vids.append(c)
        frames += [dict(f, video=c) for f in sample_frames(path, letter, workdir / "frames")]
    by_label = {f["label"]: f for f in frames}

    picks = {}
    if frames:
        sheets = contact_sheets(frames)
        print(f"[footage] {len(vids)} videos downloaded, {len(frames)} frames, {len(sheets)} sheets")
        picks = choose_moments(scenes, by_label, sheets)

    used = set()
    for s in scenes:
        shots = []
        for p in picks.get(s["n"], []):
            f = by_label[p["label"]]
            if p["label"] in used:
                continue
            used.add(p["label"])
            v = f["video"]
            shots.append({"type": "video", "path": v["path"], "t": max(0.0, f["t"] - 1.0),
                          "src_dur": v["dur"], "focus_x": float(p.get("focus_x", 0.5) or 0.5),
                          "credit": {"platform": v["platform"], "creator": v["creator"], "url": v["url"],
                                     "title": v.get("title", "")}})
        if not shots:
            fb = commons_fallback(s, workdir / "img")
            shots = [fb] if fb else [{"type": "card"}]
        s["shots"] = shots   # renderer uses the first 1-2; QA can rotate to the next ones
    script["pending_downloads"] = [{"url": c.get("url"), "creator": c.get("creator")} for c in pending]
    return script
