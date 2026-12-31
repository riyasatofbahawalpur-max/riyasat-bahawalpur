"""Multan Nagri's four editing styles, and the rule that picks one for a topic.

clean_film  slow full-screen shots, natural colour, soft fades           fits everything; the main style
fast_moves  speed changes and quick camera moves on the beat             food, bazaars, city news
match_cuts  one shot turns into the next: same shape, same place         then and now, buildings; needs clips with "shape"
map_start   a satellite zoom to the spot, then only footage              places; needs map pictures beside the clips

All four fill the screen with the clip and share the page's brand (film.py). Zee kept them on Jan 1 2027 and dropped the four before
them (cinema, scrapbook, big_words, pointers): those files only stay so that a finished reel can be made again as it was.

The topic picks: a script names the styles that fit it in "styles", best first; without that its theme decides
(STYLES in city.json). The one not used for longest wins, never the same one as the reel before or after it, and a shrine
or a grave never gets fast_moves. A style the clips can't carry is left out. A new style needs a sample that Zee has approved first.
"""
import re

ALL = ("clean_film", "fast_moves", "match_cuts", "map_start")
OLD = ("cinema", "scrapbook", "big_words", "pointers")
CALM = ("clean_film", "match_cuts", "map_start")   # the only ones for shrines and graves: never fast cuts
NEXT = {"clean_film": ("map_start", "match_cuts"), "fast_moves": ("clean_film", "map_start"),         # closest in feeling, for when
        "match_cuts": ("clean_film", "map_start"), "map_start": ("clean_film", "match_cuts")}        # the topic's own was just used
SACRED = re.compile(r"shrine|mazaa?r|maqbara|\btombs?\b|\bgraves?\b|graveyard|dargah|mausoleum|rukn[- ]?e[- ]?alam|zakariy|shams tabr|"
                    r"مزار|مقبر|درگاہ|\bقبر|قبرستان|خانقاہ", re.I)


def is_sacred(script):
    """A script can say so itself ("sacred": true). Its own words count too, and one mention is enough."""
    if script.get("sacred") is True:
        return True
    text = " ".join([str(script.get(k) or "") for k in ("topic", "episode", "title", "caption")]
                    + [f"{s.get('vo', '')} {s.get('on_screen', '')} {s.get('visual', '')}" for s in script.get("scenes", [])])
    return bool(SACRED.search(text))


def pick(script, history, day, by_theme, cant=()):
    """(style, why). history: earlier reels with "post_date" and "style". day: the date this reel is for.
    cant: styles this reel's clips can't carry."""
    past = [h for h in history if h.get("style") in ALL and h.get("post_date") != day]
    before = sorted((h for h in past if h.get("post_date", "") < day), key=lambda h: h.get("post_date", ""))
    after = sorted((h for h in past if h.get("post_date", "") > day), key=lambda h: h.get("post_date", ""))
    beside = {h["style"] for h in before[-1:] + after[:1]}               # the reels posted just before and just after
    last = {h["style"]: h["post_date"] for h in before}                   # style -> when it was last used
    sacred = is_sacred(script)
    allowed = [s for s in (CALM if sacred else ALL) if s not in cant]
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
            why = "the clips can't carry the topic's own style" if set(asked) & set(cant) else "the topic's own style has fast cuts, and this is a shrine or a grave"
    if not pool:                                                          # every style that can be used sits right before or after this day
        pool = [s for s in allowed if s not in {h["style"] for h in before[-1:]}] or allowed
        why = "the styles this reel can use are in use around this day, so only the reel before it was checked"
    style = min(pool, key=lambda s: last.get(s, ""))                      # longest unused; the order given breaks a tie
    return style, why + (", a shrine or grave so no fast cuts" if sacred and "shrine" not in why else "")
