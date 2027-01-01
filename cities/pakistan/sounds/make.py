"""Poora Pakistan's own sounds: low strings and a slow drum underneath, the pin's tap, one deep hit, and small story sounds.
Run from the repository: python -m cities.pakistan.sounds.make   (numpy and ffmpeg only)"""
from pathlib import Path
from pipeline.pages.synth import *

HERE = Path(__file__).resolve().parent
ROUND = 40.0


# ---------- what plays underneath ----------
def _strings(chords, each, gain=1.0, dark=6.0, wet=.35):
    m = Mix(each * len(chords), circle=True)
    for i, notes in enumerate(chords):
        for j, n in enumerate(notes):
            m.add(bowed(n, each + 1.3, dark=dark), i * each, gain * (1 if j == 0 else .62), 0, wet)
    return m


def low_strings_dusk():
    """Low strings at evening, a slow drum far behind."""
    m = _strings([(38, 45, 53), (38, 46, 53), (36, 43, 55), (33, 45, 52), (38, 45, 57), (34, 46, 53), (36, 43, 52), (38, 45, 53)], 5.0)
    for at, n in ((3.2, 69), (8.4, 70), (13.1, 67), (18.3, 64), (23.2, 69), (28.1, 65), (33.3, 67), (37.4, 65)):
        m.add(bowed(n, 2.6, 2, 3.5, .7, 1.2), at, .16, .25, .6)
    for i in range(16):
        m.add(drum(54), i * 2.5, .5 if i % 2 == 0 else .26, 0, .3)
    return m.done(2.2)


def low_strings_stone():
    """Low strings in a stone hall, no drum: for mines, mosques and old walls."""
    m = _strings([(36, 43, 51), (36, 44, 51), (34, 41, 50), (36, 43, 55), (36, 43, 51), (32, 44, 51), (34, 41, 53), (36, 43, 51)], 5.0, 1, 4.6, .6)
    for at, n in ((2.6, 67), (9.2, 68), (14.4, 65), (22.8, 67), (29.1, 63), (35.2, 65)):
        m.add(ring(hz(n), 3.5, ((1, 1, 1.3), (2.01, .3, 2.2), (3.02, .12, 3.5))) * np.minimum(1, T(3.5) / .02), at, .09, .3, 1.2)
    return m.done(3.4, hi=3000)


def low_strings_river():
    """Low strings with a quiet plucked line, like slow water."""
    m = _strings([(43, 50, 58), (41, 48, 57), (39, 46, 55), (38, 50, 57)] * 2, 5.0, .9)
    line = (67, 70, 74, 70, 65, 69, 72, 69, 63, 67, 70, 67, 62, 69, 66, 69)
    for i in range(64):
        m.add(pluck(line[i // 2 % 16] if i % 2 == 0 else line[i // 2 % 16] - 12, 1.6, .3), i * .625, .34 if i % 4 == 0 else .2, .35 * (-1) ** i, .45)
    return m.done(2.0)


def slow_drum_workshop():
    """A slow, steady drum with low strings holding one note: for hands and machines at work."""
    m = _strings([(38, 45), (38, 45), (36, 43), (38, 45)] * 2, 5.0, .7)
    for i in range(32):                                                  # a beat every 0.625 seconds
        at = i * 1.25
        m.add(drum(60, 1.0, .4), at, .85 if i % 2 == 0 else .5, 0, .2)
        m.add(noise(.09, 900, 5200) * np.exp(-T(.09) * 60), at + .625, .2, .3, .15)
        if i % 4 == 3:
            m.add(drum(84, .6, .5), at + .94, .4, -.25, .2)
    return m.done(1.4)


def slow_drum_paper():
    """A soft brushed drum and a few plucked notes: for letters, paper and old pictures."""
    m = _strings([(41, 48), (39, 46), (38, 45), (36, 43)] * 2, 5.0, .55)
    for i in range(32):
        at = i * 1.25
        m.add(noise(.34, 1600, 7000) * swell(.34, .1), at + .625, .11, .3, .1)
        if i % 2 == 0:
            m.add(drum(56, 1.0, .15), at, .5, 0, .25)
    for at, n in ((1.25, 65), (3.1, 69), (6.25, 67), (8.75, 63), (11.9, 62), (13.75, 65), (16.9, 64), (21.25, 72), (23.1, 69), (26.25, 70), (28.75, 67), (31.9, 65), (36.9, 64)):
        m.add(pluck(n, 2.2, .45), at, .5, -.2, .5)
    return m.done(1.8)


# ---------- the page's sign ----------
def pin_drop():
    """The pin's tap: every title, and the end card."""
    t = T(.5)
    wood = np.sin(2 * np.pi * 640 * t) * np.exp(-t * 62) + .55 * np.sin(2 * np.pi * 1510 * t) * np.exp(-t * 90) + .5 * np.sin(2 * np.pi * 210 * t) * np.exp(-t * 40)
    return Mix(.6).add(wood + .3 * filt(rng.normal(size=len(t)), 1500, 7000) * np.exp(-t * 260), .008, 1, 0, .16)


def deep_hit():
    """One deep soft hit, on the answer."""
    t = T(2.2)
    y = np.sin(2 * np.pi * np.cumsum(44 * (1 + .8 * np.exp(-t * 16))) / SR) * np.exp(-t * 2.3) + .5 * np.sin(2 * np.pi * 88 * t) * np.exp(-t * 4) + .35 * filt(rng.normal(size=len(t)), 50, 420) * np.exp(-t * 20)
    return Mix(2.4).add(y * np.minimum(1, t / .004), .01, 1, 0, .4)


def low_note():
    """One low string note under the end card."""
    return Mix(1.5).add(bowed(38, 1.5, 5, 6, .12, .9), 0, 1, 0, .4).add(bowed(45, 1.5, 3, 5, .16, .9), 0, .5, 0, .4)


# ---------- story sounds ----------
def sea_wave():
    """One wave comes in and runs back."""
    y = noise(2.8, 250, 2600) * swell(2.8, 1.0) + .45 * noise(2.8, 2400, 9000) * swell(2.8, 1.35)
    return Mix(2.8).add(y, 0, .8, -.15, .1).add(noise(2.8, 300, 2200) * swell(2.8, 1.2), 0, .4, .4, .1)


def map_unfold():
    """A big paper map opened with two folds."""
    m = Mix(1.3)
    for at, d, g in ((0, .42, .8), (.4, .6, 1)):
        y = noise(d, 900, 8500) * swell(d, d * .35) * (.45 + .55 * np.abs(filt(rng.normal(size=int(d * SR)), 0, 38)) * 14).clip(0, 1.6)
        m.add(y, at, g, .2 if at else -.2, .12)
    return m


def train_rail():
    """Two pairs of wheels over a gap in the rails."""
    m = Mix(1.9).add(noise(1.9, 90, 480) * swell(1.9, .9), 0, .4, 0, .2)
    for at in (.2, .36, .98, 1.14):
        m.add(ring(178, .5, ((1, 1, 15), (2.4, .6, 20), (5.1, .3, 30))) + .5 * noise(.5, 500, 4000) * np.exp(-T(.5) * 70), at, .9, 0, .25)
    return m


def stone_slide():
    """A heavy stone pushed aside."""
    d = 1.5
    y = noise(d, 80, 900) * (.5 + .5 * np.abs(filt(rng.normal(size=int(d * SR)), 0, 30)) * 16).clip(0, 1.7) * swell(d, .6) + .25 * noise(d, 900, 3800) * swell(d, .6)
    return Mix(1.8).add(y, 0, 1, 0, .35).add(drum(50, .9, .5), 1.1, .8, 0, .4)


def glass_ring():
    """A clear glass touched once."""
    return Mix(2.2).add(ring(1180, 2.1, ((1, 1, 2.4), (2.76, .45, 3.6), (5.4, .2, 6))) * np.minimum(1, T(2.1) / .003), .01, .7, .1, .5)


def ball_hit():
    """A leather ball kicked."""
    t = T(.5)
    return Mix(.7).add(np.sin(2 * np.pi * np.cumsum(105 * (1 + 1.1 * np.exp(-t * 40))) / SR) * np.exp(-t * 17) + .5 * filt(rng.normal(size=len(t)), 300, 2600) * np.exp(-t * 70), .01, 1, 0, .2)


def hammer_hit():
    """Steel on an anvil, deep."""
    return Mix(1.6).add(ring(410, 1.5, ((1, 1, 4.5), (2.71, .7, 6), (5.2, .4, 9), (8.4, .2, 15))) + .5 * noise(1.5, 900, 7000) * np.exp(-T(1.5) * 160), .01, 1, 0, .2)


def leaf_snip():
    """Cutters through a green stem, and the leaves move."""
    m = Mix(.9)
    for at, g in ((.02, .7), (.11, 1)):
        m.add(noise(.05, 2200, 9500) * np.exp(-T(.05) * 90) + .6 * ring(2900, .05, ((1, 1, 90),)), at, g, 0, .1)
    return m.add(noise(.6, 1800, 7500) * swell(.6, .15), .16, .28, .2, .1)


def machine_beat():
    """A stitching machine, four beats."""
    m = Mix(1.2)
    for i in range(8):
        m.add(noise(.06, 400, 5200) * np.exp(-T(.06) * 75) + .8 * ring(190 if i % 2 else 150, .06, ((1, 1, 45),)), .02 + i * .14, 1 if i % 2 == 0 else .6, .15 * (-1) ** i, .1)
    return m


def page_turn():
    """An old page turned."""
    return Mix(.9).add(noise(.55, 1200, 8800) * swell(.55, .3) * (.6 + .4 * noise(.55, 10, 45)), .05, 1, -.2, .12).add(noise(.16, 500, 3600) * np.exp(-T(.16) * 32), .56, .6, .2, .12)


def pen_scratch():
    """A reed pen on paper, three strokes."""
    m = Mix(1.3)
    for at, d in ((.02, .26), (.38, .34), (.84, .3)):
        m.add(noise(d, 2400, 7800) * swell(d, d * .3) * (.7 + .3 * noise(d, 40, 120)), at, .9, .1, .08)
    return m


def sonar_click():
    """A dolphin's clicks, quicker and quicker."""
    m, at, gap = Mix(1.1), .02, .15
    while at < .9:
        m.add(ring(3600, .03, ((1, 1, 170), (1.9, .5, 210))), at, .9, 0, .45)
        at, gap = at + gap, max(.022, gap * .86)
    return m


def tea_pour():
    """Tea poured from high up."""
    m = Mix(1.7)
    for _ in range(90):
        d = rng.uniform(.02, .06)
        m.add(np.sin(2 * np.pi * rng.uniform(700, 2100) * (1 + T(d) / d * .8) * T(d)) * np.sin(np.pi * T(d) / d) ** 2, 1.4 * rng.beta(1.5, 1.7), rng.uniform(.12, .5), rng.uniform(-.4, .4), .2)
    return m.add(noise(1.6, 1500, 6500) * swell(1.6, .7), 0, .16)


def thread_pull():
    """A strong thread pulled tight through leather."""
    d = .7
    t = T(d)
    return Mix(.9).add(noise(d, 700, 4200) * swell(d, .5) * (.6 + .4 * np.sin(2 * np.pi * (26 * t + 22 * t * t))), 0, 1, 0, .1).add(ring(300, .15, ((1, 1, 28), (2, .4, 40))), .6, .5, 0, .15)


def type_key():
    """One key of an old machine, and the paper moves."""
    return Mix(.6).add(noise(.05, 900, 7000) * np.exp(-T(.05) * 95) + .8 * ring(330, .05, ((1, 1, 60),)), .01, 1, 0, .15).add(ring(1900, .1, ((1, 1, 60), (1.6, .5, 80))), .09, .3, .1, .2)


def water_break():
    """Something comes up through still water."""
    return Mix(1.5).add(noise(1.2, 300, 3800) * np.minimum(1, T(1.2) / .05) * np.exp(-T(1.2) * 3.6), .05, 1, 0, .25).add(drum(90, .4, .3), .04, .5, 0, .2)


BEDS = [low_strings_dusk, low_strings_stone, low_strings_river, slow_drum_workshop, slow_drum_paper]
EFFECTS = [pin_drop, deep_hit, low_note, sea_wave, map_unfold, train_rail, stone_slide, glass_ring, ball_hit, hammer_hit, leaf_snip, machine_beat,
           page_turn, pen_scratch, sonar_click, tea_pour, thread_pull, type_key, water_break]
SYNC = {"sea_wave": .7, "map_unfold": .25, "train_rail": .2, "stone_slide": .35, "low_note": .05, "page_turn": .3, "tea_pour": .3, "thread_pull": .4}
UNDER = {"pin_drop": -3, "deep_hit": -1, "low_note": -3, "sea_wave": -7, "glass_ring": -6, "train_rail": -5}

if __name__ == "__main__":
    save_beds(HERE, BEDS, {"slow_drum_workshop": .625, "slow_drum_paper": .625})
    save_effects(HERE, EFFECTS, SYNC, UNDER)
