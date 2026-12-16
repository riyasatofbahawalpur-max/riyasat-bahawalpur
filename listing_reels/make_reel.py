"""Listing reel maker.

  python -m listing_reels.make_reel --address "18 Zelma Dr, Greenville, SC 29617"
  python -m listing_reels.make_reel --photo-urls "https://... https://..." --price 480000 --beds 4 --baths 3
  python -m listing_reels.make_reel --photos-dir my_photos/

Hero AI motion: --hero "1: ceiling fan slowly spinning; 4: pendant lights switch on"
(needs KAGGLE_USERNAME and KAGGLE_KEY; runs a free open-source image-to-video model on Kaggle's GPU).
"""
import argparse, json, os, re, shutil, time
from pathlib import Path
from . import photos as P, render as R, music as M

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
    lines.append("Message me to schedule a private tour.")
    if agent.get("name"): lines.append(f"{agent['name']}" + (f" | {agent['line']}" if agent.get("line") else ""))
    if agent.get("brokerage"): lines.append(agent["brokerage"])
    city = (f.get("city_line") or "").split(",")[0].replace(" ", "")
    tags = ["#realestate", "#justlisted", "#hometour", "#househunting", "#dreamhome"] + ([f"#{city}realestate"] if city else [])
    lines += ["", " ".join(tags)]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--address", default="")
    ap.add_argument("--photo-urls", default="")
    ap.add_argument("--photos-dir", default="")
    ap.add_argument("--max-photos", type=int, default=12)
    ap.add_argument("--hero", default="")
    ap.add_argument("--price", default=""); ap.add_argument("--beds", default=""); ap.add_argument("--baths", default="")
    ap.add_argument("--sqft", default=""); ap.add_argument("--street", default=""); ap.add_argument("--city-line", default="")
    ap.add_argument("--agent-name", default=""); ap.add_argument("--agent-line", default=""); ap.add_argument("--brokerage", default="")
    ap.add_argument("--details", default="", help="price | beds | baths | sqft | street | city, state zip")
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
        files = P.download(urls[: a.max_photos], work / "photos")
    if not files:
        raise SystemExit("No photos found.")
    files = files[: a.max_photos]
    if a.details:
        keys = ["price", "beds", "baths", "sqft", "street", "city_line"]
        for k, v in zip(keys, [x.strip() for x in a.details.split("|")]):
            if v and not getattr(a, k): setattr(a, k, v.replace("$", "").replace(",", "") if k in ("price", "sqft") else v)
    # typed values win over Zillow's
    for k in ["price", "beds", "baths", "sqft", "street", "city_line"]:
        v = getattr(a, k)
        if v: facts[k] = v
    if not facts.get("street") and a.address:
        parts = [x.strip() for x in a.address.split(",")]
        facts["street"], facts["city_line"] = parts[0], ", ".join(parts[1:])
    agent = {"name": a.agent_name, "line": a.agent_line, "brokerage": a.brokerage}

    images = [R.load(p) for p in files]
    hero = {k: v for k, v in parse_hero(a.hero).items() if 0 <= k < len(files)}
    clips = {}
    if hero:
        if os.getenv("KAGGLE_USERNAME") and os.getenv("KAGGLE_KEY"):
            from . import kaggle_motion
            clips = kaggle_motion.run({k: (files[k], v) for k, v in hero.items()}, work / "hero")
        else:
            print("[hero] KAGGLE_USERNAME/KAGGLE_KEY not set, so hero shots use camera moves instead.")

    name = slug(facts.get("street") or a.address or "listing") + "-" + time.strftime("%Y%m%d-%H%M")
    outdir = Path(a.out) / name
    seconds = len(images) * (R.SHOT_SEC - R.FADE_SEC) + R.END_SEC
    track = M.pick(work, seconds, seed=len(name))
    reel, secs = R.render(images, facts, agent, track, outdir / "reel.mp4", clips)
    (outdir / "caption.txt").write_text(caption(facts, agent))
    (outdir / "info.json").write_text(json.dumps({"facts": facts, "photos": len(files), "hero_clips": sorted(k + 1 for k in clips),
                                                  "music": Path(track).name, "seconds": round(secs, 1)}, indent=2))
    print(f"[done] {reel} ({secs:.1f}s)")
    gh = os.getenv("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as fh:
            fh.write(f"outdir={outdir}\nname={name}\n")


if __name__ == "__main__":
    main()
