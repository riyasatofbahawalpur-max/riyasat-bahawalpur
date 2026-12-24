"""Judge Bahawalpur businesses by their Google Business Profile reviews (public Google Maps pages, no key, free).

python -m pipeline.places "restaurant" "cafe"        # search, shortlist, read the newest reviews, save verdicts
python -m pipeline.places "=Some Place" "=Other"     # check these exact places

Verdicts go to data/businesses.json. No reviewer names or ids are ever saved or printed.
Only "pass" places may be called good or best; "new" places have too few reviews for that.
"""
import argparse, datetime, json, re, urllib.parse
from . import config

FILE = config.DATA / "businesses.json"
CENTRE = (29.3956, 71.6836)
RADIUS_DEG = 0.25         # ~25 km around the city
FRESH_DAYS = 60           # verdicts older than this must be checked again

MIN_REVIEWS, MIN_RATING = 150, 4.2
MIN_REVIEWS_NEW, MIN_RATING_NEW = 25, 4.3
MIN_RECENT_AVG, MAX_RECENT_BAD = 4.0, 0.20
NEWEST = 30


def _num(text):
    m = re.search(r"[\d,]+", text or "")
    return int(m.group().replace(",", "")) if m else 0


class Maps:
    """Reads public Google Maps pages slowly with an ordinary browser. If Google says no, it stops; it never works around it."""

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self.page = self._browser.new_page(locale="en-US", viewport={"width": 1300, "height": 1000})
        return self

    def __exit__(self, *_):
        self._browser.close()
        self._pw.stop()

    def _open(self, url):
        self.page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        self.page.wait_for_timeout(4000)
        if "/sorry/" in self.page.url or "unusual traffic" in self.page.content():
            raise RuntimeError("Google asked for a robot check, so the review check stopped. Try again another day.")
        if "consent.google" in self.page.url:
            self.page.get_by_role("button", name="Reject all").first.click()
            self.page.wait_for_timeout(4000)

    def search(self, term, limit=20):
        self._open("https://www.google.com/maps/search/" + urllib.parse.quote_plus(term) + f"/@{CENTRE[0]},{CENTRE[1]},13z?hl=en")
        if "/maps/place/" in self.page.url:         # Google went straight to one place
            return [{"title": self.page.locator("h1").last.inner_text(), "url": self.page.url}]
        for _ in range(4):
            if self.page.locator("a.hfpxzc").count() >= limit:
                break
            self.page.locator("div[role=feed]").first.evaluate("e => e.scrollBy(0, 4000)")
            self.page.wait_for_timeout(1800)
        return self.page.evaluate("""() => [...document.querySelectorAll('a.hfpxzc')].map(a => {
            const card = a.parentElement, s = card.querySelector('span[role=img][aria-label*="star"]');
            const m = (s ? s.ariaLabel : '').match(/([\\d.]+) stars? ([\\d,]+)/);
            return {title: a.ariaLabel, url: a.href, totalScore: m ? +m[1] : 0,
                    reviewsCount: m ? +m[2].replace(/,/g, '') : 0,
                    permanentlyClosed: /Permanently closed/.test(card.innerText),
                    temporarilyClosed: /Temporarily closed/.test(card.innerText)}})""")[:limit]

    def details(self, p):
        """Rating, star counts and the newest reviews of one place."""
        pg = self.page
        self._open(p["url"])
        out = {**p, "title": pg.locator("h1").last.inner_text()}
        grab = lambda sel: (pg.locator(sel).first.inner_text() if pg.locator(sel).count() else "")
        out["categoryName"] = grab("button[jsaction*='category']")
        out["address"] = grab("button[data-item-id='address']").replace("\ue0c8", "").strip()
        body = pg.locator("div[role=main]").last.inner_text()
        out["permanentlyClosed"], out["temporarilyClosed"] = "Permanently closed" in body, "Temporarily closed" in body
        tab = pg.locator("button[role=tab][aria-label^='Reviews']")
        if not tab.count():
            print(f"[places] {out['title']}: Google showed no Reviews tab")
            return {**out, "reviews": []}
        tab.first.click()
        pg.wait_for_timeout(3000)
        stars = {int(l[0]): _num(l.split(",", 1)[1]) for l in pg.evaluate(
            "() => [...document.querySelectorAll('tr[role=img]')].map(x => x.ariaLabel || '')") if re.match(r"[1-5] stars?,", l)}
        if sum(stars.values()):
            out["reviewsCount"] = sum(stars.values())
            out["totalScore"] = round(sum(k * v for k, v in stars.items()) / out["reviewsCount"], 1)
        sort = pg.locator("button[aria-label='Sort reviews'], button[aria-label='Most relevant']")
        if sort.count():
            sort.first.click()
            pg.wait_for_timeout(1200)
            newest = pg.get_by_role("menuitemradio", name="Newest")
            if newest.count():
                newest.first.click()
                pg.wait_for_timeout(3000)
                out["sorted"] = "newest"
        cards = pg.locator("div[data-review-id][aria-label]")
        for _ in range(8):
            if cards.count() >= NEWEST or not cards.count():
                break
            cards.last.scroll_into_view_if_needed()
            pg.wait_for_timeout(1500)
        out["reviews"] = [{"stars": _num(r["stars"]), "text": r["text"], "ago": r["ago"],
                           "reviewerNumberOfReviews": _num(r["by"]) if "review" in r["by"] else None}
                          for r in pg.evaluate("""() => [...document.querySelectorAll('div[data-review-id][aria-label]')].map(d => ({
            stars: (d.querySelector('span[role=img][aria-label*="star"]') || {}).ariaLabel || '',
            text: (d.querySelector('.MyEned') || {}).innerText || '',
            ago: ((d.innerText.match(/(?:an?|\\d+) (?:minute|hour|day|week|month|year)s? ago/) || [])[0]) || '',
            by: ((d.innerText.match(/[\\d,]+ reviews?/) || [])[0]) || ''}))""")][:NEWEST]
        return out


def _latlng(url):
    m = re.search(r"!3d(-?[\d.]+)!4d(-?[\d.]+)", url or "")
    return (float(m[1]), float(m[2])) if m else None


def in_city(p):
    at = _latlng(p.get("url"))
    return bool(at) and abs(at[0] - CENTRE[0]) < RADIUS_DEG and abs(at[1] - CENTRE[1]) < RADIUS_DEG


def place_id(url):
    m = re.search(r"0x[0-9a-f]+:0x[0-9a-f]+", url or "")
    return m.group() if m else None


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
    days = [r["ago"] for r in five if re.search("minute|hour|day", r.get("ago") or "")]
    if len(five) >= 10 and days and max(days.count(d) for d in set(days)) / len(five) >= 0.5:
        flags.append("half or more of the new 5-star reviews came on one day")
    why += flags

    verdict = "fail" if why else ("pass" if n >= MIN_REVIEWS else "new")
    said = [re.sub(r"\s+", " ", re.sub(r"(…|\.\.\.)?\s*More$", "", r["text"].strip())).strip()[:160] for r in revs if len(r.get("text") or "") > 25]
    return {
        "name": p.get("title"), "place_id": place_id(p.get("url")), "category": p.get("categoryName"),
        "address": p.get("address"), "maps_url": "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote_plus(f"{p.get('title')} Bahawalpur"),
        "verdict": verdict, "why": why, "rating": rating, "reviews": n,
        "newest_read": len(revs), "newest_avg": recent, "newest_bad_share": round(bad, 2),
        "newest_from": revs[0].get("ago") if revs else None, "newest_back_to": revs[-1].get("ago") if revs else None,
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
    exact = [s[1:].strip() for s in searches if s.startswith("=")]
    wide = [s.strip() for s in searches if s.strip() and not s.startswith("=")]
    with Maps() as maps:
        return _check(maps, exact, wide, kind, top)


def _check(maps, exact, wide, kind, top):
    found = {}
    for s in exact + wide:
        for p in maps.search(f"{s} in Bahawalpur"):
            if place_id(p["url"]):
                found.setdefault(place_id(p["url"]), p)
    print("DEBUG", maps.page.evaluate("() => { const a = document.querySelector('a.hfpxzc'); return a.parentElement.innerText + ' || ' + [...a.parentElement.querySelectorAll('[aria-label]')].map(x => x.tagName + ':' + x.getAttribute('role') + ':' + x.ariaLabel).join(' | ') }"))
    first = maps.details(next(iter(found.values())))
    print("DEBUG2", {k: v for k, v in first.items() if k != "reviews"}, len(first["reviews"]), [{**r, "text": r["text"][:40]} for r in first["reviews"][:3]])
    print("DEBUG3", repr(maps.page.locator("div[role=main]").last.inner_text()[:900]))
    pool = [p for p in found.values() if in_city(p) and is_open(p)]
    print(f"[places] {len(found)} places found, {len(pool)} open and in Bahawalpur")
    for p in sorted(pool, key=lambda p: -(p.get("reviewsCount") or 0)):
        print(f"   {p.get('totalScore')} ({p.get('reviewsCount')})  {p.get('title')}")
    if exact and not wide:
        short = [p for p in pool if any(e.lower() in (p.get("title") or "").lower() for e in exact)]
    else:
        short = [p for p in pool if (p.get("reviewsCount") or 0) >= MIN_REVIEWS_NEW and (p.get("totalScore") or 0) >= MIN_RATING]
    short.sort(key=lambda p: -weighted(p.get("totalScore") or 0, p.get("reviewsCount") or 0))
    short = short[:top]
    if not short:
        print("[places] nothing worth reading the reviews of")
        return []
    results = [{**judge(maps.details(p)), "kind": kind} for p in short]
    save(results)
    for r in results:
        print(f"[places] {r['verdict'].upper():4} {r['name']}: {r['rating']} from {r['reviews']}, newest "
              f"{r['newest_read']} (back to {r['newest_back_to']}) average {r['newest_avg']}. {'; '.join(r['why'])}")
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("searches", nargs="+")
    ap.add_argument("--kind", choices=["modern_food", "modern_business"], required=True)
    ap.add_argument("--top", type=int, default=6)
    a = ap.parse_args()
    check([s for x in a.searches for s in x.split(",") if s.strip()], a.kind, a.top)
