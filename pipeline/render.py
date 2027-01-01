"""Edit the reel (v2): fast cuts with slow zooms, word-by-word Urdu subtitles, headline cards,
creator credits, generated music bed + timed sound effects, end card. Output 1080x1920 MP4."""
import math, random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont
from . import config, audio, sfx

C = config
URDU_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
SHOT_LEN = 2.3          # target seconds per shot (fast reel pacing)
_cmaps = {}


# ---------------- text helpers ----------------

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
    t = (text.translate(URDU_DIGITS).replace("→", "–").replace("->", "–")
         .replace(" · ", "، ").replace("·", "،"))
    have = cmap(C.FONT_URDU)
    missing = sorted({ch for ch in t if not ch.isspace() and ord(ch) not in have})
    if missing:
        issues.append(f"{where}: characters missing from Urdu font {missing} — removed")
        t = "".join(ch for ch in t if ch.isspace() or ord(ch) in have)
    return t


def _shadow(layer, radius=10, opacity=120, dy=6):
    a = layer.split()[-1].filter(ImageFilter.GaussianBlur(radius))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(a.point(lambda v: v * opacity // 255))
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(sh, (0, dy))
    out.alpha_composite(layer)
    return out


def blank():
    return Image.new("RGBA", (C.W, C.H), (0, 0, 0, 0))


# ---------------- layers ----------------

def logo_layer(boxes):
    img = blank()
    logo = Image.open(C.BRAND / "logo_horizontal_cream.png").convert("RGBA")
    logo = logo.resize((380, int(380 * logo.height / logo.width)), Image.LANCZOS)
    lx, ly = C.SAFE["left"], C.SAFE["top"]
    img.alpha_composite(logo, (lx, ly))
    boxes.append(("logo", (lx, ly, lx + logo.width, ly + logo.height)))
    return _shadow(img, 6, 140, 3)


def credit_layer(credit, boxes):
    img = blank()
    d = ImageDraw.Draw(img)
    label = ("Photo: " if credit.get("platform") == "wikimedia" else "Video: ") + str(credit.get("creator", ""))[:36]
    f = font(C.FONT_LATIN, 26, 500)
    tw = d.textlength(label, font=f)
    x1 = C.SAFE["right"]
    x0, y0 = int(x1 - tw - 28), C.SAFE["top"] + 10
    d.rectangle([x0, y0, x1, y0 + 46], fill=C.INK + (170,))
    d.text((x0 + 14, y0 + 23), label, font=f, fill=C.CREAM, anchor="lm")
    boxes.append(("credit", (x0, y0, x1, y0 + 46)))
    return img


def headline_layer(text, card, boxes, issues, n):
    img = blank()
    d = ImageDraw.Draw(img)
    head = prep_urdu(text, issues, f"scene {n} headline")
    if not head:
        return None
    size = 120 if card else 92
    max_w = C.SAFE["right"] - C.SAFE["left"] - 60
    f = font(C.FONT_URDU, size)
    while d.textlength(head, font=f) > max_w - 60 and size > 50:
        size -= 4
        f = font(C.FONT_URDU, size)
    tw = d.textlength(head, font=f)
    lh = int(size * 1.9)
    cx = (C.SAFE["left"] + C.SAFE["right"]) // 2
    cy = 900 if card else 520
    bw, bh = tw + 80, lh
    x0, y0 = int(cx - bw / 2), int(cy - bh / 2)
    hl = blank()
    hd = ImageDraw.Draw(hl)
    if not card:
        hd.rectangle([x0, y0, x0 + bw, y0 + bh], fill=C.MAROON + (235,))
        hd.rectangle([x0, y0 + bh - 6, x0 + bw, y0 + bh], fill=C.GOLD + (255,))
    else:
        hd.line([(cx - tw / 2, y0 + bh + 6), (cx + tw / 2, y0 + bh + 6)], fill=C.GOLD + (255,), width=4)
    hd.text((cx, y0 + bh / 2), head, font=f, fill=C.CREAM, anchor="mm")
    boxes.append(("headline", (x0, y0, x0 + bw, y0 + bh + 10)))
    return _shadow(hl, 14, 120, 8)


def karaoke_layers(words_line, boxes, issues, n):
    """One image per word: the whole line, with the spoken word in gold (Urdu, right-to-left)."""
    f = font(C.FONT_URDU, 58)
    probe = ImageDraw.Draw(blank())
    toks = [prep_urdu(w["text"], issues, f"scene {n} subtitle") for w in words_line]
    widths = [probe.textlength(t, font=f) for t in toks]
    space = probe.textlength(" ", font=f) * 1.1
    total = sum(widths) + space * (len(toks) - 1)
    cx = (C.SAFE["left"] + C.SAFE["right"]) // 2
    y_mid = C.SAFE["bottom"] - 95
    pad_x, bh = 34, 128
    x0, x1 = int(cx - total / 2 - pad_x), int(cx + total / 2 + pad_x)
    y0, y1 = int(y_mid - bh / 2), int(y_mid + bh / 2)
    boxes.append(("subtitle", (x0, y0, x1, y1)))
    out = []
    for active in range(len(toks)):
        img = blank()
        d = ImageDraw.Draw(img)
        d.rectangle([x0, y0, x1, y1], fill=C.INK + (205,))
        x = cx + total / 2           # start at the right edge (RTL)
        for i, (t, w) in enumerate(zip(toks, widths)):
            col = C.GOLD if i == active else C.CREAM
            d.text((x - w / 2, y_mid), t, font=f, fill=col, anchor="mm")
            x -= w + space
        out.append(img)
    return out


def word_lines(scene, max_words=5):
    words = [w for w in (scene.get("words") or []) if w.get("text", "").strip()]
    if not words:
        ws = scene["vo"].split()
        step = scene["audio_dur"] / max(1, len(ws))
        words = [{"text": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(ws)]
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w["text"].endswith(("۔", "،", "؟", ".", ",", "?", "…")):
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    return lines


# ---------------- shots ----------------

SLOWEST = 1.5           # a short shot may be slowed this much before another one is added


def _room(shot):
    """Longest time this shot can stay on screen without freezing or running into the creator's next cut."""
    if shot["type"] != "video":
        return 1e9
    room = shot.get("src_dur", 1e9) - shot.get("t", 0) - 0.1
    if shot.get("len"):                        # "len" = seconds until the picture changes in the source
        return max(0.3, min(room, shot["len"])) * SLOWEST
    return max(0.3, room)


def plan_shots(scene, shot_len=None):
    """Split the scene into ~2.3s shots. No shot runs longer than its clip, so the picture never freezes and the
    creator's name always changes together with the picture. Clips are reused only when there aren't enough.
    The full-screen styles of the other pages ask for their own shot length, and get plan_even_shots()."""
    if shot_len:
        return plan_even_shots(scene, shot_len)
    usable = [s for s in scene["shots"] if s.get("type") in ("video", "image")]
    if not usable:
        return []
    n = max(1, math.ceil(scene["dur"] / SHOT_LEN - 0.25))
    seq = []
    while True:
        i = len(seq)
        base = dict(usable[i % len(usable)])
        rep = i // len(usable)
        if base["type"] == "video" and rep and not base.get("len"):      # later moment of the same clip
            later = base["t"] + rep * (SHOT_LEN + 0.6)
            if later + SHOT_LEN < base.get("src_dur", 1e9) - 0.2:
                base["t"] = later
        elif base["type"] == "video" and not base.get("len"):            # start earlier if the clip is about to end
            base["t"] = max(0.0, min(base["t"], base.get("src_dur", 1e9) - SHOT_LEN - 0.3))
        seq.append(base)
        if len(seq) >= n and (sum(map(_room, seq)) >= scene["dur"] or len(seq) >= 12):
            break
    left, todo = scene["dur"], sorted(seq, key=_room)
    for k, sh in enumerate(todo):              # shortest clips first; the longer ones share what is left
        sh["dur"] = min(_room(sh), left / (len(todo) - k))
        left -= sh["dur"]
    if left > 0.01:
        seq[-1]["dur"] += left
    for sh in seq:
        if sh.get("len"):
            sh["slow"] = min(SLOWEST, max(1.0, sh["dur"] / min(sh["len"], max(0.3, sh.get("src_dur", 1e9) - sh["t"] - 0.1))))
    return seq


def playable(shot):
    """Seconds of picture this shot can really give (photos never run out). Trusts the file, not the saved note."""
    if shot["type"] != "video":
        return float("inf")
    if shot["path"] not in _seconds:
        try:
            _seconds[shot["path"]] = sfx.media_seconds(shot["path"])
        except ValueError:                      # unreadable file: go by the saved length
            _seconds[shot["path"]] = shot.get("src_dur", 9999)
    return min(shot.get("src_dur", 9999), _seconds[shot["path"]])


_seconds = {}


def plan_even_shots(scene, shot_len=SHOT_LEN):
    """Split the scene into ~2.3s shots. Reuse a clip at a later moment if there aren't enough picks.
    Every shot's "dur" is what the clip can really show, so credits and cuts never drift apart."""
    usable = [s for s in scene["shots"] if s.get("type") in ("video", "image")]
    if not usable:
        return []
    n = max(1, math.ceil(scene["dur"] / shot_len - 0.25))
    d = scene["dur"] / n
    seq = []
    for i in range(n):
        base = dict(usable[i % len(usable)])
        rep = i // len(usable)
        if base["type"] == "video" and rep:
            base["t"] = base["t"] + rep * (d + 0.6)
            if base["t"] + d > base.get("src_dur", 1e9) - 0.2:
                base["t"] = max(0.0, base.get("src_dur", d) - d - 0.3)
        base["dur"] = d
        seq.append(base)
    if all(playable(s) >= s["dur"] + 0.2 for s in seq):
        return seq
    return _fit_short_clips(usable, scene["dur"], d)


def _fit_short_clips(usable, total, want):
    """Some clips are shorter than their turn: give each a share it can really fill, and bring in one more shot when
    they can't fill the scene together. Never a frozen picture, never a name over someone else's clip."""
    pool = [(s, min(want * 1.35, playable(s) - 0.2)) for s in usable]
    for least in (1.0, 0.5):                    # leave out clips that would only flash by, if others can carry it
        good = [p for p in pool if p[1] >= least]
        if good:
            break
    else:
        raise RuntimeError("every clip in this scene is shorter than 0.7 seconds")
    turns, have = [], 0.0
    while have < total:
        turns.append(good[len(turns) % len(good)])
        have += turns[-1][1]
    seq, seen = [], {}
    for s, room in turns:
        shot = dict(s, dur=room * total / have)
        if s["type"] == "video":
            t = seen.get(id(s), s["t"])         # a clip that comes round again goes on from where it stopped
            last = max(0.0, playable(s) - shot["dur"] - 0.2)
            shot["t"] = min(t, last) if t <= last + 0.3 or id(s) not in seen else 0.0
            seen[id(s)] = shot["t"] + shot["dur"]
        seq.append(shot)
    return seq


def _shot_filter(idx, shot, d, zoom_in):
    fx = min(1.0, max(0.0, shot.get("focus_x", 0.5)))
    z0, z1 = (1.0, 1.09) if zoom_in else (1.09, 1.0)
    zexpr = f"({z0}+({z1}-{z0})*t/{d:.3f})"
    rot = {90: "transpose=1,", 270: "transpose=2,", 180: "transpose=1,transpose=1,"}.get(int(shot.get("rotate") or 0), "")
    slow = f"setpts={shot['slow']:.3f}*PTS," if shot.get("slow", 1) > 1.01 else ""
    head = f"[{idx}:v]{slow}{rot}setsar=1,"
    band = shot.get("band")
    if band:                                   # keep only the picture band of a letterboxed video
        y0, y1 = float(band[0]), float(band[1])
        head += f"crop=iw:'trunc(ih*{y1 - y0:.3f}/2)*2':0:'trunc(ih*{y0:.3f})',"
    tail = (f"fps={C.FPS},trim=duration={d:.3f},setpts=PTS-STARTPTS,"
            f"scale=w='trunc({C.W}*{zexpr}/2)*2':h=-2:eval=frame,"
            f"crop={C.W}:{C.H}:'(iw-{C.W})/2':'(ih-{C.H})/2',setsar=1,"
            f"eq=contrast=1.05:saturation=1.02:brightness=0.01[v{idx}]")
    if shot.get("fit") == "blur":
        # whole landscape picture in the middle, over a blurred, darkened copy of itself
        # "zoom" makes that picture bigger and lets its left and right edges go
        wide = f"{int(C.W * float(shot.get('zoom') or 1) / 2) * 2}"
        return (head + f"split[bg{idx}][fg{idx}];"
                f"[bg{idx}]scale={C.W}:{C.H}:force_original_aspect_ratio=increase,crop={C.W}:{C.H},"
                f"boxblur=24:3,eq=brightness=-0.10:saturation=0.9[bgb{idx}];"
                f"[fg{idx}]scale={wide}:-2,crop={C.W}:ih:'(iw-ow)*{fx:.3f}':0,eq=brightness=0.04:contrast=1.12:saturation=1.15[fgs{idx}];"
                f"[bgb{idx}][fgs{idx}]overlay=0:'(H-h)/2',setsar=1," + tail)
    return (head +
            f"scale='if(gt(a,{C.W}/{C.H}),-2,{C.W})':'if(gt(a,{C.W}/{C.H}),{C.H},-2)',"
            f"crop={C.W}:{C.H}:'(iw-ow)*{fx:.3f}':'(ih-oh)/2',setsar=1," + tail)


def render_scene(scene, workdir, issues):
    workdir.mkdir(parents=True, exist_ok=True)
    n = scene["n"]
    scene["dur"] = round(scene["audio_dur"] + 0.25, 3)
    shots = plan_shots(scene)
    card = not shots
    scene["used"] = [{"credit": s["credit"], "type": s["type"], "t": s.get("t", 0), "dur": s["dur"] / s.get("slow", 1), "shown": s["dur"]} for s in shots]
    boxes = []

    overlays = []   # (png path, start, end, fade_in)
    lp = workdir / "logo.png"
    logo_layer(boxes).save(lp)
    overlays.append((lp, 0, scene["dur"], False))
    if scene.get("on_screen"):
        hl = headline_layer(scene["on_screen"], card, boxes, issues, n)
        if hl:
            hp = workdir / f"head_{n:02d}.png"
            hl.save(hp)
            overlays.append((hp, 0.05, scene["dur"], True))
    t0 = 0.0
    last_credit = None
    for k, sh in enumerate(shots):
        cr = sh["credit"]
        key = cr.get("creator")
        if key != last_credit:
            cp = workdir / f"credit_{n:02d}_{k}.png"
            credit_layer(cr, boxes if k == 0 else []).save(cp)
            end = t0
            for sh2 in shots[k:]:
                if sh2["credit"].get("creator") != key:
                    break
                end += sh2["dur"]
            overlays.append((cp, t0, end + 0.05, False))
            last_credit = key
        t0 += sh["dur"]
    lines = word_lines(scene)
    for li, line in enumerate(lines):
        imgs = karaoke_layers(line, boxes if li == 0 else [], issues, n)
        line_end = lines[li + 1][0]["start"] if li + 1 < len(lines) else scene["dur"]
        for wi, (w, im) in enumerate(zip(line, imgs)):
            p = workdir / f"sub_{n:02d}_{li:02d}_{wi:02d}.png"
            im.save(p)
            start = w["start"]
            end = line[wi + 1]["start"] if wi + 1 < len(line) else line_end
            overlays.append((p, start, end, False))
    scene["boxes"] = boxes

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    filters, labels = [], []
    for i, sh in enumerate(shots):
        d = sh["dur"]
        if sh["type"] == "video":
            start = sh["t"]
            cmd += ["-ss", f"{start:.2f}", "-t", f"{d + 0.4:.2f}", "-i", sh["path"]]
        else:
            cmd += ["-loop", "1", "-framerate", str(C.FPS), "-t", f"{d + 0.4:.2f}", "-i", sh["path"]]
        filters.append(_shot_filter(i, sh, d, (n + i) % 2 == 0))
        labels.append(f"[v{i}]")
    if card:
        cmd += ["-f", "lavfi", "-t", f"{scene['dur']:.2f}",
                "-i", f"color=c=0x{'%02X%02X%02X' % C.MAROON}:s={C.W}x{C.H}:r={C.FPS}"]
        filters.append("[0:v]setsar=1[v0]")
        labels = ["[v0]"]
    k = len(labels)
    filters.append("".join(labels) + f"concat=n={k}:v=1:a=0,format=yuv420p[base]")
    last = "base"
    for j, (p, a, b, fade) in enumerate(overlays):
        idx = k + j
        cmd += ["-loop", "1", "-framerate", str(C.FPS), "-t", f"{scene['dur']:.2f}", "-i", str(p)]
        src = f"[{idx}:v]"
        if fade:
            filters.append(f"{src}format=rgba,fade=in:st={a:.2f}:d=0.3:alpha=1[f{j}]")
            src = f"[f{j}]"
        nxt = f"o{j}"
        filters.append(f"[{last}]{src}overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[{nxt}]")
        last = nxt
    ia = k + len(overlays)
    cmd += ["-i", scene["audio"]]
    filters.append(f"[{ia}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={scene['dur']:.3f}[a]")
    out = workdir / f"scene_{n:02d}.mp4"
    cmd += ["-filter_complex", ";".join(filters), "-map", f"[{last}]", "-map", "[a]",
            "-t", f"{scene['dur']:.3f}", "-r", str(C.FPS), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"scene {n} render failed: {r.stderr[-1500:]}")
    scene["file"] = str(out)
    return out


def end_card(workdir):
    out = workdir / "end_card.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(C.FPS),
                    "-t", str(C.END_CARD_SEC), "-i", str(C.BRAND / "end_card.png"), "-f", "lavfi",
                    "-t", str(C.END_CARD_SEC), "-i", "anullsrc=r=48000:cl=stereo", "-vf",
                    f"scale={C.W}:{C.H},setsar=1,fps={C.FPS},fade=in:st=0:d=0.25,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", str(out)], check=True)
    return out


def assemble(script, workdir, out_path, make_end=None, make_music=None, make_events=None):
    parts = [Path(s["file"]) for s in script["scenes"]] + [(make_end or end_card)(workdir)]
    lst = workdir / "concat.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    joined = workdir / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(joined)], check=True)
    durs = [sfx.media_seconds(s["file"]) for s in script["scenes"]]     # real lengths, so sounds land on the cuts
    total = sum(durs) + C.END_CARD_SEC
    cuts, t = [], 0.0
    for d in durs:
        t += d
        cuts.append(t)          # scene boundaries (last one = start of end card)
    music = sorted(C.MUSIC.glob("*.mp3")) + sorted(C.MUSIC.glob("*.m4a")) + sorted(C.MUSIC.glob("*.wav"))
    if music:
        track = random.choice(music)
    else:
        track = (make_music or audio.make_music)(workdir / "music.wav", total + 1.0, seed=sum(map(ord, script.get("episode", ""))))
    script["music"] = Path(track).name
    fx = workdir / "sfx.wav"
    fx_gain = 1.0
    if sfx.SOUNDS:
        script["sfx_used"] = sfx.track((make_events or sfx.reel_events)(script, durs), total, fx, sfx.loudness(joined))
    else:                       # sound kit missing: old generated whoosh on each cut
        one = audio.make_whoosh(workdir / "whoosh.wav")
        audio.repeat_at(one, [max(0, c - 0.22) for c in cuts], total, fx)
        fx_gain = 0.30
    af = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.28,afade=t=in:d=1.0,"
          f"afade=t=out:st={max(0, total - 1.6):.2f}:d=1.6,atrim=duration={total:.2f}[m];"
          f"[0:a]asplit=2[v1][v2];"
          f"[m][v1]sidechaincompress=threshold=0.03:ratio=5:attack=25:release=400[md];"
          f"[2:a]volume={fx_gain}[fx];"
          "[v2][md][fx]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    cmd = (["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-stream_loop", "-1", "-i", str(track)]
           + ["-i", str(fx), "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out_path)])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("final mix failed: " + r.stderr[-1200:])
    return out_path
