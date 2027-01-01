"""Drawn scenes. A scene asks for one with "graphic": {"kind": "earth", ...}; its first picture is what it is drawn from.
Keep them short (3 to 6 seconds) and few. Any drawn or 3D scene carries "note": "علامتی منظر"."""
import math
import cv2
import numpy as np
from ..styles.common import FPS, H, W, smooth
from . import brand


class Earth:
    """The real Earth from space, turning east, with the evening shadow where it really is at that hour.
    graphic: {"kind": "earth", "from": [hour, minute], "to": [hour, minute], "day": [month, day], "zoom": 2.2, "pins":
              [{"at": [lat, lon], "name": "لاہور", "on": "a word, or seconds"}]}   hours in Pakistan time.
    It is a photo from space without any border line, so no outline of a country is drawn."""
    R, CX, CY = 470, W / 2, 800

    def __init__(self, sc, shot):
        g = sc["graphic"]
        im = cv2.cvtColor(cv2.imread(shot["path"]), cv2.COLOR_BGR2RGB)
        self.map = cv2.resize(im, (5400, 2700), interpolation=cv2.INTER_AREA if im.shape[1] > 5400 else cv2.INTER_CUBIC)
        self.map = np.concatenate([self.map, self.map[:, :8]], 1)
        m, d = g.get("day", [1, 11])
        n = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334][m - 1] + d
        b = math.radians(360 / 365 * (n - 81))
        self.dec = math.radians(-23.44) * math.cos(math.radians(360 / 365 * (n + 10)))
        self.eot = (9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)) / 60
        self.t0, self.t1 = (h + mi / 60 for h, mi in (g["from"], g["to"]))
        self.zoom, self.dur, self.look = g.get("zoom", 2.2), sc["dur"], math.radians(g.get("lat", 24))
        self.face = g.get("lon", 66)                            # the longitude in the middle of the picture at the end
        self.pins = [(p, _when(sc, p.get("on", 1.0))) for p in g.get("pins", [])]

    def sun_lon(self, pkt):
        return 15 * (12 - (pkt - 5) - self.eot)

    def frame(self, f):
        t = f / FPS
        turn = smooth(t / (self.dur * .62))
        hour = self.t0 + (self.t1 - self.t0) * turn
        near = smooth((t - self.dur * .38) / (self.dur * .5))
        r = self.R * (1 + (self.zoom - 1) * near)
        cy = self.CY
        look = self.look + (math.radians(29) - self.look) * near
        mid = self.face + 15 * (self.t1 - hour)                 # we stay where we are in space, the Earth turns under us
        ys, xs = np.mgrid[0:H:2, 0:W:2].astype(np.float32)
        x, y = (xs - self.CX) / r, (cy - ys) / r
        q = x * x + y * y
        z = np.sqrt(np.clip(1 - q, 0, 1))
        sl, cl = math.sin(look), math.cos(look)
        la = np.arcsin(np.clip(y * cl + z * sl, -1, 1))
        lo = np.arctan2(x, z * cl - y * sl) + math.radians(mid)
        u = ((np.degrees(lo) + 180) % 360) * 15
        v = (90 - np.degrees(la)) * 15
        up = lambda a: cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
        # the seam of the map would be smeared by the enlargement, so positions are enlarged as angles from the middle
        du = ((np.degrees(lo) - mid + 180) % 360 - 180).astype(np.float32)
        u = ((up(du) + mid + 180) % 360) * 15
        im = cv2.remap(self.map, u.astype(np.float32), up(v.astype(np.float32)), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        s = math.radians(self.sun_lon(hour))
        sun = np.sin(la) * math.sin(self.dec) + np.cos(la) * math.cos(self.dec) * np.cos(lo - s)
        day = np.clip((sun + .07) / .16, 0, 1)
        light = up((.19 + .81 * day * day * (3 - 2 * day)) * (.72 + .28 * z))[..., None]
        warm = up(np.exp(-((sun - .04) / .06) ** 2).astype(np.float32))[..., None] * np.float32([38, 12, -14])     # evening light
        im = np.clip((im.astype(np.float32) * 1.25 + 8) * light + warm, 0, 255)
        d = (np.sqrt(up(q)) - 1) * r                            # pixels outside the edge
        disc, glow = np.clip(.5 - d, 0, 1)[..., None], (np.clip(1 - d / 26, 0, 1) ** 2 * .35)[..., None]
        sky = np.float32(brand.COLOUR) * .55
        sky = sky * (1 - glow) + np.float32(brand.SOFT) * glow
        fr = (im * disc + sky * (1 - disc)).astype(np.uint8)
        for p, at in self.pins:
            if t < at:
                continue
            a, b = math.radians(p["at"][0]), math.radians(p["at"][1] - mid)
            px = self.CX + r * math.cos(a) * math.sin(b)
            py = cy - r * (math.sin(a) * cl - math.cos(a) * sl * math.cos(b))
            k = min(1.0, (t - at) / brand.LAND)
            up_ = 1 - k * k
            brand.pin(fr, px, py - 240 * up_, 92, a=min(1, k * 3))
            if k >= 1:
                w = brand.text(p["name"], 66)
                a_ = smooth((t - at - brand.LAND) / .2)
                wx = px + 46 if p.get("side", "right") == "right" else px - 46 - w.shape[1]
                brand.shadow(fr, w, wx, py - 52 - w.shape[0] / 2, a_)
                brand.over(fr, w, brand.WHITE, wx, py - 52 - w.shape[0] / 2, a_)
        return fr

    def sounds(self):
        return [(at + brand.LAND, "title") for _, at in self.pins]


def _when(sc, on):
    from ..styles.sounds import _said
    if isinstance(on, (int, float)):
        return float(on)
    at = _said(sc, on)
    if at is None:
        raise ValueError(f"scene {sc['n']}: the narrator never says {on}")
    return max(.1, at - .1)


KINDS = {"earth": Earth}


def make(sc):
    return KINDS[sc["graphic"]["kind"]](sc, sc["shots"][0])
