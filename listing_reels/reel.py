"""Beat-synced listing reel (style v2).

Hook: the best room with a short hook line, first 4 beats. Then one room per 2 to 4 beats in
walkthrough order, each with a small label. Every cut lands on a beat; on downbeats the cut gets a
zoom punch or a whip slide. Camera moves only (push, pull, pan, tilt) with a speed ramp: quick out of
the cut, slow through the middle, quick into the next cut. AI clips play at 0.75x with frame blending.
End card: price, beds/baths/sqft, address, call to action and agent, held about 5 seconds.
"""
import math, subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from pipeline import sfx
from .render import W, H, FPS, font, ease, money, facts_line, cover_window

SAFE_TOP, SAFE_BOTTOM, MARGIN = 220, H - 380, 72
WHITE, INK = (255, 255, 255), (17, 17, 17)
END_BEATS_MIN_SEC = 4.8


# ---------- speed ramp and camera windows ----------
def ramp(u, a=0.55):
    """Fast at both ends, slow in the middle (derivative 1+a at the cut, 1-a mid-shot)."""
    u = min(1.0, max(0.0, u))
    return u + a * math.sin(2 * math.pi * u) / (2 * math.pi)


class Shot:
    def __init__(self, img, move, label="", clip=None, crop=None, kind="photo", score=5):
        self.kind, self.label, self.move, self.score = kind, label, move, score
        if crop:                                     # detail shot: a tighter piece of the photo
            img = img.crop(tuple(round(v) for v in crop))
        iw, ih = img.size
        ww, wh = cover_window(iw, ih)
        s = min(1.0, (W * 1.3) / ww)                 # keep the source about 1.3x the screen: sharp and quick
        if s < 1.0:
            img = img.resize((round(iw * s), round(ih * s)), Image.LANCZOS)
        self.img = img
        self.clip = clip                             # list of frames already at W x H, or None

    def windows(self):
        """Start and end window (cx, cy, zoom) for this shot's camera move."""
        iw, ih = self.img.size
        ww, wh = cover_window(iw, ih)
        m, c = self.move, (iw / 2, ih / 2)
        if m == "push_in":
            return (c[0], c[1], 1.02), (c[0], c[1] - ih * 0.01, 1.16)
        if m == "pull_out":
            return (c[0], c[1], 1.16), (c[0], c[1], 1.02)
        if m in ("pan_lr", "pan_rl"):
            z = 1.05
            room = iw - ww / z
            span = min(room, 0.62 * ww / z)
            a, b = c[0] - span / 2, c[0] + span / 2
            return ((a, c[1], z), (b, c[1], z)) if m == "pan_lr" else ((b, c[1], z), (a, c[1], z))
        if m in ("tilt_up", "tilt_down"):
            z = 1.14
            room = ih - wh / z
            span = min(room, 0.4 * wh / z)
            a, b = c[1] + span / 2, c[1] - span / 2
            return ((c[0], a, z), (c[0], b, z)) if m == "tilt_up" else ((c[0], b, z), (c[0], a, z))
        return (c[0], c[1], 1.04), (c[0], c[1], 1.08)

    def frame(self, u, extra_zoom=1.0, i=0):
        if self.clip:
            f = self.clip[min(len(self.clip) - 1, max(0, i))]
            if extra_zoom == 1.0:
                return f
            z = extra_zoom
            return f.transform((W, H), Image.EXTENT, (W / 2 - W / 2 / z, H / 2 - H / 2 / z,
                                                       W / 2 + W / 2 / z, H / 2 + H / 2 / z), Image.BICUBIC)
        (x0, y0, z0), (x1, y1, z1) = self.windows()
        p = ramp(u)
        cx, cy, z = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p, (z0 + (z1 - z0) * p) * extra_zoom
        iw, ih = self.img.size
        ww, wh = cover_window(iw, ih)
        w2, h2 = ww / z, wh / z
        cx = min(max(cx, w2 / 2), iw - w2 / 2)
        cy = min(max(cy, h2 / 2), ih - h2 / 2)
        return self.img.transform((W, H), Image.EXTENT, (cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2),
                                  Image.BICUBIC)


def slowed_clip(path, n, speed=0.75):
    """Read an AI clip, fit it to 9:16 and play it at `speed` with frame blending, n output frames."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf",
           f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    src = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    need = n * speed
    start = max(0.0, (len(src) - 1 - need) / 2)       # use the middle of the clip
    out = []
    for i in range(n):
        t = min(len(src) - 1.0, start + i * speed)
        a, f = int(t), t - int(t)
        b = min(len(src) - 1, a + 1)
        mix = src[a] if f < 0.01 else (src[a] * (1 - f) + src[b] * f).astype(np.uint8)
        out.append(Image.fromarray(mix))
    return out


# ---------- text ----------
def text_layer(lines, align="left", width=W - 2 * MARGIN, shadow=True):
    """lines: [(text, font, colour, gap_after)] -> RGBA image with a soft shadow, tight to the text."""
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    fitted = []
    for t, f, col, gap in lines:
        while d0.textlength(t, font=f) > width and f.size > 26:
            f = font(f.size - 4, getattr(f, "_w", 600))
        fitted.append((t, f, col, gap))
    hs = [f.getbbox("Ag")[3] + gap for t, f, col, gap in fitted]
    lw, lh = width + 40, sum(hs) + 40
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    sh = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(layer), ImageDraw.Draw(sh)
    y = 20
    for (t, f, col, gap), h in zip(fitted, hs):
        tw = d.textlength(t, font=f)
        x = 20 + ((width - tw) / 2 if align == "center" else 0)
        ds.text((x + 2, y + 3), t, font=f, fill=(0, 0, 0, 170))
        d.text((x, y), t, font=f, fill=col + (255,))
        y += h
    if shadow:
        sh = sh.filter(ImageFilter.GaussianBlur(8))
        sh.alpha_composite(layer)
        return sh
    return layer


def put(frame, layer, x, y, alpha):
    if alpha <= 0.01:
        return frame
    if alpha < 0.99:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v: round(v * alpha)))
    out = frame.convert("RGBA")
    out.alpha_composite(layer, (round(x), round(y)))
    return out.convert("RGB")


def hblur(img, r):
    """Fast horizontal motion blur for whip transitions."""
    if r < 2:
        return img
    a = np.asarray(img, dtype=np.float32)
    c = np.cumsum(np.pad(a, ((0, 0), (r + 1, r), (0, 0)), mode="edge"), axis=1)
    out = (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)
    return Image.fromarray(np.clip(out[:, :W], 0, 255).astype(np.uint8))


# ---------- end card ----------
def pill(text, size=40):
    """Solid white tag with dark text (price card in the first second)."""
    f = font(size, 700)
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    tw = d0.textlength(text, font=f)
    w, h = round(tw + 2 * 30), round(size * 1.75)
    im = Image.new("RGBA", (w + 20, h + 20), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([12, 14, 12 + w, 14 + h], radius=h // 2, fill=(0, 0, 0, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    d = ImageDraw.Draw(sh)
    d.rounded_rectangle([10, 10, 10 + w, 10 + h], radius=h // 2, fill=(255, 255, 255, 255))
    d.text((10 + 30, 10 + (h - f.getbbox("Ag")[3]) / 2 - 2), text, font=f, fill=INK + (255,))
    return sh


def end_layers(facts, agent, cta):
    price = money(facts.get("price"))
    rows = []
    rows.append(("JUST LISTED", font(34, 600), (230, 230, 230), 26))
    if price:
        rows.append((price, font(132, 700), WHITE, 18))
    if facts_line(facts):
        rows.append((facts_line(facts).replace("  ·  ", "   ·   "), font(46, 500), WHITE, 34))
    if facts.get("street"):
        rows.append((facts["street"], font(44, 500), (235, 235, 235), 10))
    if facts.get("city_line"):
        rows.append((facts["city_line"], font(38, 400), (220, 220, 220), 10))
    top = text_layer(rows, align="center")
    cta_l = text_layer([(cta, font(58, 700), WHITE, 0)], align="center")
    who = [(t, font(42 if k == 0 else 34, 600 if k == 0 else 400), WHITE if k == 0 else (225, 225, 225), 10)
           for k, t in enumerate([agent.get("name"), agent.get("line"), agent.get("brokerage")]) if t]
    if facts.get("courtesy"):
        who.append(("Listing courtesy of " + facts["courtesy"], font(26, 400), (200, 200, 200), 0))
    who_l = text_layer(who, align="center") if who else None
    return top, cta_l, who_l


# ---------- assembly ----------
def plan(n_body, beats, has_clip, scores=None):
    """Beats per shot so the reel lands between 20 and 30 seconds. Shots get 2 or 4 beats, so every
    other cut falls on a bar's first beat; the best-scored rooms get the longer 4-beat shots."""
    per = (beats[8] - beats[0]) / 8
    hook = 4
    end = max(8, 2 * math.ceil(END_BEATS_MIN_SEC / per / 2))
    target = max(13.0, min(21.0, 25.0 - (hook + end) * per))
    counts = [4 if has_clip(k) else 2 for k in range(n_body)]
    scores = scores or [5] * n_body
    for k in sorted(range(n_body), key=lambda j: -scores[j]):
        if sum(counts) * per >= target:
            break
        counts[k] = 4
    return hook, counts, end, per


def render(shots, facts, agent, cta, music, music_offset, beats, out_path, hook_line="", voice=None, captions=None):
    """shots[0] is the hook. Returns (path, seconds, timeline)."""
    out_path = Path(out_path); out_path.parent.mkdir(parents=True, exist_ok=True)
    hook_b, counts, end_b, per = plan(len(shots) - 1, beats, lambda k: bool(shots[k + 1].clip),
                                      [s.score for s in shots[1:]])
    # beat index where each shot starts
    starts, b = [0], hook_b
    for c in counts:
        starts.append(b); b += c
    end_start = b
    total_b = end_start + end_b
    while len(beats) <= total_b:
        beats.append(beats[-1] + per)
    cut = [round(beats[i] * FPS) for i in starts] + [round(beats[end_start] * FPS)]
    total_frames = round(beats[total_b] * FPS)
    total_sec = total_frames / FPS

    # transition into shot k (k>=1), and into the end card
    trans = []
    for k in range(1, len(shots) + 1):
        bi = starts[k] if k < len(shots) else end_start
        if k == len(shots):
            trans.append("fade")
        elif bi % 4 == 0:
            trans.append("whip" if (bi // 4) % 2 else "punch")
        else:
            trans.append("cut")

    # clip frames for AI shots
    for k, s in enumerate(shots):
        if s.clip and isinstance(s.clip, (str, Path)):
            s.clip = slowed_clip(s.clip, cut[k + 1] - cut[k] + 8)

    labels = [text_layer([(s.label, font(54, 600), WHITE, 0)]) if s.label and k > 0 else None
              for k, s in enumerate(shots)]
    hook_l = text_layer([(hook_line, font(84, 700), WHITE, 0)], align="center") if hook_line else None
    top, cta_l, who_l = end_layers(facts, agent, cta)
    # price card in the first second: "$498,500 · 2 bd · 3 ba"
    pc = " · ".join(x for x in [money(facts.get("price"))] + facts_line(facts).split("  ·  ")[:2] if x)
    price_l = pill(pc) if pc else None
    # burned-in captions of the voiceover (most people watch muted)
    cap_l = [(round(a * FPS), round(b * FPS), text_layer([(t, font(58, 700), WHITE, 0)], align="center"))
             for a, b, t in (captions or [])]
    end_bg = shots[0]                                     # blurred hook room behind the end card

    # audio: music from its first beat, optional voice with the music ducked under it
    a_in = ["-ss", f"{music_offset:.3f}", "-i", str(music)]
    fc = (f"[1:a]atrim=0:{total_sec:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.08,"
          f"afade=t=out:st={total_sec - 1.4:.3f}:d=1.4,aformat=channel_layouts=stereo[m];")
    if voice:
        a_in += ["-i", str(voice)]
        fc += ("[2:a]aformat=channel_layouts=stereo,adelay=700|700,volume=1.0,asplit=2[v1][v2];"
               "[m][v1]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=450[md];"
               "[md][v2]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[a]")
    else:
        fc += "[m]loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    # sound effects: each one lands exactly on its cut / price card / end card
    ev = [(4 / FPS, "pop-medium-in", 4)] if price_l is not None else []
    for k, tr in enumerate(trans, start=1):
        at = cut[k] / FPS
        if tr == "whip":
            ev.append((at, "whoosh-fast-medium", 3))
        elif tr == "punch":
            ev.append((at, "impact-medium-soft", 3))
        elif tr == "fade":
            ev += [(at, "whoosh-slow-soft", 4), (at + 0.25, "shimmer-medium-soft", 4)]
    if sfx.SOUNDS and ev:
        fx = Path(tempfile.mkdtemp()) / "sfx.wav"
        sfx.track(ev, total_sec, fx)
        a_in += ["-i", str(fx)]
        head, tail = fc.rsplit("loudnorm", 1)
        src = "[md][v2]amix=inputs=2:duration=first:normalize=0," if voice else "[m]"
        i_fx = 3 if voice else 2
        fc = (head[:-len(src)] + (src[:-1] + "[pre];[pre]" if voice else "[m]")
              + f"[{i_fx}:a]amix=inputs=2:duration=first:normalize=0,loudnorm" + tail)
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", *a_in, "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total_sec:.3f}", "-movflags", "+faststart", str(out_path)],
        stdin=subprocess.PIPE)

    def shot_img(k, f, zoom=1.0):
        a, b2 = cut[k], cut[k + 1]
        return shots[k].frame((f - a) / max(1, b2 - a - 1), zoom, f - a)

    def overlay(k, f, img):
        a, b2 = cut[k], cut[k + 1]
        t = f - a
        if k == 0 and price_l is not None:              # price card from the first second
            al = ease((t - 2) / 5) * (1 - ease((t - (b2 - a - 6)) / 5))
            img = put(img, price_l, (W - price_l.size[0]) / 2, SAFE_TOP + 40 - 12 * (1 - ease((t - 2) / 5)), al)
        if k == 0 and hook_l is not None:              # hook line pops in, leaves just before the cut
            al = ease((t - 4) / 6) * (1 - ease((t - (b2 - a - 7)) / 5))
            pop = 1 - ease((t - 4) / 6)
            img = put(img, hook_l, (W - hook_l.size[0]) / 2, SAFE_TOP + 180 + 30 * pop, al)
        elif labels[k] is not None:
            al = ease((t - 3) / 6) * (1 - ease((t - (b2 - a - 5)) / 4))
            img = put(img, labels[k], MARGIN - 20, SAFE_BOTTOM - labels[k].size[1] + 24 * (1 - ease((t - 3) / 6)), al)
        return img

    bg_cache = {}

    def end_frame(f):
        t = f - cut[-1]
        key = t // 2
        if key not in bg_cache:
            bg = end_bg.frame(min(1.0, 0.3 + t / (end_b * per * FPS) * 0.7)).filter(ImageFilter.GaussianBlur(22))
            bg_cache.clear()
            bg_cache[key] = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.58)
        img = bg_cache[key]
        bf = per * FPS                                   # frames per beat: elements come in on the beats
        y_top = 560
        img = put(img, top, (W - top.size[0]) / 2, y_top + 30 * (1 - ease(t / 8)), ease(t / 8))
        y_cta = y_top + top.size[1] + 60
        img = put(img, cta_l, (W - cta_l.size[0]) / 2, y_cta + 30 * (1 - ease((t - 2 * bf) / 8)), ease((t - 2 * bf) / 8))
        if who_l is not None:
            y_who = y_cta + cta_l.size[1] + 30
            img = put(img, who_l, (W - who_l.size[0]) / 2, y_who + 24 * (1 - ease((t - 3 * bf) / 8)), ease((t - 3 * bf) / 8))
        return img

    def captioned(f, img):
        for a, b, lay in cap_l:
            if a <= f < b:
                return put(img, lay, (W - lay.size[0]) / 2, H * 0.60, min(1.0, (f - a + 1) / 3))
        return img

    def write(img):
        enc.stdin.write(np.asarray(img, dtype=np.uint8).tobytes())

    cover = None
    WH = 3                                               # whip: 3 frames each side of the cut
    for f in range(total_frames):
        k = max(i for i in range(len(cut)) if cut[i] <= f)   # k == len(shots) means end card
        # look ahead: is a whip/fade into the next section about to start?
        if k < len(shots) and cut[k + 1] - f <= WH and trans[k] in ("whip", "fade"):
            k_in, c = k + 1, cut[k + 1]
        elif k >= 1 and f - cut[k] < WH and trans[k - 1] in ("whip", "fade"):
            k_in, c = k, cut[k]
        else:
            k_in = None
        if k_in is not None:
            q = ease((f - (c - WH) + 0.5) / (2 * WH))
            out_k = k_in - 1
            a_img = overlay(out_k, f, shot_img(out_k, min(f, cut[out_k + 1] - 1)))
            b_img = end_frame(max(f, c)) if k_in == len(shots) else overlay(k_in, max(f, c), shot_img(k_in, max(f, c)))
            if trans[k_in - 1] == "fade":
                img = Image.blend(a_img, b_img, q)
            else:
                strip = Image.new("RGB", (2 * W, H))
                strip.paste(a_img, (0, 0)); strip.paste(b_img, (W, 0))
                x = round(q * W)
                speed = math.sin(math.pi * q)
                img = hblur(strip.crop((x, 0, x + W, H)), int(70 * speed))
        elif k == len(shots):
            img = end_frame(f)
        else:
            zoom = 1.0
            t_in = f - cut[k]
            t_out = cut[k + 1] - f
            if k >= 1 and trans[k - 1] == "punch" and t_in < 8:      # zoom punch on the downbeat
                zoom *= 1 + 0.11 * (1 - ease(t_in / 8))
            if k < len(shots) and trans[k] == "punch" and t_out <= 3:  # outgoing shot speeds into it
                zoom *= 1 + 0.035 * (1 - t_out / 3)
            img = overlay(k, f, shot_img(k, f, zoom))
        if f < cut[-1]:
            img = captioned(f, img)
        if cover is None and f == cut[0] + 26:
            cover = img
        write(img)
        if f % 150 == 0:
            print(f"[reel] frame {f}/{total_frames}", flush=True)
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    if cover is not None:
        cover.save(out_path.with_name("cover.jpg"), quality=92)
    timeline = {"seconds": round(total_sec, 2), "beat_sec": round(per, 3),
                "shots": [{"start": round(cut[k] / FPS, 2), "beats": (hook_b if k == 0 else counts[k - 1]),
                           "move": s.move, "label": s.label, "into_next": trans[k],
                           "kind": s.kind} for k, s in enumerate(shots)],
                "end_card": {"start": round(cut[-1] / FPS, 2), "beats": end_b}}
    return out_path, total_sec, timeline
