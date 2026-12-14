"""Edit the reel: real footage + Riyasat brand layers + Urdu subtitles + narration -> 1080x1920 MP4."""
import json, random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont
from . import config

C = config
URDU_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_cmaps = {}


def cmap(font_path):
    if font_path not in _cmaps:
        _cmaps[font_path] = set(TTFont(str(font_path)).getBestCmap().keys())
    return _cmaps[font_path]


def font(path, size, wght=None):
    f = ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)
    if wght:
        try:
            f.set_variation_by_axes([wght] if path != C.FONT_LATIN else [32, wght])
        except Exception:
            pass
    return f


def prep_urdu(text, issues, where):
    """Urdu digits + check every character exists in the Nastaliq font (QA)."""
    t = text.translate(URDU_DIGITS).replace("→", "–").replace("->", "–").replace(" · ", "، ").replace("·", "،")
    have = cmap(C.FONT_URDU)
    missing = sorted({ch for ch in t if not ch.isspace() and ord(ch) not in have})
    if missing:
        issues.append(f"{where}: characters missing from Urdu font {missing} — removed")
        t = "".join(ch for ch in t if ch.isspace() or ord(ch) in have)
    return t


def wrap(draw, text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=f) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _shadow(layer, radius=8, opacity=110):
    a = layer.split()[-1].filter(ImageFilter.GaussianBlur(radius))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(a.point(lambda v: v * opacity // 255))
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(sh, (0, 6))
    out.alpha_composite(layer)
    return out


def static_layer(scene, credit, card, boxes, issues):
    """Logo bug, credit and the on-screen headline (whole scene)."""
    img = Image.new("RGBA", (C.W, C.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    logo = Image.open(C.BRAND / "logo_horizontal_cream.png").convert("RGBA")
    logo = logo.resize((380, int(380 * logo.height / logo.width)), Image.LANCZOS)
    lx, ly = C.SAFE["left"], C.SAFE["top"]
    img.alpha_composite(_shadow(_pad(logo, img.size, (lx, ly))))
    boxes.append(("logo", (lx, ly, lx + logo.width, ly + logo.height)))


    head = prep_urdu(scene.get("on_screen", ""), issues, f"scene {scene['n']} headline")
    if head:
        size = 104 if card else 80
        max_w = C.SAFE["right"] - C.SAFE["left"] - 80
        f = font(C.FONT_URDU, size)
        while d.textlength(head, font=f) > max_w and size > 46:
            size -= 4
            f = font(C.FONT_URDU, size)
        lines = wrap(d, head, f, max_w)
        lh = int(size * 1.75)
        bw = max(d.textlength(l, font=f) for l in lines) + 70
        bh = lh * len(lines) + 30
        cx = (C.SAFE["left"] + C.SAFE["right"]) // 2
        cy = 880 if card else 470
        x0, y0 = int(cx - bw / 2), int(cy - bh / 2)
        hl = Image.new("RGBA", img.size, (0, 0, 0, 0))
        hd = ImageDraw.Draw(hl)
        if not card:
            hd.rectangle([x0, y0, x0 + bw, y0 + bh], fill=C.MAROON + (240,))
        hd.line([(x0 + 30, y0 + bh + 10), (x0 + bw - 30, y0 + bh + 10)], fill=C.GOLD + (255,), width=4)
        for i, l in enumerate(lines):
            hd.text((cx, y0 + 15 + lh * i + lh / 2), l, font=f, fill=C.CREAM, anchor="mm")
        img.alpha_composite(_shadow(hl, 10, 90) if not card else hl)
        boxes.append(("headline", (x0, y0, x0 + bw, y0 + bh + 14)))
    return img


def credit_layer(credit, boxes):
    img = Image.new("RGBA", (C.W, C.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    label = ("Photo: " if credit.get("platform") == "wikimedia" else "Video: ") + str(credit.get("creator", ""))[:38]
    f = font(C.FONT_LATIN, 28, 500)
    tw = d.textlength(label, font=f)
    x1 = C.SAFE["right"]
    x0, y0 = int(x1 - tw - 30), C.SAFE["top"] + 8
    d.rectangle([x0, y0, x1, y0 + 50], fill=C.INK + (190,))
    d.text((x0 + 15, y0 + 25), label, font=f, fill=C.CREAM, anchor="lm")
    boxes.append(("credit", (x0, y0, x1, y0 + 50)))
    return img


def _pad(im, size, pos):
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.alpha_composite(im, pos)
    return out


def subtitle_layer(text, boxes, issues, n):
    img = Image.new("RGBA", (C.W, C.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    t = prep_urdu(text, issues, f"scene {n} subtitle")
    f = font(C.FONT_URDU, 50)
    max_w = C.SAFE["right"] - C.SAFE["left"] - 60
    lines = wrap(d, t, f, max_w)[:2]
    lh = 92
    bw = max(d.textlength(l, font=f) for l in lines) + 56
    bh = lh * len(lines) + 24
    cx = (C.SAFE["left"] + C.SAFE["right"]) // 2
    y1 = C.SAFE["bottom"] - 20
    x0, y0 = int(cx - bw / 2), int(y1 - bh)
    d.rectangle([x0, y0, x0 + bw, y1], fill=C.INK + (200,))
    for i, l in enumerate(lines):
        d.text((cx, y0 + 12 + lh * i + lh / 2), l, font=f, fill=C.CREAM, anchor="mm")
    boxes.append(("subtitle", (x0, y0, x0 + bw, y1)))
    return img


def subtitle_chunks(scene, max_words=6):
    words = scene.get("words") or []
    if not words:
        ws = scene["vo"].split()
        step = scene["audio_dur"] / max(1, len(ws))
        words = [{"text": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(ws)]
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w["text"].endswith(("۔", "،", "؟", ".", ",", "?")):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    out = []
    for i, ch in enumerate(chunks):
        start = ch[0]["start"]
        end = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else scene["dur"]
        out.append({"text": " ".join(w["text"] for w in ch), "start": start, "end": end})
    return out


def _shot_filter(idx, shot, dur, direction):
    """Scale/crop a shot to 9:16 with a slow drift, centred on the subject."""
    fx = min(1.0, max(0.0, shot.get("focus_x", 0.5)))
    drift = 14 * direction
    return (f"[{idx}:v]setsar=1,"
            f"scale='if(gt(a,{C.W}/{C.H}),-2,{int(C.W * 1.1)})':'if(gt(a,{C.W}/{C.H}),{int(C.H * 1.1)},-2)',"
            f"crop={C.W}:{C.H}:'max(0,min(iw-ow,(iw-ow)*{fx:.3f}+{drift}*t))':'(ih-oh)/2',"
            f"setsar=1,eq=contrast=1.04:saturation=0.96,fps={C.FPS},trim=duration={dur:.3f},setpts=PTS-STARTPTS[v{idx}]")


def render_scene(scene, workdir, issues):
    workdir.mkdir(parents=True, exist_ok=True)
    n = scene["n"]
    scene["dur"] = round(scene["audio_dur"] + 0.35, 3)
    usable = [s for s in scene["shots"] if s.get("type") in ("video", "image")]
    want = 1 if scene["dur"] < 5.5 else (2 if scene["dur"] < 9.5 else 3)
    shots = usable[:want]
    card = not shots
    durs = [scene["dur"] / len(shots)] * len(shots) if shots else [scene["dur"]]
    scene["used"] = [{"credit": sh["credit"], "type": sh["type"], "t": sh.get("t", 0), "dur": d}
                     for sh, d in zip(shots, durs)]
    boxes = []
    static = static_layer(scene, None, card, boxes, issues)
    sp = workdir / f"static_{n:02d}.png"
    static.save(sp)
    subs = subtitle_chunks(scene)
    sub_paths = []
    for i, ch in enumerate(subs):
        p = workdir / f"sub_{n:02d}_{i:02d}.png"
        subtitle_layer(ch["text"], boxes if i == 0 else [], issues, n).save(p)
        sub_paths.append((p, ch))
    scene["boxes"] = boxes

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    filters, labels = [], []
    for i, (shot, d) in enumerate(zip(shots, durs)):
        if shot["type"] == "video":
            start = min(shot["t"], max(0, shot.get("src_dur", 9999) - d - 0.2))
            cmd += ["-ss", f"{start:.2f}", "-t", f"{d + 0.5:.2f}", "-i", shot["path"]]
        else:
            cmd += ["-loop", "1", "-t", f"{d + 0.5:.2f}", "-i", shot["path"]]
        filters.append(_shot_filter(i, shot, d, 1 if (n + i) % 2 else -1))
        labels.append(f"[v{i}]")
    if card:
        cmd += ["-f", "lavfi", "-t", f"{scene['dur']:.2f}",
                "-i", f"color=c=0x{'%02X%02X%02X' % C.MAROON}:s={C.W}x{C.H}:r={C.FPS}"]
        filters.append(f"[0:v]setsar=1[v0]")
        labels = ["[v0]"]
    k = len(labels)
    filters.append("".join(labels) + f"concat=n={k}:v=1:a=0,format=yuv420p[base]")
    i_static = k
    cmd += ["-loop", "1", "-t", f"{scene['dur']:.2f}", "-i", str(sp)]
    filters.append(f"[{i_static}:v]format=rgba,fade=in:st=0:d=0.35:alpha=1[st]")
    filters.append("[base][st]overlay=0:0[o0]")
    last = "o0"
    timed = []
    t0 = 0.0
    for k2, (sh, d) in enumerate(zip(shots, durs)):
        cp = workdir / f"credit_{n:02d}_{k2}.png"
        credit_layer(sh["credit"], boxes if k2 == 0 else []).save(cp)
        timed.append((cp, t0, t0 + d + (0.5 if k2 == len(shots) - 1 else 0)))
        t0 += d
    timed += [(p, ch["start"], ch["end"]) for p, ch in sub_paths]
    for j, (p, a, b) in enumerate(timed):
        idx = i_static + 1 + j
        cmd += ["-loop", "1", "-t", f"{scene['dur']:.2f}", "-i", str(p)]
        nxt = f"o{j + 1}"
        filters.append(f"[{last}][{idx}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[{nxt}]")
        last = nxt
    ia = i_static + 1 + len(timed)
    cmd += ["-i", scene["audio"]]
    filters.append(f"[{ia}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={scene['dur']:.3f}[a]")
    out = workdir / f"scene_{n:02d}.mp4"
    cmd += ["-filter_complex", ";".join(filters), "-map", f"[{last}]", "-map", "[a]",
            "-t", f"{scene['dur']:.3f}", "-r", str(C.FPS), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"scene {n} render failed: {r.stderr[-1500:]}")
    scene["file"] = str(out)
    return out


def end_card(workdir):
    out = workdir / "end_card.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", str(C.END_CARD_SEC),
                    "-i", str(C.BRAND / "end_card.png"), "-f", "lavfi", "-t", str(C.END_CARD_SEC),
                    "-i", "anullsrc=r=48000:cl=stereo", "-vf",
                    f"scale={C.W}:{C.H},setsar=1,fps={C.FPS},fade=in:st=0:d=0.3,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                    "-shortest", str(out)], check=True)
    return out


def assemble(script, workdir, out_path):
    parts = [Path(s["file"]) for s in script["scenes"]] + [end_card(workdir)]
    lst = workdir / "concat.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    joined = workdir / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(joined)], check=True)
    music = sorted(C.MUSIC.glob("*.mp3")) + sorted(C.MUSIC.glob("*.m4a"))
    if music:
        track = random.choice(music)
        script["music"] = track.name
        af = ("[1:a]volume=0.13,afade=t=in:d=1[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,"
              "loudnorm=I=-14:TP=-1.5:LRA=11[a]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-stream_loop", "-1", "-i", str(track),
               "-filter_complex", af, "-map", "0:v", "-map", "[a]"]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
               "-map", "0:v", "-map", "0:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)
    return out_path
