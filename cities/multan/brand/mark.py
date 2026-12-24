"""Multan Nagri brand kit: an old city gate in line inside a square tile."""
import io, math, os, sys
import cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
F = os.environ.get("FONTS", os.path.join(HERE, "..", "..", "fonts")) + "/"
OUT = os.environ.get("OUT", HERE)
os.makedirs(OUT, exist_ok=True)
BLUE, TURQ, WHITE = (0x1E, 0x4E, 0x9C), (0x1F, 0x8A, 0x9E), (0xF7, 0xF5, 0xEF)
INK, BRICK = (0x14, 0x20, 0x2B), (0xA6, 0x58, 0x3C)
URDU, TAG = "ملتان نگری", "ہر گلی، ایک کہانی"
HANDLE = os.environ.get("HANDLE", "@multannagri")


def font(name, size, w=None):
    f = ImageFont.truetype(F + name, size, layout_engine=ImageFont.Layout.RAQM)
    if w:
        f.set_variation_by_axes([32, w] if name == "Inter.ttf" else [w])
    return f


def merlons(c, x0, x1, y, n, h):
    """A cornice line with n leaf-shaped battlements (kanguras) on it."""
    c.move_to(x0, y); c.line_to(x1, y)
    step = (x1 - x0) / n
    for i in range(n):
        m, w = x0 + (i + .5) * step, step * .38
        c.move_to(m - w, y)
        c.curve_to(m - w * 1.15, y - h * .55, m - w * .35, y - h * .7, m, y - h)
        c.curve_to(m + w * .35, y - h * .7, m + w * 1.15, y - h * .55, m + w, y)


def arch(c, cx, w, base, spring, apex):
    """Pointed Multani arch."""
    l, r = cx - w / 2, cx + w / 2
    h = spring - apex
    c.move_to(l, base); c.line_to(l, spring)
    c.curve_to(l, spring - h * .55, cx - w * .22, apex + h * .22, cx, apex)
    c.curve_to(cx + w * .22, apex + h * .22, r, spring - h * .55, r, spring)
    c.line_to(r, base)


def gate(c, cx, cy, s, col, lw, detail=True):
    """Gate drawn in a 100x88 box, s = width in pixels."""
    c.save(); c.translate(cx - s / 2, cy - s * .44); c.scale(s / 100, s / 100)
    c.set_source_rgb(*[v / 255 for v in col])
    c.set_line_width(lw * 100 / s); c.set_line_cap(1); c.set_line_join(1)
    B = 86
    for sx in (0, 1):                       # two flanking towers with stacked arched panels
        t = (lambda x: x) if not sx else (lambda x: 100 - x)
        c.move_to(t(3), B); c.line_to(t(5), 24); c.move_to(t(25), B); c.line_to(t(25), 24); c.stroke()
        a, b = sorted((t(2), t(26)))
        merlons(c, a, b, 24, 3, 9); c.stroke()
        if detail:
            arch(c, t(15), 10, 48, 42, 34); c.close_path(); c.stroke()
            arch(c, t(14.5), 11, 76, 66, 57); c.close_path(); c.stroke()
    merlons(c, 27, 73, 16, 5, 10); c.stroke()   # tall centre with the big arch
    c.move_to(27, 16); c.line_to(27, 24); c.move_to(73, 16); c.line_to(73, 24); c.stroke()
    arch(c, 50, 38, B, 50, 26); c.stroke()
    arch(c, 50, 22, B, 63, 47); c.stroke()
    c.move_to(-2, B); c.line_to(102, B); c.stroke()
    c.restore()


def tile(c, cx, cy, side, col, accent, lw):
    """Square tile: outer line, thin inner line and a quarter flower in each corner."""
    h = side / 2
    c.set_line_join(0)
    c.set_source_rgb(*[v / 255 for v in col]); c.set_line_width(lw)
    c.rectangle(cx - h, cy - h, side, side); c.stroke()
    c.set_source_rgb(*[v / 255 for v in accent]); c.set_line_width(lw * .6)
    g = side * .035
    k = side * .13
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = cx + sx * (h - g), cy + sy * (h - g)
            c.save(); c.translate(x, y); c.scale(-sx, -sy)
            c.move_to(k, 0); c.curve_to(k, k * .55, k * .55, k, 0, k); c.stroke()
            c.move_to(0, 0); c.curve_to(k * .1, k * .42, k * .3, k * .5, k * .5, k * .5)
            c.curve_to(k * .5, k * .3, k * .42, k * .1, 0, 0); c.stroke()
            c.restore()
    i = h - g
    for a, b, q, r in ((-1, -1, 1, -1), (-1, 1, 1, 1), (-1, -1, -1, 1), (1, -1, 1, 1)):
        dx, dy = (k, 0) if b == r else (0, k)
        c.move_to(cx + a * i + dx, cy + b * i + dy); c.line_to(cx + q * i - dx, cy + r * i - dy); c.stroke()


def canvas(w, h, bg=None):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); c = cairo.Context(s)
    if bg:
        c.set_source_rgb(*[v / 255 for v in bg]); c.paint()
    return s, c


def pil(s):
    b = io.BytesIO(); s.write_to_png(b); b.seek(0)
    return Image.open(b).convert("RGBA")


def spaced(d, cx, y, text, f, fill, sp):
    ws = [d.textlength(ch, font=f) for ch in text]
    x = cx - (sum(ws) + sp * (len(text) - 1)) / 2
    for ch, w in zip(text, ws):
        d.text((x, y), ch, font=f, fill=fill, anchor="lm"); x += w + sp


def ink_text(img, box_center, text, f, fill):
    """Centre Nastaliq by its real ink, since the font's own box is uneven."""
    l = Image.new("L", (img.width, img.height), 0)
    ImageDraw.Draw(l).text((img.width // 2, img.height // 2), text, font=f, fill=255, anchor="mm")
    b = l.getbbox()
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    dx, dy = round(box_center[0] - cx), round(box_center[1] - cy)
    img.paste(Image.new("RGBA", img.size, fill + (255,)), (dx, dy), l) if (dx, dy) == (0, 0) else \
        img.alpha_composite(_tint(l, fill), (max(0, dx), max(0, dy)), (max(0, -dx), max(0, -dy)))
    return b[2] - b[0], b[3] - b[1]


def _tint(l, fill):
    o = Image.new("RGBA", l.size, fill + (0,)); o.putalpha(l); return o
