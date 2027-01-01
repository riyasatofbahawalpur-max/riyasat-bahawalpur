"""Looking down at the Earth from any height, in one unbroken move: from space (NASA's photo) to a neighbourhood (satellite pictures).

There is no border line anywhere in it, so no outline of a country is drawn. Distances keep their true proportion, because the ground
is drawn as the eye sees it from above and not as a flat map.

  "graphic": {"kind": "sky", "path": [[0, lat, lon, height], [2.5, ...], ["a word", ...]],
              "pins": [{"at": [lat, lon], "name": "کراچی", "on": "a word, or seconds", "side": "right"}],
              "lines": [{"from": [lat, lon], "to": [lat, lon], "on": "a word, or seconds", "for": 1.6, "label": "۹۱۰ کلومیٹر", "side": "left"}]}
height: 0 is the whole Earth in the picture, each step down halves the distance; about 2.5 shows a country, 9 a city.
The satellite pictures come with the photos: "pictures": {"sat": {"map": [lat, lon], "zooms": [5, 13]}} (see pictures.py)."""
import json, math
from pathlib import Path
import cv2
import numpy as np
from ..styles.common import FPS, H, W, smooth
from . import brand

R0, CX, CY = 470.0, W / 2, 860.0
SAT = "Satellite: Sentinel-2 cloudless by EOX"
rad = math.radians


def height(z):
    """Our height number for a web map's zoom level."""
    return z + math.log2(256 / (2 * math.pi * R0))


class Ground:
    """One source of ground pictures: where a latitude and longitude sit in it, and how fine it is."""
    def __init__(self, im, z=None, lat=0.0, lon=0.0):
        self.im, self.z, self.lat, self.lon = im, z, lat, lon
        if z is not None:
            self.k = 256 * 2 ** z
            self.y0 = self._y(np.float64(rad(lat)))

    @staticmethod
    def _y(la):
        return .5 - np.log(np.tan(np.pi / 4 + la / 2)) / (2 * np.pi)

    def find(self, la, lo):
        h, w = self.im.shape[:2]
        dl = (np.degrees(lo) - self.lon + 180) % 360 - 180
        if self.z is None:                                     # the whole Earth, flat
            return (dl + 180) / 360 * w, (90 - np.degrees(la)) / 180 * h
        la = np.clip(la, -1.45, 1.45)
        return w / 2 + dl / 360 * self.k, h / 2 + (self._y(la) - self.y0) * self.k


def load(shots):
    """The Earth photo is the scene's first picture; satellite pictures lie beside it as sat_<name>_z05.jpg ..."""
    im = cv2.cvtColor(cv2.imread(shots[0]["path"]), cv2.COLOR_BGR2RGB)
    im = cv2.addWeighted(im, .92, np.full_like(im, 255), 0, 6)
    out = [Ground(im)]
    for f in sorted(Path(shots[0]["path"]).parent.glob("sat_*.json")):
        m = json.loads(f.read_text())
        for z in range(m["zooms"][0], m["zooms"][1] + 1):
            p = f.with_name(f"{f.stem}_z{z:02d}.jpg")
            out.append(Ground(cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB), z, *m["map"]))
    return out


_ys, _xs = np.mgrid[0:H + 4:4, 0:W + 4:4].astype(np.float64)
_up = lambda a: cv2.resize(a.astype(np.float32), (W + 4, H + 4), interpolation=cv2.INTER_LINEAR)[2:H + 2, 2:W + 2]
_my, _mx = np.mgrid[0:H, 0:W].astype(np.float32)


def look(ground, lat, lon, h, cy=CY):
    """The picture from above lat, lon at height h."""
    r = R0 * 2 ** h
    xs, ys = _xs - 1.5 + 0, _ys - 1.5
    x, y = (xs - CX) / r, (cy - ys) / r
    q = x * x + y * y
    z = np.sqrt(np.clip(1 - q, 1e-9, 1))
    sl, cl = math.sin(rad(lat)), math.cos(rad(lat))
    la = np.arcsin(np.clip(y * cl + z * sl, -1, 1))
    lo = np.arctan2(x, z * cl - y * sl) + rad(lon)
    fine = math.log2(r * 2 * math.pi * cl / 256)                # the web map zoom this view needs
    base = ground[0]
    u, v = base.find(la, np.arctan2(x, z * cl - y * sl))        # measured from the middle, so the map's own seam never shows
    w = base.im.shape[1]
    u = (_up(u) + lon / 360 * w) % w
    out = cv2.remap(base.im, u, _up(v), cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP).astype(np.float32)
    for g in ground[1:]:
        a = smooth(fine - g.z + 1.35)
        if a <= 0:
            continue
        u, v = (_up(c) for c in g.find(la, lo))
        gh, gw = g.im.shape[:2]
        edge = np.minimum(np.minimum(u, gw - 1 - u), np.minimum(v, gh - 1 - v))
        m = np.clip(edge / (min(gw, gh) * .3), 0, 1)             # a wide soft edge: the steps differ a little in colour
        m = m * m * (3 - 2 * m) * a
        if m.max() <= 0:
            continue
        part = cv2.remap(g.im, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        out += (part - out) * m[..., None]
    if r < 1500:                                                # the Earth's edge, and the sky behind it
        d = np.sqrt((_mx - CX) ** 2 + (_my - cy) ** 2) - r
        dim = _up(.74 + .26 * z)[..., None]
        disc, glow = np.clip(.5 - d, 0, 1)[..., None], (np.clip(1 - d / 26, 0, 1) ** 2 * .35)[..., None]
        sky = np.float32(brand.COLOUR) * .55
        sky = sky * (1 - glow) + np.float32(brand.SOFT) * glow
        out = out * dim * disc + sky * (1 - disc)
    return np.clip(out, 0, 255).astype(np.uint8)


def spot(p, lat, lon, h, cy=CY):
    """Where a place is on the screen."""
    r, a, b = R0 * 2 ** h, rad(p[0]), rad(p[1] - lon)
    sl, cl = math.sin(rad(lat)), math.cos(rad(lat))
    return CX + r * math.cos(a) * math.sin(b), cy - r * (math.sin(a) * cl - math.cos(a) * sl * math.cos(b))


def between(p, q, n=40):
    """The straight way over the ground from p to q."""
    v = [np.array([math.cos(rad(a)) * math.cos(rad(b)), math.cos(rad(a)) * math.sin(rad(b)), math.sin(rad(a))]) for a, b in (p, q)]
    w = math.acos(np.clip(v[0] @ v[1], -1, 1))
    out = []
    for t in np.linspace(0, 1, n):
        c = (math.sin((1 - t) * w) * v[0] + math.sin(t * w) * v[1]) / math.sin(w)
        out.append((math.degrees(math.asin(c[2])), math.degrees(math.atan2(c[1], c[0]))))
    return out


class Sky:
    def __init__(self, sc, when):
        g = sc["graphic"]
        self.ground, self.dur = load(sc["shots"]), sc["dur"]
        self.path = [(when(sc, t), *rest) for t, *rest in g["path"]]
        self.pins = [(p, when(sc, p.get("on", 0))) for p in g.get("pins", [])]
        self.lines = [(between(x["from"], x["to"]), when(sc, x.get("on", 0)), x.get("for", 1.4), x) for x in g.get("lines", [])]

    def eye(self, t):
        p = self.path
        if t <= p[0][0]:
            return p[0][1:]
        for a, b in zip(p, p[1:]):
            if t < b[0]:
                u = (t - a[0]) / (b[0] - a[0])
                u = .5 * smooth(u) + .5 * (u * u * u * (u * (6 * u - 15) + 10))
                h = a[3] + (b[3] - a[3]) * u
                if abs(b[3] - a[3]) < .05:
                    k = u
                else:                                           # the sideways part of the move happens while we are still high up
                    k = (2 ** -a[3] - 2 ** -h) / (2 ** -a[3] - 2 ** -b[3])
                return a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, h
        return p[-1][1:]

    def frame(self, f):
        t = f / FPS
        lat, lon, h = self.eye(t)
        fr = look(self.ground, lat, lon, h)
        for way, at, long, own in self.lines:
            if t <= at:
                continue
            u = smooth((t - at) / long)
            pts = np.array([spot(p, lat, lon, h) for p in way], np.float64)
            n = u * (len(pts) - 1)
            i = int(n)
            part = pts[:i + 1]
            if i + 1 < len(pts):
                part = np.vstack([part, pts[i] + (pts[i + 1] - pts[i]) * (n - i)])
            part = np.round(part * 8).astype(np.int32).reshape(-1, 1, 2)
            k = 1 - smooth((h - 3.4) / 1.4)                      # it is gone when we fall towards the ground
            if k > 0:
                was = fr.copy() if k < 1 else fr
                cv2.polylines(fr, [part], False, brand.COLOUR, 17, cv2.LINE_AA, 3)
                cv2.polylines(fr, [part], False, brand.WHITE, 8, cv2.LINE_AA, 3)
                fr = cv2.addWeighted(fr, k, was, 1 - k, 0) if k < 1 else fr
                if own.get("label"):                             # how far, beside the middle of the line
                    x, y = pts[len(pts) // 2]
                    plate(fr, own["label"], 52, x, y, own.get("side", "right"), k * smooth((t - at - long * .6) / .3), brand.SOFT, brand.COLOUR)
        for p, at in self.pins:
            if t >= at:
                x, y = spot(p["at"], lat, lon, h)
                if -100 < x < W + 100 and 0 < y < H:
                    place(fr, p, x, y, t - at)
        return fr

    def sounds(self):
        return [(at + brand.LAND, "title") for _, at in self.pins if at > 0]

    def credit(self, f):
        h = self.eye(f / FPS)[2]
        return {"line": "Photo: NASA, Public domain" if h < height(4.4) or len(self.ground) == 1 else SAT}


def place(fr, p, x, y, t):
    """A pin drops on a place, and its name comes up beside it."""
    k = min(1.0, t / brand.LAND)
    brand.pin(fr, x, y - 240 * (1 - k * k), p.get("size", 92), a=min(1, k * 3))
    if k >= 1 and p.get("name"):
        plate(fr, p["name"], 54, x, y - 52, p.get("side", "right"), smooth((t - brand.LAND) / .2), brand.COLOUR, brand.TEXT)


def plate(fr, s, size, x, y, side, a, back, ink):
    """Words on a small plate beside a point, so they can be read on snow and sand too."""
    if a <= 0:
        return
    m = brand.text(s, size)
    w, h = m.shape[1] + 36, max(round(size * 1.25), m.shape[0] + 16)
    x = x + 42 if side == "right" else x - 42 - w
    brand.over(fr, brand.slab(w, h, 14), back, x, y - h / 2, a)
    brand.over(fr, m, ink, x + 18, y - m.shape[0] / 2, a)
