"""Asli manzar, the real view: the picture fills the screen, one steady shot after another (2.5 to 4 seconds), a slow push in,
straight cuts. The quietest edit, and the only one for mosques, shrines and graves.
"cuts" in a scene says where the next picture comes: a word the narrator says, or a second. One fewer than its pictures;
"cuts": [] keeps one picture for the whole scene, however long."""
from ...styles.common import FPS, base, plan
from ...styles.sounds import _said
from .. import camera

WANT = 3.4


def on_words(sc):
    """The scene's pictures, each coming exactly when its word is said."""
    total, at = int(round(sc["dur"] * FPS)), [0]
    if len(sc["cuts"]) != len(sc["shots"]) - 1:
        raise ValueError(f"scene {sc['n']}: {len(sc['shots'])} pictures need {len(sc['shots']) - 1} cuts")
    for c in sc["cuts"]:
        t = c if isinstance(c, (int, float)) else _said(sc, c)
        if t is None:
            raise ValueError(f"scene {sc['n']}: the narrator never says {c}")
        at.append(int(round(t * FPS)) - 2)
    out = [{**s, "a": a, "b": b, "speed": 1.0, "dur": (b - a) / FPS} for s, a, b in zip(sc["shots"], at, at[1:] + [total])]
    for s in out:
        if s["b"] - s["a"] < FPS or base.playable(s) < s.get("t", 0) + s["dur"]:
            raise ValueError(f"scene {sc['n']}: a picture would be too short or run out with these cuts")
    return out


def scene(sc, ctx):
    shots = on_words(sc) if "cuts" in sc else plan(sc, WANT)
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
