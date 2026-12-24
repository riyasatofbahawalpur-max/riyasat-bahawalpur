"""Copyright-free audio made in code: a tanpura-style drone bed with a soft frame-drum pulse, and a whoosh.
No downloads, no Content ID claims."""
import wave
import numpy as np

SR = 48000


def _write(path, x):
    x = np.clip(x, -1, 1)
    st = np.stack([x, x], axis=1) if x.ndim == 1 else x
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    return path


def _pluck(freq, dur, rng):
    """A tanpura-like string: many harmonics, slow decay, slight buzz (jawari)."""
    t = np.arange(int(dur * SR)) / SR
    out = np.zeros_like(t)
    for k in range(1, 14):
        amp = (1.0 / k) * (1.25 if k in (3, 5, 7) else 1.0)
        detune = 1 + rng.uniform(-0.0015, 0.0015)
        decay = np.exp(-t * (0.55 + 0.12 * k))
        out += amp * decay * np.sin(2 * np.pi * freq * k * detune * t + rng.uniform(0, 6.28))
    out *= np.minimum(1, t / 0.012)
    return np.tanh(out * 1.4) * 0.5


def make_music(path, seconds, seed=7):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    mix = np.zeros(n)
    base = 138.59 * rng.choice([1.0, 1.0595, 0.9439])          # Sa around C#3
    pattern = [base * 1.4983, base * 2, base * 2, base]          # Pa, Sa', Sa', Sa
    cycle, t = 1.25, 0.0
    i = 0
    while t < seconds:
        f = pattern[i % 4]
        note = _pluck(f, 4.0, rng)
        a = int(t * SR)
        b = min(n, a + len(note))
        mix[a:b] += note[: b - a] * (0.8 if i % 4 else 0.95)
        t += cycle / 4 * (1 + rng.uniform(-0.03, 0.03))
        i += 1
    # low warm pad
    tt = np.arange(n) / SR
    pad = 0.18 * np.sin(2 * np.pi * base / 2 * tt) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * tt))
    mix += pad
    # soft frame-drum pulse (dum ... ta) at ~72 bpm
    beat = 60 / 72
    dum_t = np.arange(int(0.6 * SR)) / SR
    dum = np.sin(2 * np.pi * (70 + 40 * np.exp(-dum_t * 18)) * dum_t) * np.exp(-dum_t * 7) * 0.55
    ta = rng.normal(0, 1, int(0.12 * SR)) * np.exp(-np.arange(int(0.12 * SR)) / SR * 45) * 0.08
    k = 0
    tb = 2.0
    while tb < seconds - 1:
        a = int(tb * SR)
        snd = dum if k % 2 == 0 else ta
        b = min(n, a + len(snd))
        mix[a:b] += snd[: b - a]
        tb += beat
        k += 1
    # gentle stereo widening via a tiny delay
    mix /= max(1e-6, np.max(np.abs(mix)))
    mix *= 0.7
    d = int(0.011 * SR)
    left, right = mix, np.concatenate([np.zeros(d), mix[:-d]])
    return _write(path, np.stack([left, right], axis=1))


def make_whoosh(path, seconds=0.55, seed=3):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    noise = rng.normal(0, 1, n)
    t = np.arange(n) / SR
    # sweep a simple one-pole low-pass from dark to bright and back
    cut = 300 + 5000 * np.sin(np.pi * t / seconds) ** 2
    alpha = 1 - np.exp(-2 * np.pi * cut / SR)
    y = np.zeros(n)
    acc = 0.0
    for i in range(n):          # 26k samples, fine
        acc += alpha[i] * (noise[i] - acc)
        y[i] = acc
    env = np.sin(np.pi * t / seconds) ** 1.5
    y = y * env
    y /= max(1e-6, np.max(np.abs(y)))
    return _write(path, y * 0.6)


def repeat_at(src, times, seconds, path):
    """One WAV holding src at each time (fallback when the sound kit is missing)."""
    with wave.open(str(src), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, 2) / 32767
    out = np.zeros((int(seconds * SR), 2))
    for t in times:
        a = int(t * SR)
        m = min(len(x), len(out) - a)
        if m > 0:
            out[a:a + m] += x[:m]
    return _write(path, out)


def make_music_rubab(path, seconds, seed=7):
    """A second bed, for pages that need to sound different: rubab-like plucks on the notes of Raag Multani
    (Sa, komal Ga, tivra Ma, Pa, Ni) over a light dhol in keherwa, about 100 beats a minute. Made in code, no claims."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    mix, drums = np.zeros(n), np.zeros(n)
    sa = 146.83 * rng.choice([1.0, 1.0595, 0.9439])
    scale = [15 / 16, 1, 6 / 5, 45 / 32, 3 / 2, 15 / 8, 2, 12 / 5]
    step = 60 / 100 / 2

    def pluck(freq, dur=1.3):
        t = np.arange(int(dur * SR)) / SR
        x = sum(np.sin(2 * np.pi * freq * k * t * (1 + 0.0004 * k)) * np.exp(-t * (3.2 + 1.3 * k)) / k ** 0.9
                for k in range(1, 9))
        return x * np.minimum(1, t / 0.004) * 0.5

    def put(buf, at, x, g):
        a = int(max(0, at) * SR)
        m = min(len(x), len(buf) - a)
        if m > 0:
            buf[a:a + m] += x[:m] * g
    td = np.arange(int(0.35 * SR)) / SR
    dha = np.sin(2 * np.pi * (78 + 50 * np.exp(-td * 25)) * td) * np.exp(-td * 11)
    tk = np.arange(int(0.07 * SR)) / SR
    na = (np.sin(2 * np.pi * 410 * tk) * 0.6 + rng.normal(0, 0.35, len(tk))) * np.exp(-tk * 60)
    keherwa = [(dha, .55), (None, 0), (na, .16), (na, .10), (na, .16), (None, 0), (dha, .38), (na, .14)]
    pos, i, at = 1, 0, 0.0
    while at < seconds:
        if i % 8 in (0, 3, 4, 6) or rng.random() < 0.25:
            pos = int(np.clip(pos + rng.choice([-2, -1, -1, 1, 1, 2]), 0, len(scale) - 1))
            if i % 32 == 0:
                pos = 1
            put(mix, at + rng.uniform(0, .008), pluck(sa * scale[pos]), 0.8 if i % 8 == 0 else 0.55)
        if i % 16 == 0:
            put(mix, at, pluck(sa / 2, 2.4), 0.5)
        hit, g = keherwa[i % 8]
        if hit is not None and at > 1.2:
            put(drums, at, hit, g)
        i += 1
        at += step
    tt = np.arange(n) / SR
    mix = mix + drums + 0.10 * np.sin(2 * np.pi * sa / 2 * tt)
    mix = np.tanh(mix * 0.24 / max(1e-6, np.sqrt(np.mean(mix ** 2))))     # as loud as the other bed, peaks rounded off
    mix *= 0.7 / max(1e-6, np.max(np.abs(mix)))
    d = int(0.013 * SR)
    return _write(path, np.stack([mix, np.concatenate([np.zeros(d), mix[:-d]])], axis=1))
