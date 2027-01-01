"""Find real footage of each scene in other creators' videos, pick the exact moments, and keep credits.

Order of sources: the script's own links (yt-dlp, free) -> one small Instagram search via Apify if those are too few -> YouTube -> Wikimedia Commons photos -> branded text card.
A scene is never left empty.
"""
import json, subprocess, string, io, re
import requests
from PIL import Image, ImageDraw, ImageFont
from . import apify, clips, config, gemini, research

SAMPLE_EVERY = 2          # seconds between sampled frames
MAX_FRAMES_PER_VIDEO = 24
MAX_VIDEOS = 8
LETTERS = string.ascii_uppercase
ENOUGH_FREE = 6           # with this many videos from the script's "links", Apify isn't used at all
IG_RESULTS = 25           # Apify: one search of 25 results is about 6 cents of the free $5 a month
IG_MAX_USD = 0.08         # hard cap per search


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


def _apify_ig(word):
    """One small keyword search. Apify charges per result, so IG_RESULTS is what keeps the free monthly credit alive."""
    url = "https://api.apify.com/v2/acts/apify~instagram-hashtag-scraper/run-sync-get-dataset-items"
    try:
        r, head = apify.post(url, {"timeout": 240, "maxTotalChargeUsd": IG_MAX_USD},
                             {"hashtags": [word], "keywordSearch": True, "resultsType": "reels", "resultsLimit": IG_RESULTS}, 300)
        if head is None:
            return []
        items = r.json()
    except Exception as e:
        print("[footage] apify instagram failed:", e)
        return []
    if not isinstance(items, list):
        print(f"[footage] Apify gave nothing ({r.status_code}): {str(items)[:160]}", flush=True)
        return []
    print(f"[footage] Apify search for '{word}': {len(items)} results, about ${len(items) * 0.0026:.2f} of the free credit", flush=True)
    return items


GENERIC = {"fort", "palace", "park", "national", "the", "and", config.CITY_NAME.lower(), "gate", "mahal", "library",
           "museum", "desert", "city", "garden", "bazaar", "market", "university", "college"}
MATCH_WORDS = {}            # topic -> extra words (e.g. Urdu name), filled from the script


def _mentions(text, topic):
    t = (text or "").lower().replace("#", " ")
    extra = [w.lower() for w in MATCH_WORDS.get(topic, [])]
    if any(w in t or w.replace(" ", "") in t.replace(" ", "") for w in extra):
        return True
    words = [w for w in topic.lower().split() if len(w) > 2]
    joined = "".join(words)
    if words and (all(w in t for w in words) or joined in t.replace(" ", "")):
        return True
    # a distinctive word alone is enough ("Derawar" for Derawar Fort), but not generic ones like "mahal"
    key = [w for w in words if w not in GENERIC]
    return bool(key) and all(w in t for w in key)


OTHER_PLACES = config.OTHER_PLACES


def _only_topic(text, topic):
    """True if the caption doesn't also name other places (multi-place 'trip' reels show the wrong spots)."""
    t = (text or "").lower().replace("#", " ")
    tp = topic.lower()
    ok = [n for k, v in config.NEAR.items() if k in tp for n in v]
    others = [p for p in OTHER_PLACES if p not in tp and p.replace(" ", "") not in tp.replace(" ", "") and p not in ok]
    return not any(re.search(r"\b" + re.escape(p) + r"\b", t) for p in others)


def instagram_candidates(topic):
    """Backup when the free links are too few: Instagram reels by keyword (Apify finds them, the download is free)."""
    if not (config.APIFY_TOKENS and topic):
        return []
    items = _apify_ig(topic if config.CITY_NAME.lower() in topic.lower() else f"{topic} {config.CITY_NAME}")
    out, seen = [], set()
    for it in items:
        vid = it.get("shortCode") or it.get("id")
        if not it.get("videoUrl") or vid in seen:
            continue
        seen.add(vid)
        score = (it.get("videoViewCount") or it.get("videoPlayCount") or 0) + 20 * (it.get("likesCount") or 0)
        cap = (it.get("caption") or "") + " " + " ".join(it.get("hashtags") or [])
        if config.CITY_WORDS and not any(w in cap.lower() for w in config.CITY_WORDS):
            continue          # "sohan halwa" alone could be any city's
        if topic and not _mentions(cap, topic):
            continue          # only reels that are really about this place
        if topic and not _only_topic(cap, topic):
            continue          # skip "city trip" reels that show many places
        out.append({"platform": "instagram", "id": vid, "url": it.get("url"), "video_url": it["videoUrl"],
                    "title": (it.get("caption") or "")[:160], "creator": "@" + (it.get("ownerUsername") or "instagram"),
                    "hits": 1, "pop": score, "dur": it.get("videoDuration") or 0})
    # popular, longer reels first (more usable B-roll)
    out.sort(key=lambda c: -(c["pop"] + 2000 * min(c["dur"] or 0, 60)))
    return out


def link_candidates(links):
    """Clips we already know by their address (the script's "links"). Fetched without any paid
    service or login. What a site refuses that way is left alone."""
    out = []
    for u in list(dict.fromkeys(links)):
        r = _run(["yt-dlp", "--no-warnings", "-J", u], timeout=90)
        try:
            j = json.loads(r.stdout)
        except Exception:
            print(f"[footage] link refused without login: {u} ({(r.stderr or '').strip()[-160:]})", flush=True)
            continue
        posts = [e for e in (j or {}).get("entries") or [j] if e and (e.get("duration") or e.get("formats"))]
        if not posts:
            print(f"[footage] no video in {u}", flush=True)       # a photo post
        for e in posts[:3]:                                        # a post can hold several videos
            names = [str(x) for x in (e.get("uploader") if "tiktok" in u else None, e.get("channel"), e.get("uploader_id"), e.get("uploader"), j.get("channel"), j.get("uploader")) if x]
            who = next((x for x in names if not x.isdigit()), "creator")       # Facebook gives a number before the page's name
            out.append({"platform": (e.get("extractor_key") or "web").lower(), "id": e.get("id"), "url": u, "ytdlp": True,
                        "item": e.get("playlist_index"), "title": (e.get("description") or e.get("title") or "")[:160],
                        "creator": "@" + str(who).lstrip("@"), "hits": 1, "pop": 0,
                        "duration": e.get("duration") or 0, "dur": e.get("duration") or 0})
    print(f"[footage] {len(out)} of {len(links)} known links can be used", flush=True)
    return out


# ---------- 2. download ----------

def download(c, folder):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{c['platform']}_{re.sub(r'[^A-Za-z0-9_-]', '', str(c['id']))}.mp4"
    if dest.exists() and dest.stat().st_size > 50_000:
        return dest
    try:
        if c["platform"] == "youtube" or c.get("ytdlp"):
            # "height<=720" would give a tall reel at 360x640, so known links are sorted by their short side instead
            want = (["-S", "res:1080,vcodec:h264", "-f", "bv*/b"] if c.get("ytdlp") else
                    ["-f", "bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/b"])
            if c.get("item"):
                want += ["--playlist-items", str(c["item"])]
            r = _run(["yt-dlp", "--no-warnings"] + _yt_extra() + want + [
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


def contact_sheets(frames, cols=6, rows=6):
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
        sheet.save(buf, "JPEG", quality=82)
        sheets.append((buf.getvalue(), {f["label"] for f in batch}))
    return sheets


DESCRIBE_PROMPT = """These are contact sheets of frames from real videos about {topic}, CITY_NAME. Each frame has a yellow label (e.g. B017).
For EVERY labelled frame return a short factual description and flags. Be precise about place and camera view.
Return JSON {{"frames": [{{"label": str, "desc": str (max 12 words, e.g. "interior hall with chandeliers, red carpet"),
 "inside": bool, "night": bool, "people_close": bool (a person's face/body fills much of the frame),
 "text_overlay": bool (big burned-in text, logos or watermarks), "rotated": 0|90|270 (degrees clockwise the image must be turned to be upright),
 "subject_x": float 0..1 (horizontal position of the main subject), "quality": int 1..10 (sharp, well lit, beautiful)}}]}}"""

MATCH_PROMPT = """You are the footage editor for "PAGE_NAME" reels about {topic}.
Below: SCENES (what each needs) and FRAMES (descriptions of real footage). Choose frames for each scene.
Rules: must genuinely fit the scene; prefer quality >= 6, no people_close, no text_overlay; different scenes get different frames;
prefer variety (different videos). If a scene's exact need isn't available, pick the closest beautiful shot of {topic}
that still makes sense with the narration (e.g. any exterior for a general line) and set "exact": false.
Also return "general": up to 12 more beautiful, clean frames of {topic} usable as backup B-roll.
Return JSON {{"scenes": [{{"n": int, "picks": [{{"label": str, "exact": bool}}]}}], "general": [str]}}
Give 3-5 picks per scene, best first.
SCENES:
{scenes}
FRAMES:
{frames}"""

DESCRIBE_PROMPT = DESCRIBE_PROMPT.replace("CITY_NAME", config.CITY_NAME)
MATCH_PROMPT = MATCH_PROMPT.replace("PAGE_NAME", config.PAGE_NAME)


def describe_frames(sheets_with_labels, topic, budget_sec=600):
    import time
    out, t0 = {}, time.time()
    for i, (sheet, labels) in enumerate(sheets_with_labels):
        if time.time() - t0 > budget_sec:
            print(f"[footage] describe time budget used, continuing with {len(out)} frames", flush=True)
            break
        try:
            res = gemini.ask_json(DESCRIBE_PROMPT.format(topic=topic), images=[(sheet, "image/jpeg")],
                                  temperature=0.1, model=config.GEMINI_VISION_MODEL)
            for f in res.get("frames", []):
                if f.get("label") in labels:
                    out[f["label"]] = f
        except Exception as e:
            print(f"[footage] describe sheet {i} failed: {e!s:.200}", flush=True)
        print(f"[footage] described sheet {i + 1}/{len(sheets_with_labels)}", flush=True)
    return out


def heuristic_describe(frames):
    """No-AI backup: score frames by sharpness and exposure so a reel can still be made."""
    import numpy as np
    out = {}
    for f in frames:
        try:
            im = np.asarray(Image.open(f["path"]).convert("L"), dtype=np.float32)
        except Exception:
            continue
        lap = np.abs(im[1:-1, 1:-1] * 4 - im[:-2, 1:-1] - im[2:, 1:-1] - im[1:-1, :-2] - im[1:-1, 2:]).mean()
        mean = im.mean()
        q = min(10, lap / 2.5) * (1.0 if 45 < mean < 210 else 0.5)
        out[f["label"]] = {"label": f["label"], "desc": "footage of the place", "quality": round(q, 1),
                           "subject_x": 0.5, "rotated": 0}
    return out


def choose_moments(scenes, desc, topic):
    lines = []
    for lab, f in sorted(desc.items()):
        flags = [k for k in ("inside", "night", "people_close", "text_overlay") if f.get(k)]
        lines.append(f"{lab}: {f.get('desc','')} | q{f.get('quality', 5)} {' '.join(flags)}")
    sc = "\n".join(f"{s['n']}. {s['visual']}  — narration: {s['vo']}" for s in scenes)
    res = gemini.ask_json(MATCH_PROMPT.format(topic=topic, scenes=sc, frames="\n".join(lines)), temperature=0.2)
    picks = {int(x["n"]): [p["label"] for p in x.get("picks", []) if p.get("label") in desc] for x in res.get("scenes", [])}
    general = [l for l in res.get("general", []) if l in desc]
    return picks, general


# ---------- 4. fallbacks ----------

def commons_fallback(scene, folder, topic="", used_urls=None):
    folder.mkdir(parents=True, exist_ok=True)
    used_urls = used_urls if used_urls is not None else set()
    for q in [f"{scene['visual']} {config.CITY_NAME}", f"{topic} {config.CITY_NAME}", topic]:
        for img in research.commons_images(q, limit=8):
            if img.get("url") in used_urls:
                continue
            if not img.get("url"):
                continue
            try:
                data = requests.get(img["url"], timeout=60, headers=research.UA).content
                p = folder / f"commons_{scene['n']:02d}.jpg"
                Image.open(io.BytesIO(data)).convert("RGB").save(p, quality=92)
                used_urls.add(img["url"])
                return {"type": "image", "path": str(p),
                        "credit": {"platform": "wikimedia", "creator": img["author"], "url": img["page"],
                                   "license": img.get("license", "")}}
            except Exception:
                continue
    return None


# ---------- main ----------

def collect(script, workdir, max_videos=None):
    """Search, download and sample frames from candidate videos."""
    scenes = script["scenes"]
    max_videos = max_videos or 12
    queries = []
    for s in scenes:
        queries += s.get("search_queries", [])
    queries = list(dict.fromkeys(q for q in queries if q))[:8]

    topic_name = script.get("topic", "")
    MATCH_WORDS[topic_name] = script.get("match_words", [])
    known = link_candidates(script.get("links", []))
    ig = []
    if len(known) < ENOUGH_FREE:
        ig = instagram_candidates(topic_name)
        print(f"[footage] {len(ig)} Instagram reels really about '{topic_name}'", flush=True)
    cands = known + ig[:max_videos] + youtube_candidates(queries)[:MAX_VIDEOS]
    print(f"[footage] {len(cands)} candidate videos")
    vids, frames, pending = [], [], []
    yt_blocked = 0
    for c in cands:
        if c["platform"] == "youtube" and yt_blocked >= 2:
            pending.append(c)          # YouTube is blocking this server today; skip the rest quickly
            continue
        if len(vids) >= max_videos:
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
    return vids, frames, pending


def gather(script, workdir):
    scenes = script["scenes"]
    if use_library(script):
        return script
    if config.ONLY_APPROVED:
        raise SystemExit(f"[footage] STOPPED: no approved footage for '{script.get('topic')}' yet. Scout it first.")
    vids, frames, pending = collect(script, workdir)
    by_label = {f["label"]: f for f in frames}

    topic = script.get("topic") or "the place"
    picks, general, desc = {}, [], {}
    if frames:
        sheets = contact_sheets(frames)
        print(f"[footage] {len(vids)} videos downloaded, {len(frames)} frames, {len(sheets)} sheets")
        desc = describe_frames(sheets, topic)
        print(f"[footage] described {len(desc)} frames", flush=True)
        if desc:
            try:
                picks, general = choose_moments(scenes, desc, topic)
            except Exception as e:
                print(f"[footage] matching failed ({e!s:.120}); using best-quality shots", flush=True)
        if not desc or not picks:
            print("[footage] AI matching unavailable — ranking frames by sharpness and light", flush=True)
            h = heuristic_describe(frames)
            h.update({k: v for k, v in desc.items()})
            desc = {k: v for k, v in h.items()
                    if not (v.get("people_close") or v.get("text_overlay"))}
            ranked = sorted(desc, key=lambda l: -(desc[l].get("quality") or 0))
            # spread across videos: round-robin by video letter
            byv = {}
            for l in ranked:
                byv.setdefault(l[0], []).append(l)
            general = []
            while any(byv.values()):
                for k in list(byv):
                    if byv[k]:
                        general.append(byv[k].pop(0))
            general = general[:len(scenes) * 3]
    # rotation per video = most common rotation flag among its frames
    rot = {}
    for lab, f in desc.items():
        rot.setdefault(lab[0], []).append(int(f.get("rotated") or 0))
    rot = {k: max(set(v), key=v.count) for k, v in rot.items()}

    def shot_for(label):
        f = by_label[label]
        v = f["video"]
        d = desc.get(label, {})
        return {"type": "video", "path": v["path"], "t": max(0.0, f["t"] - 1.0), "src_dur": v["dur"],
                "focus_x": float(d.get("subject_x", 0.5) or 0.5), "rotate": rot.get(label[0], 0),
                "credit": {"platform": v["platform"], "creator": v["creator"], "url": v["url"],
                           "title": v.get("title", "")}}

    def ok(label):
        d = desc.get(label, {})
        if d.get("desc") == "footage of the place":      # backup picker: already ranked by quality
            return True
        if d.get("people_close") or (d.get("quality") or 6) < 5:
            return False
        return not d.get("text_overlay") or (d.get("quality") or 0) >= 6   # most reels have some text; allow good ones

    used, used_urls = set(), set()
    # backup pool: Gemini's general picks first, then every other clean frame ranked by quality,
    # spread across videos — so a scene without an exact match still gets real footage, never a card
    ranked = sorted((l for l in desc if ok(l)), key=lambda l: -(desc[l].get("quality") or 0))
    byv = {}
    for l in ranked:
        byv.setdefault(l[0], []).append(l)
    spread = []
    while any(byv.values()):
        for k in list(byv):
            if byv[k]:
                spread.append(byv[k].pop(0))
    pool = list(dict.fromkeys([l for l in general if ok(l)] + spread))
    per_video = {}            # max 3 scenes per creator video, for variety

    def take(l, scene_videos):
        v = l[0]
        if l in used or (per_video.get(v, 0) >= 3 and v not in scene_videos):
            return False
        used.add(l)
        if v not in scene_videos:
            per_video[v] = per_video.get(v, 0) + 1
            scene_videos.add(v)
        return True

    for s in scenes:
        sv = set()
        labs = [l for l in picks.get(s["n"], []) if ok(l)]
        shots = [shot_for(l) for l in labs[:4] if take(l, sv)]
        for l in list(pool):                         # backup B-roll of the same place
            if len(shots) >= 2:
                break
            if take(l, sv):
                pool.remove(l)
                shots.append(shot_for(l))
        if not shots:
            fb = commons_fallback(s, workdir / "img", topic, used_urls)
            shots = [fb] if fb else [{"type": "card"}]
        s["shots"] = shots
    script["pending_downloads"] = [{"url": c.get("url"), "creator": c.get("creator")} for c in pending]
    return script



# ---------- approved footage (kept only until the reel is finished, see clips.py) ----------

def _slug(t):
    return re.sub(r"[^a-z0-9]+", "-", (t or "").lower()).strip("-")


def library_dir(topic):
    return config.LIBRARY / _slug(topic)


def use_library(script):
    """If shots for this place were approved before, use them (no AI picking needed)."""
    fresh = None if config.ONLY_APPROVED else clips.fetch(_slug(script.get("topic", "")))         # fresh clips win
    d = fresh or library_dir(script.get("topic", ""))
    f = d / "library.json"
    if not f.exists():
        return False
    lib = json.loads(f.read_text())
    by_id = {c["id"]: c for c in lib["clips"]}
    if config.MIN_CLIP_SEC:
        for i, c in list(by_id.items()):
            if probe(d / c["file"])[0] < config.MIN_CLIP_SEC:
                print(f"[footage] {i} is shorter than {config.MIN_CLIP_SEC}s, not used", flush=True)
                del by_id[i]
        lib["general"] = [i for i in lib.get("general", []) if i in by_id]

    def shot(c):
        return {"type": c.get("type", "video"), "path": str(d / c["file"]), "t": float(c["t"]), "src_dur": float(c.get("src_dur", 9999)),
                "focus_x": float(c.get("focus_x", 0.5)), "rotate": int(c.get("rotate", 0)),
                "fit": c.get("fit", "fill"), "band": c.get("band"), "len": c.get("len"), "zoom": c.get("zoom"), "orig": c.get("orig"),
                **{k: c[k] for k in ("marks", "freeze", "shape", "melt", "frame", "focus_y", "focus", "focus_half", "zoom_half", "move", "close") if c.get(k) is not None},      # for the editing styles
                "credit": {"platform": c["platform"], "creator": c["creator"], "url": c["url"], **({"license": c["license"]} if c.get("license") else {})}}
    general = list(lib.get("general", []))
    gi = 0
    for sc in script["scenes"]:
        ids = [i for i in lib.get("scenes", {}).get(str(sc["n"]), []) if i in by_id]
        while len(ids) < 2 and general:
            ids.append(general[gi % len(general)])
            gi += 1
        sc["shots"] = [shot(by_id[i]) for i in ids] or [{"type": "card"}]
    script["pending_downloads"] = []
    print(f"[footage] using approved library for '{script.get('topic')}' ({len(by_id)} clips)", flush=True)
    return True


def scout(script, workdir, outdir):
    """Collect candidates and publish big contact sheets + sources so a human (or Claude) can approve shots."""
    import shutil
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "src").mkdir(exist_ok=True)
    vids, frames, pending = collect(script, workdir, max_videos=20)
    font = ImageFont.truetype(str(config.FONT_LATIN), 26)
    cols, rows, tw, th = 6, 3, 240, 426
    index = {}
    for k in range(0, len(frames), cols * rows):
        batch = frames[k:k + cols * rows]
        sheet = Image.new("RGB", (cols * tw, rows * (th + 34)), (18, 18, 18))
        d = ImageDraw.Draw(sheet)
        for j, fr in enumerate(batch):
            im = Image.open(fr["path"]).convert("RGB")
            im.thumbnail((tw, th))
            x, y = (j % cols) * tw, (j // cols) * (th + 34)
            sheet.paste(im, (x + (tw - im.width) // 2, y + 34 + (th - im.height) // 2))
            d.text((x + 8, y + 4), fr["label"], font=font, fill=(255, 225, 90))
            v = fr["video"]
            index[fr["label"]] = {"video": v["letter"], "t": round(fr["t"], 2), "creator": v["creator"],
                                  "url": v["url"], "platform": v["platform"], "src_dur": round(v["dur"], 2)}
        sheet.save(outdir / f"sheet_{k // (cols * rows):02d}.jpg", quality=80)
    for v in vids:
        dst = outdir / "src" / f"{v['letter']}.mp4"
        rate = int(85e6 * 8 / max(1, v["dur"]) / 1000)             # GitHub takes no file over 100 MB
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", v["path"], "-an", "-vf",
                        ("scale='min(1080,iw)':-2" if config.CITY == "bahawalpur" else
                         "scale='if(gt(iw,ih),-2,min(1080,iw))':'if(gt(iw,ih),min(1080,ih),-2)'"),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                        "-maxrate", f"{rate}k", "-bufsize", f"{rate}k",
                        str(dst)], timeout=600)
    (outdir / "index.json").write_text(json.dumps({"topic": script.get("topic"), "frames": index,
        "videos": {v["letter"]: {"creator": v["creator"], "url": v["url"], "platform": v["platform"], "title": v.get("title", "")} for v in vids}},
        ensure_ascii=False, indent=1))
    print(f"[scout] {len(vids)} videos, {len(frames)} frames -> {outdir}", flush=True)
