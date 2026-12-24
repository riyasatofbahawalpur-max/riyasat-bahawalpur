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
    assert "ahawalpur" not in text
    assert footage._only_topic("Ghanta Ghar Multan at night", "Ghanta Ghar")
    assert not footage._only_topic("Ghanta Ghar Faisalabad", "Ghanta Ghar")
    assert not footage._only_topic("Noor Mahal Bahawalpur", "Ghanta Ghar")
    assert main.render.__name__.endswith("render_tiles")
    for f in sorted(config.QUEUE.glob("*.json")):
        s = json.loads(f.read_text())
        assert "ahawalpur" not in f.read_text() and "بہاولپور" not in f.read_text(), f.name
        assert "#MultanNagri" in s["caption"] and s["sources"] and 7 <= len(s["scenes"]) <= 9, f.name
        assert not re.search(r"follow|comment|فالو|کمنٹ", s["caption"] + "".join(x["vo"] for x in s["scenes"]), re.I), f.name


def short_clips():
    from pipeline import render, qa
    d = Path(tempfile.mkdtemp())

    def clip(name, sec):
        p = d / f"{name}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=s=108x192:r=30:d={sec}", str(p)], check=True)
        return {"type": "video", "path": str(p), "t": 0.5, "src_dur": 99, "credit": {"creator": "@" + name}}
    for secs, dur in (((1.3, 1.5), 6.0), ((0.9, 4.0), 5.2), ((1.3,), 4.4), ((2.0, 9.0, 1.2), 7.1), ((9.0, 9.0), 5.0)):
        shots = render.plan_shots({"dur": dur, "shots": [clip(f"c{int(s * 10)}{i}", s) for i, s in enumerate(secs)]})
        used = [{"dur": s["dur"], "room": render.playable(s)} for s in shots]
        assert not qa.shots({"used": used, "dur": dur}), (secs, dur, used)
        for s in shots:
            assert s["t"] + s["dur"] <= render.playable(s) - 0.19 or s["t"] == 0, (secs, s)
            assert s["dur"] >= 0.6, (secs, s["dur"])
    assert qa.shots({"used": [{"dur": 3, "room": 1.2}], "dur": 3})


if __name__ == "__main__":
    if len(sys.argv) > 1:
        globals()[sys.argv[1]]()
        print("ok", sys.argv[1])
    else:
        for name, city in (("bahawalpur", ""), ("multan", "multan"), ("short_clips", "")):
            subprocess.run([sys.executable, __file__, name], check=True, env={**os.environ, "CITY": city})
