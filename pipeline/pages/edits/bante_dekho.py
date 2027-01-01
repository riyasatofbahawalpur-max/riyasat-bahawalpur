"""Bante dekho, watch it being made: very close pictures of hands and machines, 0.8 to 1.5 seconds each, cut on the beat of the slow
drum, with the work's own sound on every cut.

A photo can name several close views of itself: "close": [[x, y, zoom], ...]. They are used in turn, so one sharp photo gives
three or four pictures. A clip simply plays. "work" in a scene names its sound (machine_beat, hammer_hit, thread_pull ...);
"beats" says how many beats a picture stays (2 is the rule, 3 for something that needs a look)."""
from ...styles.common import FPS, base
from .. import camera, sounds

QUIET = -6


def scene(sc, ctx):
    beat = sounds.BEDS.get(ctx.get("bed"), {}).get("beat", .625)
    step, total, t0 = sc.get("beats", 2) * beat, int(round(sc["dur"] * FPS)), ctx["start"]
    cuts, k = [0], int(t0 / beat) + 1
    while k * beat - t0 < sc["dur"] - .7:                       # on the reel's own beat, not the scene's
        f = int(round((k * beat - t0) * FPS))
        if f - cuts[-1] >= (step - .05) * FPS or (len(cuts) == 1 and f >= .8 * FPS):
            cuts.append(f)
        k += 1
    cuts.append(total)
    use, views, seen = sc["shots"], [], ctx["mem"].setdefault("seen", {})
    while len(views) < len(cuts) - 1:                           # every picture's first view, then every picture's second ...
        for s in use:
            near, r = s.get("close") or [None], seen.get(s["path"], 0)     # also through the whole reel
            if len(views) < len(cuts) - 1:
                views.append({**s, **({"view": near[r % len(near)]} if near[r % len(near)] else {})})
                seen[s["path"]] = r + 1
    shots = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        s = dict(views[i])
        if s["type"] == "video":                                # the same clip again goes on where it stopped
            shown = sum(x["b"] - x["a"] for x in shots if x["path"] == s["path"]) / FPS
            s["t"] = min(s.get("t", 0) + shown, max(0.0, base.playable(s) - (b - a) / FPS - .2))
        shots.append({**s, "a": a, "b": b, "speed": 1.0})
    pics = {}

    def picture(f):
        i = next(k for k, s in enumerate(shots) if f < s["b"])
        s = shots[i]
        if i not in pics:
            for j in list(pics):
                pics.pop(j).close()
            pics[i] = camera.Pic(s)
        g = f - s["a"]
        pics[i].at(g)
        x, y, z = s.get("view") or [*(s.get("focus") or (.5, .5)), s.get("zoom") or 1.0]
        land = max(0.0, 1 - g / 6) ** 3 if i or not ctx["first"] else 0     # each picture lands on the beat
        z *= 1.02 + .09 * land + .035 * g / FPS
        side = (-1) ** (ctx["k"] + i) * .012 * (g / FPS - .6)
        return camera.grade(pics[i].region(camera.H, x + side, y, z), 1.1)
    work = sc.get("work")
    picture.taps = [(s["a"] / FPS, work, QUIET) for i, s in enumerate(shots) if work and (i or not ctx["first"])]
    return shots, picture, lambda: [p.close() for p in pics.values()], None
