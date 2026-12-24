from mark import *
PALE = (0x9F, 0xD2, 0xDA)

def save(img, name, rgb=False):
    (img.convert("RGB") if rgb else img).save(f"{OUT}/{name}.png", optimize=True)

def flower(c, cx, cy, side, col, accent, lw):
    """One patterned tile for the cover edges."""
    h = side / 2
    c.set_line_join(1); c.set_line_width(lw)
    c.set_source_rgb(*[v / 255 for v in col]); c.rectangle(cx - h, cy - h, side, side); c.stroke()
    for k in range(4):
        c.save(); c.translate(cx, cy); c.rotate(k * math.pi / 2)
        c.set_source_rgb(*[v / 255 for v in col])
        c.move_to(0, 0); c.curve_to(h * .32, -h * .2, h * .26, -h * .5, 0, -h * .72)
        c.curve_to(-h * .26, -h * .5, -h * .32, -h * .2, 0, 0); c.stroke()
        c.set_source_rgb(*[v / 255 for v in accent])
        c.move_to(h * .16, -h * .16); c.curve_to(h * .3, -h * .5, h * .5, -h * .5, h * .5, -h * .5)
        c.curve_to(h * .5, -h * .3, h * .3, -h * .2, h * .16, -h * .16); c.stroke()
        c.arc(h, h, h * .36, math.pi, 1.5 * math.pi); c.stroke()
        c.restore()

# profile pictures: the picture itself is the square tile, sized for the round crop
for n, bg, fg in (("profile_picture", BLUE, WHITE), ("profile_picture_light", WHITE, BLUE)):
    s, c = canvas(1080, 1080, bg); gate(c, 540, 532, 720, fg, 24); save(pil(s), n, True)

# marks and logos on transparent
for n, fg, ac in (("blue", BLUE, TURQ), ("white", WHITE, PALE)):
    s, c = canvas(1200, 1200); tile(c, 600, 600, 1140, fg, ac, 22); gate(c, 600, 605, 780, fg, 26)
    save(pil(s), f"mark_{n}")
    s, c = canvas(1900, 620); tile(c, 310, 310, 570, fg, ac, 11); gate(c, 310, 313, 390, fg, 13)
    im = pil(s); d = ImageDraw.Draw(im)
    ink_text(im, (1245, 245), URDU, font("NotoNastaliqUrdu.ttf", 205), fg)
    spaced(ImageDraw.Draw(im), 1245, 520, "MULTAN NAGRI", font("Inter.ttf", 66, 600), fg, 22)
    save(im, f"logo_{n}")
    # corner logo for the reels: bolder lines so it holds at 300 px wide
    s, c = canvas(960, 300); gate(c, 150, 150, 250, fg, 12)
    im = pil(s); ink_text(im, (640, 150), URDU, font("NotoNastaliqUrdu.ttf", 122), fg); save(im, f"corner_{n}")

# Facebook cover: 851x360 at 2x. Phones show the middle 640 wide, computers the middle 315 tall
W, H = 1702, 720
s, c = canvas(W, H, WHITE)
t = 144
for r in range(5):
    for x in (t / 2, t * 1.5, W - t * 1.5, W - t / 2):
        flower(c, x, t / 2 + r * t, t, BLUE, TURQ, 3.2)
im = pil(s)
ink_text(im, (W / 2, 222), URDU, font("NotoNastaliqUrdu.ttf", 150), BLUE)
d = ImageDraw.Draw(im)
spaced(d, W / 2, 430, "MULTAN NAGRI", font("Inter.ttf", 48, 600), BLUE, 18)
d.line([(W / 2 - 60, 484), (W / 2 + 60, 484)], fill=TURQ, width=4)
ink_text(im, (W / 2, 562), TAG, font("NotoNastaliqUrdu.ttf", 62), INK)
save(im, "facebook_cover", True)

# reel end card
s, c = canvas(1080, 1920, WHITE)
tile(c, 540, 590, 620, BLUE, TURQ, 12); gate(c, 540, 595, 425, BLUE, 14)
for i in range(6):
    flower(c, 90 + i * 180, 1920 - 90, 180, BLUE, TURQ, 3.2)
im = pil(s)
ink_text(im, (540, 1150), URDU, font("NotoNastaliqUrdu.ttf", 150), BLUE)
d = ImageDraw.Draw(im)
d.line([(480, 1345), (600, 1345)], fill=TURQ, width=4)
ink_text(im, (540, 1440), TAG, font("NotoNastaliqUrdu.ttf", 68), INK)
d.text((540, 1590), HANDLE, font=font("Inter.ttf", 44, 600), fill=BLUE, anchor="mm")
save(im, "end_card", True)
