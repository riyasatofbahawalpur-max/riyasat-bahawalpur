"""Andar ka raaz, the secret inside: the real thing first, then our own 3D sketch of it opens and shows what no camera sees from
outside, then the real thing again. One 3D scene in a reel, 4 to 7 seconds ("graphic": see solid.py), always marked علامتی منظر.
Before the sketch the photo comes to rest and the sketch grows out of it; after it the photo comes back the same way."""
import cv2
from ...styles.common import FPS, H, W, np, smooth
from . import asli_manzar

FADE = int(.4 * FPS)


def scene(sc, ctx):
    shots, picture, close, title_y = asli_manzar.scene(sc, ctx)
    was = ctx["mem"].pop("drawn", None)
    if was is None:
        return shots, picture, close, title_y

    def back(f):
        im = picture(f)
        if f >= FADE:
            return im
        k = smooth((f + 1) / FADE)
        return cv2.addWeighted(was, 1 - k, im, k, 0)
    return shots, back, close, title_y
