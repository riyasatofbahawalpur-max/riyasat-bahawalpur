"""Small 3D models we build ourselves, for something a camera can't see from outside. A model is a list of flat four-sided faces.
No drawing of a person, and always with "note": "علامتی منظر", because it is our own sketch and not a survey.

  "graphic": {"kind": "tower", "open": "a word, or seconds", "climb": "a word, or seconds"}
A round brick tower that turns slowly. At "open" a slice of its wall slides out like a slice of cake and the winding stairs show;
at "climb" a light goes up the stairs, step by step."""
import math
import cv2
import numpy as np
from ..styles.common import FPS, H, W, ease, smooth
from .. import config
from . import brand

STONE, BRICK, STEP, GLOW = (np.float32(c) for c in ((224, 203, 168), (205, 176, 138), (236, 222, 196), (255, 214, 140)))
TALL, TURNS, STEPS, FOOT = 30.0, 5.0, 108, 5.95                            # Hiran Minar's own numbers: about 30 m, 108 steps, 14 rows of holes
HOLES, FLOOR = (14, 15), 28.9                                  # the floor on top, with a low wall round it
AROUND, ROWS = 96, 75
SLICE = math.radians(150)                                      # how much of the wall comes out
SUN = np.array([-.55, .62, -.56]) / np.linalg.norm([-.55, .62, -.56])


def wide(y, inner=False, a=0.0):
    """The tower's radius at a height: it leans in on the way up, and stands on an eight-sided foot."""
    r = 4.75 - 1.45 * (y / TALL) ** .9
    if inner:
        return r - 1.15
    if y < FOOT:
        r = 4.95 / np.cos((np.asarray(a) + math.pi / 8) % (math.pi / 4) - math.pi / 8) * .985
    return r


def ring(a, r, y):
    return np.stack([r * np.sin(a), np.broadcast_to(y, np.shape(a)) + 0.0, -r * np.cos(a)], -1)


class Faces:
    """Faces in world space (x right, y up, z away), each with its colour and the way it looks."""
    def __init__(self):
        self.v, self.c, self.n, self.tag, self.at = [], [], [], [], []

    def add(self, quads, colour, normal, tag=0, at=0.0):
        q = np.asarray(quads, np.float64).reshape(-1, 4, 3)
        k = len(q)
        self.v.append(q)
        self.c.append(np.broadcast_to(np.float32(colour), (k, 3)).copy())
        self.n.append(np.broadcast_to(np.float64(normal), (k, 3)).copy())
        self.tag.append(np.full(k, tag))
        self.at.append(np.broadcast_to(np.float64(at), (k,)).copy())

    def done(self):
        return (np.concatenate(x) for x in (self.v, self.c, self.n, self.tag, self.at))


def tower():
    """tag 0: stays, 1: the slice, 2: a step (at: its place from 0 to 1), 3: seen only when open."""
    f, r = Faces(), np.random.default_rng(4)
    da, half = 2 * math.pi / AROUND, SLICE / 2
    for row in range(ROWS):
        y0, y1 = row * TALL / ROWS, (row + 1) * TALL / ROWS
        a = (np.arange(AROUND) - AROUND / 2) * da
        m = a + da / 2
        band = row in (14, 33, 52, 72) or row < 2            # its rings, and the edge of the foot
        tint = (STONE if band else BRICK) * (1 + r.normal(0, .045, (AROUND, 1)) + (.03 if row % 2 else -.03))
        for inner in (False, True):
            q = np.stack([ring(a, wide(y0, inner, a), y0), ring(a + da, wide(y0, inner, a + da), y0), ring(a + da, wide(y0 + .01, inner, a + da), y1), ring(a, wide(y0 + .01, inner, a), y1)], 1)
            n = np.stack([np.sin(m), 0 * m, -np.cos(m)], -1) * (-1 if inner else 1)
            s = np.abs(m) < half
            for part, tag in ((s, 1), (~s, 0)):
                f.add(q[part], tint[part] * (.8 if inner else 1), n[part], tag)
        for side in (-1, 1):                                    # the cut faces of the wall, on both parts
            e = side * half
            for way, tag in ((-side, 3), (side, 1)):            # each looks at the other one
                f.add([[ring(e, wide(y0, a=e), y0), ring(e, wide(y0, True), y0), ring(e, wide(y1, True), y1), ring(e, wide(y0 + .01, a=e), y1)]],
                      STONE * (1 + r.normal(0, .05)), np.array([math.cos(e), 0, math.sin(e)]) * way, tag)
    def patch(x, w, y, h, colour, deep=.1):                     # something flat on the wall: a hole, a window, a carved field
        g = np.linspace(-w, w, 5)
        for g0, g1 in zip(g, g[1:]):
            q = [ring(x + t, wide(v, a=x + t) + deep, v) for t, v in ((g0, y), (g1, y), (g1, y + h), (g0, y + h))]
            f.add([q], colour, [math.sin(x), 0, -math.cos(x)], 1 if abs((x + math.pi) % (2 * math.pi) - math.pi) < half else 0, -1)
    a = (np.arange(AROUND) - AROUND / 2) * da                   # the ledge on top of the foot
    low, top = FOOT - .2, 15 * TALL / ROWS
    q = np.stack([ring(a, wide(top), top), ring(a, wide(low, a=a), top), ring(a + da, wide(low, a=a + da), top), ring(a + da, wide(top), top)], 1)
    s = np.abs(a + da / 2) < half
    for part, tag in ((s, 1), (~s, 0)):
        f.add(q[part], STONE * 1.04, [0, 1, 0], tag)
    near = lambda x, w: abs(abs((x + math.pi) % (2 * math.pi) - math.pi) - half) < w * 1.3      # the cut goes through here
    for row in range(HOLES[0]):                                 # rows of small square holes, one row shifted from the next
        y = FOOT + 1.1 + row * (TALL - FOOT - 3) / (HOLES[0] - 1)
        for i in range(HOLES[1]):
            x = (i + .5 * (row % 2)) * 2 * math.pi / HOLES[1]
            if not near(x, .035):
                patch(x, .033, y, .28, BRICK * .34)
    for x, y in ((.2, 8.2), (-.15, 13.6), (.35, 18.6), (-.05, 25.6), (2.4, 11), (-2.3, 16), (2.2, 21)):       # windows for the stairs
        patch(x, .085, y, 1.15, BRICK * .2, .13)
        patch(x, .05, y + 1.15, .3, BRICK * .2, .13)
    for k in range(8):                                          # the carved foot: two rows of fields on each side, and the door
        for dx, y, h in ((-.24, .9, 2.5), (.24, .9, 2.5), (0, .9, 2.5), (-.24, 4.0, 1.1), (.24, 4.0, 1.1), (0, 4.0, 1.1)):
            x = k * math.pi / 4 + dx
            if not near(x, .1):
                door = k == 0 and dx == 0 and y < 1
                patch(x, .095, y, h, BRICK * (.2 if door else .8), .1)
    step = TURNS * 2 * math.pi / STEPS
    for i in range(STEPS):
        y1 = (i + 1) * FLOOR / STEPS
        y0, a0 = y1 - FLOOR / STEPS * 1.5, i * step
        out = min(wide(y1, True) - .05, wide(y1, True))
        for j in range(3):
            b0, b1 = a0 + step * j / 3, a0 + step * (j + 1) / 3 + .002
            for r0, r1 in ((.55, .55 + (out - .55) / 2), (.55 + (out - .55) / 2, out)):
                top = [ring(b0, r0, y1), ring(b0, r1, y1), ring(b1, r1, y1), ring(b1, r0, y1)]
                f.add([top], STEP, [0, 1, 0], 2, i / STEPS)
                f.add([[p - [0, y1 - y0, 0] for p in top]], STEP * .7, [0, -1, 0], 2, i / STEPS)
            mid = (b0 + b1) / 2
            f.add([[ring(b0, out, y0), ring(b1, out, y0), ring(b1, out, y1), ring(b0, out, y1)]], STEP * .92, [math.sin(mid), 0, -math.cos(mid)], 2, i / STEPS)
        f.add([[ring(a0, .55, y0), ring(a0, out, y0), ring(a0, out, y1), ring(a0, .55, y1)]], STEP * .96, [-math.cos(a0), 0, -math.sin(a0)], 2, i / STEPS)
    for row in range(50):                                       # the thin post in the middle
        y0, y1 = row * FLOOR / 50, (row + 1) * FLOOR / 50
        for i in range(10):
            a, b = i * math.pi / 5, (i + 1) * math.pi / 5
            m = (a + b) / 2
            f.add([[ring(a, .55, y0), ring(b, .55, y0), ring(b, .55, y1), ring(a, .55, y1)]], STONE, [math.sin(m), 0, -math.cos(m)], 3)
    a = np.arange(AROUND) * da
    for r0, r1, y in ((wide(TALL, True) * .5, wide(TALL, True), FLOOR), (wide(TALL, True), wide(TALL), TALL)):
        f.add(np.stack([ring(a, r0, y), ring(a, r1, y), ring(a + da, r1, y), ring(a + da, r0, y)], 1), STONE * 1.02, [0, 1, 0], 0)
    return f.done()


class Scene:
    FAR, EYE, MIDY = 74.0, 7.0, 14.6                            # metres away, how high the eye is above the middle, the middle

    def __init__(self, sc, shot, when):
        g = sc["graphic"]
        self.v, self.c, self.n, self.tag, self.at = tower()
        self.dur = sc["dur"]
        self.open = when(sc, g.get("open", .8))
        self.climb = max(self.open + .7, when(sc, g.get("climb", self.open + .9)))
        self.ready = g.get("ready", False)                       # starts already standing, with no rise

    def frame(self, f):
        t, s = f / FPS, 2
        out = smooth((t - self.open) / 1.15)
        lit = (t - self.climb) / max(.6, self.dur - self.climb - .5)
        yaw = math.radians(-26 + 30 * smooth(t / self.dur) + 6 * t / self.dur)
        v, n = self.v.copy(), self.n
        keep = np.ones(len(v), bool)
        mine = self.tag == 1
        if out >= 1:
            keep &= ~mine
        else:
            v[mine] += np.array([-26 * out ** 1.25, 0, -6 * math.sin(math.pi * min(1, out * 1.1)) - 2 * out])
        if out <= 0:
            keep &= self.tag < 2
        co, si = math.cos(yaw), math.sin(yaw)
        turn = np.array([[co, 0, si], [0, 1, 0], [-si, 0, co]])
        slid = v[mine] - self.v[mine]                          # the slice slides across the screen, however the tower is turned
        v = (v if out <= 0 else np.where(mine[:, None, None], self.v, v)) @ turn.T
        if out > 0:
            v[mine] += slid
        n = n @ turn.T
        eye = np.array([0, self.MIDY + self.EYE, -self.FAR])
        tip = math.atan2(self.EYE, self.FAR)
        mid = v.mean(1)
        keep &= ((eye - mid) * n).sum(1) > 0                   # only faces that look at us
        v, n, c, tag, at, mid = v[keep], n[keep], self.c[keep], self.tag[keep], self.at[keep], mid[keep]
        light = .52 + .6 * np.clip(n @ SUN, 0, 1) + .1 * n[:, 1]
        inside = (tag == 3) | (tag == 2) | (((n[:, [0, 2]] * (mid[:, [0, 2]])).sum(1) < 0) & (tag == 0))
        col = c * light[:, None]
        if out > 0:
            back = np.clip((mid[:, 2] + 4) / 8, 0, 1)
            col[inside] *= (1 - .34 * back[inside])[:, None]
            glow = np.zeros(len(col))
            k = tag == 2
            glow[k] = np.clip((lit - at[k]) * 14, 0, 1) * (.32 + .68 * np.exp(-np.clip(lit - at[k], 0, 9) * 9))
            col = col * (1 - .7 * glow[:, None]) + GLOW * glow[:, None] * .78
        p = v - eye
        y, z = p[..., 1] * math.cos(tip) + p[..., 2] * math.sin(tip), p[..., 2] * math.cos(tip) - p[..., 1] * math.sin(tip)
        near = smooth((t - self.open - .35) / 1.3)              # we step closer and then climb along with the light
        foc = 2330 * (1 + .03 * t) * (1 + .75 * near)
        y = y - near * (-7.5 + 15.5 * smooth(lit * .55 + .45 * min(1, max(0, lit)))) * .98
        px, py = W / 2 + foc * p[..., 0] / z, 800 - foc * y / z
        g = np.array([0, 0, 0]) - eye
        gy, gz = g[1] * math.cos(tip) + g[2] * math.sin(tip) - near * (-7.5 + 15.5 * smooth(lit * .55 + .45 * min(1, max(0, lit)))) * .98, self.FAR
        order = np.argsort(-z.mean(1) + .9 * (at < 0))
        fr = _ground(s, 800 - foc * gy / gz, foc * 13.5 / gz)
        pts = np.round(np.stack([px, py], -1) * s).astype(np.int32)[order]
        col = np.clip(col[order], 0, 255)
        for q, k in zip(pts, col.tolist()):
            cv2.fillConvexPoly(fr, q, k)
        return cv2.resize(fr, (W, H), interpolation=cv2.INTER_AREA)

    def credit(self, f):
        return {"line": config.HANDLE}                           # our own drawing

    def sounds(self):
        return [(max(.02, self.open), "stone_slide")]


_bg = {}


def _ground(s, y0, r):
    """The dark room, and the round floor the tower stands on: its middle at y0, r wide."""
    if "room" not in _bg:
        y = np.linspace(0, 1, H)[:, None, None]
        _bg["room"] = np.float32(brand.COLOUR) * (.5 + .35 * np.exp(-((y - .4) / .28) ** 2)).astype(np.float32) * np.ones((1, W, 1), np.float32)
    im = _bg["room"]
    if y0 < H + 300:
        lay, sh = np.zeros((H, W), np.uint8), np.zeros((H // 2, W // 2), np.float32)
        at = lambda dx, k, q: ((int((W / 2 + dx) * 8 * q), int(y0 * 8 * q)), (int(r * k * 8 * q), int(r * k * .14 * 8 * q)))
        cv2.ellipse(lay, *at(0, 1, 1), 0, 0, 360, 255, -1, cv2.LINE_AA, 3)
        cv2.ellipse(sh, *at(r * .2, .62, .5), 0, 0, 360, .55, -1, cv2.LINE_AA, 3)
        lay, sh = lay[..., None].astype(np.float32) / 255, cv2.resize(cv2.GaussianBlur(sh, (0, 0), 9 * r / 430), (W, H))[..., None]
        im = (im * (1 - lay) + np.float32(brand.SOFT) * .62 * lay) * (1 - sh)
    return cv2.resize(np.clip(im, 0, 255).astype(np.uint8), (W * s, H * s), interpolation=cv2.INTER_LINEAR)
