"""Multan Nagri's four editing styles, and the rule that picks one for a topic.

cinema     slow film shots in a dark frame, one big title, small captions   old city, havelis, shrines, quiet places
scrapbook  taped photos, torn paper, pen drawings, stop motion              then and now, history, memories
big_words  fast cuts on the beat, giant words with video inside             food, bazaars, city pride
pointers   the picture stops, circles and labels show what is what          crafts, buildings, how something is made

The topic picks: a script names the styles that fit it in "styles", best first; without that its theme decides
(STYLES in city.json). The one not used for longest wins, never the same one as the reel before or after it, and a shrine
or a grave only ever gets cinema or pointers. A new style needs a sample that Zee has approved first.
"""
import re

ALL = ("cinema", "scrapbook", "big_words", "pointers")
CALM = ("cinema", "pointers")                      # the only two for shrines and graves: never fast cuts
NEXT = {"cinema": ("pointers", "scrapbook"), "scrapbook": ("cinema", "pointers"),          # closest in feeling, for when the
        "big_words": ("pointers", "scrapbook"), "pointers": ("cinema", "scrapbook")}     # topic's own style was just used
SACRED = re.compile(r"shrine|mazaa?r|maqbara|\btombs?\b|\bgraves?\b|graveyard|dargah|mausoleum|rukn[- ]?e[- ]?alam|zakariy|shams tabr|"
                    r"مزار|مقبر|درگاہ|\bقبر|قبرستان|خانقاہ", re.I)


def is_sacred(script):
    """A script can say so itself ("sacred": true). Its own words count too, and one mention is enough."""
    if script.get("sacred") is True:
        return True
    text = " ".join([str(script.get(k) or "") for k in ("topic", "episode", "title", "caption")]
                    + [f"{s.get('vo', '')} {s.get('on_screen', '')} {s.get('visual', '')}" for s in script.get("scenes", [])])
    return bool(SACRED.search(text))


def pick(script, history, day, by_theme):
    """(style, why). history: earlier reels with "post_date" and "style". day: the date this reel is for."""
    past = [h for h in history if h.get("style") in ALL and h.get("post_date") != day]
    before = sorted((h for h in past if h.get("post_date", "") < day), key=lambda h: h.get("post_date", ""))
    after = sorted((h for h in past if h.get("post_date", "") > day), key=lambda h: h.get("post_date", ""))
    beside = {h["style"] for h in before[-1:] + after[:1]}               # the reels posted just before and just after
    last = {h["style"]: h["post_date"] for h in before}                   # style -> when it was last used
    sacred = is_sacred(script)
    allowed = [s for s in (CALM if sacred else ALL)]
    asked = script.get("styles") or by_theme.get(script.get("theme")) or list(ALL)
    asked = [asked] if isinstance(asked, str) else asked
    unknown = [s for s in asked if s not in ALL]
    if unknown:
        raise ValueError(f"unknown editing style {unknown}; the styles are {', '.join(ALL)}")
    fits = [s for s in asked if s in allowed]
    pool, why = [s for s in fits if s not in beside], "fits the topic"
    if not pool:                                                          # its own style was just used: the next best that is allowed
        free = [s for s in allowed if s not in beside]
        pool, why = [s for s in free if s in NEXT[asked[0]]] or free, "the topic's own style would come twice in a row"
        if not fits:
            why = "the topic's own style has fast cuts, and this is a shrine or a grave"
    if not pool:                                                          # only when both calm styles sit on either side of a shrine
        pool = [s for s in allowed if s not in {h["style"] for h in before[-1:]}]
        why = "both calm styles are in use around this day, so only the reel before it was checked"
    style = min(pool, key=lambda s: last.get(s, ""))                      # longest unused; the order given breaks a tie
    return style, why + (", a shrine or grave so no fast cuts" if sacred and "shrine" not in why else "")
