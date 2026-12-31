# Multan Nagri: working playbook (for Claude's runs)

Same repository as Riyasat Bahawalpur, but a separate page. **Never change anything outside `cities/multan/` on a normal
day**: `pipeline/` is shared, so after any change there run `python tests/test_cities.py`. Owner: Zee. He posts and asks the
creators. All times are Pakistan time.

## What belongs to Multan
- `cities/multan/city.json`: every setting (names, colours, voices, sounds, themes, blocked places, permission message, style).
- `cities/multan/content/queue/`: scripts waiting. `content/done/`: used ones. `data/history.json`: what was made.
- `pipeline/render_styles.py` and `pipeline/styles/`: the four editing styles and the rule that picks one. They must stay clearly
  different from Bahawalpur's (`render.py`). The older "tile" look was turned down and is gone.
- Branch `multan-private`: approved clips and test reels, locked. **Clips and unposted reels never go anywhere else in this
  public repository**, not in a commit, an artifact or a log. The key is `multan-project/private/vault_key.pem` in the project's files.

## Weekday themes
Mon khabar (what is new in the city; if nothing safe and real, any other theme) · Tue zaiqa (food) · Wed tareekh (history) ·
Thu hunar (crafts) · Fri sair (places) · Sat androon (the old city) · Sun kal_aaj (then and now).

## Editing styles: the old four are out, new ones wait for Zee's choice
**Jan 1 2027, Zee dropped `cinema`, `scrapbook`, `big_words` and `pointers`** ("there are more thing in screen then visuals which is actually not good").
Don't render a new reel in them, and don't switch Multan on, until he has picked from the new samples and the picked styles are built.
- The rule now: the real clip fills the whole screen. On top only one small Urdu line low on the screen and the small creator name, which follows
  the picture. No cards, bars, stamps, counters, labels, frames or big titles. Keep words off faces, clock faces and a creator's own name on the clip.
- New samples (project files, `style-samples/new-full-screen/`): Clean film, Fast moves, Match cuts, Map start (`pipeline/mapshot.py` makes its satellite pictures).
- Shrines and graves still get no fast cuts. A new style needs a short sample that Zee has approved first.
- The code still holds the old four (`pipeline/styles/`), so `STYLES` in `city.json` picks from them until the new ones replace them.

### The old four, kept only to explain the finished reels
| Style | Best for | Look |
|---|---|---|
| `cinema` | old city, havelis, shrines, quiet places | slow film shots in a dark frame, one big title, small captions |
| `scrapbook` | then and now, history, memories | taped photos, torn paper, pen drawings, stop motion |
| `big_words` | food, bazaars, city pride | fast cuts on the beat, giant words with video inside |
| `pointers` | crafts, buildings, how something is made | the picture stops, circles and labels show what is what |

- Put `"styles"` in the script when the topic fits something other than its weekday theme, best first, e.g. `["big_words", "pointers"]`.
  Without it, `STYLES` in `city.json` decides by theme.
- The code picks the one not used for longest and never the same one as the reel posted before or after it. It writes the choice
  into `script.json` and `history.json`.
- Shrines and graves only get `cinema` or `pointers`, with calm sound. The code reads the script for words like مزار; also set `"sacred": true`
  whenever a shrine or grave is shown. Don't plan more than two such reels in a row, or the two calm styles run out.
- Drafts are not written into `history.json`, so check by hand which voice and style the last drafts used: blue pottery Nawaz (pointers), sohan halwa
  Elaaf (big_words), Shah Rukn-e-Alam Reva (cinema), Ghanta Ghar Zaviyar (scrapbook). All four have had a turn, so start again with the longest ago. Write years in words, so the voice reads them right.
- `cinema`: the film colour darkens a picture, so leave out clips that are already dark. Give each scene `"en"`, its line in at most 7 English words, and the first scene `"title_en"`. Best with steady clips of 3 seconds or more.
- `pointers`: at least three scenes need a clip with `"freeze"` and `"marks"` (circles and labels; the top of `styles/pointers.py` shows how).
  Look at the frozen picture, name only what is really there, and keep circles above 62% of the height, because captions sit below.
- `scrapbook` circles the first mark of a clip, if it has one. A headline with a number becomes a stamp.
- A new style needs a short sample that Zee has approved first.
- To see a draft in another style, set `TEST_STYLE=scrapbook` together with `DRAFT=1`.

## Voices and sounds: they take turns
Zee picked these on Dec 28 2026. `VOICES`, `BEDS` and `EFFECTS` in `city.json` say which fit a theme; the one not used for longest wins,
never the one from the reel just before or after (`styles/sounds.py`). `calm` is for shrines and graves: no drums, hammers or bangles.
- **Narrators:** Nawaz, Elaaf, Zaviyar, Reva (the one named "Reva - Warm Urdu Narration", at speed 1.15 because she reads slowly; Zaviyar is slow too, so his recording is sped up 1.08 with ffmpeg atempo), on Voice Studio. Recorded by hand in Zee's Chrome, one recording for the whole reel.
  `CITY=multan python -m pipeline.styles.sounds blue-pottery 2027-01-05` prints who is next and the words to paste (keep the blank lines).
  Save the recording next to the clips as `voice_full.mp3`, the lines (one per scene) as `voice.txt` and the name as `voice_name.txt`.
  Without a recording of exactly these words a reel stops; no made voice stands in. Changing one word means recording again.
- **Background:** Rubab shaam, Bansuri subah, Dholak gali, Santoor tiles, Harmonium purana shehr. `"bed"` in a script asks for one.
- **Effects:** his ten, plus twelve made the same way (`sounds/make_more.py`). A scene's `"sfx"` takes over that scene:
  `"none"`, a name, or `[{"sound": "clay_crack", "on": "تڑخ"}]` to land on a word the narrator says. `clay_crack` plays only when asked for.

## Prepare several reels in one run, to save Claude usage and searches
1. **Pick topics** from the list in the project's `topics-and-scripts.md`, then research each. Facts only from sources.
2. **Find clips by address first, it costs nothing.** Look for public Instagram, Facebook or TikTok posts of the exact place with
   web search and in the project's `creators.md`, and put the addresses in the script's `"links"`. GitHub can fetch most of
   them without a login. Apify's hashtag search costs about 40 cents a place from $5 a month shared with Bahawalpur (it resets
   on the 14th), so leave it for places with no known links. If a site refuses a link, leave it: never work around a refusal.
3. **Write each script** as `content/queue/NN-name.json` (copy the shape of the ones there): 7 to 9 scenes, 110 to 135 Urdu words,
   a hook in the first line, no greeting, question, "follow" or "comment", last line leads back to the first. `careful` says what
   to watch. Every scene needs `on_screen` (2 to 5 Urdu words) and `visual`.
4. **Search:** `gh api -X POST repos/riyasatofbahawalpur-max/riyasat-bahawalpur/actions/workflows/multan-reel.yml/dispatches -f ref=main -f 'inputs[mode]=scout' -f 'inputs[pick]=ghanta-ghar,sohan-halwa'`
5. **Look at every frame:** `CITY=multan python -m pipeline.vault get scout_<topic-slug> DIR --key vault_key.pem`, then open the
   `sheet_*.jpg` files. Keep only shots that clearly show this place in Multan. No other city, no face filling the frame, no big
   text or logo over the subject, no AI-made pictures.
6. **Cut each approved shot into its own file of 2 to 5 seconds** (short takes can play a little slower), inside one continuous take of the original, and write
   `library.json` next to them: `clips` (`id`, `file`, `t`, `src_dur`, `focus_x`, `platform`, `creator`, `url`, `orig` = where in the
   creator's video it starts), `scenes` (scene number -> 2 or 3 ids that match the line) and `general`. Use at least 3 creators
   where possible.
   If a scene has no fitting shot, rewrite its line. Never let a picture claim something it doesn't show.
   `python -m pipeline.cut cuts.json DIR` does the cutting and writes `library.json`; the top of `pipeline/cut.py` shows the shape.
7. **Save them:** `CITY=multan python -m pipeline.vault put <topic-slug> DIR --key vault_key.pem` (it also clears that place's search).
8. **Make it:** the same dispatch with `mode=draft` (test, nothing ticked off) or `mode=reel` and `for_date`. About 6 minutes.
9. **Check it yourself:** `vault get <date>_<topic-slug> DIR`. Read `qa_report.json`, look at frames, and compare every credit with the clip.
   To change the pictures but not the words, copy `voice_full.mp3` and `voice.txt` from the result next to `library.json` and
   save it again: the next version reuses the voice and costs no request.
10. **Give Zee** `reel.mp4`, `caption.txt` and `credits.md`, and add new creators to `creators.md`.

## Limits shared with Bahawalpur
- Voice: about 10 free requests a day, one per reel, reset around 1 PM. Don't render between 9:45 and 11 AM or around 3:17 PM.
- A reel is posted only after its creators said yes. Never post, never message anyone, never touch keys or settings.

## Shrines and faith
Buildings and craftsmen only. Titles such as حضرت. No miracles, urs, wishes or comparisons; a shrine never speaks as "I"; no comic
sounds. Skip Prahladpuri. For other temples, Zee sees the script first.
- `scrapbook` photos show only the middle square of a clip, so cut the box with the subject in the middle. Give a scene as many clips as it has pictures (about one per 1.5 to 2.3 s), or one comes back twice.
