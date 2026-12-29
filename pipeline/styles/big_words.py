"""Big words: fast cuts on the beat, the narrator's words filling the screen, video playing inside the letters, flat colours.
Never for shrines or graves (the chooser sees to that)."""
from .common import *

WANT, SPEED = 1.2, 1.0
MANGO, BRICK, CREAM, NIGHT = (255, 176, 0), (206, 66, 40), (250, 240, 220), (18, 22, 48)
FLATS = (MANGO, BLUE, BRICK, CREAM, NIGHT)
ON = {MANGO: (NIGHT, BLUE), BLUE: (CREAM, MANGO), BRICK: (CREAM, MANGO), CREAM: (NIGHT, BRICK), NIGHT: (CREAM, MANGO)}
ORDER = ("inside", "stack", "bars", "rows", "stack")          # in a whole reel the video fills the screen more often than a flat colour does
SFX = ["whoosh-fast-soft", "swish-soft", "whoosh-fast-medium"]
SMALL = set("یہ وہ ہے ہیں تھا تھی تھے کی کا کے کو سے میں پر اور جو نے تو بھی ہی اس ان کہ تک ایک ہو کر نہیں اب پھر".split())
Y0, Y1 = 250, 1470


def tint(pic, bg):
    """The video for inside the letters: darker than a light screen, lighter than a dark one."""
    x = np.asarray(pic, np.float32)
    return x * .62 if bg in (CREAM, MANGO) else np.clip(x * .8 + 62, 0, 255)


def clear(bg, mean):
    """Will letters filled with this video stand out on this colour?"""
    d = tint(mean, bg) - np.array(bg)
    return abs(d @ np.array([.3, .59, .11])) > 62


def pop(t, t0, a=.36, d=.15):
    return 1 + a * (1 - back((t - t0) / d))


def layout(words, y0, y1, key=None, gap=34):
    """Each word on its own line, as wide as it can be; the key word gets the most room."""
    share = [1.5 if i == key else (.72 if w in SMALL else 1.0) for i, w in enumerate(words)]
    room = (y1 - y0) - gap * (len(words) - 1)
    ms = [fitted(w, "lalezar", ROOM - 30, room * s / sum(share)) for w, s in zip(words, share)]
    tall = sum(m.shape[0] for m in ms) + gap * (len(ms) - 1)
    y, out = (y0 + y1 - tall) / 2, []
    for m in ms:
        out.append((m, y + m.shape[0] / 2))
        y += m.shape[0] + gap
    return out


def scene(sc, ctx):
    n, first, dur, t0 = sc["n"], ctx["first"], sc["dur"], ctx["start"]
    shots, boxes, iss = plan(sc, WANT, SPEED), ctx["boxes"], ctx["issues"]
    takes, state = {}, {"bg": ctx["mem"].get("bg")}
    head = clean(sc.get("on_screen") or "", "lalezar", iss, f"scene {n} headline")
    num = number(head)
    groups = []
    for a, b, g in lines(sc, 3, .4):
        ws = [(clean(w["text"], "lalezar", iss, f"scene {n} caption"), w["start"]) for w in g]
        ws = [(w, s) for w, s in ws if w]
        if ws:
            groups.append([a, b, ws])
    for i, g in enumerate(groups):
        k = ctx["mem"]["g"] = ctx["mem"].get("g", -1) + 1
        mode = ORDER[k % len(ORDER)]
        if first and i == 0:
            mode = "inside"                                                    # the reel always starts on a flat colour
        if mode == "bars" and len(g[2]) < 2:
            mode = "stack"
        if num and i == len(groups) - 1:
            mode = "number"
        key = max(range(len(g[2])), key=lambda j: (g[2][j][0] not in SMALL, len(g[2][j][0])))
        g += [mode, key]
    boxes += [("logo", box(MID, 190, 88, 70)), ("credit", box(MID, 1550, 520, 52)), ("subtitle", box(MID, (Y0 + Y1) / 2, ROOM, Y1 - Y0))]

    def fn(f):
        t = f / FPS
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        if i not in takes:
            takes[i] = Take(shots[i], W, H)
            if i - 1 in takes:
                takes.pop(i - 1).close()
        beat = ((t0 + t) % ctx["beat"]) / ctx["beat"]                          # the background sound's own beat (sounds.py)
        pic = zoom(takes[i].pic(f - shots[i]["a"]), 1.02 + .07 * (1 - ease(beat * 1.6)))
        g = next((x for x in groups if x[0] <= t < x[1]), groups[-1] if groups else None)
        a, b, ws, mode, key = g if g else (0, dur, [], "stack", 0)
        if state.get("g") is not g:                                            # the next flat colour that the picture stands out on
            state["g"] = g
            mean = pic[400:1300, 150:900].reshape(-1, 3).mean(0)
            turn = FLATS[FLATS.index(state["bg"]) + 1:] + FLATS if state["bg"] in FLATS else FLATS
            state["bg"] = next((c for c in turn[:5] if c != state["bg"] and clear(c, mean)), NIGHT)
            if mode == "number":
                state["bg"] = NIGHT
            if mode in ("inside", "rows", "number"):
                ctx["mem"]["bg"] = state["bg"]
        bg = state["bg"]
        c1, c2 = ON[bg]
        flat = mode in ("inside", "rows", "number")
        when = lambda s, j: -1 if first and a == 0 and j <= key else max(a, s)
        if flat:
            x = np.empty((H, W, 3), np.uint8)
            x[:] = bg
        if mode == "inside":
            fill = tint(pic, bg).astype(np.uint8)
            for j, ((m, y), (w, s)) in enumerate(zip(layout([w for w, _ in ws], Y0, Y1, key), ws)):
                if t >= when(s, j):
                    paint(x, m, fill if j == key else (c1, c2)[j % 2], MID, y, pop(t, when(s, j)), (-2.5, 2)[j % 2] if j == key else 0)
        elif mode == "number":
            v, i0, i1 = num
            q = ease((t - a) / max(.4, min(1.0, (b - a) * .55)))
            q = 1 if number(head[i1:]) else q                                  # "7 to 8" is not a count
            low = v - 40 if 1000 < v < 2100 and "ڈگری" not in head else 0
            now, rest = urdu(low + (v - low) * q), (head[:i0] + " " + head[i1:]).strip()
            size = fitted(urdu(v), "lalezar", ROOM - 20, 470)
            m = cv2.resize(mask(now, "lalezar", 500), None, fx=size.shape[0] / mask(urdu(v), "lalezar", 500).shape[0],
                           fy=size.shape[0] / mask(urdu(v), "lalezar", 500).shape[0], interpolation=cv2.INTER_AREA)
            if m.shape[1] > ROOM:
                m = cv2.resize(m, None, fx=ROOM / m.shape[1], fy=ROOM / m.shape[1], interpolation=cv2.INTER_AREA)
            hot = np.clip(pic.astype(np.float32) * .75 + np.array([90, 62, 24]), 0, 255).astype(np.uint8)      # always lighter than the night
            paint(x, m, hot, MID, 620, 1 if q < 1 else pop(t, a + min(1.0, (b - a) * .55), .16), -2)
            if rest:
                paint(x, fitted(rest, "lalezar", ROOM - 60, 300), MANGO, MID, 1020, pop(t, a))
            paint(x, fitted(" ".join(w for w, _ in ws), "lalezar", ROOM - 80, 120), CREAM, MID, 1330)
        elif mode == "rows":
            word = ws[key][0]
            m = fitted(word, "lalezar", 520, 150)
            step = m.shape[1] + 60
            for r, y in enumerate(range(90, H + 100, 210)):
                o = (t * 220 * (1 if r % 2 else -1)) % step
                for xx in np.arange(o - step, W + step, step):
                    over(x, m, tuple(int(p * .84 + q * .16) for p, q in zip(bg, ((255, 255, 255), (0, 0, 0))[r % 2])), xx, y - m.shape[0] / 2)
            hh = int(430 * ease((t - a) / .25))
            y = 860
            x[y - hh:y + hh] = (pic[y - hh:y + hh] * .62).astype(np.uint8)
            x[max(0, y - hh - 14):y - hh], x[y + hh:y + hh + 14] = CREAM, CREAM
            for j, ((m, cy), (w, s)) in enumerate(zip(layout([w for w, _ in ws], y - 370, y + 370, key, 22), ws)):
                if t >= when(s, j):
                    paint(x, m, MANGO if j == key else CREAM, MID, cy, pop(t, when(s, j)), shadow=.5)
        else:
            x = pic.copy() if mode == "bars" else (pic * np.array([.58, .6, .72])).astype(np.uint8)
            if mode == "bars":
                h = 280
                for j, (w, s) in enumerate(ws):
                    if t < when(s, j):
                        continue
                    col = (CREAM, MANGO, BRICK, BLUE)[j % 4]
                    y = int(860 + (j - (len(ws) - 1) / 2) * (h + 16) - h / 2)
                    xx = int((1 - back((t - when(s, j)) / .2)) * W * (1 if j % 2 else -1))
                    strip = np.empty((h, W, 3), np.uint8)
                    strip[:] = col
                    paint(strip, fitted(w, "lalezar", ROOM - 80, h * .72), ON[col][0], MID, h / 2)
                    p, q = max(0, xx), min(W, W + xx)
                    if q > p:
                        x[y:y + h, p:q] = strip[:, p - xx:q - xx]
            else:
                for j, ((m, y), (w, s)) in enumerate(zip(layout([w for w, _ in ws], Y0 + 60, Y1 - 60, key), ws)):
                    if t >= when(s, j):
                        paint(x, m, MANGO if j % 2 == 0 else CREAM, MID, y, pop(t, when(s, j), .5), -2.5, shadow=.55)
        s = credit_text(shots[i]["credit"])
        if mode in ("rows", "stack", "bars"):
            q = mask(s, "inter", 30).shape[1] // 2 + 24
            p = x[1522:1578, MID - q:MID + q]
            p[:] = (p * .22 + np.array(NIGHT) * .78).astype(np.uint8)
        write(x, s, "inter", 30, MID, 1550, ON[bg][0] if mode in ("inside", "number") else CREAM)
        gate(x, 88, MID, 190, ON[bg][0] if flat else CREAM)
        return x
    return shots, fn, lambda: [v.close() for v in takes.values()]


def end(k, n):
    t = k / FPS
    x = np.empty((H, W, 3), np.uint8)
    x[:] = BLUE
    gate(x, max(4, int(430 * back((t + .06) / .26))), MID, 560, CREAM)
    if t > .18:
        paint(x, fitted("ملتان", "lalezar", 780, 330), MANGO, MID, 960, pop(t, .18))
    if t > .4:
        paint(x, fitted("نگری", "lalezar", 640, 330), CREAM, MID, 1270, pop(t, .4))
    write(x, C.HANDLE, "inter", 44, MID, 1520, CREAM)
    return x
