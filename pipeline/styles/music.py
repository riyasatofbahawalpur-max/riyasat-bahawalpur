"""One music bed for each style, made in code, so there is nothing to license. All sit on the notes of Raag Multani."""
import wave
import numpy as np
from .. import sfx

SR = 48000
SCALE = [1, 6 / 5, 45 / 32, 3 / 2, 15 / 8, 2, 12 / 5]


def _put(b, at, x, g=1.0):
    a = int(max(0, at) * SR)
    m = min(len(x), len(b) - a)
    if m > 0:
        b[a:a + m] += x[:m] * g


def _t(d):
    return np.arange(int(d * SR)) / SR


def _low(x, f):
    q = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / (1 + (q / f) ** 4) ** .5, len(x))


def _pluck(f, d=1.6, br=3.2):
    u = _t(d)
    return sum(np.sin(2 * np.pi * f * k * u * (1 + .0004 * k)) * np.exp(-u * (br + 1.3 * k)) / k ** .9 for k in range(1, 9)) * np.minimum(1, u / .004) * .5


def _kalimba(f, d=1.1):
    u = _t(d)
    return (np.sin(2 * np.pi * f * u) * np.exp(-u * 5) + .35 * np.sin(2 * np.pi * f * 2.76 * u) * np.exp(-u * 16)
            + .12 * np.sin(2 * np.pi * f * 5.4 * u) * np.exp(-u * 30)) * np.minimum(1, u / .002)


def _kit(name, cut=None):
    """A sound from the CC0 kit, as loud as it goes."""
    x = sfx._load(name).mean(1).astype(np.float64)
    x = x / max(1e-9, np.abs(x).max())
    return x[:int(cut * SR)] if cut else x


def cinema(n, sec, rng, sa):
    """A quiet drone with a slow string now and then."""
    t = np.arange(n) / SR
    m = .5 * np.sin(np.pi * sa * t) * (.8 + .2 * np.sin(t * .7)) + .22 * np.sin(2 * np.pi * sa * 1.001 * t)
    at, k = 0.0, 0
    while at < sec:                                                 # soft chords that swell and go
        for f, g in ((sa, .15), (sa * SCALE[[3, 2, 3, 1][k % 4]], .12), (sa * SCALE[[5, 4, 1, 3][k % 4]], .06)):
            e = np.clip((t - at) / 1.8, 0, 1) * np.clip((at + 7.5 - t) / 2, 0, 1)
            m += g * e * e * (3 - 2 * e) * sum(np.sin(2 * np.pi * f * j * (1 + d) * t + j) / j ** 1.5 for j in (1, 2, 3) for d in (-.0018, .0016))
        at, k = at + 5.5, k + 1
    m += _low(rng.normal(0, 1, n), 900) * .05
    at, k = .1, 0
    while at < sec:
        x = _pluck(sa * SCALE[[0, 3, 1, 2, 0, 3, 4, 2][k % 8]], 3.2, 1.2)
        _put(m, at, x, .5)
        _put(m, at + .33, x, .14)
        at, k = at + rng.uniform(1.9, 2.7), k + 1
    return m


def scrapbook(n, sec, rng, sa):
    """A light thumb-piano tune with wood taps."""
    m, st = np.zeros(n), .3
    tune = [0, 3, 4, 3, 1, 3, 2, 1, 0, 1, 3, 5, 4, 3, 1, 0]
    tap = _kit("foley-wood-touch")
    for i in range(int(sec / st)):
        k = tune[i % 16] if (i // 16) % 2 == 0 else tune[(i * 3 + 5) % 16]
        if i % 2 == 0 or i % 8 in (3, 7):
            _put(m, i * st + .02 * rng.random(), _kalimba(sa * (2 if i % 8 == 0 else 4) * SCALE[k]), .34 if i % 2 == 0 else .2)
        if i % 8 == 0:
            _put(m, i * st, _pluck(sa, 1.8, 2.4), .4)
        if i % 4 == 2:
            _put(m, i * st, tap, .18)
    return m


def big_words(n, sec, rng, sa):
    """A dhol at 100 beats a minute with a low bass; big_words.py moves its pictures on this beat."""
    m, st = np.zeros(n), .15
    u, v, c, b = _t(.38), _t(.09), _t(.16), _t(.26)
    dha = np.sin(2 * np.pi * (62 * u - 2.5 * np.exp(-u * 22))) * np.exp(-u * 9)
    na = (np.sin(2 * np.pi * 390 * v) * .7 + rng.normal(0, .35, len(v))) * np.exp(-v * 55)
    clap = rng.normal(0, 1, len(c))
    clap = (clap - _low(clap, 1100)) * np.exp(-c * 28)
    for i in range(int(sec / st)):
        a, p = i * st, "D..nD.n.D.nnD.n."[i % 16]
        if p == "D":
            _put(m, a, dha, .95)
        if p == "n":
            _put(m, a, na, .34)
        if i % 8 == 4:
            _put(m, a, clap, .2)
        if i % 2 == 0:
            f = sa / 2 * [1, 1, 6 / 5, 1, 1, 3 / 2, 6 / 5, 15 / 16][(i // 2) % 8]
            _put(m, a, (np.sin(2 * np.pi * f * b) + .4 * np.sin(4 * np.pi * f * b)) * np.exp(-b * 7), .36)
        if i % 16 in (6, 14):
            _put(m, a, _pluck(sa * 2 * SCALE[3 if i % 16 == 6 else 1], .8, 4), .28)
    return m


def pointers(n, sec, rng, sa):
    """A soft clock and a low pulse."""
    t = np.arange(n) / SR
    m = sum(g * np.sin(2 * np.pi * f * t) * (.85 + .15 * np.sin(t * .5)) for f, g in ((sa, .10), (sa * 1.5, .07), (sa * 2, .05)))
    tick, b = _kit("mechanical-shutter-light", .05), _t(.22)
    for i in range(int(sec / .5)):
        _put(m, i * .5, tick, .10 if i % 2 else .16)
    for i in range(int(sec / .25)):
        if i % 8 in (0, 3, 6):
            _put(m, i * .25, np.sin(2 * np.pi * sa * [1, 1.5, 1.2, 1.5][(i // 8) % 4] * b) * np.exp(-b * 14), .4)
    return m


def make(style, path, seconds, seed=7):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    m = globals()[style](n, seconds, rng, 138.6 * rng.choice([1.0, 1.0595, .9439]))
    m = np.tanh(m * .22 / max(1e-6, np.sqrt(np.mean(m ** 2))))      # all four equally loud, peaks rounded off
    m *= .7 / max(1e-6, np.abs(m).max())
    d = int(.012 * SR)
    st = np.stack([m, np.concatenate([np.zeros(d), m[:-d]])], 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())
    return path
