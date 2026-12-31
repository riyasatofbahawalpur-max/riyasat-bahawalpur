"""Map start: a zoom from space into the very spot, then only footage, in the slow style of clean_film.

The satellite pictures lie beside the clips as map_z07.jpg ... map_z14.jpg (pipeline/mapshot.py makes them; the place must be in the
middle). Their maker's name shows on screen while they do, as the licence asks."""
from pathlib import Path
from . import film, clean_film
from .film import *

CREDIT = "Satellite: Sentinel-2 cloudless by EOX"
LONG, CALM_LONG = 2.6, 3.4                             # seconds of map; longer and slower for a shrine
LOW, HIGH = 7.78, 14.4
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)


def pictures(script):
    """{zoom: file} next to the reel's clips, empty when there are none."""
    for sc in script["scenes"]:
        for s in sc["shots"]:
            if s.get("path"):
                return {int(p.stem[-2:]): p for p in sorted(Path(s["path"]).parent.glob("map_z[0-9][0-9].jpg"))}
    return {}


def at_zoom(pics, z):
    lo, out = int(min(max(pics) - 1, math.floor(z))), None
    for q in (lo, lo + 1):
        im = pics[q]
        k = 2 ** (z - q) * W / im.shape[1] * 1.48
        M = np.float32([[k, 0, W / 2 - k * im.shape[1] / 2], [0, k, H / 2 - k * im.shape[0] / 2]])
        g = cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        if out is None:
            out = g
            continue
        hw, hh = k * im.shape[1] / 2, k * im.shape[0] / 2         # the sharper picture grows in the middle of the wider one
        m = np.clip(np.minimum((hw - abs(_xx - W / 2)) / 110, (hh - abs(_yy - H / 2)) / 110), 0, 1) * smooth((z - q + 1) * 2.5)
        out = (out * (1 - m[..., None]) + g * m[..., None]).astype(np.uint8)
    return out


def scene(sc, ctx):
    if not ctx["first"]:
        return clean_film.scene(sc, ctx)
    long = min(CALM_LONG if ctx["sacred"] else LONG, sc["dur"] * .55)
    m = int(round(long * FPS))
    pics = {z: cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB) for z, p in pictures({"scenes": [sc]}).items()}
    shots = clean_film.slow_plan({**sc, "dur": sc["dur"] - m / FPS})
    for s in shots:
        s["a"], s["b"] = s["a"] + m, s["b"] + m
    footage, close = clean_film.shots_picture(sc["n"], shots, True)

    def zoom_at(f):
        u = min(1.0, f / m)
        return LOW + (HIGH - LOW) * (.75 * smooth(u) + .25 * u ** 3)
    last = {}

    def picture(f):
        if f < m:
            im = np.mean([at_zoom(pics, zoom_at(f + j / 6)).astype(np.float32) for j in range(3 if f > 12 else 1)], 0).astype(np.uint8)
            last["im"] = grade(im, .84)
            return last["im"]
        im, q = footage(f), smooth((f - m + 1) / 12)
        return im if q >= 1 else cv2.addWeighted(last["im"], 1 - q, im, q, 0)
    credit = lambda f: CREDIT if f < m + 6 else credit_text(next(s for s in shots if f < s["b"])["credit"])
    return shots, play(sc, ctx, shots, picture, credit), close
