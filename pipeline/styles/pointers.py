"""Pointers: the picture stops and dims, circles and labels show what is what, a line at the bottom counts the steps.

The circles come from the clip's own entry in library.json, written by whoever looked at the picture:
  "freeze": 0.9                      the second of the clip to stop on
  "marks": [{"label": "بیلیں", "x": .26, "y": .51, "r": .15},      place and size as parts of the picture's width and height
            {"label": "بال جیسی باریک", "x": .19, "y": .52, "r": .05, "zoom": true}]     "zoom" shows it large in a round glass
A label that the narrator says appears as it is said. Without marks a scene still has its name tag, counter and captions."""
from .common import *

WANT, SPEED = 2.4, 1.0
YEL, LIGHT, DARK, SKY, HOT = (255, 196, 46), (248, 248, 244), (12, 18, 34), (92, 190, 255), (255, 92, 40)
SFX = ["swish-soft", "whoosh-medium-soft"]
PANEL = 1205


def chip(x, s, cx, cy, k, size=70, bg=YEL, fg=DARK, room=ROOM):
    """A name tag that opens sideways."""
    if k <= 0:
        return
    m = mask(s, "alexb", size)
    if m.shape[1] + 60 > room:
        z = (room - 60) / m.shape[1]
        m = cv2.resize(m, None, fx=z, fy=z, interpolation=cv2.INTER_AREA)
    w, h = m.shape[1] + 60, max(m.shape[0], int(size * .95)) + 40
    cx = min(max(cx, S["left"] + w / 2), S["right"] - w / 2)
    ww, r = max(8, int(w * k)), 14
    p = np.zeros((h, ww), np.uint8)
    cv2.rectangle(p, (r, 0), (ww - r, h), 255, -1)
    cv2.rectangle(p, (0, r), (ww, h - r), 255, -1)
    if ww > 2 * r:
        for c in ((r, r), (ww - r - 1, r), (r, h - r - 1), (ww - r - 1, h - r - 1)):
            cv2.circle(p, c, r, 255, -1, cv2.LINE_AA)
    over(x, p, bg, cx - ww / 2, cy - h / 2)
    if k > .75:
        over(x, m, fg, cx - m.shape[1] / 2, cy - m.shape[0] / 2, (k - .75) * 4)
    return box(cx, cy, w, h)


def line(x, p, q, col, w, k=1.0):
    if k > 0:
        q = (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k)
        cv2.line(x, (int(p[0] * 8), int(p[1] * 8)), (int(q[0] * 8), int(q[1] * 8)), col, w, cv2.LINE_AA, 3)


def spot(x, holes, k):
    """Everything but the circles goes dark and grey."""
    m = np.zeros((H // 4, W // 4), np.uint8)
    for cx, cy, r in holes:
        cv2.circle(m, (int(cx / 4), int(cy / 4)), int(r / 4), 255, -1, cv2.LINE_AA)
    m = cv2.resize(cv2.GaussianBlur(m, (0, 0), 2), (W, H)).astype(np.float32)[..., None] / 255
    f = x.astype(np.float32)
    g = f.mean(2, keepdims=True) * .35 + f * .65
    return (f * (1 - k) + k * (f * m + (g * .32 + np.array(DARK) * .35) * (1 - m))).clip(0, 255).astype(np.uint8)


def glass(x, src, sx, sy, cx, cy, r, z, k):
    r = int(r * k)
    if r < 8:
        return
    p = cv2.warpAffine(src, np.float32([[z, 0, r - sx * z], [0, z, r - sy * z]]), (2 * r, 2 * r), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    m = np.zeros((2 * r, 2 * r), np.uint8)
    cv2.circle(m, (r, r), r - 2, 255, -1, cv2.LINE_AA)
    over(x, m, p, cx - r, cy - r)
    cv2.circle(x, (int(cx), int(cy)), r, YEL, 9, cv2.LINE_AA)


def heat(x, v, top):
    """A heat gauge at the side, for lines about degrees."""
    X, y0, y1 = 125, 1090, 400
    p = np.zeros((H, W), np.uint8)
    cv2.rectangle(p, (X - 55, y1 - 50), (X + 60, y0 + 80), 255, -1)
    over(x, p, DARK, 0, 0, .62)
    cv2.line(x, (X, y0), (X, y1), (70, 78, 104), 28, cv2.LINE_AA)
    y = int(y0 - (y0 - y1) * v / top)
    for yy in range(y, y0, 6):
        c = (y0 - yy) / (y0 - y1)
        cv2.line(x, (X - 13, yy), (X + 13, yy), tuple(int(a + (b - a) * c) for a, b in zip(YEL, (255, 64, 24))), 6)
    cv2.circle(x, (X, y0 + 24), 38, (255, 150, 40), -1, cv2.LINE_AA)


def scene(sc, ctx):
    n, first, dur, k_sc, total = sc["n"], ctx["first"], sc["dur"], ctx["k"], ctx["total"]
    boxes, iss = ctx["boxes"], ctx["issues"]
    said = [(clean(w["text"], "alexb"), w["start"]) for w in (sc.get("words") or [])]
    lead = next((s for s in sc["shots"] if s.get("marks")), None)
    if lead:
        marks = []
        for j, m in enumerate(lead["marks"][:3]):
            lab = clean(m["label"], "alexb", iss, f"scene {n} label")
            at = next((s for w, s in said if len(w) > 2 and lab.split()[0] == w), None)
            marks.append({**m, "label": lab, "at": at if at is not None and at > .4 else None})
        t = .55
        for m in marks:                                                        # said ones on their word, the rest in turn
            m["at"] = max(t, m["at"]) if m["at"] is not None else t
            t = m["at"] + .8
        sc["mark_at"] = [m["at"] + .1 for m in marks]                          # sounds.py puts a light tap there
        rest = [s for s in sc["shots"] if s is not lead]
        go, off = marks[0]["at"] - .3, 0.0                                     # the picture plays on and stops just before the first label
        fz = float(lead.get("freeze", lead.get("t", 0) + .3))
        shots = []
        if go > min(fz, 1.2) + .7 and len(rest) > 1:                           # a late first label: another clip comes before it
            off = round((go - min(fz, .9)) * FPS) / FPS
            shots = plan({**sc, "dur": off, "shots": rest[:1]}, WANT, SPEED)
            shots[-1]["b"] = int(round(off * FPS))
            rest = rest[1:]
        long = min(dur, max(off + 2.4, marks[-1]["at"] + 1.5))
        if not rest or dur - long < 1.2:
            long = dur
        run = min(fz, max(.05, go - off))                                      # seconds of the clip that play before it stops
        shots.append({**lead, "t": max(0.0, fz - run), "a": int(round(off * FPS)), "b": int(round(long * FPS)), "dur": long - off, "hold": True,
                      "speed": 1.0, "stop": run, "dark": max(go, off)})
        if long < dur:
            more = plan({**sc, "dur": dur - long, "shots": rest}, WANT, SPEED)
            at = shots[-1]["b"]
            shots += [{**s, "a": s["a"] + at, "b": s["b"] + at} for s in more]
            shots[-1]["b"] = int(round(dur * FPS))
    else:
        marks, shots = [], plan(sc, WANT, SPEED)
    ctx["mem"]["marks"] = ctx["mem"].get("marks", 0) + len(marks)
    head = clean(sc.get("on_screen") or "", "alexb", iss, f"scene {n} headline")
    num = number(head)
    hot = bool(num and "ڈگری" in head)
    groups = [(a, b, [(clean(w["text"], "alex", iss, f"scene {n} caption"), w["start"], w["end"]) for w in g]) for a, b, g in lines(sc, 5, .5)]
    takes, state = {}, {}
    boxes += [("logo", box(905, 185, 86, 70)), ("credit", box(MID, 1548, 520, 50)), ("subtitle", box(MID, 1300, ROOM - 20, 110))]
    if head:
        boxes.append(("headline", box(MID, 320, 760, 150)))

    def fn(f):
        t = f / FPS
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        s = shots[i]
        if i not in takes:
            takes[i] = Take(s, W, H)
            if i - 1 in takes:
                takes.pop(i - 1).close()
        p = f - s["a"]
        src = takes[i].pic(min(p, int(s["stop"] * FPS)) if "stop" in s else p)
        x = src.copy()
        if "stop" in s:
            out = s["b"] / FPS
            k = ease((t - s["dark"]) / .2) * (1 if i == len(shots) - 1 else 1 - ease((t - out + .2) / .2))
            on = [m for m in marks if t >= m["at"]]
            x = spot(x, [(m["x"] * W, m["y"] * H, m.get("r", .12) * W) for m in on if not m.get("zoom")], k)
            slots = []
            for j, m in enumerate(on):
                q, col = ease((t - m["at"]) / .28) * k, (YEL, SKY, YEL)[j]
                X, Y, r = m["x"] * W, m["y"] * H, m.get("r", .12) * W
                cx = min(max(X + (180 if X < MID else -180), 240), 790)
                if m.get("zoom"):
                    gx, gy = (735, min(max(Y + 60, 640), 880)) if X < MID else (295, min(max(Y + 60, 640), 880))
                    line(x, (X, Y), (gx, gy), col, 6, q)
                    cv2.circle(x, (int(X), int(Y)), 16, col, 5, cv2.LINE_AA)
                    glass(x, src, X, Y, gx, gy, 215, 3.4, q)
                    cx, cy = gx, gy + 235
                else:
                    cv2.ellipse(x, (int(X), int(Y)), (int(r), int(r)), -90, 0, 360 * q, col, 8, cv2.LINE_AA)
                    cy = Y - r - 130 if Y - r - 130 > 470 else Y + r + 130
                    while any(abs(cy - o) < 135 for o in slots):
                        cy += -140 if cy - 140 > 470 else 140
                    edge = Y - r if cy < Y else Y + r
                    line(x, (X, edge), (cx, cy), col, 7, q)
                slots.append(cy)
                chip(x, m["label"], cx, cy, ease((t - m["at"] - .12) / .2) * k, 74, col)
        g = x[PANEL:1600].astype(np.float32)
        x[PANEL:1600] = (g * .26 + np.array(DARK) * .74).astype(np.uint8)
        x[PANEL:PANEL + 5] = YEL
        if head:
            k, txt = (1 if first else ease((t - .1) / .22)), head
            if num:
                v, i0, i1 = num
                q = ease((t - .25) / min(1.6, dur * .5))
                low = v - 40 if 1000 < v < 2100 and not hot else 0
                txt = head[:i0] + urdu(low + (v - low) * q) + head[i1:]
                if hot:
                    heat(x, v * q, v)
            chip(x, txt, MID + (30 if hot else 0), 320, k, 92, HOT if hot else YEL, LIGHT if hot else DARK, room=740)
        for a, b, ws in groups:
            if a <= t < b:
                ms = [mask(w, "alex", 58) for w, _, _ in ws]
                gap = 24
                z = min(1, (ROOM - 40) / (sum(m.shape[1] for m in ms) + gap * (len(ms) - 1)))
                line_w = sum(m.shape[1] for m in ms) * z + gap * z * (len(ms) - 1)
                full = mask(" ".join(w for w, _, _ in ws), "alex", 58)
                if full.shape[1] <= ROOM - 40:                                 # one picture of the whole line keeps every letter on its base line
                    over(x, full, LIGHT, MID - full.shape[1] / 2, 1300 - full.shape[0] / 2)
                else:
                    paint(x, full, LIGHT, MID, 1300, (ROOM - 40) / full.shape[1])
                break
        xs = [S["right"] - 30 - j * (ROOM - 60) / max(1, total - 1) for j in range(total)]
        y, here = 1430, k_sc + (0 if first else ease((t - .05) / .4) - 1)
        line(x, (xs[0], y), (xs[-1], y), (96, 106, 134), 6)
        line(x, (xs[0], y), (xs[0] + (xs[-1] - xs[0]) * here / max(1, total - 1), y), YEL, 8)
        for j, a in enumerate(xs):
            lit = here >= j - .02
            cv2.circle(x, (int(a), y), 30 if j == k_sc else 22, YEL if lit else (52, 60, 84), -1, cv2.LINE_AA)
            write(x, urdu(j + 1), "alexb", 36 if j == k_sc else 27, a, y, DARK if lit else LIGHT)
        write(x, credit_text(s["credit"]), "inter", 29, MID, 1548, (205, 208, 214))
        gate(x, 86, 905, 185, LIGHT)
        prev = LAST.get(n - 1)
        if not first and prev is not None and f < 4:                           # the next picture wipes in from the right
            e = int(W * (1 - (f + 1) / 5))
            LAST[n] = x.copy()
            x[:PANEL, :e] = prev[:PANEL, :e]
            x[:PANEL, max(0, e - 5):e + 5] = YEL
        else:
            LAST[n] = x
        return x
    return shots, fn, lambda: [v.close() for v in takes.values()]


def end(k, n):
    t = k / FPS
    x = np.empty((H, W, 3), np.uint8)
    x[:] = BLUE
    gate(x, 370, MID, 700, LIGHT, ease((t + .1) / .3))
    cv2.ellipse(x, (MID, 700), (262, 262), -90, 0, 360 * ease(t / .5), YEL, 8, cv2.LINE_AA)
    line(x, (MID, 962), (MID, 1070), YEL, 7, ease((t - .3) / .2))
    chip(x, "ملتان نگری", MID, 1140, ease((t - .4) / .22), 118)
    write(x, C.HANDLE, "inter", 46, MID, 1290, LIGHT, ease((t - .55) / .2))
    return x
