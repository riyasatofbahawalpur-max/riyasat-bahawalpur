"""Lafz aur tasveer, word and picture: a word is written in ink with a reed pen, and its own shape opens into the picture.
For language, old names, and stories nobody filmed.

A scene can have "ink": {"word": "اُردو", "on": "a word, or seconds", "for": 1.8, "open": "a word, or seconds, or none"}
  the word is written on the page's white paper, right to left, dots last. At "open" the camera goes through the ink into the
  scene's picture. Without "open" it stays on paper.
or "shapes": ["ل", "ہم", ...]: many letter shapes fill the sheet one after another while the camera pulls back.
Any other scene shows its pictures the quiet way, like asli_manzar."""
import functools, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from ... import config as C
from ...styles.common import FPS, H, W, ease, smooth
from ...styles.sounds import _said
from .. import brand, camera
from . import asli_manzar

INK = np.float32([10, 26, 19])
FONT = C.FONTS / C.LOOK.get("ink_font", "NotoNastaliqUrdu.ttf")
CY = 800


@functools.lru_cache(2)
def paper(seed=5):
    """A sheet of the page's own white, with a little grain and fibre."""
    r = np.random.default_rng(seed)
    g = cv2.GaussianBlur(r.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 1.1) * 3.4
    g += cv2.resize(r.normal(0, 1, (H // 60, W // 60)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC) * 1.6
    for _ in range(150):
        x, y, a = r.uniform(0, W), r.uniform(0, H), r.uniform(0, 6.3)
        q = np.array([[x, y], [x + 14 * math.cos(a), y + 14 * math.sin(a)], [x + 26 * math.cos(a + .5), y + 26 * math.sin(a + .5)]])
        cv2.polylines(g, [np.int32(q * 8).reshape(-1, 1, 2)], False, -4.5, 1, cv2.LINE_AA, 3)
    return np.clip(np.float32(brand.WHITE) - 5 + g[..., None], 0, 255)


@functools.lru_cache(40)
def word(s, most_w=900, most_h=620):
    """The word's ink as a mask that fits the box, and the order it is written in: for each pixel, when (0 to 1)."""
    f = ImageFont.truetype(str(FONT), 420)
    try:
        f.set_variation_by_axes([600])
    except OSError:
        pass
    kw = dict(direction="rtl", language="ur")
    b = f.getbbox(s, **kw)
    im = Image.new("L", (int(b[2] - b[0]) + 80, int(b[3] - b[1]) + 80))
    ImageDraw.Draw(im).text((40 - b[0], 40 - b[1]), s, 255, f, **kw)
    a = np.array(im)
    ys, xs = np.where(a > 8)
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = min(most_w / a.shape[1], most_h / a.shape[0])
    a = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    a = np.pad(a, 30)
    n, lab, st, mid = cv2.connectedComponentsWithStats((a > 20).astype(np.uint8), connectivity=8)
    big = max(st[1:, cv2.CC_STAT_AREA])
    parts = sorted(range(1, n), key=lambda i: -(st[i, 0] + st[i, 2]))
    nib = math.sqrt(min(st[1:, cv2.CC_STAT_AREA]))              # a dot is about as wide as the pen; a letter is longer
    body = [i for i in parts if st[i, cv2.CC_STAT_AREA] > big * .16 or max(st[i, 2], st[i, 3]) > 3.2 * nib]
    dots = [i for i in parts if i not in body]
    order, line = [], []                                       # each stroke, then the dots that sit over or under it
    for i in body:
        order.append(i)
        mine = [d for d in dots if d not in line and st[i, 0] - 12 <= mid[d][0] <= st[i, 0] + st[i, 2] + 12]
        line += mine
        order += mine
    order += [d for d in dots if d not in line]
    cost = [max(36, st[i, 2]) if i in body else 30 for i in order]
    when, t, tot = np.full(a.shape, 2, np.float32), 0.0, sum(cost)
    xx = np.arange(a.shape[1], dtype=np.float32)[None].repeat(a.shape[0], 0)
    yy = np.arange(a.shape[0], dtype=np.float32)[:, None].repeat(a.shape[1], 1)
    for i, c in zip(order, cost):
        x0, w, h0, h = st[i, 0], st[i, 2], st[i, 1], st[i, 3]
        u = ((x0 + w - xx) + .22 * (yy - h0)) / (w + .22 * h)    # the pen goes left, a little slanted
        m = lab == i
        when[m] = t / tot + u[m] * c / tot
        t += c
    near = cv2.erode(np.where(a > 0, when, 2).astype(np.float32), np.ones((5, 5)))     # the soft edge belongs to its stroke
    when = np.where(when < 2, when, near)
    return a, when


def pen(fr, x, y, a):
    """A cut reed pen, its tip at x, y."""
    if a <= 0:
        return
    d, n = np.array([.52, -.854]), np.array([.854, .52])
    at = lambda along, side: (x + d[0] * along + n[0] * side, y + d[1] * along + n[1] * side)
    for dx, col, k in ((26, (30, 36, 32), .16), (0, None, 1)):
        lay = fr.copy() if k < 1 or a < 1 else fr
        poly = lambda pts, c: cv2.fillPoly(lay, [np.int32([(px + dx, py + dx * .8) for px, py in pts]) * 1], c, cv2.LINE_AA)
        poly([at(0, -9), at(0, 9), at(95, 25), at(1300, 27), at(1300, -25), at(95, -23)], col or (176, 132, 84))
        if col is None:
            poly([at(95, 4), at(1300, 6), at(1300, 27), at(95, 25)], (143, 102, 62))
            poly([at(0, -9), at(0, 9), at(64, 17), at(58, -15)], (20, 34, 27))
            poly([at(400, -25), at(400, 27), at(414, 27), at(414, -25)], (143, 102, 62))
        if lay is not fr:
            cv2.addWeighted(lay, k * a, fr, 1 - k * a, 0, fr)


def _at(sc, x):
    if isinstance(x, (int, float)):
        return float(x)
    t = _said(sc, x)
    if t is None:
        raise ValueError(f"scene {sc['n']}: the narrator never says {x}")
    return max(0.0, t - .1)


def ink_scene(sc, ctx):
    g, total = sc["ink"], int(round(sc["dur"] * FPS))
    mask, when = word(g["word"])
    h, w = mask.shape
    t0, long = _at(sc, g.get("on", .15)), g.get("for", 1.8)
    opens = _at(sc, g["open"]) if g.get("open") not in (None, "none") else None
    opens = None if opens is None else max(opens, t0 + long + .15)
    shots = [{**s, "a": 0, "b": total, "speed": 1.0} for s in sc["shots"][:1]]
    pic = camera.Pic(shots[0]) if opens is not None else None
    x0, y0, sheet = (W - w) // 2, CY - h // 2, paper()
    inside = cv2.distanceTransform((mask > 128).astype(np.uint8), cv2.DIST_L2, 5)
    iy, ix = np.unravel_index(np.argmax(inside), inside.shape)           # the thickest place in the ink: the camera goes in there
    LONG = 1.15

    def picture(f):
        t = f / FPS
        u = np.clip((t - t0) / long, 0, 1)
        u = .8 * u + .2 * smooth(u)
        done = np.clip((u * 1.02 - when) / .012, 0, 1)
        a = mask.astype(np.float32) / 255 * done
        wet = np.clip(1 - (u - when) * long / .9, 0, 1) if u < 1 else np.clip(1 - ((t - t0 - long) + (1 - when) * long) / .9, 0, 1)
        q = 0.0 if opens is None else np.clip((t - opens) / LONG, 0, 1)
        slow = 1 + .018 * t                                             # the sheet is never quite still
        z = slow * math.exp(math.log(46) * q * q * (1.6 - .6 * q))
        px, py = x0 + ix, y0 + iy                                       # goes from where it is to the middle of the screen
        k = smooth(q * 1.5)
        cx, cy = px + (W / 2 - px) * k, py + (H / 2 - 60 - py) * k
        if q == 0:
            cx, cy = W / 2 + (px - W / 2) * slow, CY + (py - CY) * slow
        M = np.float32([[z, 0, cx - z * ix], [0, z, cy - z * iy]])
        m = cv2.warpAffine(a, M, (W, H), flags=cv2.INTER_LINEAR if z < 3 else cv2.INTER_CUBIC)
        if z > 3:                                                       # the edge of the ink stays sharp however near we are
            m = np.clip((m - .5) * min(z, 18) * .8 + .5, 0, 1)
        m = np.clip(m, 0, 1)[..., None]
        zs = 1 + (z - 1) * .05 if q else z
        S = np.float32([[zs, 0, W / 2 * (1 - zs)], [0, zs, H / 2 * (1 - zs)]])
        back = cv2.warpAffine(sheet, S, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        ink = np.broadcast_to(INK, (H, W, 3))
        if q > 0:
            im = camera.grade(camera.full(pic, shots[0], max(0, f - int(opens * FPS)), total - int(opens * FPS), ctx["k"])).astype(np.float32)
            ink = ink + (im - ink) * smooth(q * 2.6)
            if q >= 1:
                return im.astype(np.uint8)
        else:
            shine = cv2.warpAffine((wet * np.float32(mask > 200)).astype(np.float32), M, (W, H))[..., None]
            up = cv2.warpAffine(np.roll(a, 5, 0), M, (W, H))[..., None]
            ink = ink + shine * np.clip(m - up, 0, 1) * 70              # light along the wet upper edge
        fr = (back * (1 - m) + ink * m).astype(np.uint8)
        if t < t0 + long + .5 and q == 0:
            now = np.where((mask > 90) & (np.abs(when - u) < .016))
            if len(now[0]):
                picture.tip = (float(now[1].min()), float(np.median(now[0])))
            tx, ty = picture.tip
            away = smooth((t - t0 - long) / .45) + smooth((t0 - t) / .15)
            sx, sy = M[0, 0] * tx + M[0, 2], M[1, 1] * ty + M[1, 2]
            pen(fr, sx + 420 * away, sy - 300 * away, 1 - .9 * smooth(away * 1.2))
        return fr
    picture.tip = (float(w - 40), h / 2)
    picture.taps = [(t0 + .05 + i * .62, "pen_scratch", -3) for i in range(max(1, int(long / 1.1)))]
    if opens is not None:
        picture.taps.append((opens + .25, "whoosh-slow-soft", -4))
    paper_line = {"line": C.HANDLE}
    picture.credit = lambda f: paper_line if opens is None or f / FPS < opens + .4 else None
    picture.paper = lambda f: opens is None or f / FPS < opens + .75
    return shots, picture, (pic.close if pic else lambda: None), None


@functools.lru_cache(400)
def _shape(s):
    f = ImageFont.truetype(str(FONT), 120)
    kw = dict(direction="rtl", language="ur")
    b = f.getbbox(s, **kw)
    im = Image.new("L", (int(b[2] - b[0]) + 8, int(b[3] - b[1]) + 8))
    ImageDraw.Draw(im).text((4 - b[0], 4 - b[1]), s, 255, f, **kw)
    a = np.array(im)
    k = min(1.0, 150 / a.shape[1], 130 / a.shape[0])
    return cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)


def shapes_scene(sc, ctx):
    total, cell, n = int(round(sc["dur"] * FPS)), 180, 24
    big = np.zeros((cell * n * 16 // 9 // cell * cell, cell * n), np.uint8)
    rows, cols, r = big.shape[0] // cell, n, np.random.default_rng(3)
    names = sc["shapes"]
    far = []
    for y in range(rows):
        for x in range(cols):
            m = _shape(names[int(r.integers(len(names)))])
            oy, ox = y * cell + (cell - m.shape[0]) // 2, x * cell + (cell - m.shape[1]) // 2
            big[oy:oy + m.shape[0], ox:ox + m.shape[1]] = m
            far.append((math.hypot(x - cols / 2 + .5, (y - rows * .42) * 1.0) + r.uniform(-.5, .5), y, x))
    born = np.zeros((rows, cols), np.float32)
    top = max(d for d, *_ in far)
    for d, y, x in far:
        born[y, x] = (d / top) ** .8 * .78
    born = cv2.resize(born, (big.shape[1] // 4, big.shape[0] // 4), interpolation=cv2.INTER_NEAREST)
    small = [big]
    while small[-1].shape[1] > 900:
        small.append(cv2.resize(small[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
    sheet = paper()
    y = np.arange(H, dtype=np.float32)[:, None]                 # the sheet stays empty where the narrator's words stand
    room = 1 - .93 * np.clip((y - 1300) / 50, 0, 1) * np.clip((1640 - y) / 50, 0, 1)

    def picture(f):
        u = f / max(1, total - 1)
        z = math.exp(math.log(2.4) + (math.log(W / big.shape[1] * 1.02) - math.log(2.4)) * (.35 * u + .65 * smooth(u)))
        lev = min(len(small) - 1, max(0, int(math.log2(max(1, 1 / z)))))
        im, k = small[lev], 2.0 ** lev
        bx, by = big.shape[1] / 2, big.shape[0] * .42 + cell * .5
        M = np.float32([[z * k, 0, W / 2 - z * bx], [0, z * k, H * .42 - z * by]])
        m = cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32) / 255
        B = np.float32([[z * 4, 0, W / 2 - z * bx], [0, z * 4, H * .42 - z * by]])
        b = cv2.warpAffine(born, B, (W, H), flags=cv2.INTER_NEAREST, borderValue=9)
        m = (m * np.clip((u * 1.05 - b) / .03, 0, 1) * room)[..., None]
        return (sheet * (1 - m) + INK * m).astype(np.uint8)
    picture.taps = [(.1, "type_key", -4)] + [(.1 + .28 * i, "type_key", -7 - .3 * i) for i in range(1, int(sc["dur"] * .75 / .28))]
    picture.credit = lambda f: {"line": C.HANDLE}
    picture.paper = lambda f: True
    shots = [{**s, "a": 0, "b": total, "speed": 1.0} for s in sc["shots"][:1]]
    return shots, picture, lambda: None, None


def scene(sc, ctx):
    if sc.get("ink"):
        return ink_scene(sc, ctx)
    if sc.get("shapes"):
        return shapes_scene(sc, ctx)
    return asli_manzar.scene(sc, ctx)
