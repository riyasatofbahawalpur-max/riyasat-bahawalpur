"""What the four full-screen styles share: the camera, natural colour, and the page's brand on top of the picture.

Zee, Jan 1 2027: the visuals stay the biggest thing on screen, but every reel must show that it is ours. So on the picture there is
only: the gate badge, a short title at the start of a scene, the caption with the spoken word in the page's blue, the creator's name.
Two looks (BRAND_LOOK in city.json):
corner   the clip fills the screen; the badge sits in the top corner
band     a slim blue band across the lower part of the clip holds the caption, the logo and the creator's name

A clip in library.json can carry "focus_y" (0 top, 1 bottom, what must stay in view), or "frame": [[cx, cy, scale], [cx, cy, scale]]
to set the camera by hand at its start and end, for example to keep a clock face clear of the caption."""
import os
from .common import *

WHITE, INK = (255, 255, 255), (10, 16, 26)
BRAND, TURQ = C.MAROON, C.GOLD                          # config's names; for this city they are the blue and the turquoise
LOOK = (os.getenv("TEST_LOOK") if os.getenv("DRAFT") == "1" else "") or getattr(C, "BRAND_LOOK", "corner")
BAND = LOOK == "band"
TOP, BOT = 1342, 1588                                   # the band; the apps cover what is under it
CAP, ROW = (1421, 1541) if BAND else (1432, 1553)       # middle of the caption, and of the creator's name
SIZE = 66
SFX = ["whoosh-slow-soft", "foley-fabric-slide"]
_flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
_gx, _gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
_lut = np.clip(255 * (lambda x: x + .16 * (x - .5) * (1 - np.abs(2 * x - 1)))(np.arange(256) / 255), 0, 255).astype(np.uint8)
_dark = np.interp(np.arange(H), [1060, 1330, H], [1, .68, .5]).astype(np.float32)[:, None, None]    # the caption reads on brick and white walls


class Slow:
    """Slow motion with new in-between pictures, instead of the same picture shown twice."""
    def __init__(self, shot):
        self.take, self.key, self.q = Take(shot, W, H), None, None
        self.close = self.take.close

    def pic(self, p):
        a, b, f = self.take.at(p)
        if f < .05 or f > .95:
            return b if f > .5 else a
        if self.key != self.take.n:
            g = [cv2.cvtColor(cv2.resize(i, (W // 3, H // 3)), cv2.COLOR_RGB2GRAY) for i in (a, b)]
            self.key, self.q = self.take.n, cv2.resize(_flow.calc(g[0], g[1], None), (W, H)) * 3
        q = self.q
        A = cv2.remap(a, _gx - q[..., 0] * f, _gy - q[..., 1] * f, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        B = cv2.remap(b, _gx + q[..., 0] * (1 - f), _gy + q[..., 1] * (1 - f), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return cv2.addWeighted(A, 1 - f, B, f, 0)


# ---------- camera ----------
def keep(cx, cy, z):
    """The same framing, moved only as much as needed so that no edge of the clip shows."""
    z = max(1.0, z)
    x = y = .5 / z
    return min(1 - x, max(x, cx)), min(1 - y, max(y, cy)), z


def view(im, cx, cy, z, dx=0.0, dy=0.0):
    """The picture with its point cx, cy (fractions) in the middle, z times larger. dx, dy push it aside, in screens."""
    M = np.float32([[z, 0, W / 2 - z * cx * W + dx * W], [0, z, H / 2 - z * cy * H + dy * H]])
    return cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def framing(s, u, odd):
    """Where the camera is, u from 0 to 1 through the shot: a slow push in, then a slow pull back in the next one."""
    if s.get("frame"):
        a, b = s["frame"][0], s["frame"][-1]
        cx, cy, z = (a[i] + (b[i] - a[i]) * u for i in range(3))
        return keep(cx, cy, z)
    return keep(.5, float(s.get("focus_y", .5)), 1.03 + .07 * (u if odd else 1 - u))


def grade(x, sat=1.08):
    """Natural colour: a little more depth, a little richer, a little sharper."""
    x = cv2.LUT(x, _lut)
    g = cv2.cvtColor(cv2.cvtColor(x, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    x = cv2.addWeighted(x, sat, g, 1 - sat, 0)
    return cv2.addWeighted(x, 1.3, cv2.GaussianBlur(x, (0, 0), 1.6), -.3, 0)


# ---------- brand ----------
@functools.lru_cache(400)
def slab(w, h, r=16):
    big = np.zeros((h * 3, w * 3), np.uint8)
    m = Image.fromarray(big)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 3 - 1, h * 3 - 1), r * 3, 255)
    return np.array(m.resize((w, h), Image.LANCZOS))


@functools.lru_cache(800)
def word(s, size):
    """One Urdu word on the line's own baseline: (mask, how far the next word is). All masks of a size are equally tall."""
    f = ImageFont.truetype(str(FONT["gulzar"]), size)
    kw = dict(direction="rtl", language="ur")
    n = f.getlength(s, **kw)
    im = Image.new("L", (int(n) + 80, int(size * 3.2)))
    ImageDraw.Draw(im).text((40, int(size * 1.9)), s, 255, f, anchor="ls", **kw)
    return np.array(im), n


def badge(fr):
    """The gate and the page's name on the page's blue, so it shows on sky and wall alike."""
    m = mask("ملتان نگری", "gulzar", 40)
    w = m.shape[1] + 118
    over(fr, slab(w, 84), BRAND, 70, 150)
    gate(fr, 66, 70 + 48, 150 + 41, WHITE)
    over(fr, m, WHITE, 70 + 94, 150 + 42 - m.shape[0] / 2)
    return 70, 150, 70 + w, 234


def headline(fr, text, k, first):
    """A short title on a blue slab, just above the caption. k: how far it has come in."""
    m = mask(text, "gulzar", 112 if first else 66)
    f = min(1.0, (ROOM - 90) / m.shape[1])
    m = cv2.resize(m, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else m
    px, py = (44, 30) if first else (30, 20)
    w, h = m.shape[1] + 2 * px, m.shape[0] + 2 * py
    x, y = MID - w // 2, (TOP - h if BAND else 1322 - h)
    if BAND:                                             # it stands on the band, like a tab
        y += int((1 - k) * h)
        cut = slab(w, h + 30)[:h]
        over(fr[:TOP], cut, BRAND, x, y)
        over(fr[:TOP], m, WHITE, x + px, y + py)
    else:
        over(fr, slab(w, h), BRAND, x, y + 24 * (1 - k), k)
        over(fr, m, WHITE, x + px, y + py + 24 * (1 - k), k)
    return x, y, x + w, y + h


def caption(fr, words, t, k):
    """One line of the narrator's words, the word being said on a coloured slab. words: [(text, start)]"""
    size = SIZE
    while True:
        got = [word(s, size) for s, _ in words]
        gap = size * .2
        full = sum(n for _, n in got) + gap * (len(got) - 1)
        if full <= ROOM - 20 or size <= 40:
            break
        size -= 2
    ys = np.where(np.max([m.max(1) for m, _ in got], 0) > 8)[0]
    top, bot = ys[0], ys[-1]
    y, x = CAP - (top + bot) / 2, MID + full / 2
    now = max((i for i, (_, a) in enumerate(words) if a <= t + .04), default=0)
    if not BAND:
        for i in (0, 1):                                 # a soft and a tight shadow first, under all the words
            q = x
            for m, n in got:
                over(fr, _shade(m.tobytes(), m.shape, i), INK, q - n - 40 - 30, y - 30, k)
                q -= n + gap
    q = x
    for i, (m, n) in enumerate(got):
        if i == now:
            over(fr, slab(int(n + 26), int(bot - top + 26), 14), TURQ if BAND else BRAND, q - n - 13, y + top - 13, k)
        q -= n + gap
    q = x
    for m, n in got:
        over(fr, m, WHITE, q - n - 40, y, k)
        q -= n + gap


@functools.lru_cache(400)
def _shade(raw, shape, tight):
    m = np.pad(np.frombuffer(raw, np.uint8).reshape(shape), 30).astype(np.float32)
    g = cv2.GaussianBlur(m, (0, 0), 3 if tight else 14) * (1.9 if tight else 1.5)
    return np.clip(g, 0, 215 if tight else 150).astype(np.uint8)


def even_lines(sc, most=8):
    """The narrator's clauses as caption lines; a long clause is shared out evenly, so no line is left with one word."""
    out = []
    for _, _, g in lines(sc, 99, .8):
        step = math.ceil(len(g) / math.ceil(len(g) / most))
        out += [g[i:i + step] for i in range(0, len(g), step)]
    return [(0.0 if i == 0 else g[0]["start"], out[i + 1][0]["start"] if i + 1 < len(out) else sc["dur"], g) for i, g in enumerate(out)]


def overlay(sc, ctx, credit_at):
    """draw(fr, f) puts the brand on a full frame. credit_at(f) gives the creator's line for that frame."""
    n, first, iss = sc["n"], ctx["first"], ctx["issues"]
    groups = [(a, b, [(u, w["start"]) for w in g for u in [clean(w["text"], "gulzar", iss, f"scene {n} caption")] if u])
              for a, b, g in even_lines(sc)]
    head = clean(sc.get("on_screen") or "", "gulzar", iss, f"scene {n} headline")
    a0, stay = (0.0, 2.7) if first else (.3, 2.6)
    test = np.zeros((H, W, 3), np.uint8)
    boxes = [("subtitle", box(MID, CAP, ROOM - 40, 124))]
    if BAND:
        boxes += [("logo", (70, ROW - 27, 330, ROW + 27)), ("credit", (500, ROW - 16, S["right"], ROW + 16))]
    else:
        boxes += [("logo", badge(test)), ("credit", box(MID, ROW, 460, 34))]
    if head:
        boxes.append(("headline", headline(test, head, 1, first)))
    ctx["boxes"] += boxes

    def draw(fr, f):
        t = f / FPS
        if BAND:
            fr[TOP:BOT] = BRAND
        else:
            light = float(fr[1330:1540:8, 60:1020:8].mean())        # only as much shade as the place behind the words needs
            q = smooth((light - 45) / 75)
            fr[1060:] = (fr[1060:] * (1 - (1 - _dark[1060:]) * q)).astype(np.uint8)
        if head and t < stay:
            headline(fr, head, (1.0 if first else ease((t - a0) / .3)) * (1 - smooth((t - stay + .25) / .25)), first)
        if BAND:
            fr[TOP:TOP + 5] = fr[BOT - 5:BOT] = TURQ
            gate(fr, 60, 70 + 30, ROW - 1, WHITE)
            m = mask("ملتان نگری", "gulzar", 42)
            over(fr, m, WHITE, 70 + 74, ROW - m.shape[0] / 2)
            c = mask(credit_at(f), "inter", 26)
            over(fr, c, (205, 219, 240), S["right"] - c.shape[1], ROW - c.shape[0] / 2)
        else:
            badge(fr)
            write(fr, credit_at(f), "inter", 27, MID, ROW, (236, 238, 242), shadow=.8)
        for a, b, w in groups:
            if a <= t < b and w:
                caption(fr, w, t, smooth((t - a) / .15 + (.4 if a == 0 else 0)) * (1 - smooth((t - b + .1) / .1)))
                break
        return fr
    return draw


def play(sc, ctx, shots, picture, credit_at=None):
    """What a style hands back: its shots, its picture function with the brand on top, and how to close the clips."""
    at = lambda f: next(s for s in shots if f < s["b"])
    draw = overlay(sc, ctx, credit_at or (lambda f: credit_text(at(max(f, shots[0]["a"]))["credit"])))

    def fn(f):
        im = picture(f)
        LAST[sc["n"]] = im
        return draw(im.copy(), f)
    return fn


def end(k, n):
    """The page's own card: the white gate on the page's blue."""
    fr = np.empty((H, W, 3), np.uint8)
    fr[:] = BRAND
    q = smooth(k / 10)
    gate(fr, 400 + 16 * (1 - q), W / 2, 740, WHITE, q)
    write(fr, "ملتان نگری", "gulzar", 170, W / 2, 1050, WHITE, q)
    w = int(130 * smooth((k - 6) / 12))
    if w:
        fr[1218:1222, W // 2 - w:W // 2 + w] = (130, 208, 220)
    q = smooth((k - 8) / 10)
    write(fr, "ہر گلی، ایک کہانی", "gulzar", 64, W / 2, 1302, WHITE, q)
    write(fr, C.HANDLE, "inter", 38, W / 2, 1430, (205, 219, 240), q)
    return fr
