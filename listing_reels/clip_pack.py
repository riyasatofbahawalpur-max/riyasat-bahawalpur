"""Turn up to 12 listing photos into short AI motion clips (9:16, about 4 s each) on Kaggle's free GPU,
for editing into a reel by hand. Camera moves only: rooms stay exactly as photographed.
Needs KAGGLE_USERNAME and KAGGLE_KEY. Usage: python -m listing_reels.clip_pack --photos "url url ..." --out DIR"""
import argparse, json, re, sys
from pathlib import Path
from . import kaggle_motion

MOVES = [
    "slow smooth push in toward the centre of the room",
    "slow smooth pan from left to right",
    "slow smooth pull back revealing the room",
    "slow smooth pan from right to left",
    "slow gentle sideways dolly to the right",
    "slow gentle sideways dolly to the left",
]
EXTERIOR = "slow smooth push in toward the front of the house, like a low drone shot"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photos", required=True, help="photo links, space or comma separated")
    ap.add_argument("--moves", default="", help='optional per-photo moves, e.g. "1: slow pan left; 4: pull back"')
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    urls = [u for u in re.split(r"[\s,]+", a.photos) if u.startswith("http")][: a.max]
    if not urls:
        sys.exit("No photo links given")
    custom = {}
    for part in a.moves.split(";"):
        m = re.match(r"\s*(\d+)\s*:\s*(.+)", part)
        if m:
            custom[int(m.group(1)) - 1] = m.group(2).strip()
    jobs = {}
    for i, u in enumerate(urls):
        jobs[i + 1] = (u, custom.get(i) or (EXTERIOR if i == 0 else MOVES[(i - 1) % len(MOVES)]))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    print(f"[clips] sending {len(jobs)} photos to Kaggle")
    clips = kaggle_motion.run(jobs, out / "kaggle", wait_min=200, slug="listing-clip-pack")
    names = {}
    for k, p in sorted(clips.items()):
        dst = out / f"clip_{k:02d}.mp4"
        p.replace(dst)
        names[k] = dst.name
    (out / "clips.json").write_text(json.dumps(
        [{"clip": names.get(k), "photo": u, "move": m} for k, (u, m) in sorted(jobs.items())], indent=2))
    print(f"[clips] got {len(clips)} of {len(jobs)} clips")
    if not clips:
        sys.exit(1)


if __name__ == "__main__":
    main()
