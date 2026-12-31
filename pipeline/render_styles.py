"""Multan Nagri's editor: picks one of the four approved full-screen styles for the topic (styles/__init__.py) and renders the reel in it.
Same job as render.py, which stays Bahawalpur's own look."""
import importlib, json, os, subprocess
import numpy as np
from . import config, render as base, styles
from .styles import common, map_start, match_cuts, sounds

C = config
W, H, FPS = C.W, C.H, C.FPS
_now = {}


def _history():
    f = C.DATA / "history.json"
    return json.loads(f.read_text()) if f.exists() else []


def cannot(script):
    """Styles these clips can't carry: a match cut needs clips with the same shape, a map start needs map pictures."""
    out = []
    if match_cuts.pairs(script) < 2:
        out.append("match_cuts")
    if len(map_start.pictures(script)) < 6:
        out.append("map_start")
    return out


def choose(script, day=None):
    """TEST_STYLE lets a private draft try another style; a real reel always follows the rule."""
    cant = cannot(script)
    if cant:
        print(f"[style] the clips can't carry {' or '.join(cant)}", flush=True)
    style, why = styles.pick(script, _history(), day or script.get("post_date") or "9999", C.STYLES, cant)
    want = os.getenv("TEST_STYLE", "").strip()
    known = [s for s in styles.ALL + styles.OLD if s not in cant and (s in styles.CALM + ("cinema", "pointers") or not styles.is_sacred(script))]
    if want in known and os.getenv("DRAFT") == "1":
        style, why = want, "asked for in this test"
    return style, why


def prepare(script):
    """Called once before rendering."""
    style, why = choose(script)
    script["style"], script["style_why"] = style, why
    print(f"[style] {style}: {why}", flush=True)
    sacred, day = styles.is_sacred(script), script.get("post_date") or "9999"
    script["bed"] = sounds.bed(script, _history(), day, sacred, style)
    print(f"[sound] background: {script['bed']}", flush=True)
    mod = importlib.import_module(f".styles.{style}", __package__)
    if hasattr(mod, "setup"):
        mod.setup(script)
    start, t = {}, 0.0
    for sc in script["scenes"]:
        start[sc["n"]] = t
        t += round((sc["audio_dur"] + .25) * FPS) / FPS
    common.LAST.clear()
    _now.update(style=style, mod=mod, start=start, first=script["scenes"][0]["n"], total=len(script["scenes"]),
                order=[s["n"] for s in script["scenes"]], sacred=sacred, beat=sounds.beat(script["bed"]), day=day, mem={}, last={})
    if style == "pointers" and sum(bool(s.get("marks")) for sc in script["scenes"] for s in sc["shots"]) < 3:
        print("[style] fewer than three clips have circles and labels (\"marks\" in library.json): this style needs them", flush=True)


def _writer(path, audio_path, seconds):
    grainy = _now["style"] == "cinema"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    cmd += ["-i", str(audio_path)] if audio_path else ["-f", "lavfi", "-t", f"{seconds:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-filter_complex", f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={seconds:.3f}[a]",
            "-map", "0:v", "-map", "[a]", "-t", f"{seconds:.3f}", "-r", str(FPS), "-c:v", "libx264",
            "-preset", "fast" if grainy else "veryfast", "-crf", "22" if grainy else "20",       # film grain would make a 100 MB file
            "-maxrate", "8M" if grainy else "16M", "-bufsize", "12M" if grainy else "24M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _close(p, what):
    err = p.communicate()[1].decode(errors="ignore")
    if p.returncode:
        raise RuntimeError(f"{what} failed: {err[-1200:]}")


def open_scene(scene, issues):
    """The scene's picture function: frames(f) -> RGB frame f. Frames must be asked for in order. Returns (count, frames, close)."""
    n = scene["n"]
    total_f = int(round((scene["audio_dur"] + .25) * FPS))
    scene["dur"] = total_f / FPS
    scene["shots"] = [s for s in scene["shots"] if s.get("type") in ("video", "image")]
    if not scene["shots"]:
        raise RuntimeError(f"scene {n} has no footage; this page shows real footage only")
    boxes = []
    before = _now["order"].index(n) - 1                                   # a scene made again starts from what was there the first time
    mem = dict(_now["last"].get(_now["order"][before], {})) if before >= 0 else {}
    ctx = {"first": n == _now["first"], "k": _now["order"].index(n), "total": _now["total"], "start": _now["start"][n], "boxes": boxes,
           "issues": issues, "sacred": _now["sacred"], "beat": _now["beat"], "mem": mem}
    shots, frames, close = _now["mod"].scene(scene, ctx)
    scene["used"], scene["boxes"] = common.used(shots), boxes
    _now["last"][n] = mem
    return total_f, frames, close


def render_scene(scene, workdir, issues):
    workdir.mkdir(parents=True, exist_ok=True)
    total_f, frames, close = open_scene(scene, issues)
    out = workdir / f"scene_{scene['n']:02d}.mp4"
    enc = _writer(out, scene["audio"], scene["dur"])
    for f in range(total_f):
        enc.stdin.write(np.ascontiguousarray(frames(f)).tobytes())
    close()
    _close(enc, f"scene {scene['n']}")
    scene["file"] = str(out)
    return out


def end_card(workdir):
    out, n = workdir / "end_card.mp4", int(C.END_CARD_SEC * FPS)
    enc = _writer(out, None, n / FPS)
    for k in range(n):
        enc.stdin.write(np.ascontiguousarray(_now["mod"].end(k, n)).tobytes())
    _close(enc, "end card")
    return out


def assemble(script, workdir, out_path):
    sacred = _now["sacred"]
    moves = ["whoosh-slow-soft", "foley-fabric-slide"] if sacred else _now["mod"].SFX       # nothing playful at a shrine
    return base.assemble(script, workdir, out_path, make_end=end_card, make_music=lambda p, sec, seed=7: sounds.play(script["bed"], p, sec),
                         make_events=lambda s, durs: sounds.events(s, durs, moves, _history(), _now["day"], sacred))
