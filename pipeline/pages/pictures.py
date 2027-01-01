"""Free photos for a page, from Wikimedia Commons: no creator has to be asked, and the maker's name goes on the picture.

A script lists its photos under "pictures", and its scenes say which ones they show:
  "pictures": {"gwadar": {"file": "Evening in Gwadar City.jpg", "focus": [0.5, 0.4], "move": "in"}},
  "scenes": [{"n": 1, "shots": ["lahore", "gwadar"], ...}]
fetch() downloads them and writes the same library.json that approved clips have, so everything after it is the same.
A reel can mix both: a creator's approved clips simply stand beside these photos.

  CITY=pakistan python -m pipeline.pages.pictures SEARCH [SEARCH ...]     contact sheets to choose from, in output/
"""
import html, io, json, re, sys, time
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont
from .. import config

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "city-reels/1.0 (github actions)"}
FREE = re.compile(r"^(cc0|public domain|pd\b|cc by(-sa)? [1-4]\.\d)", re.I)          # nothing with NC or ND in it
Image.MAX_IMAGE_PIXELS = 400_000_000


def _get(url, **params):
    for wait in (2, 6, 20, 40, 0):
        r = requests.get(url, params=params or None, headers=UA, timeout=90)
        if r.status_code not in (429, 500, 502, 503) or not wait:
            break
        time.sleep(wait)
    r.raise_for_status()
    return r


def _plain(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def _info(page):
    i = (page.get("imageinfo") or [{}])[0]
    m = i.get("extmetadata") or {}
    v = lambda k: _plain((m.get(k) or {}).get("value"))
    return {"file": page["title"].removeprefix("File:"), "url": i.get("thumburl") or i.get("url"), "w": i.get("width"), "h": i.get("height"),
            "page": i.get("descriptionurl"), "creator": re.sub(r"^(Unknown author)( Unknown author)+", r"\1", v("Artist") or v("Credit") or "Wikimedia Commons"), "license": v("LicenseShortName"),
            "about": v("ImageDescription")[:200], "date": v("DateTimeOriginal")[:30], "mime": i.get("mime", "")}


def _ask(width, **more):
    """Ask Commons, and go on asking until every photo in the answer has come with its details."""
    pages, go = {}, {}
    for _ in range(12):
        for wait in (5, 15, 30, 60, 0):
            j = _get(API, action="query", format="json", prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=width, **more, **go).json()
            if "error" not in j or not wait:
                break
            print(f"[pictures] Commons says: {j['error'].get('code')}, trying again", flush=True)
            time.sleep(wait)
        if "error" in j:
            raise RuntimeError(str(j["error"])[:200])
        for k, p in (j.get("query", {}).get("pages") or {}).items():
            pages[k] = {**pages.get(k, {}), **p}
        go = j.get("continue") or {}
        if "iistart" not in go and "iicontinue" not in go:
            break
    return [_info(p) for p in sorted((p for p in pages.values() if p.get("imageinfo")), key=lambda p: p.get("index", 0))]


def search(words, limit=18):
    if words.startswith("Category:"):                          # a shelf of Commons, when its name is known: always answers, search often doesn't
        got = _ask(480, generator="categorymembers", gcmtitle=words, gcmtype="file", gcmlimit=60)
    else:
        got = _ask(480, generator="search", gsrsearch=words, gsrnamespace=6, gsrlimit=limit)
    if not got:
        print(f"[pictures] {words}: Commons found nothing", flush=True)
    bad = {g["license"] for g in got if not FREE.match(g["license"])}
    if bad:
        print(f"[pictures] {words}: left out because of their licence: {sorted(bad)}", flush=True)
    return [g for g in got if (g["mime"] in ("image/jpeg", "image/png") and min(g["w"] or 0, g["h"] or 0) >= 1000 or g["mime"].startswith("video") and (g["h"] or 0) >= 480)
            and FREE.match(g["license"])]


def scout(words, out):
    """One sheet for each search, every photo with its number, size and licence, so the right ones can be picked by eye."""
    out.mkdir(parents=True, exist_ok=True)
    font, index = ImageFont.truetype(str(config.FONT_LATIN), 20), {}
    for k, w in enumerate(words):
        tw, th, sheet = 420, 320, None
        try:
            found = search(w)
        except RuntimeError as e:
            print(f"[pictures] {w}: no answer, try this one again later ({str(e)[:80]})", flush=True)
            continue
        sheet = Image.new("RGB", (4 * tw, max(1, -(-len(found) // 4)) * (th + 54)), (20, 20, 20))
        d = ImageDraw.Draw(sheet)
        for i, g in enumerate(found):
            x, y, name = i % 4 * tw, i // 4 * (th + 54), f"{chr(65 + k % 26)}{i + 1:02d}"
            index[name] = g
            try:
                im = Image.open(io.BytesIO(_get(g["url"]).content)).convert("RGB")
            except Exception as e:
                print(f"[pictures] {g['file']}: {e}")
                continue
            im.thumbnail((tw - 8, th))
            sheet.paste(im, (x + 4, y + 50))
            d.text((x + 6, y + 2), f"{name}  {g['w']}x{g['h']}  {g['license']}{'  VIDEO' if g['mime'].startswith('video') else ''}", font=font, fill=(255, 225, 90))
            d.text((x + 6, y + 25), g["file"][:40], font=font, fill=(230, 230, 230))
            time.sleep(.3)
        sheet.save(out / f"sheet_{chr(65 + k)}.jpg", quality=82)
        print(f"[pictures] {w}: {len(found)} free photos", flush=True)
        (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


def bare(im):
    """Without a black frame that someone has put around the photo."""
    g = np.array(im.convert("L"))
    rows, cols = np.where(np.percentile(g, 90, axis=1) > 12)[0], np.where(np.percentile(g, 90, axis=0) > 12)[0]
    edge = lambda a, n: a[0] > n * .02 or n - 1 - a[-1] > n * .02
    if not len(rows) or not len(cols) or not (edge(rows, im.height) or edge(cols, im.width)):
        return im
    solid = lambda part: part.size == 0 or part.std() < 4              # a night sky is dark too, but never this even
    if solid(g[:rows[0]]) and solid(g[rows[-1] + 1:]) and solid(g[:, :cols[0]]) and solid(g[:, cols[-1] + 1:]):
        return im.crop((int(cols[0]) + 4, int(rows[0]) + 4, int(cols[-1]) - 3, int(rows[-1]) - 3))
    return im


def satellite(name, p, folder):
    """Satellite pictures around a place for sky.py, one for each zoom step: Sentinel-2 cloudless 2016 by EOX (CC BY 4.0)."""
    from .. import mapshot
    web = requests.Session()
    web.headers.update(UA)

    def get(url):
        for wait in (1, 4, 10, 30, 0):                         # the tile server sometimes hangs up
            try:
                r = web.get(url, timeout=40)
            except requests.ConnectionError:
                if not wait:
                    raise
                r = None
            if r is not None and (r.ok or not wait):
                break
            time.sleep(wait)
        r.raise_for_status()
        return r.content
    lat, lon = p["map"]
    for z in range(p["zooms"][0], p["zooms"][1] + 1):
        mapshot.shot(z, lat, lon, get).save(folder / f"sat_{name}_z{z:02d}.jpg", quality=93)
    (folder / f"sat_{name}.json").write_text(json.dumps({"map": [lat, lon], "zooms": p["zooms"]}))
    print(f"[pictures] satellite pictures of {name}, zoom {p['zooms'][0]} to {p['zooms'][1]}", flush=True)


def fetch(script, folder):
    """Download the script's photos into folder and write library.json. Stops if a photo isn't free to use."""
    want = script.get("pictures") or {}
    if not want:
        return False
    folder.mkdir(parents=True, exist_ok=True)
    old = json.loads((folder / "library.json").read_text(encoding="utf-8")) if (folder / "library.json").exists() else {"clips": [], "scenes": {}}
    clips = {c["id"]: c for c in old["clips"]}
    for key, p in want.items():
        if p.get("map"):
            satellite(key, p, folder)
            continue
        names = p["file"] if isinstance(p["file"], list) else [p["file"]]                # the first one that is there
        for width in (3840, 1920, 1280):                           # Commons hands out these sizes, and refuses an original to a program
            found = {g["file"]: g for g in _ask(width, titles="|".join("File:" + n for n in names))}
            g = next((found[n] for n in names if n in found), None)
            if not g or g["w"] > width:
                break
        if not g:
            raise SystemExit(f"[pictures] not found on Commons: {p['file']}")
        if not FREE.match(g["license"]):
            raise SystemExit(f"[pictures] {p['file']} is not free to use: {g['license']}")
        im = Image.open(io.BytesIO(_get(g["url"]).content)).convert("RGB")
        im = bare(im)
        im.save(folder / f"{key}.jpg", quality=94)
        clips[key] = {"id": key, "file": f"{key}.jpg", "type": "image", "t": 0, "src_dur": 9999, "platform": "wikimedia",
                      "creator": p.get("credit") or g["creator"][:60], "url": g["page"], "license": g["license"],
                      **{k: p[k] for k in ("focus", "focus_half", "move", "zoom", "zoom_half", "frame", "close", "what") if p.get(k) is not None}}
        print(f"[pictures] {key}: {g['file']} by {g['creator']} ({g['license']}) {im.width}x{im.height}", flush=True)
        time.sleep(.5)
    scenes = {**old.get("scenes", {}), **{str(s["n"]): s["shots"] for s in script["scenes"] if s.get("shots")}}
    lost = {i for v in scenes.values() for i in v} - set(clips)
    if lost:
        raise SystemExit(f"[pictures] scenes ask for pictures that aren't there: {sorted(lost)}")
    (folder / "library.json").write_text(json.dumps({"topic": script.get("topic"), "clips": list(clips.values()), "scenes": scenes,
                                                     "general": old.get("general", [])}, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


if __name__ == "__main__":
    scout([w.strip() for w in " ".join(sys.argv[1:]).split("|") if w.strip()], config.OUT / "pictures")
