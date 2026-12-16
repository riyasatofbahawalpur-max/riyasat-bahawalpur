# Listing reels: address in, 9:16 reel out

Separate from the daily Riyasat reel; nothing in `pipeline/` or `daily-reel.yml` was changed.

**Run it:** Actions → *Listing reel (address to 9:16 video)* → Run workflow → type the address → Run.
In about 2 to 4 minutes the reel, caption and cover arrive on Telegram/email (if those secrets are set) and in the run's Artifacts.

What it does
1. Address → Zillow listing photos, price, beds, baths, sqft through Apify (`delicious_zebu/zillow-property-details-scraper`, about $0.001 per address, covered by Apify's free monthly credit). Or paste photo links (Drive links work) instead.
2. Each photo becomes a 2.8 s shot: smooth push in / pull out / pan across, and some wide rooms shown whole over a blurred copy. Crossfades between shots.
3. Opening shot shows price, beds/baths/sqft and address; end card shows "Schedule a private tour" + agent name, phone/handle, brokerage.
4. Music: any licensed track you put in `listing_reels/music/` (Pixabay Music or YouTube Audio Library). If the folder is empty, a calm copyright-free bed is made in code.
5. Optional hero shots with real motion: `hero` = `3: ceiling fan slowly spinning; 6: lights switch on`. Those photos go to Kaggle's free GPU, where LTX-Video (open source) makes ~4 s portrait clips. If Kaggle fails or isn't set up, the reel still finishes with camera moves.

Secrets (Settings → Secrets and variables → Actions)
- `APIFY_TOKEN`: needed for addresses (already used by the daily reel, if set).
- `KAGGLE_USERNAME`, `KAGGLE_KEY`: only for hero AI motion. kaggle.com → Settings → API → Create New Token. The Kaggle account must be phone-verified to use the GPU.

Local run: `python -m listing_reels.make_reel --photos-dir some_folder --price 485000 --beds 4 --baths 2.5 --street "123 Main St" --city-line "Houston, TX 77002"`
