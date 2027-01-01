"""What is ours on the picture, the same in every edit, all of it set in the page's city.json under LOOK:
the corner badge, a short title that always arrives the same way, the caption with the spoken word on the page's colour,
the maker's name, and the end card. The picture stays the biggest thing: together they cover less than 15% of the screen."""
import functools, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .. import config
from ..styles import common
from ..styles.common import FPS, H, MID, ROOM, S, W, box, ease, over, smooth

C, L = config, config.LOOK
rgb = lambda x: tuple(int(x[i:i + 2], 16) for i in (1, 3, 5))
COLOUR, WHITE, SOFT = rgb(L["colour"]), rgb(L["on_colour"]), rgb(L["soft"])
TEXT = rgb(L.get("text", L["on_colour"]))               # letters on the page's colour; a yellow page needs dark ones
INK = (8, 14, 12)
TITLE_Y, CAP_Y, CREDIT_Y = 1230, 1424, 1553             # middle of the title, the caption and the maker's name
LAND, OPEN, STAY, CLOSE = .22, .30, 2.2, .22            # the title: when it touches down, opens, how long it stays, closes
MOST = .15                                              # of the screen
common.FONT["page"] = C.FONTS / L["urdu_font"]


# ---------- letters ----------
@functools.lru_cache(60)
def font(size, latin=False):
    f = ImageFont.truetype(str(C.FONT_LATIN if latin else common.FONT["page"]), size)
    try:
        ax = f.get_variation_axes()
        f.set_variation_by_axes([min(a["maximum"], max(a["minimum"], 600 if latin else L.get("urdu_weight", 700)))
                                 if b"eight" in (a["name"] if isinstance(a["name"], bytes) else a["name"].encode()) else a["default"] for a in ax])
    except OSError:                                     # not a variable font
        pass
    return f


@functools.lru_cache(900)
def word(s, size):
    """One Urdu word on the line's own baseline: (mask, how far the next word is). All masks of a size are equally tall."""
    f, kw = font(size), dict(direction="rtl", language="ur")
    n = f.getlength(s, **kw)
    im = Image.new("L", (int(n) + 80, int(size * 2.6)))
    ImageDraw.Draw(im).text((40, int(size * 1.5)), s, 255, f, anchor="ls", **kw)
    return np.array(im), n


@functools.lru_cache(300)
def text(s, size, latin=False):
    f = font(size, latin)
    kw = {} if latin else dict(direction="rtl", language="ur")
    b = f.getbbox(s or " ", **kw)
    im = Image.new("L", (int(b[2] - b[0]) + 40, int(b[3] - b[1]) + 40))
    ImageDraw.Draw(im).text((20 - b[0], 20 - b[1]), s, 255, f, **kw)
    a = np.array(im)
    ys, xs = np.where(a > 8)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(ys) else np.zeros((4, 4), np.uint8)


@functools.lru_cache(600)
def _shadow(raw, shape, tight):
    m = np.pad(np.frombuffer(raw, np.uint8).reshape(shape), 30).astype(np.float32)
    g = cv2.GaussianBlur(m, (0, 0), 3 if tight else 14) * (1.9 if tight else 1.5)
    return np.clip(g, 0, 215 if tight else 150).astype(np.uint8)


def shadow(fr, m, x, y, a=1.0):
    for tight in (False, True):
        over(fr, _shadow(m.tobytes(), m.shape, tight), INK, x - 30, y - 30, a)


@functools.lru_cache(400)
def slab(w, h, r=16):
    m = Image.new("L", (w * 3, h * 3))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 3 - 1, h * 3 - 1), r * 3, 255)
    return np.array(m.resize((w, h), Image.LANCZOS))


# ---------- corner ----------
@functools.lru_cache(1)
def _badge():
    im = Image.open(C.BRAND / "corner_badge.png").convert("RGBA")
    h = L.get("badge_height", 86)
    a = np.array(im.resize((round(im.width * h / im.height), h), Image.LANCZOS))
    return a[..., 3].copy(), a[..., :3].copy()


def badge(fr):
    m, col = _badge()
    over(fr, m, col, S["left"], S["top"] + 10)
    return S["left"], S["top"] + 10, S["left"] + m.shape[1], S["top"] + 10 + m.shape[0]


# ---------- title ----------
@functools.lru_cache(8)
def symbol(h):
    """The page's symbol as a mask, h tall, without the empty space around it."""
    a = np.array(Image.open(C.BRAND / L["symbol"]).convert("RGBA"))[..., 3]
    ys, xs = np.where(a > 8)
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return np.array(Image.fromarray(a).resize((round(a.shape[1] * h / a.shape[0]), h), Image.LANCZOS))


@functools.lru_cache(8)
def _edge(h, by=6):
    m = np.pad(symbol(h), by + 2)
    return cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * by + 1, 2 * by + 1)))


aside = [0]                                             # room kept free beside the title, for a number


def _fit(s, size, room):
    room -= aside[0]
    m = text(s, size)
    f = min(1.0, room / m.shape[1])
    return cv2.resize(m, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else m




def pin(fr, x, y, h, col=WHITE, edge=COLOUR, a=1.0):
    """A map pin whose point stands at x, y."""
    m, e = symbol(h), _edge(h)
    if edge is not None:
        over(fr, e, edge, x - e.shape[1] / 2, y - h - 8, a)
    over(fr, m, col, x - m.shape[1] / 2, y - h, a)


def pin_title(fr, s, t, cy, size):
    """Poora Pakistan: a white pin drops, and the words open beside it on green."""
    ph = round(size * 1.5)
    pw = symbol(ph).shape[1]
    m = _fit(s, size, ROOM - pw - 110)
    h = max(round(size * 1.12), m.shape[0] + 34)
    w = m.shape[1] + 64
    left = MID + aside[0] // 2 - (w + 26 + pw) // 2
    x, foot = left + w + 26 + pw / 2, cy + h / 2                       # where the pin stands
    gone = smooth((t - STAY) / CLOSE)
    k = ease((t - LAND) / OPEN) * (1 - gone)
    n = int(w * k)
    if n > 8:
        plate = np.zeros((h, n), np.uint8) + slab(n, h, min(18, n // 2 - 1))
        over(fr, plate, COLOUR, left + w - n, cy - h / 2)
        tip = np.zeros((34, 16), np.uint8)                              # the plate points at the pin
        cv2.fillConvexPoly(tip, np.array([[0, 0], [15, 17], [0, 33]]), 255, cv2.LINE_AA)
        over(fr, tip, COLOUR, left + w - 1, cy - 17)
        cut = np.zeros_like(m)
        keep = max(0, n - 32)                                          # the words show only where the plate already is
        if keep:
            cut[:, max(0, m.shape[1] - keep):] = m[:, max(0, m.shape[1] - keep):]
            over(fr, cut, TEXT, left + 32, cy - m.shape[0] / 2)
    drop = max(0.0, 1 - t / LAND)
    if 0 < t - LAND < .34:                                              # a small ring where it lands
        q = (t - LAND) / .34
        ring = np.zeros((90, 240), np.uint8)
        cv2.ellipse(ring, (120, 45), (int(18 + 92 * q), int(6 + 30 * q)), 0, 0, 360, int(230 * (1 - q)), 5, cv2.LINE_AA)
        over(fr, ring, WHITE, x - 120, foot - 45)
    up = 1 - (1 - drop) ** 2                                            # it falls faster and faster
    hop = 16 * math.sin(math.pi * min(1, max(0, (t - LAND) / .16))) if t > LAND else 0
    pin(fr, x, foot - 300 * up - hop, ph, a=min(1, (1 - drop) * 3 + .25) * (1 - gone))
    return left, int(min(cy - h / 2, foot - ph)) - 6, left + w + 26 + pw + 6, int(cy + h / 2)


def plain_title(fr, s, t, cy, size):
    """A plain plate that rises into place, for a page whose own way isn't built yet."""
    m = _fit(s, size, ROOM - 90)
    w, h = m.shape[1] + 70, max(round(size * 1.12), m.shape[0] + 34)
    k = ease((t - LAND + .1) / OPEN) * (1 - smooth((t - STAY) / CLOSE))
    over(fr, slab(w, h, 16), COLOUR, MID - w / 2, cy - h / 2 + 26 * (1 - k), k)
    over(fr, m, TEXT, MID - m.shape[1] / 2, cy - m.shape[0] / 2 + 26 * (1 - k), k)
    return MID - w // 2, int(cy - h / 2), MID + w // 2, int(cy + h / 2)


TITLES = {"pin": pin_title, "plain": plain_title}


# ---------- caption and name ----------
def caption(fr, words, t, k, dark=False):
    """One line of the narrator's words, the word being said on the page's colour. words: [(text, start)]"""
    size = L.get("caption_size", 80)
    while True:
        got = [word(s, size) for s, _ in words]
        gap = size * .24
        full = sum(n for _, n in got) + gap * (len(got) - 1)
        if full <= ROOM - 30 or size <= 44:
            break
        size -= 2
    ys = np.where(np.max([m.max(1) for m, _ in got], 0) > 8)[0]
    top, bot = ys[0], ys[-1]
    y, x0 = CAP_Y - (top + bot) / 2, MID + full / 2
    now = max((i for i, (_, a) in enumerate(words) if a <= t + .04), default=0)
    x = x0
    for m, n in got if not dark else []:
        shadow(fr, m, x - n - 40, y, k)
        x -= n + gap
    x = x0
    for i, (m, n) in enumerate(got):
        if i == now:
            over(fr, slab(int(n + 28), int(bot - top + 26), 14), COLOUR, x - n - 14, y + top - 13, k)
        over(fr, m, TEXT if i == now else COLOUR if dark else WHITE, x - n - 40, y, k)
        x -= n + gap


def name(credit):
    who = str(credit.get("creator") or "")
    who = who if all(ord(c) < 0x250 for c in who) else "Wikimedia Commons" if credit.get("platform") == "wikimedia" else who
    free = credit.get("license") or ""
    return who[:34] + (f", {free}" if free else "")


def chip(fr, title_box, number, t, size):
    """A small number that pops in beside the title, for an edit that counts."""
    k = ease((t - LAND - .12) / .22) * (1 - smooth((t - STAY) / CLOSE))
    if k <= .02:
        return
    x0, _, _, y1 = title_box
    h = max(round(size * 1.12), 10)
    m = text(number, round(size * 1.05))
    w = max(h, m.shape[1] + 44)
    cx, cy = x0 - 14 - w / 2, y1 - h / 2
    sw, sh = max(4, int(w * (.6 + .4 * k))), max(4, int(h * (.6 + .4 * k)))
    over(fr, slab(sw, sh, 18), SOFT, cx - sw / 2, cy - sh / 2, k)
    over(fr, m, COLOUR, cx - m.shape[1] / 2, cy - m.shape[0] / 2, k)


def credit_line(credits):
    """credits: one, or the upper and the lower picture's. The maker's name is on screen as long as the picture is."""
    if credits[0].get("line"):                            # a source that isn't a person, such as satellite pictures
        return credits[0]["line"]
    kind = "Photo" if all(c.get("platform") == "wikimedia" for c in credits) else "Video"
    got = list(dict.fromkeys(name(c) for c in credits))
    return f"{kind}: {got[0]}" if len(got) == 1 else f"Above: {got[0]}   Below: {got[1]}"


LEAN = {"سوا", "ساڑھے", "پونے", "تقریباً", "اور", "مگر", "تو", "تاکہ", "جتنا", "ہر", "ایک", "نہ", "اس", "اُس", "یہ", "وہ", "صرف", "زیادہ"}     # belongs to the word after it


def even_lines(sc, most=6):
    """The narrator's clauses as caption lines; a long clause is shared out evenly, so no line is left with one word."""
    out, got = [], []
    for _, _, g in common.lines(sc, 99, .8):
        part = [[]]                                          # a new sentence gets its own line; a clause too, when the line is long
        for w in g:
            part[-1].append(w)
            end = w["text"].rstrip('"')[-1:]
            if len(part[-1]) > 1 and (end == "۔" or end == "…" and len(g) > most):
                part.append([])
        part = [x for x in part if x]
        if len(part) > 1 and len(part[-1]) == 1:
            part[-2] += part.pop()
        got += part
    for g in got:
        step = math.ceil(len(g) / math.ceil(len(g) / most))
        part = [g[i:i + step] for i in range(0, len(g), step)]
        for a, b in zip(part, part[1:]):
            if len(a) > 2 and len(b) <= most and a[-1]["text"].strip("…،۔") in LEAN:
                b.insert(0, a.pop())
        out += part
    return [(0.0 if i == 0 else g[0]["start"], out[i + 1][0]["start"] if i + 1 < len(out) else sc["dur"], g) for i, g in enumerate(out)]


def title_start(first):
    return -.1 if first else .25                         # the first picture already has the title on its way


def overlay(sc, ctx, credit_at, title_y=None, paper=None):
    """draw(fr, f) puts the brand on a full frame. credit_at(f) gives the credits of the pictures in that frame;
    title_y(f) moves the title, for an edit whose own line runs elsewhere. paper(f): this frame is the page's own white sheet, so
    the words are written in its colour and nothing is shaded."""
    n, first, iss = sc["n"], ctx["first"], ctx["issues"]
    groups = [(a, b, [(u, w["start"]) for w in g for u in [common.clean(w["text"], "page", iss, f"scene {n} caption")] if u])
              for a, b, g in even_lines(sc)]
    head = common.clean(sc.get("on_screen") or "", "page", iss, f"scene {n} title")
    a0, size = title_start(first), round(L.get("title_size", 100) * (1.12 if first else 1))
    show, where = TITLES[L.get("title", "plain")], title_y or (lambda f: TITLE_Y)
    count = common.clean(str(sc["count"]), "page") if sc.get("count") else ""
    small = common.clean(sc.get("note") or "", "page")       # e.g. علامتی منظر on a map or 3D scene
    test = np.zeros((H, W, 3), np.uint8)
    boxes = [("subtitle", box(MID, CAP_Y, ROOM - 40, 120)), ("logo", badge(test)), ("credit", box(MID, CREDIT_Y, 560, 34))]
    if head:
        boxes.append(("headline", show(test, head, 1.2, where(40), size)))
    covered = sum((b[2] - b[0]) * (b[3] - b[1]) for _, b in boxes) / (W * H)
    if covered > MOST:
        iss.append(f"scene {n}: logo, title and caption cover {covered:.0%} of the screen")
    ctx["boxes"] += boxes

    def draw(fr, f):
        t = f / FPS
        light = float(fr[1330:1580:8, 60:1020:8].mean())      # only as much shade as the place behind the words needs
        sheet = bool(paper and paper(f))
        q = 0 if sheet else smooth((light - 60) / 90)
        fr[1180:] = (fr[1180:] * (1 - (1 - _dark[1180:]) * q)).astype(np.uint8)
        if head and a0 <= t < a0 + STAY + CLOSE:
            at = show(fr, head, t - a0, where(f), size)
            if count:
                chip(fr, at, count, t - a0, size)
        badge(fr)
        line = text(credit_line(credit_at(f)), 25, True)
        if line.shape[1] > ROOM:
            line = cv2.resize(line, (ROOM, round(line.shape[0] * ROOM / line.shape[1])), interpolation=cv2.INTER_AREA)
        if not sheet:
            shadow(fr, line, MID - line.shape[1] / 2, CREDIT_Y - line.shape[0] / 2)
        over(fr, line, COLOUR if sheet else (236, 240, 237), MID - line.shape[1] / 2, CREDIT_Y - line.shape[0] / 2)
        if small:
            m = text(small, 40)
            if not sheet:
                shadow(fr, m, S["right"] - m.shape[1], S["top"] + 52 - m.shape[0] / 2)
            over(fr, m, COLOUR if sheet else SOFT, S["right"] - m.shape[1], S["top"] + 52 - m.shape[0] / 2)
        for a, b, w in groups:
            if a <= t < b and w:
                caption(fr, w, t, smooth((t - a) / .15 + (.4 if a == 0 else 0)) * (1 - smooth((t - b + .1) / .1)), sheet)
                break
        return fr
    return draw


_dark = np.interp(np.arange(H), [1180, 1380, 1580, H], [1, .66, .6, .6]).astype(np.float32)[:, None, None]


# ---------- end ----------
@functools.lru_cache(1)
def _card():
    im = np.array(Image.open(C.BRAND / "end_card.png").convert("RGB").resize((W, H)))
    b = L.get("end_symbol_box")
    if not b:
        return im, None, None
    x0, y0, x1, y1 = b
    part, bare = im[y0:y1, x0:x1].copy(), im.copy()
    bare[y0:y1, x0:x1] = im[y0, x0]                                     # the card without its symbol, which then drops in
    return bare, part, (x0, y0)


def end(k, n):
    bare, part, at = _card()
    fr = bare.copy()
    if part is not None:
        t = k / FPS + .08
        drop = max(0.0, 1 - t / LAND)
        y = at[1] - int(420 * (1 - (1 - drop) ** 2)) - (int(20 * math.sin(math.pi * min(1, (t - LAND) / .18))) if t > LAND else 0)
        a, b = max(0, y), min(H, y + part.shape[0])
        fr[a:b, at[0]:at[0] + part.shape[1]] = part[a - y:b - y]
    return fr
