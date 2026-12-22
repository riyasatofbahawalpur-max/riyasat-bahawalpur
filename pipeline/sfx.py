"""Sound effects for the reels (CC0 kit in assets/sfx). Each sound is placed so its sync point lands exactly on
the moment (cut, headline, reveal), and is set a few dB under the narrator."""
import json, random, re, subprocess, wave
from pathlib import Path
import numpy as np

SR = 48000
DIR = Path(__file__).resolve().parent.parent / "assets" / "sfx"
SOUNDS = json.loads((DIR / "sounds.json").read_text()) if (DIR / "sounds.json").exists() else {}

# scene changes: quiet and organic for places/history, a bit quicker for news
CUTS = {
    "tareekh": ["props-page-turn", "whoosh-slow-soft", "whoosh-medium-soft"],
    "then_now": ["props-page-turn", "whoosh-slow-soft", "whoosh-medium-soft"],
    "khabar": ["whoosh-fast-soft", "whoosh-medium-soft", "swish-soft"],
    "default": ["whoosh-medium-soft", "whoosh-slow-soft", "reverse-whoosh-short-soft"],
}
HEADLINES = ["impact-light-soft", "foley-paper-touch"]
NUMBERS = ["data-number-land", "foley-wood-touch", "impact-light-soft"]
# the narrator and music play almost all the time, so quiet sounds need a lift to be heard on a phone
LIFT = {"props-page-turn": 10, "foley-paper-touch": 6, "foley-wood-touch": 5, "impact-light-soft": 5,
        "data-number-land": 3, "boom-hit-soft": 5}

# short names a script can use in a scene's "sfx" field
ALIASES = {
    "drum": "cinematic-drum-big", "boom": "boom-hit-medium", "drop": "boom-drop-soft", "thud": "impact-heavy-soft",
    "camera": "mechanical-shutter-heavy", "coin": "money-coin-drop", "money": "money-register", "page": "props-page-turn",
    "book": "props-book-close", "pen": "writing-pen-write", "water": "props-splash", "drip": "props-drip",
    "bell": "props-shop-bell", "clock": "time-clock", "door": "mechanical-latch-heavy", "lock": "mechanical-lock-heavy",
    "knock": "foley-wood-touch", "count": "data-countup-medium", "number": "data-number-land",
    "riser": "riser-1s-soft", "typing": "keyboard-typing-steady-medium",
}
DIGITS = re.compile(r"[0-9۰-۹٠-٩]")


def resolve(name):
    name = ALIASES.get(name, name)
    return name if name in SOUNDS and (DIR / f"{name}.wav").exists() else None


def _load(name):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(DIR / f"{name}.wav"), "-f", "f32le", "-ac", "2",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def loudness(path):
    """Integrated loudness (LUFS) of a file's audio; -16 if it can't be measured."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null",
                          "-"], capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    v = float(m[-1]) if m else -16.0
    return v if v > -50 else -16.0


def track(events, seconds, path, voice_lufs=-16.0):
    """events: (moment_s, sound, extra_gain_db). Writes a stereo WAV; returns what was placed."""
    n = int(seconds * SR)
    mix = np.zeros((n, 2), dtype=np.float32)
    ref = voice_lufs + 16.0             # the kit is levelled for a voice at -16 LUFS
    placed, cache = [], {}
    for at, name, gain in sorted(events, key=lambda e: e[0]):
        sid = resolve(name)
        if not sid:
            print(f"[sfx] unknown sound '{name}' skipped")
            continue
        x = cache.setdefault(sid, _load(sid))
        info = SOUNDS[sid]
        p = int(round((at - info["sync"]) * SR))
        if p < 0:                       # not enough room before the moment: trim the start, with a tiny fade
            x = x[-p:].copy()
            f = min(len(x), int(0.02 * SR))
            x[:f] *= np.linspace(0, 1, f)[:, None]
            p = 0
        m = min(len(x), n - p)
        if m <= 0:
            continue
        mix[p:p + m] += x[:m] * 10 ** ((ref + info["under_voice_db"] + gain) / 20)
        placed.append({"at": round(at, 2), "sound": sid})
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    return placed


def media_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


def reel_events(script, durs=None):
    """Automatic plan: a soft boom on the hook, a different soft sound on each scene change, a touch on some
    headlines, a number sound when the headline is a number. A scene's "sfx" field takes over that scene:
    durs: real length of each scene file (a little longer than planned), so sounds don't drift.
    "none", a name ("camera"), or [{"sound": "drum", "at": 1.2}] with seconds into the scene."""
    rng = random.Random(sum(map(ord, script.get("episode", "") + script.get("topic", ""))))
    pool = CUTS.get(script.get("theme"), CUTS["default"])
    k = rng.randrange(len(pool))
    ev, t, numbers = [], 0.0, 0
    scenes = script["scenes"]
    durs = durs or [sc["dur"] for sc in scenes]
    for i, sc in enumerate(scenes):
        own = sc.get("sfx")
        if i:
            ev.append((t, pool[(k + i) % len(pool)], 0))
        if isinstance(own, str) and own.strip():
            if own != "none":
                ev.append((t + 0.2, own, 0))
        elif isinstance(own, list):
            for o in own:
                if isinstance(o, dict) and o.get("sound"):
                    try:
                        at = float(o.get("at", 0.2))
                    except (TypeError, ValueError):
                        at = 0.2
                    ev.append((t + min(max(at, 0), durs[i]), o["sound"], 0))
        elif i == 0:
            ev.append((0.08, "boom-hit-soft", 0))
        elif DIGITS.search(sc.get("on_screen") or ""):
            ev.append((t + 0.25, NUMBERS[numbers % 3], 0))
            numbers += 1
        elif i % 2 == 0:
            ev.append((t + 0.2, HEADLINES[(i // 2) % 2], 0))
        t += durs[i]
    ev.append((t, "whoosh-slow-soft", 0))           # into the end card
    ev.append((t + 0.3, "boom-hit-soft", 0))        # logo lands
    return [(at, name, g + LIFT.get(resolve(name), 4)) for at, name, g in ev]
