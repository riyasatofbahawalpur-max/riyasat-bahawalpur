"""Multan Nagri's editing style ("tiles"). Same job as render.py, but it must never look like Bahawalpur's reels.

Bahawalpur: slow zooms, plain cuts, maroon headline bar that stays, dark subtitle strip with a gold word, logo top-left.
Here: the reel opens on four shots in a tile grid, shots are shorter and land with a small punch, scenes change with a
wall of blue tiles or a whip, headlines are a white tile card that slides in and leaves, captions are big and open with
the spoken word on a blue tile, small squares count the scenes, logo top-right and credit bottom-left.
"""
import math, subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from . import config, audio, render as base

C = config
W, H, FPS = C.W, C.H, C.FPS
S = C.SAFE
BLUE, TURQ, WHITE, INK = C.MAROON, C.GOLD, C.CREAM, C.INK      # the same four roles, in this city's colours
SHOT_LEN = 1.75
MARGIN = 1.14                       # shots are decoded a little larger than the frame, so moves never show an edge
BW, BH = int(W * MARGIN) // 2 * 2, int(H * MARGIN) // 2 * 2
CUT = 7                             # frames of a scene change on each side of the cut
CX = (S["left"] + S["right"]) // 2
CAP_Y, HEAD_Y, HOOK_Y, CRED_Y = 1385, 1130, 960, S["bottom"] - 50
OPEN = 27                           # frames of the opening grid
_plan = {}


def prepare(script):
    """Called once before rendering: the opening needs shots from later scenes, the counter needs the scene count."""
    _plan["total"] = len(script["scenes"])
    _plan["first"] = script["scenes"][0]["n"]
    _plan["last"] = script["scenes"][-1]["n"]
    pool, seen = [], set()
    for sc in script["scenes"]:                 # the first good shot of each scene
        for s in sc["shots"]:
            if s.get("type") in ("video", "image") and s["path"] not in seen and base.playable(s) > 1.2:
                seen.add(s["path"])
                pool.append(s)
                break
    own, rest = pool[:1], pool[1:]
    who = {s["credit"].get("creator") for s in own}
    fresh = []
    for s in rest:                              # other creators first, so the four pictures really differ
        if s["credit"].get("creator") not in who:
            who.add(s["credit"].get("creator"))
            fresh.append(s)
    _plan["grid"] = (fresh + [s for s in rest if s not in fresh])[:3]


# ---------- moves ----------

def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def overshoot(x):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + 2.2 * x ** 3 + 1.2 * x ** 2


# ---------- picture ----------

def _decode(shot, seconds, w=BW, h=BH):
    """Frames of one shot, filling w x h, as BGR arrays."""
    rot = {90: "transpose=1,", 270: "transpose=2,", 180: "transpose=1,transpose=1,"}.get(int(shot.get("rotate") or 0), "")
    band = shot.get("band")
    crop = f"crop=iw:'trunc(ih*{band[1] - band[0]:.3f}/2)*2':0:'trunc(ih*{band[0]:.3f})'," if band else ""
    fx = min(1.0, max(0.0, shot.get("focus_x", 0.5)))
    vf = (f"{rot}setsar=1,{crop}fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={w}:{h}:'(iw-ow)*{fx:.3f}':'(ih-oh)/2',eq=contrast=1.06:saturation=1.10:brightness=0.012,"
          "colorbalance=bs=0.025:bh=-0.015")
    if shot["type"] == "video":
        start = min(shot["t"], max(0, base.playable(shot) - seconds - 0.2))
        src = ["-ss", f"{start:.2f}", "-t", f"{seconds + 0.4:.2f}", "-i", shot["path"]]
    else:
        src = ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds + 0.4:.2f}", "-i", shot["path"]]
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error"] + src + ["-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt",
                          "bgr24", "-"], stdout=subprocess.PIPE)
    size, got = w * h * 3, 0
    try:
        while True:
            b = p.stdout.read(size)
            if len(b) < size:
                break
            got += 1
            yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    finally:                                    # also when the scene has all the frames it needs
        p.kill()
        p.stdout.close()
        p.wait()
    if not got:
        raise RuntimeError(f"no picture could be read from {shot['path']}")


def _framed(shot):
    """Wide clips sit in a square window between two rows of tiles, instead of over a blurred copy of themselves."""
    return shot.get("fit") == "blur"


def _place(img, move, k, n, again=0):
    """Cut the 1080x1920 frame out of the larger picture with this shot's move. k of n frames.
    A clip that comes back in the same scene comes back closer, on another part of the picture."""
    x = k / max(1, n - 1)
    punch = 0.055 * (1 - ease(k / 9))                       # every shot lands with a small punch
    if move == 0:
        z, dx, dy = 1.0 + 0.05 * x, 0, 0
    elif move == 1:
        z, dx, dy = 1.03, (x - 0.5) * 0.075 * W, 0
    else:
        z, dx, dy = 1.06 - 0.05 * x, 0, (0.5 - x) * 0.03 * H
    if again:
        z *= 1.32
        dx, dy = dx + (0.10 if again % 2 else -0.10) * W, dy + (0.07 if again % 2 else -0.05) * H
    z += punch
    m = np.float32([[z, 0, W / 2 - z * (BW / 2 + dx)], [0, z, H / 2 - z * (BH / 2 + dy)]])
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def _pattern(side, bg, line, accent, lw):
    """One flower tile, drawn large and shrunk, so thin lines stay clean."""
    q = 3
    im = Image.new("RGB", (side * q, side * q), bg)
    d = ImageDraw.Draw(im)
    h, w = side * q / 2, lw * q

    def leaf(ang, r0, r1, fat, col):
        a = math.radians(ang)
        pts = []
        for s in (1, -1):
            for i in range(21):
                u = i / 20 if s == 1 else 1 - i / 20
                r = r0 + (r1 - r0) * u
                off = s * fat * math.sin(math.pi * u) ** 0.8
                pts.append((h + r * math.cos(a) - off * math.sin(a), h + r * math.sin(a) + off * math.cos(a)))
        d.line(pts + pts[:2], fill=col, width=int(w), joint="curve")
    for k in range(4):
        leaf(45 + 90 * k, h * .22, h * .72, h * .10, accent)
        leaf(90 * k, 0, h * .74, h * .20, line)
        cx, cy = (2 * h if k in (0, 1) else 0), (2 * h if k in (1, 2) else 0)
        d.ellipse([cx - h * .36, cy - h * .36, cx + h * .36, cy + h * .36], outline=accent, width=int(w))
    d.rectangle([0, 0, side * q - 1, side * q - 1], outline=line, width=int(w))
    return np.asarray(im.resize((side, side), Image.LANCZOS))[:, :, ::-1].copy()


_tile = {}


def _wall(name):
    if name not in _tile:
        pale = tuple(int(a + (b - a) * .45) for a, b in zip(BLUE, WHITE))
        if name == "blue":
            _tile[name] = _pattern(270, BLUE, WHITE, pale, 2.4)
        else:
            soft = tuple(int(a + (b - a) * .28) for a, b in zip(BLUE, WHITE))     # quiet lines, so the logo reads on it
            t = _pattern(210, BLUE, soft, soft, 2.2)
            wall = np.tile(t, (3, 6, 1))[:420, 90:90 + W]
            _tile[name] = wall
    return _tile[name]


def _cover(frame, p):
    """Blue tiles growing over the picture, corner to corner. p = 0 nothing, 1 all covered."""
    if p <= 0:
        return frame
    t = _wall("blue")
    n = t.shape[0]
    rows, cols = math.ceil(H / n), W // n
    y0 = (H - rows * n) // 2
    for r in range(rows):
        for c in range(cols):
            late = (r + c) / (rows + cols - 2) * 0.55
            q = ease((p - late) / 0.45)
            if q <= 0.02:
                continue
            s = max(2, int(round(n * q)))
            im = t if s >= n else cv2.resize(t, (s, s), interpolation=cv2.INTER_AREA)
            x, y = c * n + (n - s) // 2, y0 + r * n + (n - s) // 2
            a, b = max(0, y), min(H, y + s)
            if b > a:
                frame[a:b, x:x + s] = im[a - y:b - y]
    return frame


def _whip(frame, p):
    """Fast sideways move with a smear. p from -1 (coming in) to 1 (gone)."""
    if abs(p) < 0.01:
        return frame
    dx = int(-p * abs(p) * W)
    k = int(abs(p) * 130) | 1
    m = np.float32([[1, 0, dx], [0, 1, 0]])
    out = cv2.warpAffine(frame, m, (W, H), borderMode=cv2.BORDER_REFLECT)
    return cv2.blur(out, (k, 1))


# ---------- text and small layers ----------

def _np(img):
    """RGBA picture -> (x, y, premultiplied BGR float, alpha) cut to what is really drawn."""
    b = img.getbbox()
    if not b:
        return None
    a = np.asarray(img.crop(b)).astype(np.float32)
    al = a[:, :, 3:] / 255
    return b[0], b[1], a[:, :, 2::-1] * al, al


def _draw(frame, layer, dx=0, dy=0, op=1.0):
    if layer is None or op <= 0:
        return
    x, y, rgb, al = layer
    x, y = int(x + dx), int(y + dy)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + al.shape[1]), min(H, y + al.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    sl = (slice(y0 - y, y1 - y), slice(x0 - x, x1 - x))
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (roi * (1 - al[sl] * op) + rgb[sl] * op).astype(np.uint8)


def _ink(text, f):
    """Where the letters really are, since Nastaliq hangs far outside the font's own box."""
    probe = Image.new("L", (W * 2, 900), 0)
    ImageDraw.Draw(probe).text((W, 450), text, font=f, fill=255, anchor="mm")
    b = probe.getbbox() or (W, 450, W, 450)
    return b[0] - W, b[1] - 450, b[2] - W, b[3] - 450


def logo_layer(boxes):
    img = base.blank()
    logo = Image.open(C.BRAND / "corner_white.png").convert("RGBA")
    logo = logo.crop(logo.getbbox())
    logo = logo.resize((250, int(250 * logo.height / logo.width)), Image.LANCZOS)
    x, y = S["right"] - logo.width, S["top"] + 4
    img.alpha_composite(logo, (x, y))
    boxes.append(("logo", (x, y, x + logo.width, y + logo.height)))
    return _np(base._shadow(base._shadow(img, 14, 200, 0), 5, 220, 2))      # readable on white walls too


def counter_layer(k, total, boxes):
    img = base.blank()
    d = ImageDraw.Draw(img)
    s, gap, x, y = 24, 10, S["left"], S["top"] + 22
    for i in range(total):
        box = [x + i * (s + gap), y, x + i * (s + gap) + s, y + s]
        d.rectangle(box, fill=WHITE + (255,) if i < k else INK + (90,), outline=WHITE + (255,), width=3)
    boxes.append(("counter", (x, y, x + total * (s + gap) - gap, y + s)))
    return _np(base._shadow(img, 5, 120, 2))


def credit_text(credit):
    return ("Photo: " if credit.get("platform") == "wikimedia" else "Video: ") + str(credit.get("creator", ""))[:36]


def credit_layer(credit, boxes, at=None, size=27):
    img = base.blank()
    d = ImageDraw.Draw(img)
    f = base.font(C.FONT_LATIN, size, 600)
    label = credit_text(credit)
    x, y = at or (S["left"], CRED_Y)
    w = d.textlength(label, font=f)
    box = (x, y, int(x + w + 38), y + size + 21)
    d.rectangle(box, fill=INK + (175,))
    d.rectangle((x, y, x + 7, box[3]), fill=TURQ + (255,))
    d.text((x + 22, (y + box[3]) / 2), label, font=f, fill=WHITE, anchor="lm")
    if boxes is not None:
        boxes.append(("credit", box))
    return _np(img)


def headline_layer(text, hook, boxes, issues, n):
    head = base.prep_urdu(text, issues, f"scene {n} headline")
    if not head:
        return None
    size, room = (116 if hook else 98), S["right"] - S["left"] - 110
    f = base.font(C.FONT_URDU, size)
    b = _ink(head, f)
    while b[2] - b[0] > room and size > 52:
        size -= 4
        f = base.font(C.FONT_URDU, size)
        b = _ink(head, f)
    w, h = b[2] - b[0], b[3] - b[1]
    bw, bh = int(max(w, 170) + 104), int(h + 72)
    y0 = int((HOOK_Y if hook else HEAD_Y) - bh / 2)
    x0 = CX - bw // 2 if hook else S["right"] - bw            # Urdu starts from the right, so the card does too
    img = base.blank()
    d = ImageDraw.Draw(img)
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill=WHITE + (255,))
    d.rectangle([x0, y0, x0 + bw, y0 + bh], outline=BLUE + (255,), width=6)
    d.rectangle([x0 + 14, y0 + 14, x0 + bw - 14, y0 + bh - 14], outline=TURQ + (255,), width=2)
    for cx, cy in ((x0 + 14, y0 + 14), (x0 + bw - 14, y0 + 14), (x0 + 14, y0 + bh - 14), (x0 + bw - 14, y0 + bh - 14)):
        d.polygon([(cx - 9, cy), (cx, cy - 9), (cx + 9, cy), (cx, cy + 9)], fill=BLUE + (255,))
    d.text((x0 + bw / 2 - (b[0] + b[2]) / 2, y0 + bh / 2 - (b[1] + b[3]) / 2), head, font=f, fill=BLUE, anchor="mm")
    boxes.append(("headline", (x0, y0, x0 + bw, y0 + bh)))
    return _np(base._shadow(img, 16, 110, 8))


def caption_layers(line, boxes, issues, n):
    """Big open words, up to three at a time; the one being said sits on a blue tile."""
    toks = [base.prep_urdu(w["text"], issues, f"scene {n} caption") for w in line]
    size = 82
    while True:
        f = base.font(C.FONT_URDU, size)
        ink = [_ink(t, f) for t in toks]
        widths = [b[2] - b[0] for b in ink]
        gap = int(size * .42)
        total = sum(widths) + gap * (len(toks) - 1)
        if total <= S["right"] - S["left"] - 60 or size <= 50:
            break
        size -= 4
    top, bot = min(b[1] for b in ink), max(b[3] for b in ink)
    y = CAP_Y - (top + bot) / 2
    y0, y1 = int(y + top - 20), int(y + bot + 20)
    boxes.append(("subtitle", (int(CX - total / 2 - 22), y0, int(CX + total / 2 + 22), y1)))
    out = []
    for active in range(len(toks)):
        words, tile = base.blank(), base.blank()
        d, dt = ImageDraw.Draw(words), ImageDraw.Draw(tile)
        x = CX + total / 2
        for i, (t, b, w) in enumerate(zip(toks, ink, widths)):
            if i == active:
                dt.rectangle([x - w - 20, y0, x + 20, y1], fill=BLUE + (255,))
                dt.rectangle([x - w - 13, y0 + 7, x + 13, y1 - 7], outline=WHITE + (120,), width=2)
                dt.text((x - b[2], y), t, font=f, fill=WHITE, anchor="mm")
            else:
                d.text((x - b[2], y), t, font=f, fill=WHITE, anchor="mm", stroke_width=5, stroke_fill=INK + (235,))
            x -= w + gap
        img = base._shadow(words, 9, 200, 3)
        img.alpha_composite(tile)
        out.append(_np(img))
    return out


# ---------- one scene ----------

def _writer(path, audio_path, seconds):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-"]
    cmd += ["-i", str(audio_path)] if audio_path else ["-f", "lavfi", "-t", f"{seconds:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-filter_complex", f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={seconds:.3f}[a]",
            "-map", "0:v", "-map", "[a]", "-t", f"{seconds:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _close(p, what):
    err = p.communicate()[1].decode(errors="ignore")
    if p.returncode:
        raise RuntimeError(f"{what} failed: {err[-1200:]}")


def _change(n):
    """How the cut after scene n looks: a wall of tiles, then a whip, in turns. The last one is always tiles."""
    return "tiles" if n == _plan["last"] or (n - _plan["first"]) % 2 == 0 else "whip"


def _quadrants(own):
    """The opening: the reel's first shot top-right (where Urdu starts), three later shots around it, all credited."""
    shots = [own] + _plan["grid"]
    if len(shots) < 4:
        return None
    w, h = W // 2, H // 2
    spots = [(w, 0), (0, 0), (w, h), (0, h)]
    out = []
    for s, (x, y) in zip(shots, spots):
        fr = list(_decode(s, OPEN / FPS, w, h))
        cy = h - 240 if y == 0 else CAP_Y + 125
        cr = credit_layer(s["credit"], None, at=(x + (70 if x == 0 else 16), cy), size=22)
        out.append((fr, x, y, cr))
    return out


def _opening(frame, quads, k):
    """Tiles snap in one after another, then the first one opens up to the full picture (frame)."""
    w, h, line = W // 2, H // 2, 7
    grow = ease((k - (OPEN - 9)) / 9)
    wall = np.empty_like(frame)
    wall[:] = BLUE[::-1]
    for i, (fr, x, y, cr) in enumerate(quads):
        q = ease((k + 11 - i * 2.6) / 5)
        if q <= 0:
            continue
        im = fr[min(k, len(fr) - 1)]
        sw, sh = int((w - line) * q), int((h - line) * q)
        if sw < 4:
            continue
        px, py = x + (w - sw) // 2, y + (h - sh) // 2
        wall[py:py + sh, px:px + sw] = cv2.resize(im, (sw, sh), interpolation=cv2.INTER_AREA)
        if q > .95 and grow <= 0:
            _draw(wall, cr)
    if grow <= 0:
        return wall
    x0, y1 = int(w * (1 - grow)), int(h + (H - h) * grow)
    wall[0:y1, x0:W] = cv2.resize(frame, (W - x0, y1), interpolation=cv2.INTER_AREA)
    return wall


def render_scene(scene, workdir, issues):
    workdir.mkdir(parents=True, exist_ok=True)
    n = scene["n"]
    first, k_scene = n == _plan["first"], n - _plan["first"]
    total_f = int(round((scene["audio_dur"] + 0.25) * FPS))
    scene["dur"] = round(total_f / FPS, 4)
    shots = base.plan_shots(scene, SHOT_LEN)
    if not shots:
        raise RuntimeError(f"scene {n} has no footage; this page shows real footage only")
    scene["used"] = [{"credit": s["credit"], "type": s["type"], "t": s.get("t", 0), "dur": s["dur"],
                      "room": min(base.playable(s), 9999), "orig": s.get("orig")} for s in shots]
    boxes = []
    logo, counter = logo_layer(boxes), counter_layer(k_scene + 1, _plan["total"], boxes)
    head = headline_layer(scene["on_screen"], first, boxes, issues, n) if scene.get("on_screen") else None
    credits = [credit_layer(s["credit"], boxes if i == 0 else None) for i, s in enumerate(shots)]
    lines, caps = base.word_lines(scene, 3), []
    for li, line in enumerate(lines):
        layers = caption_layers(line, boxes if li == 0 else [], issues, n)
        stop = lines[li + 1][0]["start"] if li + 1 < len(lines) else scene["dur"]
        for wi, (w, lay) in enumerate(zip(line, layers)):
            caps.append((w["start"], line[wi + 1]["start"] if wi + 1 < len(line) else stop, line[0]["start"], lay))
    scene["boxes"] = boxes

    # whole frames per shot, so credits change on exactly the frame the picture does
    marks, t = [0], 0.0
    for s in shots:
        t += s["dur"]
        marks.append(int(round(t * FPS)))
    marks[-1] = total_f
    quads = _quadrants(shots[0]) if first else None
    head_out = min(total_f - CUT - 2, int((2.5 if first else 2.2) * FPS))
    out = workdir / f"scene_{n:02d}.mp4"
    enc = _writer(out, scene["audio"], scene["dur"])
    before = None if first else _change(n - 1)
    after = _change(n)
    f = 0
    for i, s in enumerate(shots):
        length = marks[i + 1] - marks[i]
        framed, src, img = _framed(s), _decode(s, length / FPS, *((1240, 1240) if _framed(s) else (BW, BH))), None
        for k in range(length):
            img = next(src, img)
            if framed:
                fr = np.empty((H, W, 3), np.uint8)
                fr[:420], fr[1500:] = _wall("frame"), _wall("frame")
                z = 1.0 - 0.07 * ease(k / 10) - 0.05 * k / max(1, length)
                m = int(1240 * (1 - z) / 2)
                fr[420:1500] = cv2.resize(img[80 - min(80, m):1160 + min(80, m), 80 - min(80, m):1160 + min(80, m)], (W, 1080))
                fr[414:424], fr[1496:1506] = WHITE[:3][::-1], WHITE[:3][::-1]
            else:
                fr = _place(img, (n + i) % 3, k, length, sum(o["path"] == s["path"] for o in shots[:i]))
            opening = quads and f < OPEN
            if opening:
                fr = _opening(fr, quads, f)
            left = total_f - 1 - f
            if before == "whip" and f < CUT:
                fr = _whip(fr, -(1 - (f + 1) / CUT))
            if after == "whip" and left < CUT:
                fr = _whip(fr, 1 - left / CUT)
            if not opening:
                _draw(fr, credits[i])
            _draw(fr, logo)
            _draw(fr, counter)
            now = f / FPS
            for a, b, line_start, lay in caps:
                if a <= now < b:
                    _draw(fr, lay, dy=14 * (1 - ease((now - line_start) * FPS / 4)))
                    break
            if head:
                go = f - (8 if first else 3)
                if 0 <= go and f <= head_out + 7:
                    dx = (1 - overshoot(go / 9)) * 620 if f <= head_out else -W * ease((f - head_out) / 7) ** 2
                    _draw(fr, head, dx=dx)
            if before == "tiles" and f < CUT:
                fr = _cover(fr, 1 - (f + 1) / CUT)
            if after == "tiles" and left < CUT:
                fr = _cover(fr, 1 - left / CUT)
            enc.stdin.write(fr.tobytes())
            f += 1
        src.close()
    _close(enc, f"scene {n}")
    scene["file"] = str(out)
    return out


def end_card(workdir):
    out = workdir / "end_card.mp4"
    card = cv2.imread(str(C.BRAND / "end_card.png"))
    n = int(C.END_CARD_SEC * FPS)
    enc = _writer(out, None, n / FPS)
    for f in range(n):
        z = 1.0 + 0.025 * (1 - ease(f / 20))
        fr = cv2.warpAffine(card, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]]), (W, H),
                            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        enc.stdin.write(_cover(fr, 1 - (f + 1) / CUT).tobytes())
    _close(enc, "end card")
    return out


def assemble(script, workdir, out_path):
    return base.assemble(script, workdir, out_path, make_end=end_card, make_music=audio.make_music_rubab)
