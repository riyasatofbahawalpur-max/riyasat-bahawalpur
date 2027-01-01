"""Upar se neeche, from above to the ground: one move from space down to the place, with a line that shows how far, and then the real
photo of it. The move is a drawn scene ("graphic": {"kind": "sky", ...}, see sky.py); the scene after it opens out of its last
picture, as if the camera had gone on falling. Every other scene is quiet, like asli_manzar. Never anything about a border."""
import cv2
from ...styles.common import FPS, H, W, np, smooth
from . import asli_manzar

FALL = int(.55 * FPS)


def through(was, im, u):
    """Falling out of the last picture into this one."""
    grow = lambda a, z: cv2.warpAffine(a, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H * .46 * (1 - z)]]), (W, H), flags=cv2.INTER_LINEAR)
    k = smooth(u * 1.25 - .1)
    a = np.mean([grow(was, (1 + 1.5 * (u + j / 40) ** 2)).astype(np.float32) for j in range(3)], 0)
    b = grow(im, 1 + .35 * (1 - u) ** 2).astype(np.float32)
    return (a * (1 - k) + b * k).astype(np.uint8)


def scene(sc, ctx):
    shots, picture, close, title_y = asli_manzar.scene(sc, ctx)
    was = ctx["mem"].pop("drawn", None)
    if was is None:
        return shots, picture, close, title_y

    def falling(f):
        im = picture(f)
        return through(was, im, (f + 1) / FALL) if f < FALL else im
    falling.taps = [(.02, "whoosh-medium-soft", -5)]
    return shots, falling, close, title_y
