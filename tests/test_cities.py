"""python tests/test_cities.py - checks that each city stays itself, and that short clips never bring back late credits."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def bahawalpur():
    from pipeline import config, plan, voice, qa, footage, main
    assert config.STYLE == "render" and config.MAROON == (0x6B, 0x1F, 0x2A)
    assert "Riyasat Bahawalpur" in plan.SCRIPT_RULES and "from Bahawalpur" in voice.STYLE and "maroon" in qa.VISUAL_PROMPT
    assert "ultan Nagri" not in plan.SCRIPT_RULES + voice.STYLE + qa.VISUAL_PROMPT + footage.MATCH_PROMPT
    assert not footage._only_topic("Multan trip, Noor Mahal", "Derawar Fort")
    assert main.render.__name__.endswith(".render")


def multan():
    from pipeline import config, plan, voice, qa, footage, main, deliver
    text = plan.SCRIPT_RULES + voice.STYLE + qa.VISUAL_PROMPT + footage.DESCRIBE_PROMPT + footage.MATCH_PROMPT + config.PERMISSION
    assert "ahawalpur" not in text and "EXPLAINED TO ITS END" not in text
    assert footage._only_topic("Ghanta Ghar Multan at night", "Ghanta Ghar")
    assert not footage._only_topic("Ghanta Ghar Faisalabad", "Ghanta Ghar")
    assert not footage._only_topic("Noor Mahal Bahawalpur", "Ghanta Ghar")
    assert main.render.__name__.endswith("render_styles") and not (ROOT / "pipeline" / "render_tiles.py").exists()
    assert set(config.STYLES) == set(config.THEMES.values()) and config.BRAND_LOOK == "corner"            # Zee's pick, Jan 1 2027
    for f in sorted(config.QUEUE.glob("*.json")):
        s = json.loads(f.read_text())
        assert "ahawalpur" not in f.read_text() and "بہاولپور" not in f.read_text(), f.name
        assert "#MultanNagri" in s["caption"] and s["sources"] and 7 <= len(s["scenes"]) <= 9, f.name
        assert not re.search(r"follow|comment|فالو|کمنٹ", s["caption"] + "".join(x["vo"] for x in s["scenes"]), re.I), f.name


def styles():
    """The topic picks the editing style, never the same one twice in a row, and shrines never get fast cuts."""
    import datetime, itertools, random
    from pipeline import config, styles as st
    say = lambda theme, vo="", **k: {"topic": "x", "theme": theme, "scenes": [{"vo": vo, "on_screen": "", "visual": ""}], **k}
    pick = lambda s, h=(), day="2027-01-10": st.pick(s, list(h), day, config.STYLES)[0]
    used = lambda *a: [{"post_date": d, "style": s} for d, s in a]
    assert [pick(say(t)) for t in ("androon", "kal_aaj", "zaiqa", "sair")] == ["clean_film", "match_cuts", "fast_moves", "map_start"]
    # clips that can't carry a style: the next one that fits
    no = ("match_cuts", "map_start")
    assert st.pick(say("kal_aaj"), [], "2027-01-10", config.STYLES, no)[0] == "clean_film"
    assert st.pick(say("sair", sacred=True), used(("2027-01-09", "clean_film")), "2027-01-10", config.STYLES, no)[0] == "clean_film"
    assert not set(st.OLD) & (set(st.ALL) | {s for v in config.STYLES.values() for s in v})
    # two styles fit: the one not used for longest, and never used counts as longest
    both = say("tareekh", styles=["match_cuts", "clean_film"])
    assert pick(both) == "match_cuts"
    assert pick(both, used(("2027-01-02", "match_cuts"), ("2027-01-09", "map_start"))) == "clean_film"
    assert pick(both, used(("2027-01-02", "match_cuts"), ("2027-01-04", "clean_film"), ("2027-01-09", "map_start"))) == "match_cuts"
    # never twice in a row, also not next to a reel that is already made for the day after
    assert pick(say("zaiqa"), used(("2027-01-09", "fast_moves"))) != "fast_moves"
    assert pick(say("zaiqa"), used(("2027-01-11", "fast_moves"), ("2027-01-05", "clean_film"))) != "fast_moves"
    assert pick(say("zaiqa"), used(("2027-01-10", "fast_moves"), ("2027-01-09", "clean_film"))) == "fast_moves"      # the same day made again
    # shrines and graves, however the script puts it, and even when the script asks for something else
    for s in (say("zaiqa", "یہ مزار سات سو سال پرانا ہے"), say("zaiqa", topic="Shah Rukn-e-Alam"), say("zaiqa", sacred=True),
              say("zaiqa", styles=["fast_moves"], episode="The tomb of Shah Shams"), say("kal_aaj", "پرانی قبریں")):
        for h in ((), used(("2027-01-09", "clean_film")), used(("2027-01-09", "map_start"), ("2027-01-11", "clean_film"))):
            assert pick(s, h) in st.CALM and (not h or pick(s, h) != h[0]["style"]), (s, h)
    assert not st.is_sacred(say("zaiqa", "قبروں کا نہیں، حلوے کا ذکر".replace("قبروں کا نہیں، ", ""), topic="Sohan Halwa"))
    try:
        pick(say("zaiqa", styles=["tiles"]))
        raise AssertionError("an unapproved style was accepted")
    except ValueError:
        pass
    # half a year of daily reels: no two days in a row look the same, and all four styles get used
    days, r = [str(datetime.date(2027, 1, 1) + datetime.timedelta(d)) for d in range(180)], random.Random(1)
    for mixed in (False, True):                             # made day by day with some shrines, then a week at a time in any order
        h = []
        for week in range(0, 180, 7):
            for d in r.sample(days[week:week + 7], len(days[week:week + 7])) if mixed else days[week:week + 7]:
                s = say(config.THEMES[datetime.date.fromisoformat(d).weekday()], sacred=not mixed and r.random() < .2)
                h.append({"post_date": d, "style": pick(s, h, d), "sacred": s["sacred"]})
        row = [x["style"] for x in sorted(h, key=lambda x: x["post_date"])]
        assert all(a != b for a, b in itertools.pairwise(row)), "the same style twice in a row"
        assert all(x["style"] in st.CALM for x in h if x["sacred"])
        count = {s: row.count(s) for s in st.ALL}
        assert min(count.values()) >= 18, count
        print(count)
    for f in sorted(config.QUEUE.glob("*.json")):
        print(f"  {f.name}: {st.pick(json.loads(f.read_text()), [], '2027-01-10', config.STYLES)}")


def sounds():
    """Zee's voices, background sounds and effects take turns, fit the topic, and stay calm at shrines."""
    import datetime, random, wave
    import numpy as np
    from pipeline import config, sfx, voice
    from pipeline.styles import sounds as so, is_sacred, pick
    say = lambda theme, **k: {"topic": "x", "theme": theme, "scenes": [{"n": i, "vo": "ایک", "on_screen": "", "visual": ""} for i in range(1, 10)], **k}
    themes = set(config.THEMES.values()) | {"calm"}
    assert set(config.VOICES) == set(config.BEDS) == themes and set(config.EFFECTS) == themes | {"ends", "ends_calm"}
    names = lambda t: {n for v in t.values() for n in v}
    assert names(config.VOICES) == {"Nawaz", "Elaaf", "Zaviyar", "Reva"} and names(config.BEDS) == set(so.LOOP)
    picked = {k for k, v in sfx.CITY.items() if v["picked_by"] == "Zee"}
    assert len(picked) == 10 and picked <= names(config.EFFECTS) and names(config.EFFECTS) <= set(sfx.CITY)
    assert set(sfx.CITY) - names(config.EFFECTS) == {"clay_crack"}                  # only when a script asks for it by name
    loud = {"dholak_roll", "naqqara_hit", "glass_bangles", "copper_hammer", "ghungroo", "tonga_hooves"}
    assert not loud & set(config.EFFECTS["calm"] + config.EFFECTS["ends_calm"]) and "dholak_gali" not in config.BEDS["calm"]
    assert all((so.DIR / "effects" / f"{n}.mp3").exists() for n in sfx.CITY) and all((so.DIR / "beds" / f"{n}.mp3").exists() for n in so.LOOP)
    r, h, durs = random.Random(3), [], [5.0] * 9
    for d in range(120):
        day = str(datetime.date(2027, 1, 1) + datetime.timedelta(d))
        s = say(config.THEMES[(datetime.date(2027, 1, 1) + datetime.timedelta(d)).weekday()], sacred=r.random() < .2)
        style, calm = pick(s, h, day, config.STYLES)[0], is_sacred(s)
        s["voice"], s["bed"] = so.narrator(s, h, day, calm), so.bed(s, h, day, calm, style)
        ev = so.events(s, durs, ["swish-soft"], h, day, calm)
        assert all(sfx.resolve(n) for _, n, _ in ev) and not (calm and loud & {n for _, n, _ in ev})
        assert style != "fast_moves" or s["bed"] in so.ON_BEAT
        h.append({"post_date": day, "style": style, **{k: s[k] for k in ("voice", "bed", "effects")}, "calm": calm})
    for k in ("voice", "bed"):
        assert all(a[k] != b[k] for a, b in zip(h, h[1:])), f"the same {k} twice in a row"
        print(k, {n: sum(x[k] == n for x in h) for n in sorted({x[k] for x in h})})
    print("effects", {n: sum(n in x["effects"] for x in h) for n in sorted(sfx.CITY)})
    # every background sound runs a whole reel without a hole or a jump, and all are equally loud
    level = []
    for n in so.LOOP:
        p = so.play(n, Path(tempfile.mkdtemp()) / "b.wav", 62)
        with wave.open(str(p)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).mean(1) / 32768
        assert abs(len(x) / 48000 - 62) < .01
        rms = np.sqrt((x[:60 * 48000].reshape(-1, 48000) ** 2).mean(1))
        assert rms[1:].min() > .15 * np.median(rms), (n, rms.min(), np.median(rms))
        a, b, _ = so.LOOP[n]
        j = np.abs(np.diff(x))
        for at in (b, 2 * b - a):
            i = int(at * 48000)
            if i < len(j) - 4000:
                assert j[i - 200:i + 3200].max() <= j.max() * .999 or j[i - 200:i + 3200].max() < 3 * np.quantile(j, .9999), (n, at)
        level.append(round(20 * np.log10(np.sqrt((x ** 2).mean())), 1))
    assert max(level) - min(level) < 3, level
    print("beds", dict(zip(so.LOOP, level)))
    # without a recording the reel stops, no made voice stands in
    try:
        voice.narrate(say("hunar")["scenes"], Path(tempfile.mkdtemp()), saved=None)
        raise AssertionError("a reel was made without a recording")
    except RuntimeError as e:
        assert "recording" in str(e)


def pages():
    """The shared base: a page is only settings, its edits take turns, mosques stay calm, and held scripts are never made."""
    from pipeline import config, plan, voice, qa, main, sfx
    from pipeline.pages import brand, edits, reel, sounds
    from PIL import Image
    text = plan.SCRIPT_RULES + voice.STYLE + qa.VISUAL_PROMPT + config.PERMISSION
    assert "ahawalpur" not in text and "ultan" not in text and config.PAGE_NAME in text
    assert main.render is reel and config.ONLY_APPROVED and config.VOICE_ENGINE == "gemini"
    for n in ("corner_badge.png", "end_card.png", config.LOOK["symbol"]):
        assert (config.BRAND / n).exists(), n
    assert Image.open(config.BRAND / "end_card.png").size == (config.W, config.H)
    assert config.LOOK["title"] in brand.TITLES and common_letters(brand)
    names = {n for v in config.BEDS.values() for n in v}
    assert names <= set(sounds.BEDS) and "calm" in config.BEDS and all((sounds.DIR / "beds" / f"{n}.ogg").exists() for n in names)
    sign = config.LOOK["sound_sign"]
    assert {sign["title"], sign["answer"], *sign["end"]} <= set(sfx.CITY) and all((sounds.DIR / "effects" / f"{n}.mp3").exists() for n in sfx.CITY)
    day = lambda d: f"2027-02-{d:02d}"
    say = lambda **k: {"topic": "x", "theme": "none", "styles": ["asli_manzar", "aamne_saamne"], "scenes": [], **k}
    h = []
    for d in range(1, 21):                                                 # two edits that fit: they take turns
        h.append({"post_date": day(d), "style": reel.choose(say(), h, day(d))[0]})
    assert all(a["style"] != b["style"] for a, b in zip(h, h[1:]))
    assert reel.choose(say(topic="A mosque of salt"), h, day(22))[0] in config.SACRED_STYLES
    assert reel.choose(say(topic="Tomb of a saint", styles=["aamne_saamne"]), [], day(22))[0] in config.SACRED_STYLES
    try:
        reel.choose(say(styles=["not_there"]), [], day(22))
        raise AssertionError("an edit that isn't built was accepted")
    except SystemExit:
        pass
    h = []
    for d in range(1, 9):                                                  # the page's voices take turns
        script = say(post_date=day(d))
        os.environ.pop("GEMINI_VOICE", None)
        reel._history = lambda: h
        h.append({"post_date": day(d), "voice": reel.cast(script, day(d))})
    assert len({x["voice"] for x in h}) == len(config.VOICES["all"]) and all(a["voice"] != b["voice"] for a, b in zip(h, h[1:]))
    os.environ.pop("DRAFT", None)
    for f in sorted(config.QUEUE.glob("*.json")) + sorted((config.QUEUE.parent / "samples").glob("*.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        words = "".join(x["vo"] + (x.get("on_screen") or "") for x in s["scenes"])
        assert not re.search("[يك]", words) and not re.search(r"follow|comment|فالو|کمنٹ", s["caption"] + words, re.I), f.name
        assert s.get("sample") or (config.HASHTAGS.split()[0] in s["caption"] and s["sources"] and 7 <= len(s["scenes"]) <= 9), f.name
        for x in s["scenes"]:
            own = x.get("sfx") or []
            assert x.get("visual"), (f.name, x["n"], "says what the picture shows, for the check by eye")
            assert all(sfx.resolve(o) for o in ([own] if isinstance(own, str) else [o["sound"] for o in own]) if o != "none"), (f.name, x["n"])
            assert set(x.get("shots") or []) <= set(s.get("pictures") or {}), (f.name, x["n"])
        assert s.get("sample") or len(s.get("meaning", "")) > 20, (f.name, "says what the viewer takes home")
        if s.get("hold"):
            assert f not in plan.queued_for(f.name[:10]), f.name
    assert not any("samples" in str(f) for f in plan.queued_for("2027-01-11"))
    assert "EXPLAINED TO ITS END" in plan.SCRIPT_RULES


def page_edits():
    """Every edit gives full frames, its cuts are in order, and its sounds exist."""
    import cv2, tempfile
    import numpy as np
    from pathlib import Path
    from pipeline import config, sfx
    from pipeline.pages import edits, sky, solid, sounds
    d = Path(tempfile.mkdtemp())
    im = np.random.default_rng(1).integers(0, 255, (60, 90, 3), np.uint8)
    cv2.imwrite(str(d / "a.jpg"), cv2.resize(im, (1800, 1200)))
    shot = lambda **k: {"path": str(d / "a.jpg"), "type": "image", "credit": {"creator": "x", "license": "CC0", "platform": "wikimedia"}, "dur": 2, **k}
    for name in sorted(edits.BUILT):
        mod = __import__(f"pipeline.pages.edits.{name}", fromlist=["scene"])
        kinds = [{}] + ([{"ink": {"word": "نوری", "for": 1.0, "open": 1.4}}, {"shapes": ["ہم", "علم"]}] if name == "lafz_tasveer" else [])
        for more in kinds:
            sc = {"n": 2, "dur": 4.0, "work": "thread_pull", "shots": [shot(close=[[.3, .4, 1.6], [.6, .5, 2]]), shot()], "words": [], **more}
            shots, picture, close, _ = mod.scene(sc, {"first": False, "k": 1, "start": 3.1, "bed": "slow_drum_workshop", "boxes": [], "issues": [],
                                                      "mem": {"drawn": np.zeros((config.H, config.W, 3), np.uint8)}})
            assert shots[0]["a"] == 0 and shots[-1]["b"] == 120 and (name == "aamne_saamne" or all(a["b"] == b["a"] for a, b in zip(shots, shots[1:]))), name
            for f in (0, 3, 40, 119):
                fr = picture(f)
                assert fr.shape == (config.H, config.W, 3) and fr.dtype == np.uint8, name
            assert all(0 <= at < 4 and sfx.resolve(what) for at, what, *_ in getattr(picture, "taps", [])), name
            close()
            if name == "bante_dekho":                                      # every cut is on the drum
                beat = sounds.BEDS["slow_drum_workshop"]["beat"]
                assert all(abs((3.1 + s["a"] / 30) / beat - round((3.1 + s["a"] / 30) / beat)) < .05 for s in shots[1:])
    t = solid.Scene({"n": 1, "dur": 5.0, "graphic": {"open": .8}}, None, lambda sc, x: float(x))
    assert all(t.frame(f).shape == (config.H, config.W, 3) for f in (0, 40, 149))
    x, y = sky.spot((33.7, 73.06), 33.7, 73.06, 5)
    assert abs(x - sky.CX) < 1e-6 and abs(y - sky.CY) < 1e-6


def common_letters(brand):
    """The page's font can draw every Urdu letter and number we use."""
    return all(brand.common.clean(w, "page") == w for w in "آ ا ب پ ت ٹ ث ج چ ح خ د ڈ ذ ر ڑ ز ژ س ش ص ض ط ظ ع غ ف ق ک گ ل م ن ں و ہ ھ ء ی ے ئ ؤ ۓ ۰ ۱ ۲ ۳ ۴ ۵ ۶ ۷ ۸ ۹".split())


def short_clips():
    from pipeline import render, qa
    d = Path(tempfile.mkdtemp())

    def clip(name, sec):
        p = d / f"{name}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=s=108x192:r=30:d={sec}", str(p)], check=True)
        return {"type": "video", "path": str(p), "t": 0.5, "src_dur": 99, "credit": {"creator": "@" + name}}
    for secs, dur in (((1.3, 1.5), 6.0), ((0.9, 4.0), 5.2), ((1.3,), 4.4), ((2.0, 9.0, 1.2), 7.1), ((9.0, 9.0), 5.0)):
        shots = render.plan_shots({"dur": dur, "shots": [clip(f"c{int(s * 10)}{i}", s) for i, s in enumerate(secs)]}, render.SHOT_LEN)
        used = [{"dur": s["dur"], "room": render.playable(s)} for s in shots]
        assert not qa.shots({"used": used, "dur": dur}), (secs, dur, used)
        for s in shots:
            assert s["t"] + s["dur"] <= render.playable(s) - 0.19 or s["t"] == 0, (secs, s)
            assert s["dur"] >= 0.6, (secs, s["dur"])
    assert qa.shots({"used": [{"dur": 3, "room": 1.2}], "dur": 3})


def scene_cuts():
    """A scene that ends on a short pause (0.3 s) after longer pauses inside it is still cut at its own end."""
    from pipeline import voice
    scenes = [{"vo": "a" * 30 + "… " + "b" * 25 + "۔"}, {"vo": "c" * 28 + "… " + "d" * 9 + "… " + "e" * 9 + "۔"},
              {"vo": "f" * 32 + "… " + "g" * 18 + "۔"}]
    t, gaps = 0.0, []
    for size, quiet in ((30, .55), (25, .5), (28, .5), (9, .6), (9, .3), (32, .6), (18, 0)):
        t += size * 0.07
        if quiet:
            gaps.append((t, t + quiet))
            t += quiet
    assert voice._cuts_by_clause(scenes, lambda noise: gaps, t) == [gaps[1], gaps[4]]
    assert voice._cuts_by_clause(scenes, lambda noise: gaps[:3], t) is None


if __name__ == "__main__":
    if len(sys.argv) > 1:
        globals()[sys.argv[1]]()
        print("ok", sys.argv[1])
    else:
        for name, city in (("bahawalpur", ""), ("multan", "multan"), ("styles", "multan"), ("sounds", "multan"), ("short_clips", ""), ("scene_cuts", "multan"), ("pages", "pakistan"), ("page_edits", "pakistan")):
            subprocess.run([sys.executable, __file__, name], check=True, env={**os.environ, "CITY": city})
