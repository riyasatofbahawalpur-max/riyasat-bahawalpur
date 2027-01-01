"""Central settings for Riyasat Bahawalpur."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
BRAND = ASSETS / "brand"
MUSIC = ASSETS / "music"
DATA = ROOT / "data"
QUEUE = ROOT / "content" / "queue"
DONE = ROOT / "content" / "done"
WORK = ROOT / "work"          # scratch, not committed
OUT = ROOT / "output"         # finished videos, not committed

# Video
W, H, FPS = 1080, 1920, 30
END_CARD_SEC = 2.5
# Reels/TikTok UI covers bottom ~330px and right ~120px. Keep all text inside this box.
SAFE = {"left": 70, "top": 140, "right": W - 120, "bottom": H - 340}

# Brand colours
MAROON = (0x6B, 0x1F, 0x2A)
CREAM = (0xF3, 0xEB, 0xDD)
INK = (0x1B, 0x16, 0x16)
GOLD = (0xB0, 0x8D, 0x57)

FONT_URDU = FONTS / "NotoNastaliqUrdu.ttf"
FONT_LATIN = FONTS / "Inter.ttf"
FONT_SERIF = FONTS / "PlayfairDisplay.ttf"

# Voice (free Microsoft neural voices)
VOICE = os.getenv("VOICE", "ur-PK-UzmaNeural")          # Microsoft backup voice
VOICE_ENGINE = os.getenv("VOICE_ENGINE") or "gemini"     # gemini | edge
GEMINI_VOICE = os.getenv("GEMINI_VOICE") or ""                 # set to force one voice
GEMINI_VOICES = (os.getenv("GEMINI_VOICES") or "Aoede,Sulafat,Charon").split(",")   # rotated per reel
VOICE_RATE = os.getenv("VOICE_RATE", "-4%")

# AI brain (free Gemini tier)
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
# Picking footage needs sharper eyes: try the bigger Flash model first, fall back to Flash-Lite automatically
GEMINI_VISION_MODEL = os.getenv("GEMINI_VISION_MODEL") or "gemini-3.5-flash-lite"
GEMINI_FALLBACKS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

# Optional services
APIFY_TOKENS = [t for t in (os.getenv(n, "").strip() for n in ("APIFY_TOKEN", "APIFY_TOKEN_2", "APIFY_TOKEN_3")) if t]   # tried in this order
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT = os.getenv("TELEGRAM_CHAT_ID", "")
GMAIL_USER = os.getenv("GMAIL_USER", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
DELIVER_TO = os.getenv("DELIVER_TO", GMAIL_USER)

HANDLE = "@riyasat.bahawalpur"

# ---- everything that belongs to one city ----
# These are Bahawalpur's values. Another city keeps its own in cities/<city>/city.json, under the same names, and is
# chosen with CITY=<city>. Bahawalpur never reads that folder, so a change for another city can't reach its reels.
CITY = os.getenv("CITY") or "bahawalpur"
CITY_NAME = "Bahawalpur"
PAGE_NAME = "Riyasat Bahawalpur"
HASHTAGS = "#RiyasatBahawalpur #Bahawalpur"
FLAVOUR = "a little Saraiki flavour is fine"
STORYTELLER = ("like a warm storyteller from Bahawalpur telling a story to friends at night: unhurried, expressive, "
               "intimate, with small dramatic pauses at '…' and a slight smile in the voice.")
NEWS_TAG_URL = "https://www.app.com.pk/tag/bahawalpur-news/"
BRAND_NOTE = "maroon/cream, Urdu Nastaliq text, small logo top-left, creator credit top-right"
EXTRA_RULES = ""                          # extra writing rules for this city
OTHER_PLACES = ["noor mahal", "noormahal", "darbar mahal", "gulzar mahal", "sadiq garh", "sadiqgarh", "derawar",
                "uch sharif", "uch", "bukhari", "jalaluddin", "bara dari", "baradari", "lal suhanra", "cholistan",
                "farid gate", "fareed gate", "central library", "museum", "zoo", "multan", "lahore", "islamabad"]
CITY_WORDS = []                           # if set, a found clip must name the city, not only the topic
NEAR = {"derawar": ["cholistan"], "lal suhanra": ["cholistan"], "cholistan": ["derawar"]}
PERMISSION = ("Assalam o Alaikum {creator}! Main Riyasat Bahawalpur page chalata hoon. "
              "Aap ki video ka ek chhota hissa ({parts}) humari \"{episode}\" reel mein use hua hai, "
              "screen par aap ke naam ke credit ke sath. Kya hum ise post kar sakte hain? Agar aap na chahein to "
              "hum ise hata denge. Shukriya!")
STYLE = "render"                          # the module that edits the reel
THEME_VOICES = {}                         # theme -> voice; empty = the daily rotation in GEMINI_VOICES
SFX_CUTS = {}                             # theme (or "default") -> sounds on scene changes; empty = the kit in sfx.py
MIN_CLIP_SEC = 0                          # saved clips shorter than this are not used
VOICES = {}                               # theme -> recorded narrators that fit, they take turns (styles/sounds.py)
BEDS = {}                                 # theme -> background sounds that fit, they take turns
EFFECTS = {}                              # theme -> sound effects that fit, they take turns
ONLY_RECORDED = False                     # True: the narrator is recorded by hand and saved next to the clips, no made voice stands in
BRAND_LOOK = "corner"                     # how the page shows itself on the picture: corner or band (styles/film.py)
STYLES = {}                               # theme -> editing styles that fit, best first (render_styles.py)
LOOK = {}                                 # a page on the shared base: its colours, font, badge, title and sound sign (cities/PAGES.md)
STYLE_LIMITS = {}                         # shared base: edit -> how many reels must pass before it comes again
SACRED_STYLES = []                        # shared base: the only edits for mosques, shrines and graves
ONLY_APPROVED = False                     # True: only make queued scripts with approved footage, never invent a reel
CREDITS_LOG = True                        # write creators to data/credits.csv (public)
LIBRARY = ASSETS / "library"
TOPICS = ROOT / "content" / "topics.json"

# Weekly themes (Mon=0)
THEMES = {
    0: "khabar",    # local news explained
    1: "khana",     # food spot
    2: "tareekh",   # history; takes turns with "pride", see ALTERNATE
    3: "modern_food",      # Modern Bahawalpur: restaurants and cafes, chosen by Google reviews
    4: "sair",      # places & culture
    5: "property_students",
    6: "modern_business",  # Modern Bahawalpur: malls, growing businesses, new openings
}
# Themes that share a day: whichever was made longer ago goes next
ALTERNATE = {"tareekh": ["tareekh", "pride"]}
# Themes about businesses: only places that passed the Google review check (pipeline/places.py)
BUSINESS_THEMES = ("modern_food", "modern_business")

# Topics the page never touches (legal safety in Pakistan)
BLOCKED_TOPICS = [
    "politics", "political parties", "elections", "religion", "sectarian", "blasphemy",
    "army", "military", "courts", "crime", "murder", "rape", "terror", "protest",
]

if CITY != "bahawalpur":
    import json as _json
    CITY_DIR = ROOT / "cities" / CITY
    for _k, _v in _json.loads((CITY_DIR / "city.json").read_text(encoding="utf-8")).items():
        if _k not in globals():
            raise KeyError(f"cities/{CITY}/city.json: unknown setting {_k}")
        globals()[_k] = {int(k): v for k, v in _v.items()} if _k == "THEMES" else tuple(
            int(_v[i:i + 2], 16) for i in (1, 3, 5)) if isinstance(_v, str) and _v[:1] == "#" and len(_v) == 7 else _v
    BRAND, DATA = CITY_DIR / "brand", CITY_DIR / "data"
    QUEUE, DONE = CITY_DIR / "content" / "queue", CITY_DIR / "content" / "done"
    TOPICS = CITY_DIR / "content" / "topics.json"
    PRIVATE = WORK / "private"            # approved clips, unpacked at run time and never committed
    LIBRARY = PRIVATE / "library"

for p in (WORK, OUT, DONE, DATA):
    p.mkdir(parents=True, exist_ok=True)
