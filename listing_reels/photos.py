"""Get listing photos + facts: from a Zillow address (Apify), from photo links, or from a local folder."""
import os, re, json
from pathlib import Path
import requests

APIFY_ACTOR = "delicious_zebu~zillow-property-details-scraper"   # ~$0.001 per address on Apify's free plan
UA = {"User-Agent": "Mozilla/5.0 (listing-reel-bot)"}


def from_zillow(address, token):
    """Look the address up on Zillow through Apify. Returns (facts dict, [photo urls])."""
    url = f"https://api.apify.com/v2/acts/{APIFY_ACTOR}/run-sync-get-dataset-items"
    r = requests.post(url, params={"token": token, "timeout": 240},
                      json={"addresses": [address], "include_zestimate_history": False}, timeout=300)
    r.raise_for_status()
    items = r.json()
    if not items:
        raise SystemExit(f"Zillow had no exact match for: {address}. Check the house number, city/state or ZIP, and unit.")
    it = items[0]
    a = it.get("address") or {}
    if isinstance(a, dict):
        street = a.get("streetAddress", "")
        city_line = ", ".join(x for x in [a.get("city", ""), " ".join(x for x in [a.get("state", ""), a.get("zipcode", "")] if x)] if x)
    else:
        street, city_line = str(a), ""
    attr = it.get("attribution_info") or {}
    facts = {
        "street": street or address, "city_line": city_line,
        "price": it.get("listing_price") or "", "status": it.get("home_status") or "",
        "beds": it.get("bedrooms") or "", "baths": it.get("bathrooms") or "", "sqft": it.get("living_area") or "",
        "listing_agent": attr.get("agentName", ""), "brokerage": it.get("brokerage_name") or attr.get("brokerName", ""),
        "zillow_url": it.get("original_url", ""),
    }
    photos = [p for p in (it.get("photos") or []) if p]
    return facts, photos


def drive_direct(u):
    """Turn a Google Drive 'anyone with the link' file link into a direct download link."""
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:.*&)?id=)([\w-]+)", u)
    return f"https://drive.google.com/uc?export=download&id={m.group(1)}" if m else u


def download(urls, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i, u in enumerate(urls, 1):
        u = drive_direct(u.strip())
        try:
            r = requests.get(u, headers=UA, timeout=60)
            r.raise_for_status()
            if len(r.content) < 20_000:
                print(f"[photos] skipped {u[:80]} (too small)")
                continue
            p = folder / f"{i:02d}.jpg"
            p.write_bytes(r.content)
            out.append(p)
        except Exception as e:
            print(f"[photos] could not download {u[:80]}: {e}")
    return out


def from_folder(folder):
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    return sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in exts)


def split_list(text):
    return [x for x in re.split(r"[\s,]+", text or "") if x.startswith("http")]
