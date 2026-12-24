# Riyasat Bahawalpur — working playbook (for Claude's scheduled runs)

Repo: `riyasatofbahawalpur-max/riyasat-bahawalpur` (public). Owner: Zee (Zuryab), Bahawalpur. He only posts.
All times are Pakistan time (PKT, UTC+5). Brand, script and footage rules live in `pipeline/` and `README.md`.

## The plan
- **Evergreen reels** (history, places, food, pride, then & now…) are made **3 days ahead**.
  The morning run on day D prepares, renders, checks and delivers the reel for **D+3**.
- **News reels** (theme `khabar`, Mondays, or any day with big Bahawalpur news) are made **the same day**:
  research from ~10 AM, script queued for today, final render around 3 PM.
- The GitHub schedule (3:17 PM) renders today's reel only if no reel for today exists yet (`post_date` in
  `data/history.json`). Reels made ahead are never re-made.

Weekday themes (`pipeline/config.py THEMES`): Mon khabar · Tue khana · Wed tareekh · Thu pride · Fri sair ·
Sat property_students · Sun then_now. Pick a topic that fits the theme AND has good real footage. If the theme
can't get good real footage this week, use tareekh/sair on a place instead — never ship weak footage.

## Surprise first (Zee's rule, 25 Dec 2026)
The reel that did best (17,000 views on Facebook, 1,500 on Instagram, Zee's figures) most likely was Sadiq Garh Palace, which opened with
"نوابوں کے زمانے میں… اس محل میں لفٹ چلتی تھی۔" Zee wants more hooks like it: a true thing nobody expects, so people stop and
want to know more. It is one reel, so treat it as a strong hint, not proof.
1. **Before choosing a topic, open `content/stories.json`.** Take an unused story whose `themes` fit the day (`suggested_for`
   is a suggestion, not a booking). Read its `careful` note and its sources again, scout the footage, and set `used` to the
   post date when you queue the script. Its `hook` is a starting point.
2. **No story fits? Look for one for a few minutes** while researching the day's topic: something that seems out of place
   (a ship in a desert), came from far away, was first, or vanished. Prefer what other pages have not told. Add good finds to the
   file with sources, and tall tales to `do_not_use`.
3. **Still nothing, or no real footage of the actual place? Make the normal reel for the theme.** Never force or stretch a surprise,
   and never let one outrank the theme on Monday news or the business days. Food days rarely have one, and that is fine.
4. **The hook line:** one odd, concrete detail in under about 10 words, stated plainly. Not a date, not praise ("beautiful",
   "historic"), not a riddle about nothing. Show the place while it is said. Scene 2 deepens it; the explanation comes late.
5. **It must be true.** Two sources for the surprising part, or say "کہا جاتا ہے". Where sources disagree, leave the detail out.
6. In the delivery message, name the surprise in one line, so Zee can compare views later.

## Tools that work from a Claude session
- `gh api repos/riyasatofbahawalpur-max/riyasat-bahawalpur/...` (REST only — GraphQL / `gh run list` /
  `gh workflow run` fail). Dispatch:
  `gh api -X POST repos/riyasatofbahawalpur-max/riyasat-bahawalpur/actions/workflows/daily-reel.yml/dispatches -f ref=main -f 'inputs[mode]=scout' -f 'inputs[for_date]=YYYY-MM-DD'`
  Run status: `.../actions/runs?per_page=3`; logs: `.../actions/runs/<id>/jobs` then `.../actions/jobs/<job>/logs`
  (logs are only readable after the run finishes).
- Finished output is on the **`reels` branch** (artifact downloads are blocked):
  `git clone -q --depth=1 -b reels https://github.com/riyasatofbahawalpur-max/riyasat-bahawalpur.git /tmp/reels`
- Before every push: `git fetch --depth=50 origin main && git rebase origin/main` (other sessions commit too),
  then `git -c push.negotiate=true push origin HEAD:main`.
- Only one workflow run at a time (concurrency group) — dispatch, wait, then the next.
- Gemini speech free limit is ~10 requests/day on `gemini-3.1-flash-tts-preview`; a reel uses 1 request.
  Don't run `mode=voices` (uses 5). Daily limits reset around **1 PM PKT**. If the run stops with
  "[voice] STOPPED: Gemini speech is not available", the voice quota is used up: don't render with the
  Microsoft voice; tell Zee and re-run after 1 PM PKT (use send_later / a later check if you can).

## Making a reel ahead (for date P)
1. **Research** the topic yourself (WebSearch/WebFetch). Facts only from sources; list them in `sources`.
2. **Write the script** as `content/queue/P_<slug>.json` (format: see `content/done/008_noor_mahal_story.json`):
   7–9 scenes, 35–55 s narration (~110–130 Urdu words), story rules from `pipeline/plan.py SCRIPT_RULES`
   (3-second curiosity hook, reveal late, no call to action anywhere, last line loops to the first),
   a format from `FORMATS` not used in the last few entries of `data/history.json`, `on_screen` 2–5 Urdu
   words with Urdu digits, `visual`, `search_queries`, `instagram_hashtags` (place-specific tags first),
   `caption` (Urdu hook line, Roman Urdu line, hashtags incl. #RiyasatBahawalpur #Bahawalpur, no CTA),
   `sfx` on 2–4 scenes (see "Sound effects"), `topic` (the place name — it is also the footage library name), `theme`, `format`, `episode`.
3. If `assets/library/<topic-slug>/` doesn't exist: push the script, dispatch **`mode=scout`, `for_date=P`**,
   wait (~10–15 min), fetch the reels branch, open `scout_<slug>/sheet_*.jpg` and `index.json`.
4. **Review every sheet frame by frame.** Approve only shots that clearly show THIS place in Bahawalpur:
   no other cities (e.g. Noor Mahal hotel in Karnal, India), no song/lip-sync reels, no faces filling the frame,
   no heavy creator text over the subject (or crop it away with `band`), no watermarks covering the subject.
   Sideways clips get `rotate` (90/270); landscape clips get `"fit": "blur"`.
5. Write `assets/library/<slug>/library.json` (format: `assets/library/noor-mahal/library.json`): `clips`
   with id = frame label, `file` = `<letter>.mp4`, `t`, `src_dur`, credit fields; `scenes` {"1": [ids…]} with
   2–3 clips per scene matching the scene's `visual`; `general` = backup clips. Copy the needed
   `scout_<slug>/src/<letter>.mp4` files into the library folder (only the letters used). Keep it under ~40 MB.
   If a scene has no good footage, rewrite that scene's line to fit footage you DO have.
6. Push, dispatch **`mode=reel`, `for_date=P`**, wait (~8–12 min).
7. **QA yourself**: `qa_report.json` problems empty; look at `preview_frames.jpg` and pull 4–6 frames with
   ffmpeg (`-ss` before `-i`); check `script.json` scene `audio_dur` vs word count (≈2–2.6 words/s; a scene far
   off means a bad voice split); voice engine in the run log should be `gemini:…` (not `edge`).
   Fix and re-render if anything is off (at most 2 re-renders a day — voice quota).
8. **Deliver**: send `reel.mp4`, `caption.txt`, `credits.md` to Zee with SendUserFile, saying which day it is
   for (e.g. "Sunday 20 Dec reel"), and a one-line summary. Push notification on.

## Sound effects (every reel)
The mixer adds sounds by itself from `assets/sfx` (CC0, code in `pipeline/sfx.py`): a soft boom on the hook, a
different soft whoosh or page turn on each scene change, a light touch on some headlines, and a boom when the logo
lands. **You add the story sounds**: give 2–4 scenes per reel an `"sfx"` field that matches what is SEEN or SAID.
- `"sfx": "camera"` (plays as the headline appears), or `"sfx": [{"sound": "drum", "at": 2.1}]` with seconds into
  the scene, to hit an exact word or shot. `"sfx": "none"` keeps a scene quiet (sad or serious lines).
- Names: `drum` `boom` `drop` (big reveal) · `thud` · `riser` (put `at` on the reveal; it builds up to it) ·
  `camera` · `coin` `money` · `page` `book` `pen` (history, letters, library) · `water` `drip` · `bell` (bazaar, shop) ·
  `clock` (time passing) · `door` `lock` (closed palace, secrets) · `knock` · `count` `number` · `typing`.
  Any name in `assets/sfx/sounds.json` or `assets/sfx/pack.json` works too.
- From Zee's shared Rensei pack (modern motion-graphics sounds): `bassdrop` `wobble` (big reveal) · `riser` `glass` ·
  `wipe` `warp` `speed` (energetic moves) · `count` `spin` · `power` · `click` `beatbox` · `typing`. Best on news,
  food, sport, rally and property reels; on forts, shrines and palaces prefer the natural sounds above.
- One `drum`, `boom`, `drop`, `bassdrop` or `wobble` per reel, on the main reveal. Never a comic or techy sound on graves, shrines or loss.
- After rendering, check `sfx_used` in the reel's `script.json`: your sounds are listed at the right seconds, and the
  run log has no `[sfx] unknown sound`.
- The pack's audio is fetched from the shared Drive link at render time (Zee has the OK to use it). Never commit those
  audio files here. If the log says `[sfx] … not available`, a stand-in played: tell Zee the Drive link may be down.
- Otherwise only CC0 / clearly free-for-commercial-use sounds go in this public repo. Never sounds from "free packs" without a
  licence or files named `ES_…` (Epidemic Sound, paid).

## News day (P = today)
Research Bahawalpur news from the last 24–48 h (Google News, APP, Dawn, local pages). Skip politics, religion,
crime, accidents and anything in `BLOCKED_TOPICS`. Write `content/queue/P_news.json` (theme khabar, format
story_loop or numbers, every fact sourced). News rarely has an approved library: use the topic's place library
if one fits, else let the pipeline search footage, and review the result hard at QA.
If nothing safe and real happened, make a evergreen reel instead.

## Never
- Never post anything. Never message creators (Zee asks them for permission himself).
- Never paste or print API keys. Never change repo secrets or settings.
