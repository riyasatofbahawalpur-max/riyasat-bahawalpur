"""Turn listing photos into a 1080x1920 listing reel: smooth pans/zooms, clean text, crossfades, music.

Every frame is drawn in Python with sub-pixel camera moves (no zoompan jitter) and piped into FFmpeg.
"""
import math, subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

W, H, FPS = 1080, 1920, 30
SHOT_SEC = 3.2          # length of each photo shot
FADE_SEC = 0.4          # crossfade between shots
END_SEC = 3.0           # end card
SAFE_BOTTOM = H - 360   # Reels/TikTok buttons cover the bottom; keep text above this
INK = (17, 17, 17)
WHITE = (255, 255, 255)
MUTED = (200, 200, 200)

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "fonts" / "Inter.ttf"


def font(size, weight=500):
    f = ImageFont.truetype(str(FONT), size)
    try:
        f.set_variation_by_axes([32, weight])
    except Exception:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)          # smoothstep: gentle start and stop


# ---------- camera moves ----------
def load(path, max_side=3000):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    return im


def cover_window(iw, ih):
    """Largest 9:16 window that fits inside the photo."""
    ar = W / H
    if iw / ih > ar:
        return ih * ar, ih
    return iw, iw / ar


def frame_extent(im, cx, cy, ww, wh):
    x0, y0 = cx - ww / 2, cy - wh / 2
    return im.transform((W, H), Image.EXTENT, (x0, y0, x0 + ww, y0 + wh), Image.BICUBIC)


def shot_fullbleed(im, move, n):
    """Fill the whole 9:16 screen: pan across a wide photo, or push in / pull out."""
    iw, ih = im.size
    ww, wh = cover_window(iw, ih)
    # work from a copy sized so the window is ~1.25x output: sharp and fast
    s = min(1.0, (W * 1.25) / ww)
    if s < 1.0:
        im = im.resize((round(iw * s), round(ih * s)), Image.LANCZOS)
        iw, ih, ww, wh = im.size[0], im.size[1], ww * s, wh * s
    frames = []
    for i in range(n):
        t = ease(i / max(1, n - 1))
        if move in ("pan_lr", "pan_rl"):
            z = 1.0 + 0.04 * t                      # a touch of zoom keeps pans alive
            w2, h2 = ww / z, wh / z
            span = iw - w2
            a, b = (0.08, 0.92) if move == "pan_lr" else (0.92, 0.08)
            cx = w2 / 2 + span * (a + (b - a) * t)
            cy = ih / 2
        else:
            z = 1.0 + 0.12 * (t if move == "push_in" else 1 - t)
            w2, h2 = ww / z, wh / z
            cx, cy = iw / 2, ih / 2
        frames.append(frame_extent(im, cx, cy, w2, h2))
    return frames


def shot_framed(im, n):
    """Show the whole wide photo: sharp photo across the middle, same photo blurred and dimmed behind it."""
    iw, ih = im.size
    ww, wh = cover_window(iw, ih)
    bg = frame_extent(im, iw / 2, ih / 2, ww, wh).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.45)
    fw = W - 2 * 40
    fh = round(fw * ih / iw)
    if fh > H * 0.62:
        fh = round(H * 0.62)
        fw = round(fh * iw / ih)
    small = im.resize((round(fw * 1.15), round(fh * 1.15)), Image.LANCZOS)
    frames = []
    for i in range(n):
        t = ease(i / max(1, n - 1))
        z = 1.0 + 0.06 * t
        sw, sh = small.size
        cw, ch = sw / 1.15 / z * 1.0, sh / 1.15 / z
        crop = small.transform((fw, fh), Image.EXTENT,
                               (sw / 2 - cw / 2, sh / 2 - ch / 2, sw / 2 + cw / 2, sh / 2 + ch / 2), Image.BICUBIC)
        f = bg.copy()
        f.paste(crop, ((W - fw) // 2, (H - fh) // 2 - 60))
        frames.append(f)
    return frames


def plan_moves(images):
    """Mostly full-screen moves; wide photos sometimes shown whole so the room reads."""
    cycle = ["push_in", "pan_lr", "framed", "pan_rl", "pull_out", "pan_lr", "framed", "pan_rl"]
    out = []
    for k, im in enumerate(images):
        m = cycle[k % len(cycle)]
        wide = im.size[0] / im.size[1] > 1.2
        if not wide and m in ("pan_lr", "pan_rl", "framed"):
            m = "push_in" if k % 2 else "pull_out"
        if k == 0:
            m = "push_in"                       # open on the hero photo
        out.append(m)
    return out


def video_frames(path, n):
    """Read an AI hero clip, fit it to 1080x1920, and return n frames (holds last frame if short)."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf",
           f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    arr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    frames = [Image.fromarray(a) for a in arr[:n]]
    while len(frames) < n:
        frames.append(frames[-1])
    return frames


# ---------- text ----------
def money(v):
    try:
        return f"${float(v):,.0f}"
    except Exception:
        return str(v or "")


def facts_line(f):
    parts = []
    if f.get("beds"): parts.append(f"{f['beds']:g} bd" if isinstance(f["beds"], (int, float)) else f"{f['beds']} bd")
    if f.get("baths"): parts.append(f"{f['baths']:g} ba" if isinstance(f["baths"], (int, float)) else f"{f['baths']} ba")
    if f.get("sqft"):
        try:
            parts.append(f"{int(float(f['sqft'])):,} sqft")
        except Exception:
            parts.append(f"{f['sqft']} sqft")
    return "  ·  ".join(parts)


def draw_text_block(frame, lines, alpha, rise):
    """lines: [(text, font, colour)] drawn bottom-left inside the safe area, with a soft shadow."""
    if alpha <= 0:
        return frame
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(layer), ImageDraw.Draw(shadow)
    x = 72
    heights = [f.getbbox(t)[3] + 18 for t, f, _ in lines]
    y = SAFE_BOTTOM - sum(heights) + round(rise)
    for (t, f, col), h in zip(lines, heights):
        ds.text((x + 2, y + 3), t, font=f, fill=(0, 0, 0, round(150 * alpha)))
        d.text((x, y), t, font=f, fill=col + (round(255 * alpha),))
        y += h
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    out = frame.convert("RGBA")
    out.alpha_composite(shadow)
    out.alpha_composite(layer)
    return out.convert("RGB")


def end_card(facts, agent, n):
    base = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(base)
    y = 700
    big, mid, small = font(78, 700), font(44, 500), font(38, 400)
    rows = [("Schedule a private tour", big, WHITE)]
    if facts.get("street"):
        rows.append((facts["street"], mid, MUTED))
    if facts.get("city_line"):
        rows.append((facts["city_line"], small, MUTED))
    rows.append(("", small, MUTED))
    for t in [agent.get("name"), agent.get("line"), agent.get("brokerage")]:
        if t:
            rows.append((t, mid if t == agent.get("name") else small, WHITE if t == agent.get("name") else MUTED))
    for t, f, col in rows:
        if t:
            w = d.textlength(t, font=f)
            if w > W - 140:                      # shrink long lines to fit
                f = font(max(28, int(f.size * (W - 140) / w)), 500)
                w = d.textlength(t, font=f)
            d.text(((W - w) / 2, y), t, font=f, fill=col)
        y += (f.getbbox("Ag")[3] + 26) if t else 40
    d.line([(W / 2 - 60, 640), (W / 2 + 60, 640)], fill=WHITE, width=3)
    return [base] * n


# ---------- assembly ----------
def render(images, facts, agent, music, out_path, hero_clips=None, workdir=None):
    hero_clips = hero_clips or {}
    shot_n = round(SHOT_SEC * FPS)
    fade_n = round(FADE_SEC * FPS)
    moves = plan_moves(images)
    total_sec = len(images) * (SHOT_SEC - FADE_SEC) + END_SEC
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    price = money(facts.get("price"))
    title = [(price, font(96, 700), WHITE)] if price else []
    if facts_line(facts):
        title.append((facts_line(facts), font(44, 500), WHITE))
    if facts.get("street"):
        title.append((facts["street"], font(40, 400), (235, 235, 235)))
    if facts.get("city_line"):
        title.append((facts["city_line"], font(36, 400), (225, 225, 225)))

    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-i", str(music),
         "-filter_complex", f"[1:a]atrim=0:{total_sec:.2f},afade=t=in:d=0.6,afade=t=out:st={total_sec - 1.8:.2f}:d=1.8,"
                            f"loudnorm=I=-16:TP=-1.5:LRA=11[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)],
        stdin=subprocess.PIPE)

    def write(img):
        enc.stdin.write(np.asarray(img, dtype=np.uint8).tobytes())

    tail = []                 # last fade_n frames of the previous shot, for the crossfade
    cover = None
    for k, (im, mv) in enumerate(zip(images, moves)):
        if k in hero_clips:
            frames = video_frames(hero_clips[k], shot_n + fade_n)
            print(f"[render] shot {k + 1}: AI motion clip")
        elif mv == "framed":
            frames = shot_framed(im, shot_n)
        else:
            frames = shot_fullbleed(im, mv, shot_n)
        if k == 0 and title:
            for i in range(len(frames)):
                t = i / FPS
                a = ease((t - 0.35) / 0.5) * (1 - ease((t - (SHOT_SEC - 0.6)) / 0.45))
                frames[i] = draw_text_block(frames[i], title, a, 24 * (1 - ease((t - 0.35) / 0.5)))
            cover = frames[round(1.4 * FPS)]
        frames = frames[:shot_n]
        for i, f in enumerate(frames):
            if i < len(tail):
                a = ease((i + 1) / (len(tail) + 1))
                f = Image.blend(tail[i], f, a)
            if i < len(frames) - fade_n:
                write(f)
        tail = frames[-fade_n:]
        print(f"[render] shot {k + 1}/{len(images)} ({'hero' if k in hero_clips else mv})")
    ends = end_card(facts, agent, round(END_SEC * FPS))
    for i, f in enumerate(ends):
        if i < len(tail):
            f = Image.blend(tail[i], f, ease((i + 1) / (len(tail) + 1)))
        write(f)
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    if cover is not None:
        cover.save(out_path.with_name("cover.jpg"), quality=92)
    return out_path, total_sec
