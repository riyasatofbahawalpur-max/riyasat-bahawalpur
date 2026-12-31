"""Clean film: slow full-screen shots, natural colour, soft fades. Fits any topic, and is the page's main style."""
from . import film
from .film import *

WANT, SPEED, SLOWEST, FADE = 3.0, 0.8, 0.5, 14


def slow_plan(sc):
    """plan(), but short clips run slower, so a shot can stay long: the in-between pictures keep it smooth."""
    use = [s for s in sc["shots"] if s.get("type") in ("video", "image")]
    n = max(1, math.ceil(sc["dur"] / WANT - .25))
    room = min((base.playable(s) - s.get("t", 0) if s["type"] == "video" else 99 for s in use[:n]), default=99)
    return plan(sc, WANT, min(SPEED, max(SLOWEST, room / (sc["dur"] / n + .3))))


def shots_picture(n, shots, first, start=0):
    """picture(f) for slow shots that melt into each other. start: frames before the first shot (a map can fill them)."""
    takes, state = {}, {}

    def raw(i, f):
        s = shots[i]
        u = (f - s["a"]) / max(1, s["b"] - s["a"])
        return grade(view(takes[i].pic(max(0, f - s["a"]) * s["speed"]), *framing(s, min(1, max(0, u)), (n + i) % 2)))

    def picture(f):
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        s = shots[i]
        if i not in takes:
            takes[i] = Slow(s)
            if i - 1 in takes:
                takes.pop(i - 1).close()
                state["old"] = state["now"]
            elif not first:
                state["old"] = LAST.get(n - 1)
        im = raw(i, f)
        q = smooth((f - s["a"] + 1) / FADE)
        if state.get("old") is not None and q < 1:
            im = cv2.addWeighted(state["old"], 1 - q, im, q, 0)
        state["now"] = im
        return im
    return picture, lambda: [t.close() for t in takes.values()]


def scene(sc, ctx):
    shots = slow_plan(sc)
    picture, close = shots_picture(sc["n"], shots, ctx["first"])
    return shots, play(sc, ctx, shots, picture), close
