"""Cinematic listing reel (style "cinematic"), modelled on a slow, moody luxury tour edit.

Structure, counted in beats of our own 120 bpm bed (one beat = 0.5 s):
  1. Title words on black, one at a time, big extended capitals with the front of the house showing
     through the letters (8 beats).
  2. A small window in the middle of the black screen grows until the house fills the frame (8 beats).
  3. Three slow gimbal-style shots: a long one, a one-beat flash, another long one (15 beats).
  4. A fast montage, one room per beat, that covers every room type so bedrooms and baths are in.
  5. Two calmer shots, then the house again with a quiet price, address and call to action.
A short line of our own words runs one word at a time in small thin lowercase under the middle of
the frame from step 3 on. Warm, muted grade with soft contrast. Hard cuts on the beat throughout.
"""
import math, re, subprocess, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from .render import W, H, FPS, font, ease, money, facts_line, cover_window
from .reel import Shot, put

BPM = 120
BEAT = 60 / BPM
SR = 44100
ORDER = ["exterior", "entry", "living", "kitchen", "dining", "office", "bedroom", "primary bedroom",
         "bathroom", "primary bathroom", "laundry", "garage", "backyard", "pool", "view", "other"]

FALLBACK_TITLE = ["THIS", "COULD", "BE", "HOME"]
WORDS_PROMPT = """You write the on-screen words for a slow, cinematic real estate tour video.
The rooms shown, in order: {rooms}.
Return JSON with:
- "title": 3 or 4 short words (each 2 to 7 letters, capitals) that appear one at a time on black at the
  start, a calm invitation, e.g. ["COME", "ON", "IN"], ["WELCOME", "HOME"]. Not a sentence about price.
- "line": one quiet, poetic line of 12 to 16 words in lowercase, with a comma or two and a full stop at the
  end, about how the home feels, using only things that are in the room list (light, rooms, kitchen,
  patio, yard). Plain, natural words a person would say; nothing odd or vague. It is shown one word at a time.
Rules (US Fair Housing): never mention who the home suits, ages, families, couples, religion, schools,
safety, the neighbourhood or the people in it. No claims like new, renovated or luxury. No price, no address."""


# ---------- shot choice ----------
def choose(tags, n_montage_max=14):
    """Pick the photos for each part. Returns dict of lists of photo indexes (0-based)."""
    ph = [p for p in tags["photos"]]
    kept = [p for p in ph if p["keep"]] or ph
    by_room = {}
    for p in sorted(kept, key=lambda p: -p["score"]):
        by_room.setdefault(p["room"], []).append(p["i"] - 1)
    used = set()

    def take(rooms, fallback=True):
        for r in rooms:
            for k in by_room.get(r, []):
                if k not in used:
                    used.add(k)
                    return k
        if fallback:
            for p in sorted(kept, key=lambda p: -p["score"]):
                if p["i"] - 1 not in used:
                    used.add(p["i"] - 1)
                    return p["i"] - 1
        return None

    front = take(["exterior"])
    hook = tags["hook"] - 1
    if hook in used or not any(p["i"] - 1 == hook for p in kept):
        hook = take(["living", "kitchen"])
    else:
        used.add(hook)
    flash = take(["kitchen", "dining", "living"])
    second = take(["primary bedroom", "kitchen", "living", "backyard"])
    calm = [take(["backyard", "pool", "view", "dining"]), take(["primary bathroom", "bathroom", "office"])]
    final = take(["exterior", "view", "backyard"], fallback=False)
    if final is None:
        final = front
    # montage: one of each room type in walkthrough order, then second-best of each, ...
    montage, depth = [], 0
    while len(montage) < n_montage_max and depth < 6:
        added = False
        for r in ORDER:
            ks = [k for k in by_room.get(r, []) if k not in used]
            if ks and len(montage) < n_montage_max:
                montage.append(ks[0]); used.add(ks[0]); added = True
        depth += 1
        if not added:
            break
    # few photos kept (Gemini drops near-duplicates): top up with the rest so every photo gets a chance
    rest = sorted([p for p in ph if p["i"] - 1 not in used], key=lambda p: -p["score"])
    while len(montage) < 12 and rest:
        montage.append(rest.pop(0)["i"] - 1)
        used.add(montage[-1])
    rank = {r: j for j, r in enumerate(ORDER)}
    room = {p["i"] - 1: p["room"] for p in ph}
    montage.sort(key=lambda k: (rank.get(room[k], 99), k))
    return {"front": front, "hook": hook, "flash": flash, "second": second,
            "calm": [c for c in calm if c is not None], "final": final, "montage": montage}


def words(tags, picks):
    """Title words and the one-word-at-a-time line, written by Gemini (fallback: plain words)."""
    labels = {p["i"] - 1: (p["label"] or p["room"]) for p in tags["photos"]}
    order = [picks["hook"], picks["flash"], picks["second"]] + picks["montage"] + picks["calm"]
    rooms = ", ".join(labels[k] for k in order if k is not None)
    title, line = FALLBACK_TITLE, ""
    try:
        import os
        if os.getenv("GEMINI_API_KEY"):
            from pipeline import gemini
            r = gemini.ask_json(WORDS_PROMPT.format(rooms=rooms), temperature=0.8)
            t = [re.sub(r"[^A-Z']", "", str(w).upper()) for w in r.get("title", [])]
            t = [w for w in t if 1 <= len(w) <= 9][:4]
            if len(t) >= 2:
                title = t
            line = " ".join(str(r.get("line", "")).lower().split()[:18])
    except Exception as e:
        print(f"[cinematic] Gemini words failed ({e!s:.80}); using plain words")
    if len(line.split()) < 6:
        line = "soft light, open rooms, space to slow down, a place that feels like yours."
    return title, line


# ---------- look ----------
_vig = None


def grade(img):
    """Warm, muted, soft-contrast film look with a light vignette."""
    global _vig
    a = np.asarray(img, dtype=np.float32) / 255.0
    lum = a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    a = lum[..., None] + (a - lum[..., None]) * 0.80                 # less saturation
    a = a * np.array([1.045, 1.0, 0.92], dtype=np.float32) + np.array([0.012, 0.004, -0.004], dtype=np.float32)
    a = 0.045 + 0.90 * (a + 0.10 * (a - a * a * (3 - 2 * a)) * -1)   # gentle S, lifted blacks, soft highlights
    if _vig is None:
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
        _vig = (1 - 0.22 * np.clip((r - 0.55) / 0.85, 0, 1) ** 1.6)[..., None].astype(np.float32)
    a *= _vig
    return Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))


def gimbal(shot, u, fast=False):
    """Slow, even camera move (no speed ramp), like a gimbal walk."""
    (x0, y0, z0), (x1, y1, z1) = shot.windows()
    p = 0.5 - 0.5 * math.cos(math.pi * min(1, max(0, u))) if not fast else u
    if not fast:                                     # keep slow shots gentle
        z0, z1 = 1.0 + (z0 - 1) * 0.6, 1.0 + (z1 - 1) * 0.6
    cx, cy, z = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p, z0 + (z1 - z0) * p
    iw, ih = shot.img.size
    ww, wh = cover_window(iw, ih)
    w2, h2 = ww / z, wh / z
    cx = min(max(cx, w2 / 2), iw - w2 / 2)
    cy = min(max(cy, h2 / 2), ih - h2 / 2)
    return shot.img.transform((W, H), Image.EXTENT, (cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2), Image.BICUBIC)


# ---------- text ----------
def wide_word(word, max_w=W * 0.86, height=210):
    """White-on-black mask of one word in wide, heavy, letter-spaced capitals."""
    f = font(height, 900)
    d0 = ImageDraw.Draw(Image.new("L", (8, 8)))
    track = height * 0.10
    widths = [d0.textlength(c, font=f) for c in word]
    tw = sum(widths) + track * (len(word) - 1)
    bb = f.getbbox("HQ")
    m = Image.new("L", (int(tw) + 20, bb[3] + 20), 0)
    d = ImageDraw.Draw(m)
    x = 10
    for c, w in zip(word, widths):
        d.text((x, 10), c, font=f, fill=255)
        x += w + track
    m = m.crop(m.getbbox() or (0, 0, 1, 1))
    stretch = 1.32                                   # extended look
    nw = m.size[0] * stretch
    s = min(1.0, max_w / nw)
    return m.resize((max(1, round(nw * s)), max(1, round(m.size[1] * s))), Image.LANCZOS)


def thin_text(text, size=46, weight=250, alpha=235):
    f = font(size, weight)
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    tw = d0.textlength(text, font=f)
    hgt = f.getbbox("Ag")[3]
    lay = Image.new("RGBA", (int(tw) + 40, hgt + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((21, 22), text, font=f, fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(5))
    ImageDraw.Draw(lay).text((20, 20), text, font=f, fill=(255, 255, 255, alpha))
    sh.alpha_composite(lay)
    return sh


# ---------- music: our own cinematic bed, beats exactly on a 0.5 s grid ----------
def _tone(freq, dur, harm=(1, 0.3, 0.12), attack=0.01, decay=1.6):
    t = np.arange(int(dur * SR)) / SR
    env = np.exp(-t * decay) * np.minimum(1, t / attack)
    return sum(a * np.sin(2 * np.pi * freq * (k + 1) * t) for k, a in enumerate(harm)) * env


def _pad(freqs, dur):
    t = np.arange(int(dur * SR)) / SR
    env = np.minimum(1, t / 0.9) * np.minimum(1, (dur - t) / 0.6).clip(0, 1)
    s = np.zeros_like(t)
    for f in freqs:
        for det in (-0.6, 0.0, 0.7):
            s += np.sin(2 * np.pi * (f + det) * t) + 0.25 * np.sin(2 * np.pi * 2 * (f + det) * t)
    return s * env / (3 * len(freqs))


def make_music(path, seconds, sections):
    """sections: dict with beat indexes 'reveal', 'montage', 'calm', 'final'."""
    n = int((seconds + 1) * SR)
    mix = np.zeros(n)
    rng = np.random.default_rng(7)

    def add(snd, t, g=1.0):
        a = int(t * SR)
        if a >= n:
            return
        b = min(n, a + len(snd))
        mix[a:b] += snd[: b - a] * g

    bar = 4 * BEAT
    # Am - F - C - G, one chord per bar
    chords = [[110.0, 164.81, 220.0, 261.63], [87.31, 174.61, 220.0, 261.63],
              [130.81, 164.81, 196.0, 261.63], [98.0, 146.83, 196.0, 246.94]]
    melody = [[659.25, 523.25], [698.46, 523.25], [659.25, 587.33], [587.33, 493.88]]
    k, t0 = 0, 0.0
    while t0 < seconds:
        add(_pad(chords[k % 4], bar + 0.6), t0, 0.55)
        add(_tone(chords[k % 4][0] / 2, bar, (1, 0.2), 0.02, 0.6), t0, 0.35)      # soft bass
        for j, f in enumerate(melody[k % 4]):                                        # piano notes
            add(_tone(f, 2.2, (1, 0.25, 0.08), 0.004, 2.2), t0 + j * 2 * BEAT, 0.16)
        k += 1
        t0 += bar
    kt = np.arange(int(0.4 * SR)) / SR
    kick = np.sin(2 * np.pi * (45 + 70 * np.exp(-kt * 28)) * kt) * np.exp(-kt * 8)
    bt = np.arange(int(1.8 * SR)) / SR
    boom = np.sin(2 * np.pi * (38 + 40 * np.exp(-bt * 6)) * bt) * np.exp(-bt * 2.2)
    clap = rng.normal(0, 1, int(0.12 * SR)) * np.exp(-np.arange(int(0.12 * SR)) / SR * 38)
    hat = rng.normal(0, 1, int(0.03 * SR)) * np.exp(-np.arange(int(0.03 * SR)) / SR * 140)
    rv, mo, ca, fi = sections["reveal"], sections["montage"], sections["calm"], sections["final"]
    total_b = int(seconds / BEAT)
    for b in range(total_b):
        t = b * BEAT
        if rv <= b < mo:                      # steady heartbeat under the slow shots
            if b % 2 == 0:
                add(kick, t, 0.55)
            if b % 4 == 2:
                add(clap, t, 0.10)
        elif mo <= b < ca:                    # driving montage
            add(kick, t, 0.75)
            if b % 2 == 1:
                add(clap, t, 0.22)
            add(hat, t + BEAT / 2, 0.06)
            add(hat, t, 0.04)
        elif ca <= b < fi and b % 4 == 0:
            add(kick, t, 0.4)
    for b in (rv, mo, fi):                    # deep hits where the picture opens up
        add(boom, b * BEAT, 0.6)
    # riser into the reveal and into the montage
    for b in (rv, mo):
        dur = 4 * BEAT
        t = np.arange(int(dur * SR)) / SR
        noise = rng.normal(0, 1, len(t))
        noise = np.convolve(noise, np.ones(6) / 6, mode="same")
        add(noise * (t / dur) ** 2.5 * 0.10, b * BEAT - dur)
    mix /= max(1e-6, np.max(np.abs(mix)))
    mix *= 0.85
    d = int(0.014 * SR)
    st = np.stack([mix, np.concatenate([np.zeros(d), mix[:-d]])], axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


# ---------- render ----------
def render(files, tags, facts, agent, cta, out_path, work, music=None):
    out_path = Path(out_path); out_path.parent.mkdir(parents=True, exist_ok=True)
    from .render import load
    picks = choose(tags)
    title, line = words(tags, picks)
    ph = {p["i"] - 1: p for p in tags["photos"]}
    cache = {}

    def img(k):
        if k not in cache:
            cache[k] = load(files[k])
        return cache[k]

    moves_slow = ["push_in", "pan_lr", "pull_out", "pan_rl"]
    moves_fast = ["push_in", "pan_rl", "pull_out", "pan_lr"]
    seg = []                                         # (kind, beats, shot or word)
    front = Shot(img(picks["front"]), "push_in", kind="photo")
    for w in title:
        seg.append(("title", 2, w))
    seg.append(("reveal", 8, front))
    seg.append(("slow", 7, Shot(img(picks["hook"]), "push_in")))
    if picks["flash"] is not None:
        seg.append(("slow", 1, Shot(img(picks["flash"]), "pull_out")))
    if picks["second"] is not None:
        seg.append(("slow", 7, Shot(img(picks["second"]), "pan_lr")))
    for j, k in enumerate(picks["montage"]):
        seg.append(("fast", 1, Shot(img(k), moves_fast[j % 4])))
    calm_beats = [2, 5]
    for j, k in enumerate(picks["calm"]):
        seg.append(("slow", calm_beats[j % 2], Shot(img(k), moves_slow[(j + 1) % 4])))
    fin = Shot(img(picks["final"]), "pull_out")
    seg.append(("final", 10, fin))

    starts, b = [], 0
    for s in seg:
        starts.append(b); b += s[1]
    total_b = b
    secs = total_b * BEAT
    first = lambda kind: next(starts[i] for i, s in enumerate(seg) if s[0] == kind)
    sec = {"reveal": first("reveal"), "montage": next((starts[i] for i, s in enumerate(seg) if s[0] == "fast"), first("final")),
           "final": first("final")}
    sec["calm"] = max([starts[i] + seg[i][1] for i, s in enumerate(seg) if s[0] == "fast"] or [sec["final"]])
    if music is None:
        music = make_music(Path(work) / "cinematic_bed.wav", secs + 1, sec)

    # captions: our line, one word at a time, from the first slow shot to the final shot
    cw = line.split()
    c0, c1 = (first("slow") + 0.5) * BEAT, (sec["final"] - 0.5) * BEAT
    step = (c1 - c0) / max(1, len(cw))
    caps = [(round((c0 + j * step) * FPS), round((c0 + (j + 0.86) * step) * FPS), thin_text(w)) for j, w in enumerate(cw)]

    # end text, quiet and thin, on the final shot
    price = money(facts.get("price"))
    end_rows = [r for r in [price, facts_line(facts).replace("  ·  ", "  ·  "), facts.get("street"),
                            facts.get("city_line")] if r]
    end_l = [thin_text(r, 64 if j == 0 else 40, 300 if j == 0 else 260) for j, r in enumerate(end_rows)]
    cta_l = thin_text(cta.lower() if cta else 'comment "tour" for a private showing', 44, 400)
    who = " · ".join(x for x in [agent.get("name"), agent.get("brokerage")] if x)
    who_l = thin_text(who, 30, 300, 210) if who else None
    court_l = thin_text("Listing courtesy of " + facts["courtesy"], 24, 300, 190) if facts.get("courtesy") and \
        facts["courtesy"] != agent.get("brokerage") else None

    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", str(music), "-filter_complex",
         f"[1:a]atrim=0:{secs:.3f},afade=t=out:st={secs - 2:.3f}:d=2,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{secs:.3f}", "-movflags", "+faststart", str(out_path)],
        stdin=subprocess.PIPE)

    bf = round(BEAT * FPS)
    total_frames = total_b * bf
    black = Image.new("RGB", (W, H), (0, 0, 0))
    masks = {w: wide_word(w) for w in title}
    title_total = len(title) * 2 * bf
    cover = None
    timeline = []
    for i, s in enumerate(seg):
        timeline.append({"start": round(starts[i] * BEAT, 2), "beats": s[1], "part": s[0],
                         "what": s[2] if isinstance(s[2], str) else (s[2].move)})
    for f in range(total_frames):
        bi = f // bf
        i = max(j for j in range(len(seg)) if starts[j] <= bi)
        kind, nb, obj = seg[i]
        a, z = starts[i] * bf, (starts[i] + nb) * bf
        u = (f - a) / max(1, z - a - 1)
        if kind == "title":
            # the front of the house drifts slowly behind the letters across all title words
            bg = grade(gimbal(front, 0.15 * f / max(1, title_total)))
            m = masks[obj]
            t = f - a
            sc = 1.0 + 0.05 * (1 - ease(t / 6))
            mm = m.resize((round(m.size[0] * sc), round(m.size[1] * sc)), Image.LANCZOS) if sc > 1.001 else m
            alpha = mm.point(lambda v: round(v * min(1.0, (t + 1) / 4)))
            frame = black.copy()
            x, y = (W - mm.size[0]) // 2, round(H * 0.30 - mm.size[1] / 2)
            frame.paste(bg.crop((x, y, x + mm.size[0], y + mm.size[1])), (x, y), alpha)
        elif kind == "reveal":
            shot = grade(gimbal(obj, 0.15 + 0.85 * u))
            q = u ** 2.2                               # starts tiny, opens faster near the end
            ww = 70 + (W - 70) * q
            hh = 90 + (H - 90) * q
            cy = H * 0.56 + (H / 2 - H * 0.56) * q
            box = (round(W / 2 - ww / 2), round(cy - hh / 2), round(W / 2 + ww / 2), round(cy + hh / 2))
            frame = black.copy()
            frame.paste(shot.crop(box), box[:2])
        else:
            frame = grade(gimbal(obj, u, fast=(kind == "fast")))
            if kind == "final":
                t = f - a
                frame = Image.blend(frame, black, 0.45 * ease((t - bf * 0.5) / 12))   # dim so the words read
                y = H * 0.36
                for j, lay in enumerate(end_l):
                    al = ease((t - bf - j * 4) / 10)
                    frame = put(frame, lay, (W - lay.size[0]) / 2, y + 16 * (1 - al), al)
                    y += lay.size[1] - 6 + (14 if j == 0 else 0)
                al = ease((t - 3 * bf) / 10)
                frame = put(frame, cta_l, (W - cta_l.size[0]) / 2, y + 40 + 16 * (1 - al), al)
                y += cta_l.size[1] + 40
                for lay in [l for l in (who_l, court_l) if l is not None]:
                    al = ease((t - 4 * bf) / 10)
                    frame = put(frame, lay, (W - lay.size[0]) / 2, y + 10, al)
                    y += lay.size[1] - 8
        for c_a, c_b, lay in caps:
            if c_a <= f < c_b:
                frame = put(frame, lay, (W - lay.size[0]) / 2, H * 0.64, min(1.0, (f - c_a + 1) / 3))
                break
        if cover is None and kind == "slow":
            cover = frame
        enc.stdin.write(np.asarray(frame, dtype=np.uint8).tobytes())
        if f % 150 == 0:
            print(f"[cinematic] frame {f}/{total_frames}", flush=True)
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    if cover is not None:
        cover.save(out_path.with_name("cover.jpg"), quality=92)
    used = [picks["front"], picks["hook"], picks["flash"], picks["second"]] + picks["montage"] + picks["calm"] + [picks["final"]]
    rooms = [ph[k]["room"] for k in used if k is not None]
    return out_path, secs, {"title": title, "line": line, "timeline": timeline, "photos_used": [k + 1 for k in used if k is not None],
                            "rooms_used": rooms, "music": Path(music).name, "bpm": BPM}
