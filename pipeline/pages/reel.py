"""Makes a reel for a page on the shared base: picks the edit, the voice and the background sound, and renders it.
main.py calls it the way it calls render.py for Bahawalpur and render_styles.py for Multan."""
import importlib, json, os, re, subprocess
import numpy as np
from .. import config as C, render as base, sfx, styles
from ..styles import common
from ..styles.sounds import _said, turn
from . import brand, edits, graphics, pictures, private, sounds

W, H, FPS = C.W, C.H, C.FPS
HOLY = re.compile(r"mosque|masjid|مسجد", re.I)
_now = {}


def _history():
    f = C.DATA / "history.json"
    return json.loads(f.read_text()) if f.exists() else []


def is_sacred(script):
    if script.get("sacred") is not None:
        return bool(script["sacred"])
    return styles.is_sacred(script) or bool(HOLY.search(" ".join(str(script.get(k) or "") for k in ("topic", "episode", "title"))))


def choose(script, history, day):
    """(edit, why). The script's own edits first, else its theme's. Never the same one as the reel before or after, and the one
    not used for longest wins. A mosque, shrine or grave gets only SACRED_STYLES. An edit that isn't built is left out."""
    asked = script.get("styles") or C.STYLES.get(script.get("theme")) or list(edits.BUILT)
    if is_sacred(script):
        asked = C.SACRED_STYLES or asked
    fits = [s for s in asked if s in edits.BUILT]
    if not fits:
        raise SystemExit(f"[style] STOPPED: none of {', '.join(asked)} is built yet; built: {', '.join(edits.BUILT)}")
    past = sorted((h for h in history if h.get("style") and h.get("post_date") and h["post_date"] != day), key=lambda h: h["post_date"])
    before = [h for h in past if h["post_date"] < day]
    beside = {h["style"] for h in before[-1:] + [h for h in past if h["post_date"] > day][:1]}
    worn = {s for s, n in C.STYLE_LIMITS.items() if any(h["style"] == s for h in before[-(n - 1):])} if before else set()
    others = [s for s in (C.STYLES.get(script.get("theme")) or []) if s in edits.BUILT and not is_sacred(script)]
    for pool, why in ((fits, "fits the topic"), (others, "the topic's own edit would come twice in a row")):
        free = [s for s in pool if s not in beside | worn]
        if free:
            last = {h["style"]: h["post_date"] for h in before}
            return min(free, key=lambda s: last.get(s, "")), why
    return fits[0], "the only edit this reel can have, so it comes twice in a row"


def before(day):
    """Called before a script is picked: get the free photos it names, and its earlier reading if there is one."""
    from .. import footage, plan
    from ..main import slug
    for q in plan.queued_for(day)[:1]:
        script = json.loads(q.read_text(encoding="utf-8"))
        folder = footage.library_dir(script.get("topic", ""))
        pictures.fetch(script, folder)
        if os.getenv("PRIVATE_TOKEN") and not os.getenv("SILENT_VOICE"):
            private.voice(folder, slug(script.get("topic") or script.get("episode")), cast(script, day))


def cast(script, day):
    """The narrator: the script's own, else the page's voices take turns."""
    names = C.VOICES.get(script.get("theme")) or C.VOICES["all"]
    return script.get("voice") or turn(names, _history(), day, "voice")


def prepare(script):
    """Called once before rendering."""
    day = script.get("post_date") or "9999"
    style, why = choose(script, _history(), day)
    want = os.getenv("TEST_STYLE", "").strip()
    if want in edits.BUILT and os.getenv("DRAFT") == "1":
        style, why = want, "asked for in this test"
    script["style"], script["style_why"] = style, why
    script["voice"] = cast(script, day)
    script["bed"] = sounds.bed(script, _history(), day, is_sacred(script))
    print(f"[style] {style}: {why}\n[sound] voice {script['voice']}, background {script['bed']}", flush=True)
    start, t = {}, 0.0
    for sc in script["scenes"]:
        start[sc["n"]] = t
        t += round((sc["audio_dur"] + .25) * FPS) / FPS
    _now.update(mod=importlib.import_module(f".edits.{style}", __package__), start=start, bed=script["bed"], order=[s["n"] for s in script["scenes"]], last={}, taps={})
    names = list(dict.fromkeys(brand.name(s["credit"]) for sc in script["scenes"] for s in sc["shots"]
                               if s.get("credit", {}).get("platform") == "wikimedia"))
    if names and "Wikimedia Commons" not in script.get("caption", ""):
        script["caption"] = f"{script.get('caption', '').rstrip()}\n\nPhotos from Wikimedia Commons: {'; '.join(names)}"


def _writer(path, audio_path, seconds):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    cmd += ["-i", str(audio_path)] if audio_path else ["-f", "lavfi", "-t", f"{seconds:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-filter_complex", f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={seconds:.3f}[a]",
            "-map", "0:v", "-map", "[a]", "-t", f"{seconds:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-maxrate", "16M", "-bufsize", "24M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _close(p, what):
    err = p.communicate()[1].decode(errors="ignore")
    if p.returncode:
        raise RuntimeError(f"{what} failed: {err[-1200:]}")


def open_scene(scene, issues):
    """The scene's picture function with the brand on top. Frames must be asked for in order. Returns (count, frames, close)."""
    n = scene["n"]
    total = int(round((scene["audio_dur"] + .25) * FPS))
    scene["dur"] = total / FPS
    scene["shots"] = [s for s in scene["shots"] if s.get("type") in ("video", "image")]
    if not scene["shots"]:
        raise RuntimeError(f"scene {n} has no picture")
    k, boxes = _now["order"].index(n), []
    mem = dict(_now["last"].get(_now["order"][k - 1], {})) if k else {}
    ctx = {"first": k == 0, "k": k, "start": _now["start"][n], "bed": _now.get("bed"), "boxes": boxes, "issues": issues, "mem": mem}
    taps = []
    source = None
    if scene.get("graphic"):
        source = g = graphics.make(scene)
        shots, picture, close, title_y = [{**scene["shots"][0], "a": 0, "b": total, "speed": 1.0}], None, lambda: None, None
        taps, mem = g.sounds(), {}                        # the edit starts afresh after a drawn scene, but can see how it ended

        def picture(f):
            im = g.frame(f)
            if f == total - 1:
                mem["drawn"] = im
            return im
    else:
        shots, picture, close, title_y = _now["mod"].scene(scene, ctx)
        source = picture
        taps = [(at, "slide") for at, *_ in getattr(picture, "steps", [])] + list(getattr(picture, "taps", []))
    share = getattr(picture, "share", None)

    def credits(f):
        if share:
            v = share(f)
            return [shots[0]["credit"]] if v > .88 else [shots[1]["credit"]] if v < .12 else [s["credit"] for s in shots]
        own = getattr(source, "credit", None)                # a drawn scene can name its own source, frame by frame
        return [own(f)] if own and own(f) else [next(s for s in shots if f < s["b"])["credit"]]
    brand.aside[0] = 140 if scene.get("count") else 0
    draw = brand.overlay(scene, ctx, credits, title_y, getattr(source, "paper", None))
    if scene.get("on_screen"):
        taps.append((brand.title_start(k == 0) + brand.LAND, "title"))
    _now["taps"][n] = taps
    both = share is not None
    scene["used"] = [{"credit": s["credit"], "type": s["type"], "t": s.get("t", 0), "dur": (s["b"] - s["a"]) / FPS,
                      "shown": 0 if both and i else (s["b"] - s["a"]) / FPS, "orig": s.get("orig")} for i, s in enumerate(shots)]
    scene["boxes"] = boxes
    _now["last"][n] = mem
    return total, lambda f: draw(picture(f).copy(), f), close


def render_scene(scene, workdir, issues):
    workdir.mkdir(parents=True, exist_ok=True)
    total, frames, close = open_scene(scene, issues)
    out = workdir / f"scene_{scene['n']:02d}.mp4"
    enc = _writer(out, scene["audio"], scene["dur"])
    for f in range(total):
        enc.stdin.write(np.ascontiguousarray(frames(f)).tobytes())
    close()
    _close(enc, f"scene {scene['n']}")
    scene["file"] = str(out)
    return out


def end_card(workdir):
    out, n = workdir / "end_card.mp4", int(C.END_CARD_SEC * FPS)
    enc = _writer(out, None, n / FPS)
    for k in range(n):
        enc.stdin.write(np.ascontiguousarray(brand.end(k, n)).tobytes())
    _close(enc, "end card")
    return out


def assemble(script, workdir, out_path):
    return base.assemble(script, workdir, out_path, make_end=end_card,
                         make_music=lambda p, sec, seed=7: sounds.play(script["bed"], p, sec),
                         make_events=lambda s, durs: sounds.events(s, durs, _now["taps"]))
