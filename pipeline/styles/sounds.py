"""Which background sound, effects and narrator a Multan reel gets, and where the effects land.

Zee picked four voices, five beds and ten effects on Dec 28 2026 and wants them to take turns. The topic's theme says which ones
fit (VOICES, BEDS, EFFECTS in city.json); of those the one not used for longest wins, never the one used in the reel just before
or after. Shrines and graves only get the lists under "calm": no drums, bangles or hammers there.

    CITY=multan python -m pipeline.styles.sounds blue-pottery        which narrator is next, and the words to record
"""
import json, re, subprocess, sys, wave
import numpy as np
from .. import config, sfx

SR = 48000
DIR = config.CITY_DIR / "sounds"
# seconds of the file that repeat without a seam, the length of one beat, and how much of the file's own ending fade is undone
LOOP = {"rubab_shaam": (4.8, 24.0, .6), "bansuri_subah": (10.5, 26.6, .875), "dholak_gali": (16 * 60 / 208, 80 * 60 / 208, 60 / 104),
        "santoor_tiles": (4.0, 20.0, .5), "harmonium_purana_shehr": (0.0, 27.2, .85)}
ON_BEAT = ("dholak_gali", "rubab_shaam", "santoor_tiles")          # fast_moves cuts on the beat, so it needs one of these


def turn(names, history, day, key, off=()):
    """The name not used for longest; the order given breaks a tie."""
    past = sorted((h for h in history if h.get("post_date") and h.get("post_date") != day), key=lambda h: h["post_date"])
    has = lambda h, n: n in (h.get(key) if isinstance(h.get(key), list) else [h.get(key)])
    beside = [h for h in past if h["post_date"] < day][-1:] + [h for h in past if h["post_date"] > day][:1]
    free = [n for n in names if n not in off and not any(has(h, n) for h in beside)] or [n for n in names if n not in off] or list(names)
    last = lambda n: max((h["post_date"] for h in past if has(h, n) and h["post_date"] < day), default="")
    return min(free, key=last)


def _fits(table, script, sacred):
    return table["calm"] if sacred else table.get(script.get("theme")) or sorted({n for k, v in table.items() for n in v})


def narrator(script, history, day, sacred):
    return script.get("voice") or turn(_fits(config.VOICES, script, sacred), history, day, "voice")


def bed(script, history, day, sacred, style):
    names = _fits(config.BEDS, script, sacred)
    if script.get("bed") in LOOP and not sacred:
        return script["bed"]
    if style in ("big_words", "fast_moves"):
        names = [n for n in names if n in ON_BEAT] or ON_BEAT
    return turn(names, history, day, "bed")


def beat(name):
    return LOOP[name][2]


def _mp3(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def play(name, path, seconds):
    """The bed, repeated on its own bars until it is long enough, as loud as every other bed."""
    x = _mp3(DIR / "beds" / f"{name}.mp3")
    a, b, _ = LOOP[name]
    t = np.arange(len(x)) / SR
    x *= (1 / np.clip((28 - t) / 2, .25, 1))[:, None]              # the file fades out over its last two seconds
    a, b, n, k = int(a * SR), int(b * SR), int(seconds * SR), int(.06 * SR)
    b = min(b, len(x) - k)
    out, at = x[:b + k].copy(), b
    up = np.sin(np.linspace(0, np.pi / 2, k))[:, None]
    while len(out) < n + k:                                        # a short blend where one round meets the next
        more = x[a:b + k].copy()
        out[at:at + k] = out[at:at + k] * up[::-1] + more[:k] * up
        out = np.concatenate([out[:at + k], more[k:]])
        at += b - a
    out = out[:n]
    out = np.tanh(out * .22 / max(1e-6, np.sqrt(np.mean(out ** 2))))
    out *= .7 / max(1e-6, np.abs(out).max())
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    return path


def _said(sc, word):
    bare = lambda x: re.sub(r"[^\w]", "", x)
    return next((w["start"] for w in sc.get("words") or [] if bare(w["text"]).startswith(bare(word))), None)


def events(script, durs, moves, history, day, sacred):
    """(moment, sound, extra dB). moves: the style's own soft sounds for scene changes. A scene can say what it wants in "sfx":
    "none", a name, or a list of {"sound", "at": seconds} or {"sound", "on": "a word the narrator says"}."""
    fits = _fits(config.EFFECTS, script, sacred)
    used, ev, t, since = [], [], 0.0, 1

    def add(at, name, gain=0):
        ev.append((at, name, gain))
        if name in sfx.CITY:
            used.append(name)

    for i, sc in enumerate(script["scenes"]):
        own = sc.get("sfx")
        if i:
            ev.append((t, moves[i % len(moves)], sfx.LIFT.get(moves[i % len(moves)], 4) - 2))
        if isinstance(own, str) and own.strip():
            own = [] if own == "none" else [{"sound": own}]
        if isinstance(own, list):
            for o in own:
                at = _said(sc, o["on"]) if o.get("on") else o.get("at")
                if at is None:
                    at = max(.25, sfx.info_of(o["sound"])["sync"])
                if sacred and o["sound"] in sfx.CITY and o["sound"] not in fits:
                    continue
                add(t + min(max(float(at), 0), durs[i]), o["sound"], float(o.get("gain", 0)))
            since = 0
        elif i == 0 or since >= 1:                                  # every other scene, so the narrator has room
            name = turn(fits, history, day, "effects", used)
            add(t + max(.25, sfx.info_of(name)["sync"]), name, 0 if i else 2)
            since = 0
        else:
            since += 1
        for at in sc.get("mark_at") or []:                          # a light tap as each label opens
            ev.append((t + at, "tile_tap", -4))
        t += durs[i]
    ev.append((t, "whoosh-slow-soft", 2))
    ends = config.EFFECTS["ends_calm" if sacred else "ends"]
    add(t + .35, turn(ends, history, day, "effects", used), 0)      # the logo lands
    script["effects"] = list(dict.fromkeys(used))
    return ev


def main():
    import datetime
    from . import is_sacred
    word = sys.argv[1]
    f = next(p for p in sorted(config.QUEUE.glob("*.json")) if word in p.name)
    h = config.DATA / "history.json"
    s = json.loads(f.read_text(encoding="utf-8"))
    day = (sys.argv[2:] or [str(datetime.date.today())])[0]
    print("Voice:", narrator(s, json.loads(h.read_text()) if h.exists() else [], day, is_sacred(s)), "\n")
    print("\n\n".join(x["vo"].strip() for x in s["scenes"]))


if __name__ == "__main__":
    main()
