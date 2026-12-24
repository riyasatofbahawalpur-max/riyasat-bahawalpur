"""Judge Bahawalpur businesses by their Google Business Profile reviews (Apify's Google Maps scraper, free credit).

python -m pipeline.places "restaurant" "cafe"        # search, shortlist, read the newest reviews, save verdicts
python -m pipeline.places "=Some Place" "=Other"     # check these exact places

Good places go to data/businesses.json. This repo and its logs are public, so places that did not make it are never
saved and never explained, and no reviewer names or ids are saved or printed.
Only "pass" places may be called well rated; "new" places have too few reviews for that.
The footage search uses the same free Apify credit, so check rarely: the saved list covers several weeks.
"""
import argparse, datetime, json, re, time
import requests
from . import config

FILE = config.DATA / "businesses.json"
ACTOR = "https://api.apify.com/v2/acts/compass~crawler-google-places/runs"
MAX_USD = 0.20            # hard cap per Apify run; a normal check costs about 5-15 cents of the free monthly credit
CENTRE = (29.3956, 71.6836)
RADIUS_DEG = 0.25         # ~25 km around the city
FRESH_DAYS = 90           # verdicts older than this must be checked again

MIN_REVIEWS, MIN_RATING = 150, 4.2
MIN_REVIEWS_NEW, MIN_RATING_NEW = 25, 4.3
MIN_RECENT_AVG, MAX_RECENT_BAD = 4.0, 0.20
MAX_SINGLE = 0.5
NEWEST = 30


def _apify(payload, wait=600):
    head = {"Authorization": f"Bearer {config.APIFY_TOKEN}"}
    r = requests.post(ACTOR, params={"maxTotalChargeUsd": MAX_USD}, headers=head, json=payload, timeout=60)
    if "monthly usage" in r.text:
        raise SystemExit("[places] Apify's free monthly credit is used up, so nothing new can be checked "
                         f"until {(re.findall(r'until ([^.]+)', r.text) or ['it resets'])[0]}. "
                         "Use the places already in data/businesses.json.")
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


def verdict(rating, n, read, avg, bad, five, single, one_day, closed=False):
    """Zee's rule in numbers. `read` newest reviews averaged `avg`; `bad` of them gave 1-2 stars; of the `five` that gave
    5 stars, `single` came from accounts with one review and `one_day` arrived on the same day."""
    why = []
    if closed:
        why.append("closed on Google")
    if read < 10:
        why.append(f"only {read} reviews could be read")
    if n < MIN_REVIEWS_NEW:
        why.append(f"only {n} reviews")
    if rating < (MIN_RATING if n >= MIN_REVIEWS else MIN_RATING_NEW):
        why.append(f"rating {rating}")
    if read and avg < MIN_RECENT_AVG:
        why.append(f"newest reviews average {avg}")
    if read and bad / read > MAX_RECENT_BAD:
        why.append(f"{bad} of the newest {read} reviews are 1-2 stars")
    if five >= 10 and single / five > MAX_SINGLE:
        why.append(f"{single} of the {five} newest 5-star reviews are from accounts with a single review")
    if five >= 10 and one_day / five >= 0.5:
        why.append(f"{one_day} of the {five} newest 5-star reviews came on one day")
    return ("fail" if why else "pass" if n >= MIN_REVIEWS else "new"), why


def judge(p, now=None):
    """One place with its newest reviews (Apify's format) -> the record saved in data/businesses.json."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    n, rating = p.get("reviewsCount") or 0, p.get("totalScore") or 0
    revs = [r for r in p.get("reviews") or [] if r.get("stars")]
    five = [r for r in revs if r["stars"] == 5]
    days = [(r.get("publishedAtDate") or "")[:10] for r in five]
    avg = round(sum(r["stars"] for r in revs) / len(revs), 2) if revs else 0
    bad = sum(r["stars"] <= 2 for r in revs)
    result, why = verdict(rating, n, len(revs), avg, bad, len(five),
                          sum(r.get("reviewerNumberOfReviews") == 1 for r in five),
                          max((days.count(d) for d in set(days) if d), default=0), not is_open(p))
    said = [re.sub(r"\s+", " ", r["text"]).strip()[:160] for r in revs if r["stars"] >= 4 and len(r.get("text") or "") > 25]
    return {
        "name": p.get("title"), "place_id": p.get("fid") or p.get("placeId"), "category": p.get("categoryName"),
        "address": p.get("address"), "verdict": result, "why": why, "rating": rating, "reviews": n,
        "newest_read": len(revs), "newest_avg": avg, "newest_bad": bad,
        "people_say": said[:5], "checked": now.strftime("%Y-%m-%d"),
    }


def load():
    return json.loads(FILE.read_text()) if FILE.exists() else []


def save(results):
    """Add or refresh the good places; a saved place that no longer makes it is taken off the list."""
    new = {r["place_id"]: r for r in results}
    # "kind" and other notes written by hand are kept when a place is checked again
    keep = [{**r, **new.pop(r["place_id"])} if r["place_id"] in new else r for r in load()]
    good = [{k: v for k, v in r.items() if k != "why"} for r in keep + list(new.values()) if r["verdict"] != "fail"]
    FILE.write_text(json.dumps(good, ensure_ascii=False, indent=1) + "\n")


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
        if r["verdict"] == "fail":
            print(f"[places] not used: {r['name']}")
        else:
            print(f"[places] {r['verdict'].upper()} {r['name']}: {r['rating']} from {r['reviews']} reviews, "
                  f"newest {r['newest_read']} average {r['newest_avg']}")
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("searches", nargs="+")
    ap.add_argument("--kind", choices=["modern_food", "modern_business"], required=True)
    ap.add_argument("--top", type=int, default=6)
    a = ap.parse_args()
    check([s for x in a.searches for s in x.split(",") if s.strip()], a.kind, a.top)
