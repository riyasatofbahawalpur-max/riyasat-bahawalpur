"""How a photo or a clip moves. A photo never stands still, and a clip gets only a slow push in."""
import cv2
import numpy as np
from ..styles.common import FPS, H, W, Take
from ..cut import size

MOVES = ("in", "right", "out", "left")


class Pic:
    """One photo or clip. region() gives any part of it at any size, without an edge ever showing."""
    def __init__(self, shot):
        self.shot, self.take, self.n = shot, None, -1
        if shot["type"] == "video":
            w, h, _ = size(shot["path"])
            k = (1920 if h > w else 1200) / h
            self.take = Take(shot, int(w * k) // 2 * 2, int(h * k) // 2 * 2)
        else:
            im = cv2.cvtColor(cv2.imread(shot["path"]), cv2.COLOR_BGR2RGB)
            self.levels = [im]
            while min(self.levels[-1].shape[:2]) > 700:                      # smaller copies, so a small view doesn't flicker
                self.levels.append(cv2.resize(self.levels[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))

    def at(self, f):
        """Go to frame f of a clip."""
        if self.take:
            self.levels = [self.take.pic(f)]

    def region(self, h, fx=.5, fy=.5, z=1.0):
        """h rows of the screen, with the picture's point fx, fy as near to their middle as its edges allow."""
        ih, iw = self.levels[0].shape[:2]
        s = max(W / iw, h / ih) * max(1.0, z)
        cx = min(iw - W / 2 / s, max(W / 2 / s, fx * iw))
        cy = min(ih - h / 2 / s, max(h / 2 / s, fy * ih))

        def draw(i):
            im = self.levels[i]
            k = im.shape[1] / iw
            M = np.float32([[s / k, 0, W / 2 - s * cx], [0, s / k, h / 2 - s * cy]])
            return cv2.warpAffine(im, M, (W, h), flags=cv2.INTER_LINEAR if s / k < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        lev = min(len(self.levels) - 1, max(0.0, np.log2(1 / s)))
        i, q = int(lev), lev - int(lev)
        if q < .02 or i + 1 >= len(self.levels):
            return draw(i)
        return cv2.addWeighted(draw(i), 1 - q, draw(i + 1), q, 0)

    def close(self):
        if self.take:
            self.take.close()


_x, _y = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))


def forward(im, amount, cx=.5, cy=.45):
    """Walk into the picture: what is near the edges comes closer faster than what is far away in the middle."""
    dx, dy = _x - cx * W, _y - cy * H
    k = 1 / (1 + amount * np.minimum(1.4, np.sqrt(dx * dx + dy * dy) / 900))
    return cv2.remap(im, cx * W + dx * k, cy * H + dy * k, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def full(pic, shot, f, n, k=0):
    """The picture filling the screen at frame f of n. k: which shot of the reel it is, so two neighbours move differently."""
    t, d = f / FPS, n / FPS
    fx, fy = shot.get("focus") or (shot.get("focus_x", .5), shot.get("focus_y", .5))
    move = shot.get("move") or ("in" if shot["type"] == "video" else MOVES[k % len(MOVES)])
    z = float(shot.get("zoom") or 1.0) * 1.03
    u = t - d / 2                                              # seconds from the middle of the shot, so a long one isn't faster
    pic.at(f)
    if shot.get("frame"):                                      # the camera set by hand: [x, y, zoom] at the start and at the end
        a, b = shot["frame"][0], shot["frame"][-1]
        q = (1 - np.cos(np.pi * (.12 + .76 * f / max(1, n)))) / 2
        return pic.region(H, *(x + (y - x) * q for x, y in zip(a, b)))
    if move == "in":
        z *= 1 + .028 * t
    elif move == "out":
        z *= 1 + .028 * (d - t)
    elif move in ("left", "right"):
        fx += (.016 if move == "right" else -.016) * u
        z *= 1.03
    elif move in ("up", "down"):
        fy += (.02 if move == "down" else -.02) * u
        z *= 1.06
    im = pic.region(H, fx, fy, z)
    return forward(im, .085 * t) if move == "forward" else im


_curve = np.clip(255 * (lambda x: x + .14 * (x - .5) * (1 - np.abs(2 * x - 1)))(np.arange(256) / 255), 0, 255).astype(np.uint8)


def grade(x, rich=1.06):
    """Natural colour: a little more depth, a little richer."""
    x = cv2.LUT(x, _curve)
    g = cv2.cvtColor(cv2.cvtColor(x, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    return cv2.addWeighted(x, rich, g, 1 - rich, 0)
