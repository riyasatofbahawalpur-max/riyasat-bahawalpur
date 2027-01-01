"""The page's background sound and effects, and where they land. The sounds are files of the page (cities/<page>/sounds):
beds/<name>.ogg   a round that repeats without a seam, followed by its own first second again (beds.json: length of the round)
effects/*.mp3     with effects.json, read by sfx.py the same way as Multan's
LOOK "sound_sign" in city.json names the sounds that never change: on the title, on the answer and on the end card."""
import json, subprocess, wave
import numpy as np
from .. import config as C, sfx
from ..styles.sounds import _said, turn

SR = 48000
DIR = C.CITY_DIR / "sounds"
BEDS = json.loads((DIR / "beds.json").read_text()) if (DIR / "beds.json").exists() else {}
SIGN = C.LOOK.get("sound_sign", {})
GAIN = {"title": -1, "slide": -7}


def bed(script, history, day, sacred):
    names = C.BEDS["calm"] if sacred else [script["bed"]] if script.get("bed") in BEDS else C.BEDS.get(script.get("theme")) or list(BEDS)
    names = [n for n in names if n in BEDS]
    if not names:
        raise SystemExit("[sound] STOPPED: this page has no background sound that fits")
    return script["bed"] if script.get("bed") in names else turn(names, history, day, "bed")


def play(name, path, seconds):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(DIR / "beds" / f"{name}.ogg"), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    a, k, n = int(BEDS[name]["round"] * SR), int(.25 * SR), int(seconds * SR)
    x = x[:a + k]
    up = np.sin(np.linspace(0, np.pi / 2, k))[:, None] ** 2
    out = np.zeros((n + a + k, 2))
    for at in range(0, n, a):
        y = x.copy()
        if at:
            y[:k] *= up
        y[-k:] *= 1 - up
        out[at:at + len(y)] += y
    out = out[:n]
    out = np.tanh(out * .2 / max(1e-6, np.sqrt(np.mean(out ** 2))))
    out *= .7 / max(1e-6, np.abs(out).max())
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    return path


def events(script, durs, taps):
    """(moment, sound, extra dB). A scene says what it wants in "sfx": "none", a name, or a list of {"sound", "at": seconds} or
    {"sound", "on": "a word the narrator says"}. The title's own sound comes by itself."""
    ev, t, used = [], 0.0, []
    for i, sc in enumerate(script["scenes"]):
        for at, what, *more in taps.get(sc["n"], []):               # the title, a slide, or a sound by its own name; then extra dB
            name = SIGN.get(what) or ("whoosh-slow-soft" if what == "slide" else what)
            ev.append((t + max(.02, at), name, GAIN.get(what, 0) + sum(more)))
        own = sc.get("sfx")
        if isinstance(own, str) and own.strip():
            own = [] if own in ("none", SIGN.get("title")) and sc.get("on_screen") or own == "none" else [{"sound": own}]
        for o in own or []:
            at = _said(sc, o["on"]) if o.get("on") else o.get("at")
            at = .3 if at is None else float(at)
            ev.append((t + min(max(at, 0), durs[i]), o["sound"], float(o.get("gain", 0))))
            used.append(o["sound"])
        t += durs[i]
    for k, name in enumerate(SIGN.get("end", [])):
        ev.append((t + .14 + .05 * k, name, 1))
    script["effects"] = list(dict.fromkeys(used))
    return ev
