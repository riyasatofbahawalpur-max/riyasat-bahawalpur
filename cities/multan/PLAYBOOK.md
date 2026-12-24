# Multan Nagri: working playbook (for Claude's runs)

Same repository as Riyasat Bahawalpur, but a separate page. **Never change anything outside `cities/multan/` on a normal
day**: `pipeline/` is shared, so after any change there run `python tests/test_cities.py`. Owner: Zee. He posts and asks the
creators. All times are Pakistan time.

## What belongs to Multan
- `cities/multan/city.json`: every setting (names, colours, voices, themes, blocked places, permission message, style).
- `cities/multan/content/queue/`: scripts waiting. `content/done/`: used ones. `data/history.json`: what was made.
- `pipeline/render_tiles.py`: the editing style. It must stay clearly different from Bahawalpur's (`render.py`).
- Branch `multan-private`: approved clips and test reels, locked. **Clips and unposted reels never go anywhere else in this
  public repository**, not in a commit, an artifact or a log. The key is `multan-project/private/vault_key.pem` in the project's files.

## Weekday themes
Mon khabar (what is new in the city; if nothing safe and real, any other theme) · Tue zaiqa (food) · Wed tareekh (history) ·
Thu hunar (crafts) · Fri sair (places) · Sat androon (the old city) · Sun kal_aaj (then and now).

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
   where possible: the opening shows four different shots.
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
