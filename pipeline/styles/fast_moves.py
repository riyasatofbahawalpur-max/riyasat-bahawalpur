"""Fast moves: cuts on the beat, speed that runs, slows and runs again, quick camera moves from one shot into the next.
For food, bazaars and city news. Never for shrines and graves."""
from . import film
from .film import *

SFX = ["whoosh-fast-soft", "whoosh-medium-soft"]
MOVES = ("L", "in", "R", "in", "L", "U")
OUT, IN = 5, 7                                          # frames a move takes to leave a shot, and to land in the next


def beats(sc, ctx, least=1.05):
    """The scene's shots, cut on the background sound's beat. Each shows a longer piece of its clip than it lasts, where there is one."""
    total, beat, t0 = int(round(sc["dur"] * FPS)), ctx["beat"], ctx["start"]
    cuts, k = [0], int(t0 / beat) + 1
    while k * beat - t0 < sc["dur"] - least:
        f = int(round((k * beat - t0) * FPS))
        if f - cuts[-1] >= least * FPS:
            cuts.append(f)
        k += 1
    cuts.append(total)
    out, use = [], sc["shots"]
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        s, again, d = dict(use[i % len(use)]), i // len(use), (b - a) / FPS
        room = min(base.playable(s), 9999) - .15
        span = min(d * 1.7, max(.4, room - s.get("t", 0)))
        if again and s["type"] == "video":
            s["t"] = max(0.0, min(s.get("t", 0) + again * span, room - span))
        out.append({**s, "a": a, "b": b, "speed": span / d})
    return out


def ramp(u):
    v = 2 * u - 1
    return .5 + v ** 3 * .33 + v * .17


def scene(sc, ctx):
    n, mem = sc["n"], ctx["mem"]
    shots, takes = beats(sc, ctx), {}
    out = [MOVES[(ctx["k"] * 2 + i) % len(MOVES)] for i in range(len(shots))]
    came, mem["out"] = mem.get("out"), out[-1]

    def cam(i, f):
        s = shots[i]
        cx, cy, z = framing(s, (f - s["a"]) / (s["b"] - s["a"]), True)
        x = y = 0.0
        q = max(0.0, (f - s["b"] + OUT) / OUT) ** 2.2
        if out[i] == "in":
            z *= 1 + 1.4 * q
        elif q:
            x, y = {"L": (-.9 * q, 0), "R": (.9 * q, 0), "U": (0, .9 * q)}[out[i]]
        m, q = out[i - 1] if i else came, max(0.0, 1 - (f - s["a"]) / IN) ** 2.6
        if m == "in":
            z *= 1 + .45 * q
        elif m and q:
            dx, dy = {"L": (.9 * q, 0), "R": (-.9 * q, 0), "U": (0, -.9 * q)}[m]
            x, y = x + dx, y + dy
        return cx, cy, z, x, y

    def picture(f):
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        s = shots[i]
        if i not in takes:
            for j in list(takes):
                takes.pop(j).close()
            takes[i] = Slow(s)
        d = s["b"] - s["a"]
        u = ramp((f - s["a"]) / d) if i or not ctx["first"] else 1 - (1 - (f - s["a"]) / d) ** 1.8
        im = takes[i].pic(u * d * s["speed"])
        if f >= s["b"] - OUT - 1 or ((i or came) and f < s["a"] + IN):        # motion blur, only while it moves
            m = np.zeros((H, W, 3), np.float32)
            for j in range(9):
                m += view(im, *cam(i, min(s["b"] - .01, f + j / 9 * .7)))
            return grade((m / 9).astype(np.uint8), 1.12)
        return grade(view(im, *cam(i, f)), 1.12)
    return shots, play(sc, ctx, shots, picture), lambda: [t.close() for t in takes.values()]
