"""Muse route, step 2: Muse's clips in, finished beat-synced 9:16 reel out.

  python -m listing_reels.muse_reel --clips clips_folder --manifest manifest.json --out out/reel

Clips are matched to the photos by their number (01-exterior.mp4 goes with 01-exterior.jpg; any name
that starts with the number works). Hook = the best room, then the walkthrough in order, each clip at
0.75x on the beat with room labels, our own music bed, and the price / agent end card.
"""
import argparse, json, re, subprocess
from pathlib import Path
from PIL import Image
from . import music as M, beats as B, reel as RV
from .render import W, H

MAX_SHOTS = 10


def first_frame(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-vf",
                          f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return Image.frombytes("RGB", (W, H), raw)


def find_clips(folder):
    """{photo number: clip path} for every video whose name starts with a number."""
    out = {}
    for p in sorted(Path(folder).iterdir()):
        m = re.match(r"\D*?(\d{1,2})\D", p.name + " ")
        if p.suffix.lower() in {".mp4", ".mov", ".m4v", ".webm"} and m:
            out.setdefault(int(m.group(1)), p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--photos", default="", help="folder with the portrait photos (optional)")
    ap.add_argument("--cta", default='Comment "TOUR" for a private showing')
    ap.add_argument("--out", default="out/muse-reel")
    a = ap.parse_args()

    man = json.loads(Path(a.manifest).read_text())
    clips = find_clips(a.clips)
    items = [it for it in man["photos"] if it["n"] in clips]
    if not items:
        raise SystemExit("No clips matched the photos yet.")
    missing = [it["file"] for it in man["photos"] if it["n"] not in clips]
    print(f"[clips] {len(items)} of {len(man['photos'])} clips found" + (f"; missing {missing}" if missing else ""))

    inside = [it for it in items if it["room"] not in ("exterior", "other")] or items
    hook = max(inside, key=lambda it: it["score"])
    body = [it for it in items if it is not hook][: MAX_SHOTS - 1]
    shots = []
    for it in [hook] + body:
        ph = Path(a.photos) / it["file"] if a.photos else None
        img = Image.open(ph).convert("RGB") if ph and ph.exists() else first_frame(clips[it["n"]])
        shots.append(RV.Shot(img, "push_in", it["label"], clip=clips[it["n"]], kind="ai_clip", score=it["score"]))

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    track = M.pick(out, 45, seed=len(man["name"]))
    beats, offset, bpm = B.grid(track, 45)
    agent = dict(man.get("agent") or {})
    reel, secs, _ = RV.render(shots, man.get("facts", {}), agent, a.cta, track, offset, beats, out / "reel.mp4",
                              hook_line=man.get("hook_line", ""))
    info = {"address": man.get("address"), "seconds": round(secs, 1), "bpm": round(bpm),
            "clips_used": [it["clip"] for it in [hook] + body], "missing": missing}
    (out / "info.json").write_text(json.dumps(info, indent=2))
    print(f"[done] {reel} ({secs:.1f}s)")


if __name__ == "__main__":
    main()
