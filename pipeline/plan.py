import re
"""Decide today's reel and write its script (or take one waiting in content/queue)."""
import json, datetime, os, random
from . import config, research, gemini, places

HISTORY = config.DATA / "history.json"


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def save_history(entry):
    h = load_history()
    h.append(entry)
    HISTORY.write_text(json.dumps(h, ensure_ascii=False, indent=1))


def today_pk():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5)


# The pages owner's rule of January 2, 2027, for every page on the shared base (not for Bahawalpur and Multan)
PAGES_RULES = """
THE STORY IS EXPLAINED TO ITS END. This matters as much as the hook:
- The surprising fact is only the door. Before the reel ends the viewer knows WHY it is so, and WHAT IT HAS TO DO WITH THEM: their food, language, home, work, weather, family or city.
- The last line is never a bare number, distance, rank or name. "Tashkent is nearer than Karachi" stops too early; "that is why they say bazaar and kitab there too" is an end.
- The meaning comes from the SOURCES or follows plainly from them. Never invent one, never preach, never thank or order the viewer. If the sources give no such meaning, return {"skip": true, "reason": "no meaning for the viewer"}.
- Also return "meaning": one plain English sentence, what the viewer takes home.
""" if config.STYLE.startswith("pages.") else ""

SCRIPT_RULES = f"""
You write short vertical-video (Reels/TikTok/Shorts) scripts for "{config.PAGE_NAME}", a page about the city of {config.CITY_NAME}, Pakistan.
Voice: warm, proud, simple Urdu ({config.FLAVOUR}). Never tabloid, never "breaking news" style.
Length: 35–50 seconds of narration in total, 6–8 scenes, each scene 1–2 short sentences.
STORY RULES (these matter most):
- Scene 1 opens a curiosity loop in under 3 seconds: the most UNEXPECTED concrete fact in the sources, stated plainly in under 10 words (e.g. "In the Nawabs' time, a lift ran in this palace"), so people think "wait, what?". Not a date, not praise. If the sources hold no real surprise, use a question or contradiction instead; never exaggerate one. Never start with "Assalam o Alaikum", "aaj hum", or the place name alone.
- Hold the answer back; reveal it near the end. One idea per line, short spoken sentences, like telling a friend, not reading a book.
- Make numbers feel real (compare to today, to a person, to time).
- NO call to action of any kind: no "comment karein", "follow karein", "kya aap gaye hain", no questions to the audience at the end.
- The last line lands the story with a punch AND connects back to the first line, so the reel loops seamlessly when it replays.
- Use the FORMAT given below.
Only state facts that appear in the SOURCES below. If a fact is not in the sources, leave it out. Never invent numbers, dates, prices or names.
For food, places and culture you MAY describe general, widely known sights, tastes and atmosphere (e.g. busy evening streets, sweet smell of halwa, colourful khussas) without specific claims — the real footage carries these scenes.
Only skip if the sources show nothing at all connecting the topic to {config.CITY_NAME}.
Never touch: {", ".join(config.BLOCKED_TOPICS)}. If the topic would need these, return {{"skip": true, "reason": "..."}}.
"on_screen" is 2–5 words of Urdu shown big on screen. Use Urdu digits (۱۸۷۲) and Urdu words only, no English letters.
"visual" describes in English exactly what real footage this scene needs (e.g. "interior of Noor Mahal durbar hall with chandeliers").
"search_queries": 2–3 English YouTube search queries likely to find real footage of that exact place/thing in {config.CITY_NAME}.
"instagram_hashtags": 2–3 hashtags (no #) likely to have reels of the place.
Caption: Urdu first line hook, one line of Roman Urdu, then hashtags including {config.HASHTAGS}. No call to action in the caption either.
Return ONLY JSON:
{{"episode": str, "theme": str, "scenes": [{{"n": int, "vo": str, "on_screen": str, "visual": str, "search_queries": [str], "instagram_hashtags": [str]}}],
 "caption": str, "sources": [str]}}
""" + PAGES_RULES + config.EXTRA_RULES


BUSINESS_RULES = """
BUSINESS RULES (this reel is about a real business):
- This is not an advert. Tell what the place is and what ordinary customers say about it on Google.
- Never say "best", "number one" or "sab se behtareen" as the page's own claim. Say what the reviews show, e.g. "Google par hazaron logon ki rating 4.5".
- Ignore claims by the business itself, promoters and influencers. No phone numbers, deals, discounts or invitations to visit.
- Never say anything negative about this or any other business.
"""


FORMATS = {
    "story_loop": "A story told in order with a twist at the end; the final line echoes the opening line.",
    "walls_talk": "First person: the place itself narrates ('Mujhe ... ne banaya tha'). Emotional, intimate.",
    "pov": "POV: the viewer is a person in that moment of history ('Aap 1875 mein ... hain'). Present tense, immersive.",
    "myth_truth": "Starts with what everyone believes, then what the sources really say. Respectful, never mocking.",
    "three_secrets": "'3 baatein jo ... ke baare mein koi nahi batata' — three surprising facts, building to the best one.",
    "then_now": "Contrast: how it was then vs how it is today, line by line, ending on what stayed the same.",
    "numbers": "The story told through 4-5 striking numbers, each made relatable.",
}


def pick_format():
    """Rotate formats: use the one not used for the longest time."""
    hist = [h.get("format") for h in load_history()]
    for f in FORMATS:
        if f not in hist:
            return f
    return min(FORMATS, key=lambda f: max(i for i, x in enumerate(hist) if x == f))


def pick_topic(theme):
    topics = json.loads(config.TOPICS.read_text())
    used = {h.get("topic") for h in load_history()}
    pool = [t for t in topics.get(theme, []) if t not in used] or topics.get(theme, [])
    return random.choice(pool)


def write_news_script():
    items = research.google_news(config.CITY_NAME) + research.app_news()
    if not items:
        return None
    listing = "\n".join(f"{i}. {x['title']} ({x.get('source','')})" for i, x in enumerate(items))
    choice = gemini.ask_json(
        f"From these {config.CITY_NAME} news headlines, pick the ONE story most useful/interesting for ordinary "
        f"people of {config.CITY_NAME} (civic works, transport, weather, education, events, prices). "
        f"Reject anything about: {', '.join(config.BLOCKED_TOPICS)}. "
        'Return JSON {"index": int} or {"index": -1} if none qualify.\n\n' + listing)
    idx = choice.get("index", -1)
    if idx is None or idx < 0 or idx >= len(items):
        return None
    story = items[idx]
    body = research.page_text(story["link"])
    sources = f"HEADLINE: {story['title']}\nSOURCE: {story.get('source')}\nLINK: {story['link']}\nTEXT: {body}"
    fmt = "story_loop"
    s = gemini.ask_json(SCRIPT_RULES + f"\nTHEME: khabar (local news explained simply)\nFORMAT: {fmt} — {FORMATS[fmt]}\n\nSOURCES:\n" + sources)
    s["format"] = fmt
    s["topic"] = story["title"]
    return s


def write_topic_script(theme):
    topic = pick_topic(theme)
    src = f"TOPIC: {topic}\n\n" + research.gather_sources(topic)
    fmt = pick_format()
    s = gemini.ask_json(SCRIPT_RULES + f"\nTHEME: {theme}\nFORMAT: {fmt} — {FORMATS[fmt]}\n\nSOURCES:\n{src}")
    s["format"] = fmt
    s["topic"] = topic
    s["episode"] = f"{theme.replace('_', ' ').title()} — {topic}"
    return s


def write_business_script(theme):
    """Modern Bahawalpur without Claude: only a place that passed the Google review check, never a random one."""
    used = {h.get("topic") for h in load_history()}
    pool = [b for b in places.approved(theme) if b["name"] not in used]
    if not pool:
        return {"skip": True, "reason": "no unused business has passed the Google review check"}
    b = max(pool, key=lambda b: places.weighted(b["rating"], b["reviews"]))
    fmt = pick_format()
    src = (f"TOPIC: {b['name']} ({b['category']}), {b['address']}\n"
           f"GOOGLE BUSINESS PROFILE, checked {b['checked']}: {b['rating']} stars from {b['reviews']} reviews.\n"
           "WHAT RECENT GOOGLE REVIEWS SAY (opinions; paraphrase, never quote or name anyone):\n- "
           + "\n- ".join(b["people_say"]) + "\n\n" + research.gather_sources(b["name"]))
    s = gemini.ask_json(SCRIPT_RULES + BUSINESS_RULES + f"\nTHEME: {theme}\nFORMAT: {fmt} — {FORMATS[fmt]}\n\nSOURCES:\n{src}")
    s["format"], s["topic"] = fmt, b["name"]
    s["episode"] = f"Modern Bahawalpur — {b['name']}"
    return s


def share_day(theme):
    """History and city pride share Wednesday: the one made longer ago goes next."""
    group = config.ALTERNATE.get(theme)
    if not group:
        return theme
    hist = [h.get("theme") for h in load_history()]
    return min(group, key=lambda t: max((i for i, x in enumerate(hist) if x == t), default=-1))


def queued_for(post_date):
    """Queue files: 'YYYY-MM-DD_name.json' is only for that posting date; undated files are used first-come."""
    files = sorted(config.QUEUE.glob("*.json")) if config.QUEUE.exists() else []
    if config.LOOK:                                       # "hold": why this script has to wait, e.g. until Zee has read it
        files = [f for f in files if not json.loads(f.read_text(encoding="utf-8")).get("hold")]
        if os.getenv("DRAFT") == "1":                     # short private samples can only be made as a draft
            files += sorted((config.QUEUE.parent / "samples").glob("*.json"))
    dated = [f for f in files if f.name.startswith(post_date + "_")]
    undated = [f for f in files if not re.match(r"\d{4}-\d{2}-\d{2}_", f.name)]
    pick = os.getenv("PICK", "").strip()                  # run one queued script by (part of) its file name
    return [f for f in files if pick in f.name] if pick else dated + undated


def get_script(theme_override=None, post_date=None):
    post_date = post_date or today_pk().strftime("%Y-%m-%d")
    # 1. A script prepared for this date (or an undated one) goes first
    queued = queued_for(post_date)
    if config.ONLY_APPROVED:                                  # the first script whose clips are approved goes next
        from . import footage
        ready = [q for q in queued if (footage.library_dir(json.loads(q.read_text())["topic"]) / "library.json").exists()]
        if queued and not ready:
            raise SystemExit("[plan] STOPPED: scripts are queued, but none has approved footage yet.")
        queued = ready
    if queued:
        f = queued[0]
        s = json.loads(f.read_text())
        s["_queue_file"] = str(f)
        s.setdefault("topic", s.get("episode"))
        print(f"[plan] using queued script {f.name}")
        return s
    if config.ONLY_APPROVED:
        raise SystemExit(f"[plan] STOPPED: no script is queued for {post_date}, and this page never invents one.")
    day = datetime.datetime.strptime(post_date, "%Y-%m-%d")
    theme = theme_override or share_day(config.THEMES[day.weekday()])
    print(f"[plan] theme today: {theme}")
    # try today's theme twice, then fall back to themes with rich sources, so a day is never skipped
    order = [theme, theme, "sair", "tareekh", "tareekh"]
    for th in order:
        try:
            if th == "khabar":
                s = write_news_script()
            elif th in config.BUSINESS_THEMES:
                s = write_business_script(th)
            else:
                s = write_topic_script(th)
        except Exception as e:
            print("[plan] error:", e)
            s = None
        if s and not s.get("skip") and s.get("scenes"):
            s.setdefault("theme", th)
            return s
        print(f"[plan] {th}: skipped ({(s or {}).get('reason')}), trying another")
    raise RuntimeError("Could not write a script today")
