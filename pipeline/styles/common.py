"""What the four styles share: reading clips, drawing text, colours, the logo. Pictures are RGB arrays here."""
import functools, math, subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .. import config, render as base

C = config
W, H, FPS, S = C.W, C.H, C.FPS, C.SAFE
MID = (S["left"] + S["right"]) // 2                # the middle of the part no app button covers
ROOM = S["right"] - S["left"]
BLUE, WHITE = (22, 66, 170), (250, 244, 230)
FONT = {k: C.FONTS / v for k, v in dict(gulzar="Gulzar.ttf", nastaliq="NotoNastaliqUrdu.ttf", lalezar="Lalezar.ttf",
        alex="Alexandria-SemiBold.ttf", alexb="Alexandria-ExtraBold.ttf", inter="Inter.ttf", cinzel="Cinzel.ttf",
        caveat="Caveat.ttf", serif="PlayfairDisplay.ttf").items()}
LAST = {}                                           # scene number -> its last picture, for the change into the next scene


# ---------- moves ----------
def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def back(x):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + 2.7 * x ** 3 + 1.7 * x ** 2


# ---------- clips ----------
class Take:
    """One shot, read frame by frame in order. at(p) gives source frame p (can be between two, or stay on one)."""
    def __init__(self, shot, w, h):
        rot = {90: "transpose=1,", 270: "transpose=2,", 180: "transpose=1,transpose=1,"}.get(int(shot.get("rotate") or 0), "")
        band = shot.get("band")
        crop = f"crop=iw:'trunc(ih*{band[1] - band[0]:.3f}/2)*2':0:'trunc(ih*{band[0]:.3f})'," if band else ""
        fx = min(1.0, max(0.0, shot.get("focus_x", 0.5)))
        self.w, self.h, self.n, self.a, self.b = w, h, -1, None, None
        vf = (f"{rot}setsar=1,{crop}fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={w}:{h}:'(iw-ow)*{fx:.3f}':'(ih-oh)/2'")
        src = (["-ss", f"{shot.get('t', 0):.2f}", "-i", shot["path"]] if shot["type"] == "video"
               else ["-loop", "1", "-framerate", str(FPS), "-t", "20", "-i", shot["path"]])
        self.p = subprocess.Popen(["ffmpeg", "-loglevel", "error"] + src + ["-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt",
                                   "rgb24", "-"], stdout=subprocess.PIPE)
        self.b = self._read()
        if self.b is None:
            raise RuntimeError(f"no picture could be read from {shot['path']}")
        self.step()

    def _read(self):
        raw = self.p.stdout.read(self.w * self.h * 3) if self.p else b""
        if len(raw) < self.w * self.h * 3:
            self.close()
            return None
        return np.frombuffer(raw, np.uint8).reshape(self.h, self.w, 3)

    def step(self):
        self.a, self.n = self.b, self.n + 1
        nxt = self._read()
        self.b = nxt if nxt is not None else self.a

    def at(self, p):
        while self.n < int(p + 1e-6) and self.b is not self.a:
            self.step()
        return self.a, self.b, (min(1.0, max(0.0, p - self.n)) if self.b is not self.a else 0.0)

    def pic(self, p):
        return self.at(p)[0]

    def close(self):
        if self.p:
            self.p.kill()
            self.p.stdout.close()
            self.p.wait()
            self.p = None


def plan(scene, want, speed=1.0):
    """The scene's shots with screen times "a" to "b" in frames. speed 0.8 = slow motion, so short clips last longer.
    A shot with "hold" stays on one picture, so it can be longer than its clip."""
    total = int(round(scene["dur"] * FPS))
    seq = base.plan_shots({**scene, "dur": scene["dur"] * speed}, want * speed)
    if not seq:
        raise RuntimeError(f"scene {scene['n']} has no footage; this page shows real footage only")
    t, out = 0.0, []
    for s in seq:
        a = int(round(t * FPS))
        t += s["dur"] / speed
        out.append({**s, "a": a, "b": int(round(t * FPS)), "speed": speed})
    out[-1]["b"] = total
    return out


def used(shots):
    """What qa.py and the credits list need to know. b - a is what is on screen; room is what the clip can fill."""
    return [{"credit": s["credit"], "type": s["type"], "t": s.get("t", 0), "dur": (s["b"] - s["a"]) / FPS,
             "room": 9999 if s.get("hold") else min(base.playable(s) / s["speed"] + 1.01 / FPS, 9999), "orig": s.get("orig")} for s in shots]


def lines(scene, most, short=0.45):
    """The spoken words in small groups: [(start, stop, [words])]. A group too short to read joins the one before it."""
    got = []
    for g in base.word_lines(scene, most):
        if got and g[-1]["end"] - g[0]["start"] < short and len(got[-1]) < most + 1:
            got[-1] += g
        else:
            got.append(list(g))
    return [(0.0 if i == 0 else g[0]["start"], got[i + 1][0]["start"] if i + 1 < len(got) else scene["dur"], g) for i, g in enumerate(got)]


# ---------- text ----------
_cmap = functools.lru_cache(20)(lambda f: base.cmap(FONT[f]))


def clean(text, font, issues=None, where=""):
    """Urdu digits, no loose punctuation (a question keeps its mark), and nothing the font can't draw."""
    t = text.translate(base.URDU_DIGITS).replace("·", "،").replace("…", " ").replace("?", "؟").strip(" ۔،.,!")
    miss = sorted({c for c in t if not c.isspace() and ord(c) not in _cmap(font)})
    if miss and issues is not None:
        issues.append(f"{where}: letters missing from the {font} font {miss}, removed")
    return " ".join("".join(c for c in t if c.isspace() or c not in miss).split())


@functools.lru_cache(600)
def mask(s, font, size, track=0):
    f = ImageFont.truetype(str(FONT[font]), size)
    kw = dict(direction="rtl", language="ur") if any("\u0600" <= c <= "\u06ff" for c in s) else {}
    if track:
        ws = [f.getlength(c) + track for c in s]
        im, x = Image.new("L", (int(sum(ws)) + 80, size * 2 + 80)), 40
        d = ImageDraw.Draw(im)
        for c, q in zip(s, ws):
            d.text((x, 40), c, 255, f)
            x += q
    else:
        b = f.getbbox(s or " ", **kw)
        im = Image.new("L", (int(b[2] - b[0]) + 120, int(b[3] - b[1]) + 120))
        ImageDraw.Draw(im).text((60 - b[0], 60 - b[1]), s, 255, f, **kw)
    a = np.array(im)
    ys, xs = np.where(a > 8)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(ys) else np.zeros((4, 4), np.uint8)


@functools.lru_cache(300)
def fitted(s, font, w, h, top=900):
    """The word as large as fits a box of w x h."""
    m = mask(s, font, 500)
    k = min(w / m.shape[1], h / m.shape[0], top / 500)
    return cv2.resize(m, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)


def over(dst, m, col, x, y, a=1.0):
    """Paint a colour, or a picture the size of m, through the mask m with its top left at x, y."""
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(dst.shape[1], x + m.shape[1]), min(dst.shape[0], y + m.shape[0])
    if x1 <= x0 or y1 <= y0 or a <= 0:
        return
    mm = (m[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32) * (a / 255))[..., None]
    c = np.asarray(col, np.float32)
    c = c if c.ndim == 1 else c[y0 - y:y1 - y, x0 - x:x1 - x]
    r = dst[y0:y1, x0:x1]
    r[:] = (r * (1 - mm) + c * mm).astype(np.uint8)


def paint(dst, m, col, cx, cy, sc=1.0, rot=0.0, a=1.0, shadow=0.0):
    """A mask centred on cx, cy, scaled and turned. col can be a full frame: then it shows inside the letters."""
    if sc != 1 or rot:
        h, w = m.shape
        d = int(math.hypot(h, w) * max(1, sc)) + 4
        M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, max(.02, sc))
        M[0, 2] += d / 2 - w / 2
        M[1, 2] += d / 2 - h / 2
        m = cv2.warpAffine(m, M, (d, d))
    h, w = m.shape
    x, y = cx - w / 2, cy - h / 2
    if shadow:
        over(dst, cv2.GaussianBlur(np.pad(m, 24), (0, 0), 9), (0, 0, 0), x - 24, y - 20, a * shadow)
    if isinstance(col, np.ndarray):
        full, x, y = np.zeros(dst.shape[:2], np.uint8), int(x), int(y)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(full.shape[1], x + w), min(full.shape[0], y + h)
        if x1 > x0 and y1 > y0:
            full[y0:y1, x0:x1] = m[y0 - y:y1 - y, x0 - x:x1 - x]
            over(dst, full, col, 0, 0, a)
    else:
        over(dst, m, col, x, y, a)


def write(dst, s, font, size, cx, cy, col=WHITE, a=1.0, sc=1.0, rot=0.0, shadow=0.0, track=0, fit=0):
    m = mask(s, font, size, track)
    if fit and m.shape[1] > fit:
        sc *= fit / m.shape[1]
    paint(dst, m, col, cx, cy, sc, rot, a, shadow)
    return box(cx, cy, m.shape[1] * sc, m.shape[0] * sc)


def box(cx, cy, w, h):
    return int(cx - w / 2), int(cy - h / 2), int(cx + w / 2), int(cy + h / 2)


def zoom(im, s, cx=.5, cy=.5, dx=0.0, dy=0.0):
    h, w = im.shape[:2]
    M = cv2.getRotationMatrix2D((w * cx, h * cy), 0, s)
    M[0, 2] += dx
    M[1, 2] += dy
    return cv2.warpAffine(im, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------- brand ----------
@functools.lru_cache(20)
def _gate(size):
    return cv2.resize(cv2.imread(str(C.BRAND / "gate_mask.png"), 0), (size, size), interpolation=cv2.INTER_AREA)


def gate(dst, size, cx, cy, col=WHITE, a=1.0):
    over(dst, _gate(int(size)), col, cx - size / 2, cy - size / 2, a)
    return box(cx, cy, size, size * .8)


def credit_text(credit):
    return ("Photo: " if credit.get("platform") == "wikimedia" else "Video: ") + str(credit.get("creator", ""))[:36]


DIGITS = "۰۱۲۳۴۵۶۷۸۹"


def urdu(v):
    return "".join(DIGITS[int(c)] for c in str(int(v)))


def number(text):
    """The first number in an on-screen line, as (value, where it starts, where it ends), or None."""
    t = text.translate(base.URDU_DIGITS)
    i = next((k for k, c in enumerate(t) if c in DIGITS), None)
    if i is None:
        return None
    j = i
    while j < len(t) and t[j] in DIGITS:
        j += 1
    return int("".join(str(DIGITS.index(c)) for c in t[i:j])), i, j
