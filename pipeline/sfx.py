"""Sound effects for the reels (CC0 kit in assets/sfx). Each sound is placed so its sync point lands exactly on
the moment (cut, headline, reveal), and is set a few dB under the narrator."""
import json, os, random, re, subprocess, wave
from pathlib import Path
import numpy as np
from . import config

SR = 48000
DIR = Path(__file__).resolve().parent.parent / "assets" / "sfx"
SOUNDS = json.loads((DIR / "sounds.json").read_text()) if (DIR / "sounds.json").exists() else {}
# Rensei's pack: only the timing data is in this public repo; the audio is fetched from the shared Drive link at
# render time. If a file can't be fetched, STAND_IN is used, so a reel never fails because of a sound.
PACK = json.loads((DIR / "pack.json").read_text()) if (DIR / "pack.json").exists() else {}
CACHE = Path(os.getenv("SFX_CACHE") or Path.home() / ".cache" / "sfx-pack")
STAND_IN = {"r-button-1": "pop-small-in", "r-button-2": "pop-medium-in", "r-button-3": "pop-small-in",
            "r-move-1": "whoosh-fast-soft", "r-move-2": "whoosh-medium-soft", "r-move-3": "whoosh-fast-soft",
            "r-move-warp": "whoosh-slow-soft", "r-wipe": "whoosh-slow-soft", "r-speed": "whoosh-medium-medium",
            "r-riser": "riser-2s-soft", "r-riser-glass": "riser-1s-soft", "r-impact-drop": "boom-drop-soft",
            "r-impact-wobble": "boom-hit-medium", "r-count": "data-countup-medium", "r-count-spin": "data-countup-short",
            "r-power-up": "riser-1s-soft", "r-enter": "click-button-medium", "r-type": "keyboard-typing-steady-medium",
            "r-click-beatbox": "pop-medium-in"}
_failed = set()
# A city can bring sounds of its own (cities/<city>/sounds/effects.json and effects/*.mp3). Bahawalpur has none.
OWN = config.CITY_DIR / "sounds" if config.CITY != "bahawalpur" else None
CITY = json.loads((OWN / "effects.json").read_text()) if OWN and (OWN / "effects.json").exists() else {}


def pack_file(name):
    """Local path of a pack sound, downloading it once; None if it can't be fetched."""
    info = PACK[name]
    f = CACHE / f"{name}.{info['ext']}"
    if f.exists():
        return f
    if name in _failed:
        return None
    try:
        import requests
        r = requests.get("https://drive.google.com/uc", params={"export": "download", "id": info["id"]}, timeout=40)
        ok = r.ok and (r.content[:4] == b"RIFF" or r.content[:3] == b"ID3" or r.content[:1] == b"\xff")
        if not ok:
            raise RuntimeError(f"HTTP {r.status_code}, not audio")
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
        return f
    except Exception as e:
        print(f"[sfx] {name} not available ({str(e)[:120]}), using {STAND_IN.get(name)}")
        _failed.add(name)
        return None


def info_of(sid):
    return CITY.get(sid) or PACK.get(sid) or SOUNDS[sid]

# scene changes: quiet and organic for places/history, a bit quicker for news
CUTS = {
    "tareekh": ["props-page-turn", "whoosh-slow-soft", "whoosh-medium-soft"],
    "then_now": ["props-page-turn", "whoosh-slow-soft", "whoosh-medium-soft"],
    "khabar": ["r-wipe", "whoosh-fast-soft", "r-move-2", "r-speed", "whoosh-medium-soft"],
    "default": ["whoosh-medium-soft", "r-wipe", "whoosh-slow-soft", "r-move-2"],
}
HEADLINES = ["impact-light-soft", "foley-paper-touch"]
HEADLINES_NEWS = ["r-button-2", "r-button-1", "r-click-beatbox"]
HOOKS = {"khabar": "r-impact-drop", "property_students": "r-impact-drop", "modern_food": "r-impact-drop",
         "modern_business": "r-impact-drop", "pride": "r-impact-wobble"}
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
    "knock": "foley-wood-touch", "count": "r-count", "number": "data-number-land",
    "riser": "r-riser", "glass": "r-riser-glass", "bassdrop": "r-impact-drop", "wobble": "r-impact-wobble",
    "wipe": "r-wipe", "warp": "r-move-warp", "speed": "r-speed", "power": "r-power-up", "spin": "r-count-spin",
    "click": "r-button-2", "beatbox": "r-click-beatbox", "typing": "r-type",
}
DIGITS = re.compile(r"[0-9۰-۹٠-٩]")


def resolve(name):
    if name in CITY:
        return name
    name = ALIASES.get(name, name)
    if name in PACK:
        if pack_file(name):
            return name
        name = STAND_IN.get(name)
    return name if name in SOUNDS and (DIR / f"{name}.wav").exists() else None


def _load(name):
    src = OWN / "effects" / f"{name}.mp3" if name in CITY else pack_file(name) if name in PACK else DIR / f"{name}.wav"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-f", "f32le", "-ac", "2",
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
        info = info_of(sid)
        p = int(round((at - info["sync"]) * SR))
        if p < 0:                       # not enough room before the moment: trim the start, with a tiny fade
            x = x[-p:].copy()
            f = min(len(x), int(0.02 * SR))
            x[:f] *= np.linspace(0, 1, f)[:, None]
            p = 0
        m = min(len(x), n - p)
        if m <= 0:
            continue
        mix[p:p + m] += x[:m] * 10 ** ((ref + info.get("level_db", 0) + info["under_voice_db"] + gain) / 20)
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
    cuts = config.SFX_CUTS or CUTS
    pool = cuts.get(script.get("theme"), cuts["default"])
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
            ev.append((0.08, HOOKS.get(script.get("theme"), "boom-hit-soft"), 0))
        elif DIGITS.search(sc.get("on_screen") or ""):
            ev.append((t + 0.25, NUMBERS[numbers % 3], 0))
            numbers += 1
        elif i % 2 == 0:
            heads = HEADLINES_NEWS if script.get("theme") == "khabar" else HEADLINES
            ev.append((t + 0.2, heads[(i // 2) % len(heads)], 0))
        t += durs[i]
    ev.append((t, "whoosh-slow-soft", 0))           # into the end card
    ev.append((t + 0.3, "boom-hit-soft", 0))        # logo lands
    return [(at, name, g + LIFT.get(resolve(name), 4)) for at, name, g in ev]


if __name__ == "__main__":          # python -m pipeline.sfx : check that every pack sound can be fetched
    got = [n for n in PACK if pack_file(n)]
    print(f"[sfx] pack: {len(got)}/{len(PACK)} sounds fetched")
    for n in got:
        print("  ", n, len(_load(n)) / SR, "s")
    raise SystemExit(0 if len(got) == len(PACK) else 1)
