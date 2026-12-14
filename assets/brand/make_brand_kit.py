"""Riyasat Bahawalpur brand kit generator."""
import math, io, os
import cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont

OUT = "/home/claude/riyasat/kit"
os.makedirs(OUT, exist_ok=True)
F = "/home/claude/riyasat/fonts/"

MAROON = (0x6B, 0x1F, 0x2A)
CREAM = (0xF3, 0xEB, 0xDD)
INK = (0x1B, 0x16, 0x16)
GOLD = (0xB0, 0x8D, 0x57)

def rgb(c):
    return tuple(v / 255 for v in c)

def font(name, size, wght=None):
    f = ImageFont.truetype(F + name, size, layout_engine=ImageFont.Layout.RAQM)
    if wght is not None:
        try:
            f.set_variation_by_axes([wght] if name != "Inter.ttf" else [14 if size < 40 else 32, wght])
        except Exception:
            pass
    return f

def draw_mark(ctx, cx, cy, s, color, lw):
    """Noor Mahal inspired mark: arch frame with central dome, drum and finial, two side chhatris.
    s = height of the arch frame."""
    ctx.set_source_rgb(*rgb(color))
    ctx.set_line_width(lw)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    w = s * 0.72
    left, right = cx - w / 2, cx + w / 2
    top, bottom = cy - s / 2, cy + s / 2
    # Arch frame (round arch)
    r = w / 2
    ctx.move_to(left, bottom)
    ctx.line_to(left, top + r)
    ctx.arc(cx, top + r, r, math.pi, 2 * math.pi)
    ctx.line_to(right, bottom)
    ctx.stroke()
    # Base line (plinth)
    base = bottom - s * 0.14
    ctx.move_to(left + w * 0.12, base)
    ctx.line_to(right - w * 0.12, base)
    ctx.stroke()
    # Central drum
    dw = w * 0.34
    drum_top = base - s * 0.16
    ctx.rectangle(cx - dw / 2, drum_top, dw, base - drum_top)
    ctx.stroke()
    # Doorway arch on drum
    dr = dw * 0.16
    ctx.move_to(cx - dr, base)
    ctx.line_to(cx - dr, base - (base - drum_top) * 0.45)
    ctx.arc(cx, base - (base - drum_top) * 0.45, dr, math.pi, 2 * math.pi)
    ctx.line_to(cx + dr, base)
    ctx.stroke()
    # Central dome (onion-ish via beziers)
    dh = s * 0.24
    dome_base_w = dw * 1.05
    ctx.move_to(cx - dome_base_w / 2, drum_top)
    ctx.curve_to(cx - dome_base_w * 0.75, drum_top - dh * 0.55,
                 cx - dome_base_w * 0.12, drum_top - dh * 0.75,
                 cx, drum_top - dh)
    ctx.curve_to(cx + dome_base_w * 0.12, drum_top - dh * 0.75,
                 cx + dome_base_w * 0.75, drum_top - dh * 0.55,
                 cx + dome_base_w / 2, drum_top)
    ctx.stroke()
    # Finial
    ft = drum_top - dh
    ctx.move_to(cx, ft)
    ctx.line_to(cx, ft - s * 0.06)
    ctx.stroke()
    ctx.arc(cx, ft - s * 0.035, lw * 0.9, 0, 2 * math.pi)
    ctx.fill()
    # Side chhatris
    for side in (-1, 1):
        sx = cx + side * w * 0.30
        cw = w * 0.13
        ct = base - s * 0.10
        ctx.move_to(sx - cw / 2, base)
        ctx.line_to(sx - cw / 2, ct)
        ctx.move_to(sx + cw / 2, base)
        ctx.line_to(sx + cw / 2, ct)
        ctx.stroke()
        ctx.move_to(sx - cw * 0.7, ct)
        ctx.line_to(sx + cw * 0.7, ct)
        ctx.stroke()
        ch = s * 0.08
        ctx.move_to(sx - cw * 0.55, ct)
        ctx.curve_to(sx - cw * 0.6, ct - ch * 0.7, sx - cw * 0.1, ct - ch * 0.8, sx, ct - ch)
        ctx.curve_to(sx + cw * 0.1, ct - ch * 0.8, sx + cw * 0.6, ct - ch * 0.7, sx + cw * 0.55, ct)
        ctx.stroke()
        ctx.move_to(sx, ct - ch)
        ctx.line_to(sx, ct - ch - s * 0.03)
        ctx.stroke()

def canvas(w, h, bg=None):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surf)
    if bg is not None:
        ctx.set_source_rgb(*rgb(bg))
        ctx.paint()
    return surf, ctx

def to_pil(surf):
    buf = io.BytesIO()
    surf.write_to_png(buf)
    buf.seek(0)
    return Image.open(buf).convert("RGBA")

def center_text(d, xy, text, f, fill, spacing_px=0, anchor="mm"):
    if spacing_px:
        # manual letter spacing for latin caps
        widths = [d.textlength(ch, font=f) for ch in text]
        total = sum(widths) + spacing_px * (len(text) - 1)
        x = xy[0] - total / 2
        for ch, cw in zip(text, widths):
            d.text((x, xy[1]), ch, font=f, fill=fill, anchor="lm")
            x += cw + spacing_px
    else:
        d.text(xy, text, font=f, fill=fill, anchor=anchor, direction=None)

URDU = "ریاست بہاولپور"

# 1. Mark alone, transparent, both colourways
for name, col in (("mark_maroon", MAROON), ("mark_cream", CREAM), ("mark_ink", INK)):
    surf, ctx = canvas(1200, 1200)
    draw_mark(ctx, 600, 620, 900, col, 26)
    to_pil(surf).save(f"{OUT}/{name}.png")

# 2. Profile picture (maroon disc look, square file)
surf, ctx = canvas(1080, 1080, MAROON)
draw_mark(ctx, 540, 560, 760, CREAM, 22)
to_pil(surf).convert("RGB").save(f"{OUT}/profile_picture.png")

# 3. Stacked logo on cream and on maroon
def stacked(bg, fg, accent, fname):
    W, H = 1600, 1600
    surf, ctx = canvas(W, H, bg)
    draw_mark(ctx, W / 2, 560, 620, fg, 16)
    img = to_pil(surf)
    d = ImageDraw.Draw(img)
    center_text(d, (W / 2, 1010), "RIYASAT", font("PlayfairDisplay.ttf", 150, 600), fg, spacing_px=14)
    d.line([(W / 2 - 330, 1110), (W / 2 + 330, 1110)], fill=accent, width=3)
    center_text(d, (W / 2, 1170), "BAHAWALPUR", font("Inter.ttf", 58, 500), fg, spacing_px=22)
    d.text((W / 2, 1330), URDU, font=font("NotoNastaliqUrdu.ttf", 92), fill=fg, anchor="mm")
    img.convert("RGB").save(f"{OUT}/{fname}.png")

stacked(CREAM, MAROON, GOLD, "logo_stacked_cream")
stacked(MAROON, CREAM, GOLD, "logo_stacked_maroon")

# 4. Horizontal logo (for video corner bug / banners), transparent
def horizontal(fg, fname):
    W, H = 1400, 360
    surf, ctx = canvas(W, H)
    draw_mark(ctx, 170, 185, 280, fg, 9)
    img = to_pil(surf)
    d = ImageDraw.Draw(img)
    d.text((330, 150), "RIYASAT", font=font("PlayfairDisplay.ttf", 118, 600), fill=fg, anchor="lm")
    d.text((336, 250), "B A H A W A L P U R", font=font("Inter.ttf", 44, 500), fill=fg, anchor="lm")
    img.save(f"{OUT}/{fname}.png")

horizontal(MAROON, "logo_horizontal_maroon")
horizontal(CREAM, "logo_horizontal_cream")

# 5. End card 1080x1920
surf, ctx = canvas(1080, 1920, MAROON)
draw_mark(ctx, 540, 700, 520, CREAM, 14)
img = to_pil(surf)
d = ImageDraw.Draw(img)
center_text(d, (540, 1060), "RIYASAT", font("PlayfairDisplay.ttf", 110, 600), CREAM, spacing_px=10)
d.line([(300, 1135), (780, 1135)], fill=GOLD, width=3)
center_text(d, (540, 1185), "BAHAWALPUR", font("Inter.ttf", 42, 500), CREAM, spacing_px=16)
d.text((540, 1380), "روز بہاولپور کی خبر کے لیے", font=font("NotoNastaliqUrdu.ttf", 64), fill=CREAM, anchor="mm")
d.text((540, 1580), "فالو کریں", font=font("NotoNastaliqUrdu.ttf", 80), fill=GOLD, anchor="mm")
d.text((540, 1760), "@riyasat.bahawalpur", font=font("Inter.ttf", 40, 500), fill=CREAM, anchor="mm")
img.convert("RGB").save(f"{OUT}/end_card.png")

# 6. Brand sheet
W, H = 2000, 1300
img = Image.new("RGB", (W, H), CREAM)
d = ImageDraw.Draw(img)
d.text((100, 110), "Riyasat Bahawalpur — Brand Kit", font=font("PlayfairDisplay.ttf", 72, 600), fill=INK, anchor="lm")
d.text((100, 180), "Nawabon ka shehr, har roz.", font=font("Inter.ttf", 34, 400), fill=INK, anchor="lm")
mark = Image.open(f"{OUT}/logo_stacked_maroon.png").resize((520, 520))
img.paste(mark, (100, 260))
mark2 = Image.open(f"{OUT}/logo_stacked_cream.png").resize((520, 520))
d.rectangle([660, 260, 1180, 780], outline=(220, 210, 195), width=2)
img.paste(mark2, (660, 260))
# colours
sw = [("Maroon", "#6B1F2A", MAROON), ("Cream", "#F3EBDD", CREAM), ("Ink", "#1B1616", INK), ("Gold line", "#B08D57", GOLD)]
for i, (n, hx, c) in enumerate(sw):
    x = 1280 + (i % 2) * 330
    y = 260 + (i // 2) * 270
    d.rectangle([x, y, x + 290, y + 170], fill=c, outline=(200, 190, 175), width=2)
    d.text((x, y + 200), f"{n}  {hx}", font=font("Inter.ttf", 28, 500), fill=INK, anchor="lm")
# typography
y0 = 880
d.text((100, y0), "Typography", font=font("Inter.ttf", 30, 600), fill=INK, anchor="lm")
d.text((100, y0 + 90), "Playfair Display — RIYASAT", font=font("PlayfairDisplay.ttf", 56, 600), fill=MAROON, anchor="lm")
d.text((100, y0 + 180), "Inter — numbers, labels, English text  1748 · 1872 · 35", font=font("Inter.ttf", 40, 500), fill=INK, anchor="lm")
d.text((1900, y0 + 300), "نوری نستعلیق — اردو سرخیاں اور کیپشن", font=font("NotoNastaliqUrdu.ttf", 64), fill=MAROON, anchor="rm")
d.text((100, H - 40), "Rule: one main colour per frame, no gradients, gold only as thin lines.", font=font("Inter.ttf", 26, 400), fill=(110, 100, 95), anchor="lm")
img.save(f"{OUT}/brand_sheet.png")
print("done", sorted(os.listdir(OUT)))
