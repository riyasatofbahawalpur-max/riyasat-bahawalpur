"""Listing reel maker: address in, finished 9:16 listing reel out.

  python -m listing_reels.make_reel --address "18 Zelma Dr, Greenville, SC 29617"
  python -m listing_reels.make_reel --photo-urls "https://... https://..." --price 480000 --beds 4 --baths 3
  python -m listing_reels.make_reel --photos-dir my_photos/

Hero AI motion: --hero "1: ceiling fan slowly spinning; 4: pendant lights switch on"
(needs KAGGLE_USERNAME and KAGGLE_KEY; runs a free open-source image-to-video model on Kaggle's GPU).
"""
import argparse, json, os, re, shutil, time
from pathlib import Path
from PIL import Image
from . import photos as P, render as R, music as M, tagging as T, portrait as PT, beats as B, reel as RV, voice as V, cinematic as CI

ROOT = Path(__file__).resolve().parent.parent


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "listing"


def parse_hero(text):
    """'1: fan spinning; 4: lights on' -> {0: 'fan spinning', 3: 'lights on'} (photo numbers start at 1)."""
    out = {}
    for part in re.split(r"[;\n]+", text or ""):
        m = re.match(r"\s*(\d+)\s*[:=-]\s*(.+)", part)
        if m:
            out[int(m.group(1)) - 1] = m.group(2).strip()
    return out


def caption(f, agent):
    lines = []
    head = " · ".join(x for x in [R.money(f.get("price")), R.facts_line(f)] if x)
    if head: lines.append(head)
    if f.get("street"): lines.append(f"📍 {f['street']}" + (f", {f['city_line']}" if f.get("city_line") else ""))
    lines.append("")
    lines.append(agent.get("cta") or "Message me to schedule a private tour.")
    if agent.get("name"): lines.append(f"{agent['name']}" + (f" | {agent['line']}" if agent.get("line") else ""))
    if agent.get("brokerage"): lines.append(agent["brokerage"])
    city = (f.get("city_line") or "").split(",")[0].replace(" ", "")
    tags = ["#realestate", "#justlisted", "#hometour", "#househunting", "#dreamhome"] + ([f"#{city}realestate"] if city else [])
    lines += ["", " ".join(tags)]
    return "\n".join(lines)


CAMERA_ONLY = "Slow smooth camera push-in"


def detail_box(im, k):
    """A tighter 9:16 piece of a photo (left or right part) for an extra detail shot."""
    iw, ih = im.size
    h = ih * 0.74
    w = h * 9 / 16
    cx = iw * (0.3 if k % 2 == 0 else 0.7)
    cx = min(max(cx, w / 2), iw - w / 2)
    cy = ih * 0.52
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--address", default="")
    ap.add_argument("--photo-urls", default="")
    ap.add_argument("--photos-dir", default="")
    ap.add_argument("--max-photos", type=int, default=14)
    ap.add_argument("--hero", default="", help='AI motion shots, e.g. "2: slow push in; 5: slow pan". Empty = best 2 rooms')
    ap.add_argument("--price", default=""); ap.add_argument("--beds", default=""); ap.add_argument("--baths", default="")
    ap.add_argument("--sqft", default=""); ap.add_argument("--street", default=""); ap.add_argument("--city-line", default="")
    ap.add_argument("--agent", default="", help="Name | phone or email | brokerage | listing courtesy of (optional)")
    ap.add_argument("--agent-name", default=""); ap.add_argument("--agent-line", default=""); ap.add_argument("--brokerage", default="")
    ap.add_argument("--details", default="", help="price | beds | baths | sqft | street | city, state zip")
    ap.add_argument("--cta", default="")
    ap.add_argument("--courtesy", default="", help="listing brokerage, shown small on the end card")
    ap.add_argument("--ai-fill", default="yes", help="yes = Nano Banana portrait fill (free tier only), no = pans only")
    ap.add_argument("--voice-sample", default="", help="link to the agent's own 10-20 s recording")
    ap.add_argument("--voice-consent", default="no")
    ap.add_argument("--voice-script", default="")
    ap.add_argument("--style", default="beat", help="beat (default), cinematic (slow luxury edit) or classic (the first version)")
    ap.add_argument("--out", default=str(ROOT / "output" / "listing"))
    a = ap.parse_args()

    work = ROOT / "work" / "listing"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    facts, files = {}, []
    if a.photos_dir:
        files = P.from_folder(a.photos_dir)
    elif P.split_list(a.photo_urls):
        files = P.download(P.split_list(a.photo_urls), work / "photos")
    elif a.address:
        tok = os.getenv("APIFY_TOKEN", "")
        if not tok:
            raise SystemExit("An address needs APIFY_TOKEN (repo secret). Or pass photo links instead.")
        facts, urls = P.from_zillow(a.address, tok)
        print(f"[photos] Zillow: {len(urls)} photos for {facts['street']}")
        files = P.download(urls if a.style == "cinematic" else urls[: a.max_photos + 6], work / "photos")
    if not files:
        raise SystemExit("No photos found.")
    if a.style != "cinematic":                     # the cinematic edit looks at every photo
        files = files[: a.max_photos + 6]
    print(f"[photos] using {len(files)} photos")
    if a.details:
        keys = ["price", "beds", "baths", "sqft", "street", "city_line"]
        for k, v in zip(keys, [x.strip() for x in a.details.split("|")]):
            if v and not getattr(a, k): setattr(a, k, v.replace("$", "").replace(",", "") if k in ("price", "sqft") else v)
    for k in ["price", "beds", "baths", "sqft", "street", "city_line"]:     # typed values win over Zillow's
        v = getattr(a, k)
        if v: facts[k] = v
    if a.courtesy:
        facts["courtesy"] = a.courtesy
    if not facts.get("street") and a.address:
        parts = [x.strip() for x in a.address.split(",")]
        facts["street"], facts["city_line"] = parts[0], ", ".join(parts[1:])
    ag = [x.strip() for x in a.agent.split("|")] + ["", "", "", ""]
    if ag[3] and not a.courtesy:
        facts["courtesy"] = ag[3]
    if facts.get("brokerage") and not facts.get("courtesy"):
        facts["courtesy"] = facts["brokerage"]
    agent = {"name": a.agent_name or ag[0], "line": a.agent_line or ag[1], "brokerage": a.brokerage or ag[2],
             "cta": a.cta.strip() or 'Comment "TOUR" for a private showing'}

    if a.style == "cinematic":
        tags = T.tag(files)
        name = slug(facts.get("street") or a.address or "listing") + "-" + time.strftime("%Y%m%d-%H%M")
        outdir = Path(a.out) / name
        tracks = [p for p in M.HERE.glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".aac"}]
        reel, secs, extra = CI.render(files, tags, facts, agent, agent["cta"], outdir / "reel.mp4", work,
                                      music=tracks[0] if tracks else None)
        info = {"facts": facts, "style": "cinematic", "seconds": round(secs, 1), "tags": tags, **extra}
    elif a.style == "classic":
        images = [R.load(p) for p in files[: a.max_photos]]
        name = slug(facts.get("street") or a.address or "listing") + "-" + time.strftime("%Y%m%d-%H%M")
        outdir = Path(a.out) / name
        track = M.pick(work, len(images) * (R.SHOT_SEC - R.FADE_SEC) + R.END_SEC, seed=len(name))
        reel, secs = R.render(images, facts, agent, track, outdir / "reel.mp4", {})
        info = {"facts": facts, "style": "classic", "seconds": round(secs, 1)}
    else:
        # 1. Gemini looks at the photos: rooms, labels, best hook room, order
        tags = T.tag(files)
        order = T.sequence(tags, a.max_photos)
        ph = {p["i"] - 1: p for p in tags["photos"]}
        images = {k: R.load(files[k]) for k in order}

        # 2. Portrait: Nano Banana fills plain ceiling/floor (free tier only), otherwise the photo pans
        fill_notes, filled = {}, {}
        for k in order:
            if a.ai_fill.lower() in ("yes", "y", "true", "1"):
                img, note = PT.make_portrait(images[k], allowed=ph[k]["fill_ok"])
            else:
                img, note = None, "AI fill switched off for this run"
            fill_notes[k + 1] = note
            if img is not None:
                filled[k] = img
                img.save(work / f"filled_{k + 1}.jpg", quality=92)
            print(f"[portrait] photo {k + 1}: {note}")

        # 3. Optional AI motion on 1-2 hero rooms (Kaggle free GPU), camera moves only
        hero = {k: v for k, v in parse_hero(a.hero).items() if k in images}
        if not hero:
            best = sorted([k for k in order if ph[k]["room"] not in ("exterior", "other")], key=lambda k: -ph[k]["score"])[:2]
            hero = {k: CAMERA_ONLY for k in best}
        clips = {}
        if os.getenv("KAGGLE_USERNAME") and os.getenv("KAGGLE_KEY"):
            from . import kaggle_motion
            jobs = {k: ((work / f"filled_{k + 1}.jpg") if k in filled else files[k], v) for k, v in hero.items()}
            clips = kaggle_motion.run(jobs, work / "hero")
        else:
            print("[hero] Kaggle keys not set, so hero rooms use camera moves instead of AI motion")

        # 4. Shots: hook first, then the walkthrough; extra detail shots when there are few photos
        wide_moves, tall_moves = ["pan_lr", "push_in", "pan_rl", "pull_out"], ["tilt_up", "push_in", "tilt_down", "pull_out"]
        shots, wi, ti = [], 0, 0
        for n, k in enumerate(order):
            src = filled.get(k, images[k])
            if n == 0:
                mv = "push_in"
            elif k in filled or src.size[0] / src.size[1] < 0.75:
                mv = tall_moves[ti % 4]; ti += 1
            else:
                mv = wide_moves[wi % 4]; wi += 1
            shots.append(RV.Shot(src, mv, ph[k]["label"], clip=clips.get(k), kind="ai_clip" if k in clips else
                                 ("ai_fill" if k in filled else "photo"), score=ph[k]["score"]))
        parent = list(order)                    # which photo each shot comes from
        extra = sorted([k for k in order[1:] if k not in filled and images[k].size[0] / images[k].size[1] > 1.2],
                       key=lambda k: -ph[k]["score"])
        d = 0
        while len(shots) < 8 and extra and d < 2 * len(extra):
            k = extra[d % len(extra)]
            pos = len(parent) - parent[::-1].index(k)   # right after the last shot of that photo
            shots.insert(pos, RV.Shot(images[k], "push_in" if d % 2 else "pull_out", "",
                                      crop=detail_box(images[k], d), kind="detail", score=ph[k]["score"] - 3))
            parent.insert(pos, k)
            d += 1

        # 5. Music and its beats
        name = slug(facts.get("street") or a.address or "listing") + "-" + time.strftime("%Y%m%d-%H%M")
        outdir = Path(a.out) / name
        track = M.pick(work, 40, seed=len(name))
        beats, offset, bpm = B.grid(track, 40)
        hook_b, counts, end_b, per = RV.plan(len(shots) - 1, beats, lambda j: bool(shots[j + 1].clip),
                                           [s.score for s in shots[1:]])
        est = (hook_b + sum(counts) + end_b) * per

        # 6. Optional cloned voiceover, only with the agent's own recording and the consent box ticked
        rooms = [ph[k]["label"] or ph[k]["room"] for k in order]
        vpath, vrec = V.make(a.voice_sample.strip(), a.voice_consent.lower() in ("yes", "true", "1"), a.voice_script.strip(),
                             rooms, facts, agent["cta"], est, work, agent.get("name", ""))

        # 7. Captions for the voiceover (3-4 words at a time, spread over the spoken length)
        caps = []
        if vpath and vrec.get("script"):
            words = vrec["script"].split()
            chunks = [" ".join(words[j:j + 4]) for j in range(0, len(words), 4)]
            span = min(vrec.get("seconds", est - 2), est - 1.2)
            t0, step = 0.7, span / max(1, len(chunks))
            caps = [(t0 + j * step, t0 + (j + 1) * step, c) for j, c in enumerate(chunks)]

        # 8. Render
        reel, secs, timeline = RV.render(shots, facts, agent, agent["cta"], track, offset, beats, outdir / "reel.mp4",
                                         hook_line=tags.get("hook_line", ""), voice=vpath, captions=caps)
        info = {"facts": facts, "style": "beat", "seconds": round(secs, 1), "bpm": round(bpm),
                "music": Path(track).name, "tags": tags, "order": [k + 1 for k in order],
                "portrait": fill_notes, "ai_fill_model": PT.state["model"], "ai_fill_stopped": PT.state["off"],
                "ai_fill_calls": PT.state["used"], "hero_clips": sorted(k + 1 for k in clips),
                "voice": vrec, "timeline": timeline}
    for f in sorted(work.glob("filled_*.jpg")):          # keep the AI-filled portraits to check by eye
        (outdir / "filled").mkdir(exist_ok=True)
        shutil.copy(f, outdir / "filled" / f.name)
    (outdir / "caption.txt").write_text(caption(facts, agent))
    (outdir / "info.json").write_text(json.dumps(info, indent=2, default=str))
    print(f"[done] {outdir / 'reel.mp4'} ({info['seconds']}s)")
    gh = os.getenv("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as fh:
            fh.write(f"outdir={outdir}\nname={name}\n")


if __name__ == "__main__":
    main()
