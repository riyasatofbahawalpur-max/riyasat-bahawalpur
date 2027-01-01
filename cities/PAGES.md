# The shared base for the city pages

Made January 1, 2027, from the way Bahawalpur and Multan work, for the seven pages that come after them: Poora Pakistan (first), Lahore
Jharoka, Islamabad Sector, Karachi Kinara, Aath Bazaar (Faisalabad), Quetta Wadi and Buland Shumal (north). It lives on the branch `pages`.
Bahawalpur and Multan keep their own look, workflow and settings; nothing here changes them.

## What is where
- `pipeline/pages/` is the base. There is no page's name, colour or sound in it.
- `cities/<page>/city.json` holds everything that belongs to one page.
- `.github/workflows/pages-reel.yml` makes the reels. It has **no schedule**: it runs only when `cities/run.json` changes on this branch.
- Reels go to a **private draft release** of the page. Never press Publish on it. Never put a reel or a creator's clip in a branch: the
  repository is public.

## Add a page
1. Copy `cities/pakistan/` and change `city.json`:
   - `LOOK.colour`, `on_colour`, `soft`, and `text` (letters on the page's colour; a yellow page needs dark ones)
   - `LOOK.urdu_font`: the file goes in `assets/fonts/`, its licence in `LICENSES.txt`
   - `LOOK.title`: how the title arrives. Built: `pin` and `plain`. A page's own way (window, number board, tile, thread ...) is one more
     function in `brand.py`, added to `TITLES`
   - `LOOK.sound_sign`, `VOICES` (they take turns), `BEDS` (with a `calm` list for mosques and graves), `STYLES` for each theme,
     `STYLE_LIMITS` (an edit that may come only once in so many reels) and `SACRED_STYLES`
2. `brand/`: `corner_badge.png`, `end_card.png` (1080x1920) and the symbol, from the approved brand files.
3. `sounds/make.py` makes the page's sounds in code (`python -m cities.<page>.sounds.make`).
4. Run `CITY=<page> python tests/test_cities.py pages`.

## Make a reel
Change `cities/run.json` and push:
- `{"page": "pakistan", "mode": "pictures", "pick": "Gwadar sunset | Lahore night"}` looks for free photos; the sheets go to the draft release
- `{"page": "pakistan", "mode": "draft", "pick": "khewra", "voice": "off"}` shows the pictures without using a voice request
- the same without `"voice": "off"` makes the whole reel. One reel is one Gemini voice request; about ten a day are shared by all pages,
  and they start again at 1 PM in Pakistan. A reading is saved with its reel and used again as long as the words don't change.
- `"mode": "reel"` is the real one: it ticks the script off and keeps the history that makes edits and voices take turns.

## A script
The same JSON as Bahawalpur's and Multan's, and also:
- **Every story is explained to its end** (Zee's rule for all seven pages, January 2, 2027). Before the last line the viewer knows why it is so and what it has to do with them. The last line is never a bare number,
  distance, rank or name. `"meaning"` says in one English sentence what the viewer takes home; the test stops a script without it.
  A topic with no honest answer is left out. The same rule is in `plan.py` (`PAGES_RULES`) for scripts that are written on GitHub.
- `"pictures"` and each scene's `"shots"`: free photos (see `pictures.py`). Approved clips work as on Multan.
- `"sfx"`: a name, or `[{"sound": "sea_wave", "on": "سمندر"}]` to land it on a word
- `"cuts"` (Asli manzar): the words on which the next picture comes
- `"graphic"`: a drawn or 3D scene (see `graphics.py`), with `"note": "علامتی منظر"`
- `"hold"`: a script that has to wait, and why. It is never made while that is there.
- Any outline of Pakistan must be the Survey of Pakistan's official map.
- Looking for photos (`"mode": "pictures"`): a shelf of Commons (`Category:Hiran Minar`) always answers; its search is often too busy.

## Edits
One file each in `pipeline/pages/edits/`. Zee sees a sample of every new one before it is used.
- `asli_manzar`: the real view, one calm picture after another. The only one for mosques, shrines and graves.
- `aamne_saamne`: two pictures face each other, the line between them moves.
- `bante_dekho`: very close, a new picture on every second beat of the drum. `"close": [[x, y, zoom], ...]` on a photo gives several
  close views of it; `"work"` in a scene is the sound on its cuts; `"beats"` how long a picture stays.
- `lafz_tasveer`: `"ink"` writes a word with a reed pen and can open it into the picture; `"shapes"` fills a sheet with letters.
- `upar_se_neeche`: `"graphic": {"kind": "sky"}` (`sky.py`) falls from space to the place in one move, then the real photo. Satellite
  pictures come with `"pictures": {"name": {"map": [lat, lon], "zooms": [5, 13]}}`. No border is ever drawn.
- `andar_ka_raaz`: `"graphic": {"kind": "tower"}` (`solid.py`) is our own 3D sketch that opens. A new object is a new list of faces there.
- `ginti`: `"count"` in a scene puts its number beside the title, and the next picture rolls up like a counter.
