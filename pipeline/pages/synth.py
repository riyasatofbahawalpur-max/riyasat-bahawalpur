"""Tools for a page's own sounds, made in code: nothing to license, nothing to be claimed. Used by cities/<page>/sounds/make.py."""
import json, subprocess, tempfile, wave
from pathlib import Path
import numpy as np

SR = 48000
T = lambda d: np.arange(int(d * SR)) / SR
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
rng = np.random.default_rng(14)


def filt(x, lo=0, hi=20000):
    X, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / SR) + 1e-6
    g = 1 / np.sqrt(1 + (f / hi) ** 6)
    if lo:
        g /= np.sqrt(1 + (lo / f) ** 6)
    return np.fft.irfft(X * g, len(x))


def noise(d, lo, hi):
    x = filt(rng.normal(size=int(d * SR)), lo, hi)
    return x / np.abs(x).max()


def swell(d, peak):
    """0 to 1 and back, highest at `peak` seconds."""
    t = T(d)
    return np.where(t < peak, np.sin(np.pi / 2 * np.clip(t / peak, 0, 1)) ** 2, np.cos(np.pi / 2 * np.clip((t - peak) / (d - peak), 0, 1)) ** 2)


def ring(f, d, parts):
    t = T(d)
    return sum(a * np.exp(-t * k) * np.sin(2 * np.pi * f * h * t) for h, a, k in parts)


def bowed(m, d, players=5, dark=6.0, rise=.9, fall=1.3):
    """A small group playing one long low note together: each a little out of tune, with a slow vibrato."""
    t, f, y = T(d), hz(m), np.zeros((int(d * SR), 2))
    for p in range(players):
        late, out = rng.uniform(0, .18), 1 + rng.normal(0, .0016)
        vib = .0028 * np.sin(2 * np.pi * rng.uniform(4.4, 5.3) * t + rng.uniform(0, 6)) * np.clip((t - .7) / 1.2, 0, 1)
        ph = 2 * np.pi * np.cumsum(f * out * (1 + vib)) / SR
        v = sum(np.sin(k * ph + rng.uniform(0, 6)) / k * np.exp(-k / dark) * (1.25 if k in (2, 3) else 1) for k in range(1, 15) if k * f < 5200)
        v *= 1 + .05 * np.sin(2 * np.pi * rng.uniform(.3, .7) * t + rng.uniform(0, 6))
        env = np.clip((t - late) / rise, 0, 1) ** 1.4 * np.clip((d - t) / fall, 0, 1) ** 1.2
        pan = (p / max(1, players - 1) - .5) * .9
        y += (v * env)[:, None] * [np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)]
    return y / players


def pluck(m, d, bright=.5):
    n = int(SR / hz(m))
    b = rng.uniform(-1, 1, n)
    k = int(1 + (1 - bright) * 8)
    b = np.convolve(np.r_[b, b], np.ones(k) / k, "same")[:n]
    b, out = b - b.mean(), []
    for _ in range(int(d * SR / n) + 2):
        out.append(b)
        b = .996 * (.5 * b + .25 * np.roll(b, 1) + .25 * np.roll(b, -1))
    y = np.concatenate(out)
    y = np.interp(np.arange(int(d * SR)) * (n * hz(m) / SR), np.arange(len(y)), y)
    return y * np.minimum(1, (d - T(d)[:len(y)]) / .1)


def drum(f=58, d=1.1, hit=.25):
    """A big soft frame drum."""
    t = T(d)
    return np.sin(2 * np.pi * np.cumsum(f * (1 + .55 * np.exp(-t * 22))) / SR) * np.exp(-t * 5.2) + hit * filt(rng.normal(size=len(t)), 60, 700) * np.exp(-t * 34)


class Mix:
    def __init__(s, d, circle=False):
        s.d, s.circle = d, circle
        s.x, s.w = np.zeros((int(d * SR), 2)), np.zeros((int(d * SR), 2))

    def add(s, y, at=0.0, g=1., pan=0., wet=.2):
        """circle: what runs past the end goes on at the start, so the round has no seam."""
        if y.ndim == 1:
            y = y[:, None] * np.array([np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)])
        i = int(max(0, at) * SR)
        if s.circle:
            k = (i + np.arange(len(y))) % len(s.x)
            np.add.at(s.x, k, y * g)
            np.add.at(s.w, k, y * g * wet)
        else:
            n = min(len(y), len(s.x) - i)
            if n > 0:
                s.x[i:i + n] += y[:n] * g
                s.w[i:i + n] += y[:n] * g * wet
        return s

    def done(s, room=1.2, peak=.8, lo=120, hi=4200):
        t, out = T(room), s.x.copy()
        n = len(s.x) if s.circle else len(s.x) + len(t)
        for c in range(2):
            ir = filt(rng.normal(size=len(t)) * np.exp(-t * 6.9 / room), lo, hi)
            ir /= np.sqrt((ir ** 2).sum())
            out[:, c] += np.fft.irfft(np.fft.rfft(s.w[:, c], n) * np.fft.rfft(ir, n), n)[:len(s.x)]
        if not s.circle:
            out *= np.clip((s.d - T(s.d)[:len(out)]) / .15, 0, 1)[:, None]
        out = np.tanh(out / np.abs(out).max() * 1.15)
        return out * peak / np.abs(out).max()


def write(x, path, *codec):
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "x.wav"
        with wave.open(str(w), "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(SR)
            f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w), *codec, str(path)], check=True)


def save_beds(here, beds, beat={}):
    """beat: name -> seconds, for edits that cut on it. beds: functions that give one round. Its first second is added again at the end, for the blend into the next round."""
    rows = {}
    for fn in beds:
        x = fn()
        write(np.concatenate([x, x[:SR]]), here / "beds" / f"{fn.__name__}.ogg", "-c:a", "libvorbis", "-q:a", "4")
        rows[fn.__name__] = {"round": round(len(x) / SR, 4), "what": fn.__doc__, **({"beat": beat[fn.__name__]} if fn.__name__ in beat else {})}
    (here / "beds.json").write_text(json.dumps(rows, indent=1) + "\n")


def save_effects(here, effects, sync, under):
    """sync: the moment of the sound that lands on the picture (else its first hit). under: how far below the narrator it sits."""
    rows = {}
    for fn in effects:
        x = fn().done()
        write(x, here / "effects" / f"{fn.__name__}.mp3", "-b:a", "128k")
        a = np.abs(x).max(1)
        e = np.convolve((x ** 2).mean(1), np.ones(SR // 10) / (SR // 10), "same")
        rows[fn.__name__] = {"sync": round(sync.get(fn.__name__, float(np.argmax(a > .35 * a.max()) / SR)), 3), "dur": round(len(x) / SR, 2),
                             "level_db": round(-20 - 10 * np.log10(max(1e-9, e.max())), 1), "under_voice_db": under.get(fn.__name__, -4), "what": fn.__doc__}
    (here / "effects.json").write_text("{\n" + ",\n".join(f' "{k}": {json.dumps(v)}' for k, v in rows.items()) + "\n}\n")
