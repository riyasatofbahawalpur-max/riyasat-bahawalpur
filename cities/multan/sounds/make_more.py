"""More Multan sound effects, made in code like the first ten (numpy only, nothing to license), and the timing list for all of them.
Run from the repository: python cities/multan/sounds/make_more.py
Zee picked the five beds and the first ten effects on Dec 28 2026; those files are his picks and are never made again here."""
import json, subprocess, tempfile, wave
from pathlib import Path
import numpy as np

SR, HERE = 44100, Path(__file__).resolve().parent
rng = np.random.default_rng(61)
T = lambda d: np.arange(int(d * SR)) / SR
hz = lambda m: 440 * 2 ** ((m - 69) / 12)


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


def pluck(m, d, bright=.5):
    p = SR / hz(m)
    n = int(p)
    b = rng.uniform(-1, 1, n)
    k = int(1 + (1 - bright) * 8)
    b = np.convolve(np.r_[b, b], np.ones(k) / k, "same")[:n]
    b, out = b - b.mean(), []
    for _ in range(int(d * SR / n) + 1):
        out.append(b)
        b = .997 * (.5 * b + .25 * np.roll(b, 1) + .25 * np.roll(b, -1))
    y = np.concatenate(out)
    y = np.interp(np.arange(int(d * SR)) / (p / n), np.arange(len(y)), y)
    return y * np.minimum(1, (d - T(d)[:len(y)]) / .08)


class Mix:
    def __init__(s, d):
        s.d, s.x, s.w = d, np.zeros((int(d * SR), 2)), np.zeros((int(d * SR), 2))

    def add(s, y, at, g=1., pan=0., wet=.2):
        a = int(max(0, at) * SR)
        n = min(len(y), len(s.x) - a)
        if n > 0:
            st = y[:n, None] * g * np.array([np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)])
            s.x[a:a + n] += st
            s.w[a:a + n] += st * wet
        return s

    def done(s, room=.9, peak=.8):
        t = T(room)
        n, out = len(s.x) + len(t), s.x.copy()
        for c in range(2):
            ir = filt(rng.normal(size=len(t)) * np.exp(-t * 6.9 / room), 180, 4500)
            ir /= np.sqrt((ir ** 2).sum())
            out[:, c] += np.fft.irfft(np.fft.rfft(s.w[:, c], n) * np.fft.rfft(ir, n), n)[:len(s.x)]
        out *= np.clip((s.d - T(s.d)[:len(out)]) / .15, 0, 1)[:, None]
        out = np.tanh(out / np.abs(out).max() * 1.2)
        return out * peak / np.abs(out).max()


def potter_wheel():
    """The low turning whirr of a potter's wheel."""
    d, t = 1.8, T(1.8)
    turn = .62 + .38 * np.sin(2 * np.pi * (3.4 * t + .5 * t ** 2))
    y = (noise(d, 70, 420) * 1.2 + noise(d, 700, 1900) * .22) * turn + .25 * np.sin(2 * np.pi * 88 * t) * turn
    return Mix(d).add(y * swell(d, .7), 0, 1, 0, .1)


def brush_sweep():
    """Two soft strokes of a brush on clay."""
    m = Mix(1.2)
    for at, d, g, pan in ((.0, .5, 1, -.2), (.5, .6, .7, .2)):
        m.add(noise(d, 1400, 7000) * swell(d, d * .4) * (.8 + .2 * noise(d, 20, 60)), at, g, pan, .1)
    return m


def water_pour():
    """Water poured into a clay pot."""
    m = Mix(1.7)
    for _ in range(70):
        d = rng.uniform(.03, .09)
        t, f = T(d), rng.uniform(420, 1500)
        at = 1.4 * rng.beta(1.6, 1.8)
        m.add(np.sin(2 * np.pi * f * (1 + 2.2 * t / d * .4) * t) * np.sin(np.pi * t / d) ** 2, at, rng.uniform(.15, .55), rng.uniform(-.4, .4), .3)
    return m.add(noise(1.6, 900, 5000) * swell(1.6, .6), 0, .12)


def ghee_sizzle():
    """Halwa or a jalebi meeting hot ghee."""
    d, t = 1.6, T(1.6)
    e = np.minimum(1, t / .03) * np.exp(-t * 1.7)
    pops = np.where(rng.random(len(t)) < .004 * e, rng.uniform(-1, 1, len(t)), 0)
    pops = np.convolve(pops, np.exp(-T(.006) * 700) * np.sin(2 * np.pi * 2600 * T(.006)), "same")
    return Mix(d).add((noise(d, 2600, 9500) * .5 + pops * 1.3) * e, 0, 1, 0, .08)


def ladle_tap():
    """A steel ladle knocked on the rim of a big pot."""
    m, parts = Mix(1.4), ((1, .9, 9), (2.32, .6, 13), (3.87, .35, 20), (5.6, .2, 32))
    for at, f, g in ((.01, 640, 1), (.17, 655, .65)):
        m.add(ring(f, .9, parts) + .3 * noise(.9, 1500, 8000) * np.exp(-T(.9) * 220), at, g, 0, .25)
    return m


def clay_crack():
    """A pot that cracks: a snap, then small pieces."""
    m, t = Mix(1.1), T(.3)
    m.add(noise(.3, 900, 6500) * np.exp(-t * 60) + .8 * np.sin(2 * np.pi * 250 * t) * np.exp(-t * 45), .02, 1.2)
    for at in (.06, .09, .15, .21, .30, .36, .47):
        f = rng.uniform(1500, 3200)
        m.add(ring(f, .14, ((1, 1, 60), (1.7, .5, 90))) + .4 * noise(.14, 1800, 7000) * np.exp(-T(.14) * 150), at, rng.uniform(.2, .5), rng.uniform(-.5, .5))
    return m


def ghungroo():
    """Ankle bells, one shake."""
    m = Mix(1.2)
    for beat, g in ((.01, .6), (.16, .75), (.31, 1)):
        for _ in range(9):
            m.add(ring(rng.uniform(3000, 5200), .3, ((1, 1, 26), (1.49, .5, 34))), beat + abs(rng.normal(0, .012)), g * rng.uniform(.12, .3), rng.uniform(-.5, .5))
    return m


def santoor_rise():
    """Quick rising santoor notes, for a number or a reveal."""
    m = Mix(1.9)
    for i, n in enumerate((64, 67, 71, 74, 76, 79, 83)):
        m.add(ring(hz(n), 1.2, ((1, 1, 3.2), (2.003, .5, 5), (3.01, .28, 7), (4.03, .15, 9))) + .15 * noise(1.2, 2000, 8000) * np.exp(-T(1.2) * 260),
              .01 + i * .085, .4 + .09 * i, -.3 + .1 * i, .4)
    return m


def rubab_strum():
    """One open strum of the rubab, to land a title."""
    m = Mix(2.0)
    for i, n in enumerate((50, 57, 62, 66, 69)):
        m.add(pluck(n, 1.9, .5), .01 + i * .028, .8, -.2 + .1 * i, .3)
    return m


def desert_wind():
    """A soft gust, for a quiet scene change."""
    d, t = 1.5, T(1.5)
    y = noise(d, 180, 900) + .4 * noise(d, 900, 2600) * (.6 + .4 * np.sin(2 * np.pi * 2.1 * t))
    return Mix(d).add(y * swell(d, .6), 0, 1, 0, .1)


def pigeon_wings():
    """Pigeons leaving a roof."""
    d, m = 1.4, Mix(1.4)
    for _ in range(3):
        rate, at, k = rng.uniform(11, 14), rng.uniform(0, .2), 0
        while at < 1.2:
            m.add(noise(.05, 300, 2600) * np.sin(np.pi * T(.05) / .05) ** 2, at, np.exp(-at * 1.3) * rng.uniform(.6, 1), rng.uniform(-.2, .2) + at * .5)
            at += 1 / rate
    return m


def wooden_door():
    """An old haveli door: the latch, then a short creak."""
    m, t = Mix(1.6), T(.25)
    m.add(np.sin(2 * np.pi * 140 * t) * np.exp(-t * 28) + .6 * noise(.25, 300, 2400) * np.exp(-t * 60), .01, 1)
    d = .9
    t = T(d)
    f = 210 + 90 * np.sin(np.pi * t / d) + 14 * np.sin(2 * np.pi * 9 * t)
    ph = np.cumsum(f) / SR
    m.add(filt((2 * (ph % 1) - 1) * (.6 + .4 * np.sin(2 * np.pi * 31 * t)), 350, 2600) * swell(d, .4), .3, .5, .1, .3)
    return m


MORE = [potter_wheel, brush_sweep, water_pour, ghee_sizzle, ladle_tap, clay_crack, ghungroo, santoor_rise, rubab_strum, desert_wind, pigeon_wings, wooden_door]
# moment of the sound that must land on the picture (seconds; None = its first hit), and how far under the narrator it sits
SYNC = {"potter_wheel": .5, "brush_sweep": .2, "water_pour": .3, "desert_wind": .6, "kiln_breath": .45, "flute_flick": .3, "dholak_roll": 1.25, "santoor_rise": .5}
UNDER = {"kiln_breath": -3, "potter_wheel": -4, "desert_wind": -4, "ghee_sizzle": -5, "glass_bangles": -6, "ghungroo": -6, "clay_crack": -4, "tile_tap": -5}


def load(p):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def loudest(x):
    """RMS of its loudest 0.1 s in dB, so a click and a gust can be set to the same loudness."""
    e = np.convolve((x ** 2).mean(1), np.ones(SR // 10) / (SR // 10), "same")
    return 10 * np.log10(max(1e-9, e.max()))


def main():
    for fn in MORE:
        x = fn().done()
        with tempfile.TemporaryDirectory() as d:
            w = Path(d) / "x.wav"
            with wave.open(str(w), "wb") as f:
                f.setnchannels(2)
                f.setsampwidth(2)
                f.setframerate(SR)
                f.writeframes((x * 32767).astype("<i2").tobytes())
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w), "-b:a", "128k", str(HERE / "effects" / f"{fn.__name__}.mp3")], check=True)
    rows, docs = {}, {f.__name__: f.__doc__ for f in MORE}
    for p in sorted((HERE / "effects").glob("*.mp3")):
        x = load(p)
        a = np.abs(x).max(1)
        first = float(np.argmax(a > .35 * a.max()) / SR)
        rows[p.stem] = {"sync": round(SYNC.get(p.stem, first), 3), "dur": round(len(x) / SR, 2), "level_db": round(-20 - loudest(x), 1),
                        "under_voice_db": UNDER.get(p.stem, -3), "picked_by": "Zee" if p.stem not in docs else "new", "what": docs.get(p.stem, "")}
    (HERE / "effects.json").write_text("{\n" + ",\n".join(f' "{k}": {json.dumps(v)}' for k, v in rows.items()) + "\n}\n")
    for k, v in rows.items():
        print(f"{k:15s} {v}")


if __name__ == "__main__":
    main()
