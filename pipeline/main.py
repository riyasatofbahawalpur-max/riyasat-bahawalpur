"""Riyasat Bahawalpur daily run: plan -> voice -> footage -> edit -> QA (+auto-fix) -> package -> deliver.

python -m pipeline.main                 # normal daily run
python -m pipeline.main --theme tareekh # force a theme
python -m pipeline.main --test          # local test: silent voice + footage from test_footage.json, no AI/delivery
"""
import math
import sys
import argparse, csv, datetime, importlib, json, os, re, shutil
from pathlib import Path
from . import config, plan, voice, footage, qa, deliver

C = config
render = importlib.import_module(f".{C.STYLE}", __package__)     # each city can have its own editing style


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "-", s or "reel").strip("-").lower()
    return s[:40] or "reel"


def fmt(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def credits_md(script):
    lines, seen = ["CREATOR CREDITS — ask permission before posting", ""], {}
    for sc in script["scenes"]:
        for sh in sc.get("used", []):
            cr = sh["credit"]
            key = cr.get("url")
            seen.setdefault(key, {"cr": cr, "parts": []})
            if sh.get("orig"):                                    # which part of the creator's own video it is
                part = f"{fmt(sh['orig'][0])}–{fmt(math.ceil(sh['orig'][1]))}"
                if part not in seen[key]["parts"]:
                    seen[key]["parts"].append(part)
            elif sh["type"] == "video":
                seen[key]["parts"].append(f"{fmt(sh['t'])}–{fmt(sh['t'] + sh['dur'])}")
    for i, v in enumerate(seen.values(), 1):
        cr = v["cr"]
        parts = ", ".join(v["parts"]) or "photo"
        lines += [f"{i}. {cr.get('creator')} ({cr.get('platform')})", f"   {cr.get('url')}", f"   used: {parts}"]
        if cr.get("platform") == "wikimedia":
            lines += [f"   licence: {cr.get('license', '')} — free to use with credit, no message needed", ""]
            continue
        lines += ["   Message to send:",
                  "   " + C.PERMISSION.format(creator=cr.get("creator"), parts=parts, episode=script.get("episode", "")), ""]
    if script.get("pending_downloads"):
        lines += ["COULD NOT DOWNLOAD (grab with your downloader if needed):"]
        lines += [f" - {p['creator']}: {p['url']}" for p in script["pending_downloads"]]
    return "\n".join(lines), list(seen.values())


def post_date():
    """The day this reel is for: FOR_DATE (prepared days ahead) or today in Pakistan."""
    d = (os.getenv("FOR_DATE") or "").strip()
    return d or (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                 + datetime.timedelta(hours=5)).strftime("%Y-%m-%d")


def already_made(day):
    h = C.DATA / "history.json"
    return h.exists() and any(e.get("post_date") == day for e in json.loads(h.read_text()))


def run(theme=None, test=False):
    today = post_date()
    if os.getenv("SCHEDULED") == "1" and already_made(today):
        print(f"[main] the reel for {today} was already made ahead of time — nothing to do")
        return None
    if C.LOOK:                                    # a page on the shared base: its free photos and an earlier reading come first
        render.before(today)
    script = plan.get_script(theme, today)
    if C.LOOK:
        script["voice"] = render.cast(script, today)
    name = f"{today}_{slug(script.get('topic') or script.get('episode'))}"
    work = C.WORK / name
    outdir = C.OUT / name
    outdir.mkdir(parents=True, exist_ok=True)
    print(f"[main] episode: {script.get('episode')} -> {outdir}")

    voice.narrate(script["scenes"], work / "voice", C.GEMINI_VOICE or (script["voice"] if C.LOOK else C.THEME_VOICES.get(script.get("theme"))),
                  saved=footage.library_dir(script.get("topic", "")) if C.ONLY_APPROVED else None)

    who = footage.library_dir(script.get("topic", "")) / "voice_name.txt"
    if C.ONLY_RECORDED and who.exists():
        script["voice"] = who.read_text(encoding="utf-8").strip()
    if test:
        tf = json.loads((C.ROOT / "test_footage.json").read_text())
        for i, sc in enumerate(script["scenes"]):
            sc["shots"] = tf[i % len(tf)]
        script["pending_downloads"] = []
    else:
        footage.gather(script, work)

    if hasattr(render, "prepare"):
        script["post_date"] = today               # the style must differ from the reels on the days beside it
        render.prepare(script)
    issues = []
    for sc in script["scenes"]:
        render.render_scene(sc, work / "render", issues)

    # ---- QA with one automatic fix round ----
    layout_issues = {sc["n"]: qa.layout(sc) for sc in script["scenes"]}
    vis = {} if test else qa.visual(script)
    fixed = []
    for sc in script["scenes"]:
        v = vis.get(sc["n"])
        if v and (v.get("footage_match") is False or v.get("clean") is False):
            usable = [s for s in sc["shots"] if s.get("type") in ("video", "image")]
            if len(usable) > 1 and "cuts" not in sc:          # with "cuts" each picture belongs to a word, so it stays and only the note is kept
                sc["shots"] = usable[1:]
                render.render_scene(sc, work / "render", issues)
                fixed.append(f"scene {sc['n']}: footage swapped ({v.get('notes', '')})")
    if fixed:
        vis = qa.visual(script)

    final = outdir / "reel.mp4"
    render.assemble(script, work / "render", final)
    tech = qa.technical(final)
    sheet = qa.contact_sheet(script, outdir / "preview_frames.jpg")

    problems = list(tech["issues"]) + issues
    for sc in script["scenes"]:
        problems += [f"scene {sc['n']}: {x}" for x in qa.shots(sc)]
    for n, li in layout_issues.items():
        problems += [f"scene {n}: {x}" for x in li]
    for n, v in vis.items():
        bad = [k for k in ("footage_match", "text_ok", "clean") if v.get(k) is False]
        if bad:
            problems.append(f"scene {n}: {', '.join(bad)} — {v.get('notes', '')}")
    heard = qa.words(script, work / "voice" / "vo_full.mp3") if (C.ONLY_RECORDED or C.LOOK) and not test and not os.getenv("SILENT_VOICE") else None
    if heard and heard.get("checked") and heard["same"] < .85:
        problems.append(f"the recording differs from the script ({heard['same']:.0%} the same)")
    qa_report = {"technical": tech, "fixed": fixed, "problems": problems, "visual": vis, **({"words": heard} if heard else {})}
    (outdir / "qa_report.json").write_text(json.dumps(qa_report, ensure_ascii=False, indent=1))
    summary = "PASS" if not problems else f"{len(problems)} note(s): " + " | ".join(problems[:4])

    vf = work / "voice" / "vo_full.mp3"
    if vf.exists():
        shutil.copy(vf, outdir / "voice_full.mp3")      # clean narration, handy for checks
        if C.ONLY_APPROVED:                              # put both next to the clips and the next edit needs no voice request
            (outdir / "voice.txt").write_text(voice.spoken(script["scenes"]), encoding="utf-8")
    (outdir / "caption.txt").write_text(script.get("caption", ""))
    cmd_text, sources = credits_md(script)
    (outdir / "credits.md").write_text(cmd_text + "\n\nFACT SOURCES:\n" + "\n".join(f"- {s}" for s in script.get("sources", [])))
    (outdir / "script.json").write_text(json.dumps(
        {k: v for k, v in script.items() if k != "_queue_file"}, ensure_ascii=False, indent=1, default=str))

    # ---- bookkeeping ----
    if C.CREDITS_LOG:
        cpath = C.DATA / "credits.csv"
        new = not cpath.exists()
        with open(cpath, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["date", "episode", "creator", "platform", "url", "status"])
            for s in sources:
                cr = s["cr"]
                w.writerow([today, script.get("episode"), cr.get("creator"), cr.get("platform"), cr.get("url"),
                            "free licence" if cr.get("platform") == "wikimedia" else "permission pending"])
    if not test and os.getenv("DRAFT") != "1":            # a draft can be made again: nothing is ticked off or sent
        plan.save_history({"date": today, "post_date": today,
                           "made": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "topic": script.get("topic"), "episode": script.get("episode"),
                           "theme": script.get("theme"), "format": script.get("format"),
                           **{k: script[k] for k in ("style", "voice", "bed", "effects") if script.get(k)}})
        if script.get("_queue_file"):
            q = Path(script["_queue_file"])
            shutil.move(str(q), str(C.DONE / q.name))
        deliver.send(outdir, script, summary)
    print(f"[main] done: {final}  QA: {summary}")
    return outdir


def run_scout():
    """Collect footage candidates for queued scripts and publish them for approval. FOR_DATE may hold several dates, and
    PICK several scripts ("ghanta-ghar,blue-pottery"), so one run looks for a whole week's clips."""
    picks = [p.strip() for p in os.getenv("PICK", "").split(",") if p.strip()] or [""]
    for day in post_date().split(","):
        found = 0
        for p in picks:
            os.environ["PICK"] = p
            queued = plan.queued_for(day.strip())
            if not queued:
                print(f"[scout] nothing in the queue to scout for {p or day}", flush=True)
                continue
            script = json.loads(queued[0].read_text())
            name = f"scout_{slug(script.get('topic') or script.get('episode'))}"
            footage.scout(script, C.WORK / name, C.OUT / name)
            found += 1
        if not found:
            raise SystemExit(f"[scout] nothing in content/queue to scout for {day}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--theme")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--scout", action="store_true")
    ap.add_argument("--voices", action="store_true")
    a = ap.parse_args()
    if a.voices:
        voice.samples(C.OUT / "voice_samples")
        raise SystemExit(0)
    if a.test:
        os.environ["SILENT_VOICE"] = "1"
    if a.scout:
        run_scout()
    else:
        run(a.theme, a.test)
    # leave right away: a stuck background request must never keep the job alive after the reel is done
    sys.stdout.flush()
    os._exit(0)
