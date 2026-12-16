"""Pick the music bed. Your own licensed tracks in listing_reels/music/ come first.
If there are none, a calm modern bed is made in code (no copyright, no Content ID claims)."""
import random, wave
from pathlib import Path
import numpy as np

SR = 44100
HERE = Path(__file__).resolve().parent / "music"


BED_BPM = 100


def pick(workdir, seconds, seed=1):
    tracks = [p for p in HERE.glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".aac"}]
    if tracks:
        return random.Random(seed).choice(tracks)
    return make_bed(Path(workdir) / "bed.wav", seconds + 2, seed)


def _ep(freq, dur):
    """Soft electric-piano note."""
    t = np.arange(int(dur * SR)) / SR
    env = np.exp(-t * 1.6) * np.minimum(1, t / 0.008)
    tone = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * 4) \
        + 0.12 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-t * 7)
    return tone * env


def make_bed(path, seconds, seed=1, bpm=BED_BPM):
    """Beats land exactly on a 60/bpm grid starting at 0 s (beats.py relies on this)."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    mix = np.zeros(n)
    beat = 60 / bpm
    bar = beat * 4
    # Cmaj9 – Am9 – Fmaj7 – G6 (warm, "home tour" feel)
    chords = [[130.81, 164.81, 196.00, 246.94, 293.66], [110.00, 164.81, 196.00, 261.63, 246.94],
              [87.31, 130.81, 174.61, 220.00, 329.63], [98.00, 146.83, 196.00, 246.94, 329.63]]
    t0, k = 0.0, 0
    while t0 < seconds:
        ch = chords[k % 4]
        for j, f in enumerate(ch):                     # gently strummed chord
            note = _ep(f, bar + 1.5) * (0.22 if j else 0.3)
            a = int((t0 + j * 0.035) * SR)
            b = min(n, a + len(note))
            if a < n:
                mix[a:b] += note[: b - a]
        for off in (beat * 1.5, beat * 2.5, beat * 3.5):  # light offbeat melody note
            f = ch[rng.integers(2, 5)] * 2
            note = _ep(f, 1.2) * 0.08
            a = int((t0 + off) * SR); b = min(n, a + len(note))
            if a < n:
                mix[a:b] += note[: b - a]
        t0 += bar
        k += 1
    # soft kick on 1 and 3, shaker on 8ths
    kt = np.arange(int(0.35 * SR)) / SR
    kick = np.sin(2 * np.pi * (48 + 60 * np.exp(-kt * 30)) * kt) * np.exp(-kt * 9) * 0.45
    sh = rng.normal(0, 1, int(0.05 * SR)) * np.exp(-np.arange(int(0.05 * SR)) / SR * 80) * 0.035
    tb, i = bar, 0                                      # drums come in after the first bar
    while tb < seconds - 0.5:                           # 8th-note grid
        a = int(tb * SR)
        hits = [sh] + ([kick] if i % 8 in (0, 3, 4) else [])
        for snd in hits:
            b = min(n, a + len(snd)); mix[a:b] += snd[: b - a]
        tb += beat / 2
        i += 1
    mix /= max(1e-6, np.max(np.abs(mix)))
    mix *= 0.8
    d = int(0.012 * SR)
    st = np.stack([mix, np.concatenate([np.zeros(d), mix[:-d]])], axis=1)
    Path(str(path) + ".bpm").write_text(str(bpm))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes())
    return path
