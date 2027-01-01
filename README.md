# Riyasat Bahawalpur — daily reel machine

Every day at 3:17 PM (Pakistan time) GitHub runs this repo and:

1. **Plans** today's reel (weekly theme, or the next script waiting in `content/queue/`), with facts only from real sources (news, Wikipedia).
2. **Narrates** it in Urdu (free Microsoft voice `ur-PK-UzmaNeural`).
3. **Finds real footage**: fetches the public videos listed in the script's `links` (free); if there are too few, one small Instagram search through Apify; downloads them, has Gemini look at the frames and pick the exact seconds that show each scene. Falls back to Wikimedia photos, then a branded text card, so a reel is never skipped.
4. **Edits** a 1080×1920 reel in the Riyasat style: logo, creator credit, Urdu headline, timed Urdu subtitles, end card.
5. **QA**: checks resolution, length, black frames, sound level, every text box inside the safe area, every Urdu letter exists in the font, credit present, and Gemini reviews a frame from every scene (right footage? text readable? clean?). Bad footage gets swapped and re-rendered automatically.
6. **Delivers** the reel, caption and a creator list with ready-to-send permission messages (Telegram and/or email). Everything is also saved in the run's *Artifacts*.

Weekly themes: Mon khabar · Tue khana · Wed tareekh and pride in turns · Thu Modern Bahawalpur (restaurants, cafes) · Fri sair · Sat property/students · Sun Modern Bahawalpur (malls, growing businesses, openings).

## Setup (one time)

1. Upload this folder to the new GitHub repo `riyasat-bahawalpur`.
2. Repo → **Settings → Secrets and variables → Actions → New repository secret**:
   - `GEMINI_API_KEY` (required): from aistudio.google.com, new Gmail.
   - `APIFY_TOKEN`, then `APIFY_TOKEN2` and `APIFY_TOKEN3` as spares (optional): from Apify → Settings → API & Integrations. Backup search for Instagram reels when the free links are too few, and the Google review check.
   - Delivery, at least one:
     - Telegram: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
     - Email: `GMAIL_USER`, `GMAIL_APP_PASSWORD` (a Google *App password*, not your normal password), `DELIVER_TO`
   - `YT_COOKIES` (only if a run log says YouTube asked to sign in).
3. **Actions** tab → enable workflows → *Riyasat Bahawalpur daily reel* → **Run workflow** to test now.

## Daily use

- Post the reel after the creators in `credits.md` say yes. If one says no, tell Claude which clip and it gets replaced.
- Want a specific topic? Drop a script JSON into `content/queue/`; it is used before the automatic plan.
- Background music: put royalty-free `.mp3` files in `assets/music/`. They're mixed in quietly under the voice.
- `data/credits.csv` keeps every creator used, for your permission tracking.
