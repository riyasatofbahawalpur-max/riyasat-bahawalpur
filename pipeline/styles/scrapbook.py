"""Scrapbook: clips as taped photos on diary paper, torn-paper captions, pen drawings, twelve pictures a second like stop motion.
A library clip can carry "marks" (see pointers.py); the pen then circles the first of them."""
import math
from .common import *

WANT, SPEED = 2.3, 1.0
STEP = 12                                           # pictures a second
INK, RED, PEN, GREEN = (28, 54, 128), (196, 52, 38), (44, 40, 46), (40, 104, 62)
SFX = ["props-page-turn", "foley-paper-touch", "props-page-turn", "foley-fabric-slide"]
FIRE = ("آگ", "بھٹی", "چولہ", "دہک")


def _paper(seed, base_col, ruled):
    r = np.random.default_rng(seed)
    n = sum(cv2.resize(r.normal(0, 1, (H // s + 1, W // s + 1)).astype(np.float32), (W, H)) * a
            for s, a in ((2, 3.0), (9, 2.6), (60, 3.5), (300, 4)))
    p = np.array(base_col, np.float32) + n[..., None]
    for _ in range(260):
        x, y, a, l = r.integers(0, W), r.integers(0, H), r.uniform(0, 6.3), r.uniform(8, 34)
        cv2.line(p, (int(x), int(y)), (int(x + l * math.cos(a)), int(y + l * math.sin(a))),
                 tuple(float(b - r.uniform(10, 26)) for b in base_col), 1, cv2.LINE_AA)
    if ruled:
        for y in range(260, H, 92):
            cv2.line(p, (0, y), (W, y), (196, 205, 214), 2, cv2.LINE_AA)
        cv2.line(p, (118, 0), (118, H), (222, 150, 140), 3, cv2.LINE_AA)
    return np.clip(p, 0, 255).astype(np.uint8)


_pages = functools.lru_cache(2)(lambda brown: _paper(2, (214, 188, 150), False) if brown else _paper(1, (238, 228, 206), True))


def pen(x, pts, col, w, seed, upto=1.0, amt=3.2):
    """A hand-drawn line that trembles a little each time seed changes."""
    if upto <= 0:
        return
    r = np.random.default_rng(seed)
    p = np.array(pts, np.float32)
    if len(p) == 2:
        p = np.stack([np.linspace(p[0], p[1], 9)[:, k] for k in (0, 1)], 1)
    p = p + cv2.GaussianBlur(r.normal(0, amt, p.shape).astype(np.float32), (1, 3), 0) * 1.6
    q = (p[:max(2, int(len(p) * min(1, upto)))] * 8).astype(np.int32)
    cv2.polylines(x, [q], False, col, w, cv2.LINE_AA, 3)


def loop(cx, cy, rx, ry):
    a, k = np.linspace(-1.9, 5.15, 46), np.linspace(1, 1.07, 46)
    return np.stack([cx + rx * k * np.cos(a), cy + ry * k * np.sin(a)], 1)


def flame(cx, cy, s):
    b = np.array([(0, 1), (-.5, .8), (-.62, .35), (-.4, -.05), (-.3, -.3), (-.18, -.02), (0, -.45), (.02, -1), (.3, -.5),
                  (.45, -.1), (.6, .35), (.48, .8), (0, 1)])
    t = np.linspace(0, len(b) - 1, 50)
    return np.stack([cx + s * np.interp(t, range(len(b)), b[:, 0]), cy + s * np.interp(t, range(len(b)), b[:, 1])], 1)


def star(cx, cy, s):
    a = np.linspace(-1.57, 11.0, 6)
    p = np.stack([cx + s * np.cos(a), cy + s * np.sin(a)], 1)
    return np.concatenate([np.linspace(p[i], p[i + 1], 8) for i in range(5)])


def stick(dst, rgb, m, cx, cy, rot=0.0, sc=1.0, shadow=.42):
    """Lay a cut piece of paper on the page, with a soft shadow."""
    h, w = m.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, sc)
    d = int(math.hypot(h, w) * max(1, sc)) + 40
    M[0, 2] += d / 2 - w / 2
    M[1, 2] += d / 2 - h / 2
    mm = cv2.warpAffine(m, M, (d, d), flags=cv2.INTER_LINEAR)
    r = cv2.warpAffine(rgb, M, (d, d), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    sh = cv2.resize(cv2.GaussianBlur(cv2.resize(mm, (d // 4, d // 4)), (0, 0), 4), (d, d))
    over(dst, sh, (40, 28, 18), cx - d / 2 + 12, cy - d / 2 + 20, shadow)
    over(dst, mm, r, cx - d / 2, cy - d / 2)


@functools.lru_cache(80)
def rag(w, h, seed, col=(250, 246, 236)):
    """A torn strip of paper."""
    r = np.random.default_rng(seed)
    m = np.zeros((h + 50, w + 50), np.uint8)
    edge = lambda n, a: np.clip(np.cumsum(r.normal(0, 1.6, n)) * .55 + r.normal(0, 2.2, n) * a, -11, 11)
    xs, ys = np.linspace(20, w + 30, 90), np.linspace(30, h + 20, 22)
    p = np.concatenate([np.stack([xs, 25 + edge(90, 1)], 1), np.stack([w + 25 + edge(22, 1.6), ys], 1),
                        np.stack([xs[::-1], h + 25 + edge(90, 1)], 1), np.stack([25 + edge(22, 1.6), ys[::-1]], 1)])
    cv2.fillPoly(m, [(p * 8).astype(np.int32)], 255, cv2.LINE_AA, 3)
    c = np.empty(m.shape + (3,), np.float32)
    c[:] = col
    c += cv2.resize(r.normal(0, 4, (m.shape[0] // 2, m.shape[1] // 2)).astype(np.float32), m.shape[::-1])[..., None]
    c[cv2.erode(m, np.ones((7, 7))) < 128] = (255, 253, 247)
    return np.clip(c, 0, 255).astype(np.uint8), m


def label(dst, s, cx, cy, size, col, rot=0.0, sc=1.0, seed=1, room=ROOM - 60):
    m = mask(s, "nastaliq", size)
    if m.shape[1] > room - 70:
        k = (room - 70) / m.shape[1]
        m = cv2.resize(m, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    c, p = rag(m.shape[1] + 70, m.shape[0] + 34, seed)
    c = c.copy()
    over(c, m, col, 60, 42)
    stick(dst, c, p, cx, cy, rot, sc)
    return box(cx, cy, p.shape[1] - 40, p.shape[0] - 40)


def tape(dst, cx, cy, rot, seed):
    m = np.zeros((70, 230), np.uint8)
    z, z2 = [(6 + (i % 2) * 7, 8 + i * 6) for i in range(10)], [(224 - (i % 2) * 7, 62 - i * 6) for i in range(10)]
    cv2.fillPoly(m, [np.array(z[::-1] + [(12, 6), (218, 6)] + z2[::-1] + [(218, 64), (12, 64)], np.int32)], 255)
    c = np.empty((70, 230, 3), np.uint8)
    c[:] = (232, 214, 150)
    stick(dst, c, (m * .78).astype(np.uint8), cx, cy, rot, 1, .12)


def photo(dst, pic, cx, cy, rot, sc=1.0, seed=1, low=62):
    h, w = pic.shape[:2]
    c = np.full((h + 20 + low, w + 40, 3), 252, np.uint8)
    c[20:20 + h, 20:20 + w] = np.clip(pic.astype(np.float32) * np.array([1.07, 1.04, .97]) + 6, 0, 255)
    stick(dst, c, np.full(c.shape[:2], 255, np.uint8), cx, cy, rot, sc)
    a, d = math.radians(rot), c.shape[0] / 2 * sc - 6
    tape(dst, cx - math.sin(a) * d, cy - math.cos(a) * d, rot + (seed % 3 - 1) * 5, seed)


def stamp(dst, s, cx, cy, sc):
    """The number of a scene, as a rubber stamp."""
    m = mask(s, "lalezar", 200)
    k = min(1, 600 / m.shape[1])
    m = cv2.resize(m, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    h, w = m.shape[0] + 100, m.shape[1] + 130
    c = np.zeros((h, w), np.uint8)
    cv2.rectangle(c, (14, 14), (w - 15, h - 15), 255, 12)
    cv2.rectangle(c, (34, 34), (w - 35, h - 35), 255, 4)
    c[50:50 + m.shape[0], 65:65 + m.shape[1]] = np.maximum(c[50:50 + m.shape[0], 65:65 + m.shape[1]], m)
    wear = cv2.resize(np.random.default_rng(5).normal(0, 1, (h // 3, w // 3)).astype(np.float32), (w, h))
    paint(dst, cv2.GaussianBlur((c * (wear > -1.05)).astype(np.uint8), (3, 3), 0), (186, 30, 24), cx, cy, sc, 5, .92)
    return box(cx, cy, w, h + 30)


def scene(sc, ctx):
    n, first, dur, k_sc = sc["n"], ctx["first"], sc["dur"], ctx["k"]
    shots, boxes, iss = plan(sc, WANT, SPEED), ctx["boxes"], ctx["issues"]
    head = clean(sc.get("on_screen") or "", "nastaliq", iss, f"scene {n} headline")
    num = number(head)
    brown = bool(num) if not first else False
    many = len({s["path"] for s in shots}) >= 3 and dur >= 4.2 and k_sc % 2 == 1        # three small photos, every other page
    groups = [(a, b, clean(" ".join(w["text"] for w in g), "nastaliq", iss, f"scene {n} caption")) for a, b, g in lines(sc, 4, .5)]
    hot = any(w in sc["vo"] for w in FIRE) and not ctx["sacred"]
    if many:
        keep, seen = [], set()
        for s in shots:                                                       # each photo once; it stays on the page
            if s["path"] not in seen and len(keep) < 3:
                seen.add(s["path"])
                keep.append(s)
        shots = keep
        for i, s in enumerate(shots):
            s["a"], s["b"] = int(dur * FPS * i / len(shots) * .8), int(dur * FPS * (i + 1) / len(shots) * .8)
        shots[-1]["b"] = int(round(dur * FPS))
        for s in shots:
            s["hold"] = True                                                   # a photo that has played to its end stays still
    sizes = [(440, 470)] * 3 if many else [(760, 740)] * len(shots)
    spots = [(300, 420, -5), (715, 590, 4), (330, 815, -3)]
    takes = {}
    boxes += [("logo", box(905, 176, 78, 62)), ("credit", box(MID, 1545, 620, 46)), ("subtitle", box(MID, 1388, 700, 160))]
    if head:
        boxes.append(("headline", box(MID, 1145, 660, 190)))
    marked = [next(iter(s.get("marks") or []), None) for s in shots]

    def page(st):
        """The page at step st (twelve a second)."""
        t = st / STEP
        f = min(int(t * FPS), int(dur * FPS) - 1)
        shake = lambda s, a=.6: np.random.default_rng((st // 2) * 31 + s).uniform(-a, a)
        x = _pages(brown).copy()
        now = next((k for k, s in enumerate(shots) if f < s["b"]), len(shots) - 1)
        up = range(now + 1) if many else [now]
        for i in up:
            s = shots[i]
            if i not in takes:
                takes[i] = Take(s, *sizes[i])
                if not many and i - 1 in takes:
                    takes.pop(i - 1).close()
            pic = takes[i].pic(max(0, f - s["a"]))
            q = (f - s["a"]) / FPS
            drop = 1 + .35 * (1 - ease(q / .22)) if not (first and i == 0) else 1
            if many:
                cx, cy, rot = spots[i]
                photo(x, pic, cx, cy, rot + shake(i, .4), drop, seed=n + i)
            else:
                rot = (-2.2, 1.8, -1.2)[(n + i) % 3]
                photo(x, pic, MID, 632, rot + shake(1, .4), drop, seed=n + i)
                m = marked[i]
                if m and q > .5:
                    pen(x, loop(MID - 380 + 760 * m["x"], 632 - 411 + 20 + 740 * m["y"], 760 * m.get("r", .12), 760 * m.get("r", .12)),
                        (250, 190, 40), 11, st // 2, (q - .5) / .35)
        gate(x, 78, 905, 176, PEN if brown else INK, .9)
        if head and t >= (0 if first else .25):
            k = 1 if first else 1 + .5 * (1 - ease((t - .25) / .2))
            if num and not first:
                wide = stamp(x, clean(sc["on_screen"], "lalezar"), MID, 1145, k * .82)
            else:
                wide = label(x, head, MID, 1140, 112, (INK, RED, GREEN)[k_sc % 3], (-2, 1.6)[n % 2] + shake(5), k, seed=n * 7 + 1)
            side = (wide[2] - wide[0]) / 2 + 62
            if t > .7 and side < 400:
                for j, (dx, dy, z) in enumerate(((-side, -10, 58), (side, 24, 64))):
                    pen(x, (flame if hot else star)(MID + dx, 1140 + dy, z if hot else z * .55), RED if hot else (214, 150, 30), 8, st // 2 + j,
                        (t - .7 - .15 * j) / .3)
        for g, (a, b, u) in enumerate(groups):
            if a <= t < b and u:
                label(x, u, MID, 1388, 80, PEN, (1.2, -1.4)[g % 2] + shake(6), 1 + .22 * (1 - ease((t - a + (.2 if a == 0 else 0)) / .18)), seed=g % 5 + 20)
                break
        seen = []
        for i in up:
            c = str(shots[i]["credit"].get("creator", ""))
            if c not in seen:
                seen.append(c)
        write(x, "Video: " + "  ".join(seen), "caveat", 46, MID, 1545, (84, 74, 66), fit=ROOM)
        return x
    state = {}

    def fn(f):
        st = int(f * STEP / FPS + 1e-6)
        if state.get("st") != st:
            x = page(st)
            state["raw"] = x
            prev = LAST.get(n - 1)
            if not first and prev is not None and st < 3:                      # the next page slides over the last one in three steps
                s = (700, 330, 90)[st]
                z = prev.copy()
                z[:, s:] = x[:, :W - s]
                z[:, max(0, s - 26):s] = (z[:, max(0, s - 26):s] * np.linspace(1, .55, min(26, s))[None, :, None]).astype(np.uint8)
                x = z
            state.update(st=st, x=x)
            LAST[n] = state["raw"]
        return state["x"]
    return shots, fn, lambda: [v.close() for v in takes.values()]


def end(k, n):
    st = int(k * STEP / FPS)
    x = _pages(True).copy()
    c, m = rag(780, 880, 40, BLUE)
    sc = 1 + .3 * (1 - ease(st / 3))
    stick(x, c, m, MID, 850, -2 + np.random.default_rng(st // 2).uniform(-.4, .4), sc)
    if st >= 1:
        gate(x, 360, MID, 690)
        write(x, "ملتان نگری", "nastaliq", 146, MID + 5, 1000, WHITE, rot=2)
        write(x, C.HANDLE, "caveat", 66, MID + 8, 1200, (250, 206, 110), rot=2)
        tape(x, MID, 412, 4, 3)
    return x
