"""Cinema: slow film shots in a dark frame that opens from a wide strip, soft dissolves, grain, one big title, small captions.
A scene can carry "en", its line in short English; it shows under the Urdu. The first scene can carry "title_en"."""
import math
from .common import *

WANT, SPEED = 3.0, 0.8                              # longer shots, a little slower than real
TOP, BOT = 130, 1290                                # the picture; captions sit in the dark under it
AH = BOT - TOP
AW, AHH = int(W * 1.06) // 2 * 2, int(AH * 1.06) // 2 * 2
STRIP = (430, 1090)                                 # the wide strip the reel starts with
OPEN = (2.2, 3.1)
BLACK, GOLD, DIM = (6, 6, 6), (232, 205, 150), (160, 154, 140)
SFX = ["whoosh-slow-soft", "foley-fabric-slide"]
yy, xx = np.mgrid[0:AH, 0:W].astype(np.float32)
VIG = (1 - .34 * np.clip(((xx - W / 2) / (W * .75)) ** 2 + ((yy - AH / 2) / (AH * .75)) ** 2, 0, 1))[..., None]
_r = np.random.default_rng(3)
GRAIN = [cv2.resize(_r.normal(0, 1, (AH // 2 + 64, W // 2 + 64)).astype(np.float32), None, fx=2, fy=2) * 10 for _ in range(6)]
_flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
GX, GY = np.meshgrid(np.arange(AW, dtype=np.float32), np.arange(AHH, dtype=np.float32))


class Slow:
    """Slow motion with new in-between pictures, instead of the same picture shown twice."""
    def __init__(self, take):
        self.take, self.key, self.q = take, None, None

    def pic(self, p):
        a, b, f = self.take.at(p)
        if f < .05:
            return a
        if self.key != self.take.n:
            g = [cv2.cvtColor(cv2.resize(i, (AW // 3, AHH // 3)), cv2.COLOR_RGB2GRAY) for i in (a, b)]
            self.key, self.q = self.take.n, cv2.resize(_flow.calc(g[0], g[1], None), (AW, AHH)) * 3
        q = self.q
        A = cv2.remap(a, GX - q[..., 0] * f, GY - q[..., 1] * f, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        B = cv2.remap(b, GX + q[..., 0] * (1 - f), GY + q[..., 1] * (1 - f), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return cv2.addWeighted(A, 1 - f, B, f, 0)


def grade(x):
    """Film colour: softer, warm lights, cool shadows, a glow round what is bright."""
    x = x.astype(np.float32) / 255
    l = (x @ np.array([.3, .59, .11], np.float32))[..., None]
    x = l + (x - l) * .86
    x = x * x * (3 - 2 * x) * .5 + x * .5
    x = x * np.array([1.05, .99, .92], np.float32) + (1 - l) ** 2 * np.array([0, .03, .055], np.float32)
    g = cv2.GaussianBlur(cv2.resize(np.clip(x - .66, 0, 1), (W // 8, AH // 8)), (0, 0), 12) * np.array([1.1, .62, .38], np.float32)
    return np.clip((x + cv2.resize(g, (W, AH)) * .6) * VIG * .97 + .018, 0, 1) * 255


def scene(sc, ctx):
    n, first, dur = sc["n"], ctx["first"], sc["dur"]
    shots, boxes, iss = plan(sc, WANT, SPEED), ctx["boxes"], ctx["issues"]
    takes = {}
    groups = [(a, b, clean(" ".join(w["text"] for w in g), "gulzar", iss, f"scene {n} caption")) for a, b, g in lines(sc, 6, .8)]
    head = clean(sc.get("on_screen") or "", "gulzar", iss, f"scene {n} headline")
    en, title_en = sc.get("en") or "", (sc.get("title_en") or C.PAGE_NAME).upper()
    boxes += [("logo", box(MID, 178, 78, 62)), ("credit", box(MID, 1553, 460, 34)), ("subtitle", box(MID, 1385, min(ROOM, 860), 150))]
    if head:
        boxes.append(("headline", box(MID, 760, ROOM - 40, 300) if first else box(MID, 1130, ROOM - 60, 190)))
    state = {"clean": None}

    def fn(f):
        t = f / FPS
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        s = shots[i]
        if i not in takes:
            takes[i] = Slow(Take(s, AW, AHH))
            if i - 1 in takes:
                takes.pop(i - 1).take.close()
                state["old"] = state["clean"]
            elif not first:
                state["old"] = LAST.get(n - 1)
        im = takes[i].pic((f - s["a"]) * SPEED)
        d = (f - s["a"]) / max(1, s["b"] - s["a"]) - .5                    # a slow slide, never a zoom: zooms are Bahawalpur's
        ox, oy = (AW - W) / 2 - d * 40 * (1 if (n + i) % 2 else -1), (AHH - AH) / 2
        im = cv2.warpAffine(im, np.float32([[1, 0, -ox], [0, 1, -oy]]), (W, AH), borderMode=cv2.BORDER_REFLECT)
        old, q = state.get("old"), smooth((f - s["a"]) / 13)
        if old is not None and q < 1:
            im = cv2.addWeighted(old, 1 - q, im, q, 0)
        if q >= 1 or old is None:
            state["clean"] = im
        LAST[n] = im
        x = grade(im) + np.roll(GRAIN[f % 6], (f * 37 % 64, f * 53 % 64), (0, 1))[:AH, :W, None]
        x = np.roll(np.clip(x, 0, 255).astype(np.uint8), int(round(1.5 * math.sin(f * .9) + math.sin(f * 2.3))), 0)
        fr = np.empty((H, W, 3), np.uint8)
        fr[:] = BLACK
        o = smooth((t - OPEN[0]) / (OPEN[1] - OPEN[0])) if first else 1.0
        a, b = int(STRIP[0] + (TOP - STRIP[0]) * o), int(STRIP[1] + (BOT - STRIP[1]) * o)
        fr[a:b] = x[a - TOP:b - TOP]
        gate(fr, 78, MID, 178, (240, 232, 214), .95)
        if first and head:
            k = 1 - smooth((t - OPEN[0] + .25) / .35)
            if k > 0:
                fr[a:b] = (fr[a:b] * (1 - .38 * k)).astype(np.uint8)        # a title must read on a white wall too
                write(fr, head, "gulzar", 230, MID, 755, WHITE, k, sc=1 + .025 * t, shadow=1, fit=ROOM - 90)
                write(fr, title_en, "cinzel", 34, MID, 350, GOLD, k, track=9, fit=ROOM)
        elif head and t < 2.6:
            k = smooth((t - .25) / .4) * (1 - smooth((t - 2.2) / .4))
            write(fr, head, "gulzar", 120, MID, 1130, WHITE, k, shadow=1, fit=ROOM - 120)
        for ga, gb, u in groups:
            if ga <= t < gb and u:
                k = smooth((t - ga) / .2 + (.4 if ga == 0 else 0)) * (1 - smooth((t - gb + .12) / .12))
                y = 1385 if t > OPEN[0] + .3 or not first else 1200
                if first and OPEN[0] - .1 < t < OPEN[1]:
                    y = 1385
                write(fr, u, "gulzar", 74, MID, y - (22 if en else 0), (252, 248, 238), k, fit=ROOM)
                if en:
                    write(fr, en, "serif", 36, MID, y + 68, (232, 214, 176), k, fit=ROOM)
                break
        write(fr, credit_text(s["credit"]), "inter", 27, MID, 1553, DIM)
        return fr
    return shots, fn, lambda: [v.take.close() for v in takes.values()]


def end(k, n):
    fr = np.empty((H, W, 3), np.uint8)
    fr[:] = BLACK
    q = smooth(k / 12)
    gate(fr, 300, MID + 25, 790, WHITE, q)
    write(fr, "ملتان نگری", "gulzar", 150, MID + 25, 1040, WHITE, q)
    write(fr, C.HANDLE, "serif", 46, MID + 25, 1200, GOLD, q)
    g = np.clip(fr.astype(np.float32) + np.vstack([GRAIN[k % 6][:AH, :W], GRAIN[(k + 3) % 6][:H - AH, :W]])[..., None] * .8 + 9, 0, 255)
    return g.astype(np.uint8)
