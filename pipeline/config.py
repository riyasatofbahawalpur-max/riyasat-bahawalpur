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

for p in (WORK, OUT, DONE, DATA):
    p.mkdir(parents=True, exist_ok=True)
