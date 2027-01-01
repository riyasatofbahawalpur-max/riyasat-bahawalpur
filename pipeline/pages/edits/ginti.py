"""Ginti, the count: a few places one after another, each with its number beside its name. The next picture rolls up from below,
like the numbers on a counter. 25 to 30 seconds in all.
"count" in a scene is its number. A scene has one picture, or two: "cuts" says on which word the second one comes."""
from ...styles.common import FPS, H, W, np, plan
from .. import brand, camera
from .asli_manzar import on_words

ROLL, LINE = 11, 10


def scene(sc, ctx):
    shots = on_words(sc) if "cuts" in sc else plan(sc, 4.6)
    pics, mem = {}, ctx["mem"]
    was = mem.get("last") if not ctx["first"] else None
    for s in shots:
        s.setdefault("move", None)
    line = np.uint8(brand.COLOUR)

    def view(i, f):
        if i not in pics:
            for j in list(pics):
                pics.pop(j).close()
            pics[i] = camera.Pic(shots[i])
        s = shots[i]
        s = s if s.get("move") or s.get("frame") else {**s, "move": "up" if (ctx["k"] + i) % 2 else "in"}
        return camera.grade(camera.full(pics[i], s, f - s["a"], s["b"] - s["a"], ctx["k"] + i))

    def picture(f):
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        im = view(i, f)
        if f == shots[-1]["b"] - 1:
            mem["last"] = im
        if i == 0 and was is not None and f < ROLL:
            u = 1 - (1 - (f + 1) / ROLL) ** 3
            y = int(H * (1 - u))                                # how much of the last picture is still there
            fr = np.empty((H, W, 3), np.uint8)
            fr[:y], fr[y:] = was[H - y:], im[:H - y]
            fr[max(0, y - LINE // 2):y + LINE // 2] = line
            return fr
        return im
    picture.taps = [(.12, "whoosh-medium-soft", -6)] if was is not None else []
    return shots, picture, lambda: [p.close() for p in pics.values()], None
