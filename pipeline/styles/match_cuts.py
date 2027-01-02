"""Match cuts: a shape stays in the same place while the clip under it changes: clock to clock, arch to arch, day to night.

Clips carry "shape" in library.json: {"kind": "clock", "at": [x, y], "w": width}, all as fractions of the picture, and
"zoom" if the clip must be at least that much larger (to leave something at its edge out). Clips of one kind
that follow each other are framed so the shape lands on the same spot at the same size. "melt": true fades instead of cutting,
for the same view at another hour. It needs at least two pairs; without them the reel is made in another style."""
from . import film, clean_film
from .film import *

WANT, SPEED, SLOWEST, LEAST = 1.9, 0.85, 0.5, 0.95
TARGET = {}


def pairs(script):
    """How many times one shape follows the same shape."""
    k = [(s.get("shape") or {}).get("kind") for sc in script["scenes"] for s in sc["shots"]]
    return sum(bool(a) and a == b for a, b in zip(k, k[1:]))


def setup(script):
    """The size and the spot each kind of shape gets, chosen so that every clip of the kind can reach it."""
    TARGET.clear()
    kinds = {}
    for sc in script["scenes"]:
        for s in sc["shots"]:
            if s.get("shape"):
                kinds.setdefault(s["shape"]["kind"], []).append(s["shape"])
    for kind, all_ in kinds.items():
        size = min(max(a["w"] * max(1.03, a.get("zoom", 1)) for a in all_), min(a["w"] for a in all_) * 2)
        lo, hi = [0.0, 0.0], [1.0, 1.0]
        for a in all_:
            z = max(1.0, size / a["w"])
            for i in (0, 1):        # where the shape can be on screen without showing an edge
                lo[i] = max(lo[i], 1 - (1 - a["at"][i]) * z)
                hi[i] = min(hi[i], a["at"][i] * z)
        want = (.5, .40)
        TARGET[kind] = size, [min(max(w, l), h) if l <= h else (l + h) / 2 for w, l, h in zip(want, lo, hi)]


def matched(s):
    size, spot = TARGET[s["shape"]["kind"]]
    z, at = max(1.0, size / s["shape"]["w"]), s["shape"]["at"]
    return keep(at[0] - (spot[0] - .5) / z, at[1] - (spot[1] - .5) / z, z)


def turns(sc):
    """Every clip of the scene once, in its order: an equal turn each, less for a short clip, which also runs slower to last longer.
    None when the clips can't fill the scene that way; plan() then repeats some."""
    total = int(round(sc["dur"] * FPS))
    use = [s for s in sc["shots"] if s["type"] == "video"][:max(1, int(sc["dur"] / LEAST))]
    room = [max(0.0, base.playable(s) - s.get("t", 0) - .07) for s in use]
    most, left, dur = [r / SLOWEST for r in room], sc["dur"], {}
    if len(use) < 2 or len(use) < len(sc["shots"]) and any(s["type"] != "video" for s in sc["shots"]) or sum(most) < sc["dur"]:
        return None
    todo = list(range(len(use)))
    while todo:
        each = left / len(todo)
        short = [i for i in todo if most[i] < each]
        for i in short or todo:
            dur[i] = most[i] if short else each
            left -= dur[i]
        todo = [i for i in todo if i not in dur]
    out, t = [], 0.0
    for i, s in enumerate(use):
        a, t = int(round(t * FPS)), t + dur[i]
        out.append({**s, "a": a, "b": int(round(t * FPS)), "speed": min(SPEED, room[i] / dur[i])})
    out[-1]["b"] = total
    return out


def scene(sc, ctx):
    n, mem = sc["n"], ctx["mem"]
    want = max(WANT, min(3.6, sc["dur"] / len(sc["shots"]) + .1))        # never back to the day once it is night
    shots, takes, state = turns(sc) or plan(sc, want, SPEED), {}, {}
    kinds = [mem.get("kind")] + [(s.get("shape") or {}).get("kind") for s in shots]
    mem["kind"] = kinds[-1]

    def picture(f):
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        s = shots[i]
        if i not in takes:
            for j in list(takes):
                takes.pop(j).close()
            takes[i] = Slow(s)
            state["old"] = state.get("now") if i else LAST.get(n - 1)
        u = (f - s["a"]) / max(1, s["b"] - s["a"])
        im = grade(view(takes[i].pic((f - s["a"]) * s["speed"]), *(matched(s) if s.get("shape") else framing(s, u, (n + i) % 2))))
        same = kinds[i] and kinds[i] == kinds[i + 1]
        fade = (20 if s.get("melt") else 0) if same else 9
        q = smooth((f - s["a"] + 1) / fade) if fade else 1
        if state.get("old") is not None and q < 1:
            im = cv2.addWeighted(state["old"], 1 - q, im, q, 0)
        state["now"] = im
        return im
    return shots, play(sc, ctx, shots, picture), lambda: [t.close() for t in takes.values()]
