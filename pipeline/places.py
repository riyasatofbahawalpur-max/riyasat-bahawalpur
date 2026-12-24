"""Judge Bahawalpur businesses by their Google Business Profile reviews (Apify's Google Maps scraper, free credit).

python -m pipeline.places "restaurant" "cafe"        # search, shortlist, read the newest reviews, save verdicts
python -m pipeline.places "=Some Place" "=Other"     # check these exact places

Verdicts go to data/businesses.json. No reviewer names or ids are ever saved or printed.
Only "pass" places may be called good or best; "new" places have too few reviews for that.
"""
import argparse, datetime, json, re, time
import requests
from . import config

FILE = config.DATA / "businesses.json"
ACTOR = "https://api.apify.com/v2/acts/compass~crawler-google-places/runs"
MAX_USD = 0.20            # hard cap per Apify run; a normal check costs about 5-15 cents of the free monthly credit
CENTRE = (29.3956, 71.6836)
RADIUS_DEG = 0.25         # ~25 km around the city
FRESH_DAYS = 60           # verdicts older than this must be checked again

MIN_REVIEWS, MIN_RATING = 150, 4.2
MIN_REVIEWS_NEW, MIN_RATING_NEW = 25, 4.3
MIN_RECENT_AVG, MAX_RECENT_BAD = 4.0, 0.20
NEWEST = 30


def _apify(payload, wait=600):
    head = {"Authorization": f"Bearer {config.APIFY_TOKEN}"}
    r = requests.post(ACTOR, params={"maxTotalChargeUsd": MAX_USD}, headers=head, json=payload, timeout=60)
    if r.status_code >= 300:
        raise RuntimeError(f"Apify refused the check ({r.status_code}): {r.text[:200]}")
    run = r.json()["data"]
    end = time.time() + wait
    while run["status"] in ("READY", "RUNNING") and time.time() < end:
        time.sleep(8)
        run = requests.get(f"https://api.apify.com/v2/actor-runs/{run['id']}", headers=head, timeout=60).json()["data"]
    print(f"[places] Apify run {run['status']}, used ${run.get('usageTotalUsd') or 0:.3f} of the free credit", flush=True)
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Apify run did not finish: {run['status']}")
    return requests.get(f"https://api.apify.com/v2/datasets/{run['defaultDatasetId']}/items", headers=head,
                        params={"clean": "true", "format": "json"}, timeout=120).json()


def in_city(p):
    loc = p.get("location") or {}
    if loc.get("lat") is None:
        return False
    return abs(loc["lat"] - CENTRE[0]) < RADIUS_DEG and abs(loc["lng"] - CENTRE[1]) < RADIUS_DEG


def is_open(p):
    return not (p.get("permanentlyClosed") or p.get("temporarilyClosed"))


def weighted(rating, n, prior=4.0, weight=150):
    """A 5.0 from 12 people should not beat a 4.6 from 900."""
    return (rating * n + prior * weight) / (n + weight)


def _share(items, test):
    return sum(1 for x in items if test(x)) / len(items) if items else 0.0


def judge(p, now=None):
    """One place with its newest reviews -> {verdict, why, numbers}. Verdicts: pass, new, fail."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    n, rating = p.get("reviewsCount") or 0, p.get("totalScore") or 0
    revs = [r for r in p.get("reviews") or [] if r.get("stars")]
    recent = round(sum(r["stars"] for r in revs) / len(revs), 2) if revs else None
    bad = _share(revs, lambda r: r["stars"] <= 2)
    why, flags = [], []

    if not is_open(p):
        why.append("closed on Google")
    if len(revs) < 10:
        why.append(f"only {len(revs)} reviews could be read")
    if n < MIN_REVIEWS_NEW:
        why.append(f"only {n} reviews")
    if rating < (MIN_RATING if n >= MIN_REVIEWS else MIN_RATING_NEW):
        why.append(f"rating {rating}")
    if recent is not None and recent < MIN_RECENT_AVG:
        why.append(f"newest reviews average {recent}")
    if bad > MAX_RECENT_BAD:
        why.append(f"{bad:.0%} of the newest reviews are 1-2 stars")

    # signs of bought or asked-for reviews
    five = [r for r in revs if r["stars"] == 5]
    known = [r for r in five if r.get("reviewerNumberOfReviews") is not None]
    if len(known) >= 10 and _share(known, lambda r: r["reviewerNumberOfReviews"] <= 1) >= 0.5:
        flags.append("half or more of the new 5-star reviews are from accounts with a single review")
    days = [r["publishedAtDate"][:10] for r in five if r.get("publishedAtDate")]
    if len(days) >= 10 and max(days.count(d) for d in set(days)) / len(days) >= 0.5:
        flags.append("half or more of the new 5-star reviews came on one day")
    why += flags

    verdict = "fail" if why else ("pass" if n >= MIN_REVIEWS else "new")
    dates = sorted(r["publishedAtDate"][:10] for r in revs if r.get("publishedAtDate"))
    said = [re.sub(r"\s+", " ", r["text"]).strip()[:160] for r in revs if len(r.get("text") or "") > 25]
    return {
        "name": p.get("title"), "place_id": p.get("placeId"), "category": p.get("categoryName"),
        "address": p.get("address"), "maps_url": p.get("url"),
        "verdict": verdict, "why": why, "rating": rating, "reviews": n,
        "newest_read": len(revs), "newest_avg": recent, "newest_bad_share": round(bad, 2),
        "oldest_of_newest": dates[0] if dates else None, "latest_review": dates[-1] if dates else None,
        "people_say": said[:6], "checked": now.strftime("%Y-%m-%d"),
    }


def load():
    return json.loads(FILE.read_text()) if FILE.exists() else []


def save(results):
    new = {r["place_id"]: r for r in results}
    # "kind" and other notes written by hand are kept when a place is checked again
    keep = [{**r, **new.pop(r["place_id"])} if r["place_id"] in new else r for r in load()]
    FILE.write_text(json.dumps(keep + list(new.values()), ensure_ascii=False, indent=1) + "\n")


def approved(kind, today=None):
    """Places the automatic writer may use: passed, right kind, checked recently."""
    today = today or datetime.date.today()
    return [b for b in load() if b["verdict"] == "pass" and b.get("kind") == kind
            and (today - datetime.date.fromisoformat(b["checked"])).days <= FRESH_DAYS]


def check(searches, kind, top=6):
    if not config.APIFY_TOKEN:
        raise SystemExit("[places] APIFY_TOKEN is missing, so Google reviews can't be read")
    exact = [s[1:].strip() for s in searches if s.startswith("=")]
    wide = [s.strip() for s in searches if s.strip() and not s.startswith("=")]
    terms = [f"{s} in Bahawalpur" for s in exact + wide]
    per = 3 if exact and not wide else 12
    found = {p["placeId"]: p for p in _apify({"searchStringsArray": terms, "maxCrawledPlacesPerSearch": per,
                                              "language": "en"}) if p.get("placeId")}
    pool = [p for p in found.values() if in_city(p) and is_open(p)]
    print(f"[places] {len(found)} places found, {len(pool)} open and in Bahawalpur")
    for p in sorted(pool, key=lambda p: -(p.get("reviewsCount") or 0)):
        print(f"   {p.get('totalScore')} ({p.get('reviewsCount')})  {p.get('title')}  [{p.get('categoryName')}]")
    if exact and not wide:
        short = [p for p in pool if any(e.lower() in (p.get("title") or "").lower() for e in exact)]
    else:
        short = [p for p in pool if (p.get("reviewsCount") or 0) >= MIN_REVIEWS_NEW and (p.get("totalScore") or 0) >= MIN_RATING]
    short.sort(key=lambda p: -weighted(p.get("totalScore") or 0, p.get("reviewsCount") or 0))
    short = short[:top]
    if not short:
        print("[places] nothing worth reading the reviews of")
        return []
    full = _apify({"placeIds": [p["placeId"] for p in short], "maxReviews": NEWEST, "reviewsSort": "newest",
                   "reviewsOrigin": "google", "scrapeReviewsPersonalData": True, "language": "en"})
    results = [{**judge(p), "kind": kind} for p in full]
    save(results)
    for r in results:
        print(f"[places] {r['verdict'].upper():4} {r['name']}: {r['rating']} from {r['reviews']}, newest "
              f"{r['newest_read']} average {r['newest_avg']}. {'; '.join(r['why'])}")
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("searches", nargs="+")
    ap.add_argument("--kind", choices=["modern_food", "modern_business"], required=True)
    ap.add_argument("--top", type=int, default=6)
    a = ap.parse_args()
    check([s for x in a.searches for s in x.split(",") if s.strip()], a.kind, a.top)
