"""Aamne saamne, face to face: two places share the screen, one above the other, and take turns filling it.
One line runs between them, and that line is the whole edit: it slides towards the place being talked about.

A scene has two pictures, the upper one first. "share" says how much of the screen the upper one has:
  "share": .5                                   half and half
  "share": [["لاہور", .64], ["گوادر", .36]]       when the narrator says the word (or at a second), slide there
  "share": 1  or  0                             the upper or the lower one fills the screen
A picture can have "focus" for the full screen and "focus_half" for when it shares it ("zoom" and "zoom_half" too). In the lower
half, keep what matters in its upper part: the caption runs across the middle."""
import math
from ...styles.common import FPS, H, W, np, smooth
from ...styles.sounds import _said
from .. import brand, camera

SLIDE, LINE = .6, 10
ease = lambda x: (lambda q: q * q * q * (q * (6 * q - 15) + 10))(min(1.0, max(0.0, x)))


def moves(sc, was):
    want = sc.get("share", .5)
    want = [[.1, want]] if isinstance(want, (int, float)) else want
    out, last = [], was
    for at, to in want:
        if isinstance(at, str):
            said = _said(sc, at)
            if said is None:
                raise ValueError(f"scene {sc['n']}: the narrator never says {at}")
            at = max(0.0, said - .2)
        if abs(to - last) > .01:
            out.append((at, last, to))
            last = to
    return out, last


def scene(sc, ctx):
    shots = [dict(s) for s in sc["shots"][:2]]
    if len(shots) < 2:
        raise RuntimeError(f"scene {sc['n']}: this edit needs two pictures, one for each place")
    total = int(round(sc["dur"] * FPS))
    first = sc.get("share", .5)
    still = first if isinstance(first, (int, float)) else .5
    steps, last = moves(sc, ctx["mem"].get("share", still if ctx["first"] else .5))
    was = steps[0][1] if steps else last
    ctx["mem"]["share"] = last
    pics = [camera.Pic(s) for s in shots]
    for s in shots:
        s.update(a=0, b=total, speed=1.0)
    line = np.uint8(brand.COLOUR)

    def share(f):
        v = was
        for at, a, b in steps:
            v = v + (b - v) * ease((f / FPS - at) / SLIDE)
        return v

    def part(i, f, h):
        s, p = shots[i], pics[i]
        p.at(f)
        full = s.get("focus") or (.5, .5)
        half = s.get("focus_half") or full
        q = smooth((h / H - .5) * 2)
        fx, fy = (a + (b - a) * q for a, b in zip(half, full))
        t = ctx["start"] + f / FPS                            # the camera goes on where the last scene left it
        z0 = float(s.get("zoom") or 1)
        z0 = (s.get("zoom_half") or z0) * (1 - q) + z0 * q
        z = z0 * (1.07 + .04 * math.sin(t * .42 + i * 2.1))
        fx += .012 * math.sin(t * .31 + i * 1.7)
        big = max(h, 620)                                     # a narrow strip shows the middle of a larger view
        im = p.region(big, fx, fy, z)
        return im[(big - h) // 2:(big - h) // 2 + h]

    def picture(f):
        y = int(round(share(f) * H))
        fr = np.empty((H, W, 3), np.uint8)
        if y > 0:
            fr[:y] = part(0, f, y)
        if y < H:
            fr[y:] = part(1, f, H - y)
        fr = camera.grade(fr)
        if 0 < y < H:
            fr[max(0, y - LINE // 2):min(H, y + LINE // 2)] = line
        return fr

    def title_y(f):
        y = share(f) * H                                      # on the line while there is one, in its usual place when one fills the screen
        return y if 500 < y < 1300 else brand.TITLE_Y

    picture.share = share
    picture.steps = steps
    return shots, picture, lambda: [p.close() for p in pics], title_y
