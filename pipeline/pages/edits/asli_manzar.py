"""Asli manzar, the real view: the picture fills the screen, one steady shot after another (2.5 to 4 seconds), a slow push in,
straight cuts. The quietest edit, and the only one for mosques, shrines and graves."""
from ...styles.common import plan
from .. import camera

WANT = 3.4


def scene(sc, ctx):
    shots = plan(sc, WANT)
    seen = {}
    for i, s in enumerate(shots):                            # the same photo a second time is shown from nearer, moving the other way
        again = seen.get(s["path"], 0)
        seen[s["path"]] = again + 1
        if again and s["type"] == "image":
            s["zoom"], s["move"] = (s.get("zoom") or 1) * (1 + .22 * again), "out" if again % 2 else "in"
    pics = {}

    def picture(f):
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        if i not in pics:
            for j in list(pics):
                pics.pop(j).close()
            pics[i] = camera.Pic(shots[i])
        s = shots[i]
        return camera.grade(camera.full(pics[i], s, f - s["a"], s["b"] - s["a"], ctx["k"] + i))
    return shots, picture, lambda: [p.close() for p in pics.values()], None
