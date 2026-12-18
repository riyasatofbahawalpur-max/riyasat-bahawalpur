"""Muse route, step 1: address in, portrait photos out, ready for a Google Drive "in" folder.

Pulls the listing photos from Zillow (Apify), lets Gemini label and rank them (free key, optional),
keeps the best 12 in walkthrough order, cuts each to 9:16 portrait (1080x1920), gives it a light
clean-up (levels, a touch of colour and sharpness) and names it like 01-exterior.jpg.
Meta Muse then turns each photo into a short clip and saves it to the "out" folder.
Writes manifest.json (labels and listing facts) so the reel editor can finish the job later.
"""
import argparse, json, os, re, shutil
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps
from . import photos as P, tagging as T

PW, PH = 1080, 1920


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "listing"


def portrait(path):
    """Centre cut to 9:16 (a little higher than centre for rooms, so the ceiling line stays), cleaned up."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    iw, ih = im.size
    if iw / ih > PW / PH:                       # wider than 9:16: cut the sides
        cw = round(ih * PW / PH)
        x0 = (iw - cw) // 2
        im = im.crop((x0, 0, x0 + cw, ih))
    else:                                       # taller: cut top and bottom
        ch = round(iw * PH / PW)
        y0 = max(0, (ih - ch) // 2)
        im = im.crop((0, y0, iw, y0 + ch))
    im = im.resize((PW, PH), Image.LANCZOS)
    im = ImageOps.autocontrast(im, cutoff=0.4, preserve_tone=True)
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Sharpness(im).enhance(1.25)
    return im


def pick(tags, n):
    """Best photo of each room first (front of the house, living, kitchen, bedrooms, baths, outside),
    then second-best of each, until there are n. Shown in walkthrough order."""
    kept = [p for p in tags["photos"] if p["keep"]] or tags["photos"]
    by_room = {}
    for p in sorted(kept, key=lambda p: -p["score"]):
        by_room.setdefault(p["room"], []).append(p)
    rank = {r: j for j, r in enumerate(T.ORDER)}
    rooms = sorted(by_room, key=lambda r: rank.get(r, 99))
    chosen, depth = [], 0
    while len(chosen) < n and depth < 8:
        for r in rooms:
            if depth < len(by_room[r]) and len(chosen) < n:
                chosen.append(by_room[r][depth])
        depth += 1
    chosen.sort(key=lambda p: (rank.get(p["room"], 99), -p["score"]))
    return [p["i"] - 1 for p in chosen]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--address", default="")
    ap.add_argument("--photo-urls", default="")
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--agent", default="", help="Name | phone or email | brokerage")
    ap.add_argument("--out", default="out/muse")
    a = ap.parse_args()

    work = Path("work/muse"); shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
    facts = {}
    if P.split_list(a.photo_urls):
        files = P.download(P.split_list(a.photo_urls), work / "photos")
    elif a.address:
        tok = os.getenv("APIFY_TOKEN", "")
        if not tok:
            raise SystemExit("An address needs the APIFY_TOKEN secret. Or pass photo links instead.")
        facts, urls = P.from_zillow(a.address, tok)
        print(f"[photos] Zillow: {len(urls)} photos for {facts['street']}")
        files = P.download(urls, work / "photos")
    else:
        raise SystemExit("Give an address or photo links.")
    if not files:
        raise SystemExit("No photos found.")
    if not facts.get("street") and a.address:
        parts = [x.strip() for x in a.address.split(",")]
        facts["street"], facts["city_line"] = parts[0], ", ".join(parts[1:])

    tags = T.tag(files)
    order = pick(tags, a.max)
    ph = {p["i"] - 1: p for p in tags["photos"]}

    name = slug(facts.get("street") or a.address)
    outdir = Path(a.out) / name
    (outdir / "photos").mkdir(parents=True, exist_ok=True)
    items = []
    for n, k in enumerate(order, 1):
        room = ph[k]["room"]
        fn = f"{n:02d}-{slug(room)}.jpg"
        portrait(files[k]).save(outdir / "photos" / fn, quality=92)
        items.append({"n": n, "file": fn, "clip": fn.replace(".jpg", ".mp4"), "room": room,
                      "label": ph[k]["label"], "score": ph[k]["score"], "source_photo": k + 1})
        print(f"[muse] {fn}  {ph[k]['label']!r}")
    ag = [x.strip() for x in a.agent.split("|")] + ["", "", ""]
    manifest = {"address": a.address, "name": name, "facts": facts,
                "agent": {"name": ag[0], "line": ag[1], "brokerage": ag[2]},
                "hook_line": tags.get("hook_line", ""), "tag_source": tags.get("source"),
                "photos": items}
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    print(f"[done] {len(items)} portrait photos in {outdir}")


if __name__ == "__main__":
    main()
