"""Cut the approved shots out of the creators' videos and write library.json (used by Claude when preparing Multan reels).

python3 -m pipeline.cut cuts.json OUT
cuts.json: {"topic": "...", "sources": {"A": {"file": "path.mp4", "creator": "@name", "url": "...", "platform": "instagram"}},
            "clips": [{"id": "A01", "src": "A", "from": 3.2, "to": 6.4, "box": [x0, y0, x1, y1], "speed": 1.0, "what": "..."}],
            "scenes": {"1": ["A01", ...]}, "general": ["A01"], "excluded": "..."}
box = the part of the picture to keep, as fractions; it is filled to 9:16 around its middle. "fit": "square" suits landscape videos. speed 0.8 = a little slower.
"shape" and "melt" (styles/match_cuts.py), "frame" and "focus_y" (styles/film.py) and the older "marks" and "freeze" are copied to library.json as they are.
Their numbers are fractions of the clip after it is cut, not of the creator's whole video."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config


def size(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    return j["streams"][0]["width"], j["streams"][0]["height"], float(j["format"]["duration"])


def cut(c, src, out):
    w, h, _ = size(src["file"])
    x0, y0, x1, y1 = c.get("box") or [0, 0, 1, 1]
    bw, bh = (x1 - x0) * w, (y1 - y0) * h
    ratio = config.W / config.H
    cw, ch = (bh * ratio, bh) if bw / bh > ratio else (bw, bw / ratio)
    cx, cy = (x0 + x1) / 2 * w - cw / 2, (y0 + y1) / 2 * h - ch / 2
    even = lambda v: max(2, int(v) // 2 * 2)
    vf = (f"crop={even(cw)}:{even(ch)}:{int(cx)}:{int(cy)},scale={config.W}:{config.H}:flags=lanczos,setsar=1,"
          f"setpts=PTS/{c.get('speed', 1)},fps={config.FPS}")
    if c.get("fit") == "square":           # a landscape video: a square picture
        side = min(bw, bh)
        sx, sy = int((x0 + x1) / 2 * w - side / 2), int((y0 + y1) / 2 * h - side / 2)
        vf = (f"setpts=PTS/{c.get('speed', 1)},fps={config.FPS},crop={even(side)}:{even(side)}:{sx}:{sy},"
              f"scale={config.W}:{config.W}:flags=lanczos,unsharp=5:5:0.5,setsar=1")
    p = out / f"{c['id']}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(c["from"]), "-t", str(c["to"] - c["from"]), "-i", str(src["file"]),
                    "-an", "-vf", vf, "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(p)], check=True)
    return {"id": c["id"], "file": p.name, "t": 0.1, "src_dur": round(size(p)[2], 2), "focus_x": 0.5, "platform": src["platform"],
            "creator": src["creator"], "url": src["url"], "orig": [round(c["from"], 2), round(c["to"], 2)],
            "fit": "blur" if c.get("fit") == "square" else "fill", "what": c.get("what", ""), **{k: c[k] for k in ("marks", "freeze", "shape", "melt", "frame", "focus_y") if c.get(k) is not None}}


def main(spec, out):
    s, out = json.load(open(spec)), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ids = {c["id"] for c in s["clips"]}
    named = {i for v in s["scenes"].values() for i in v} | set(s.get("general", []))
    if named - ids:
        raise SystemExit(f"no such clip: {sorted(named - ids)}")
    with ThreadPoolExecutor(3) as ex:
        clips = list(ex.map(lambda c: cut(c, s["sources"][c["src"]], out), s["clips"]))
    lib = {"topic": s["topic"], "approved_by": s.get("approved_by", "Claude (frame by frame)"), "excluded": s.get("excluded", ""),
           "clips": clips, "scenes": s["scenes"], "general": s.get("general", [])}
    (out / "library.json").write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in clips:
        print(c["id"], c["src_dur"], c["creator"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
