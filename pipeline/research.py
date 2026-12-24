"""Gather facts: local news (Google News RSS + APP), and Wikipedia summaries for evergreen topics."""
import re, html, urllib.parse, xml.etree.ElementTree as ET
import requests
from . import config

UA = {"User-Agent": f"Mozilla/5.0 ({config.PAGE_NAME.replace(' ', '')} research bot)"}


def google_news(query=config.CITY_NAME, limit=25):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + "+when:3d&hl=en-PK&gl=PK&ceid=PK:en")
    try:
        r = requests.get(url, headers=UA, timeout=30)
        root = ET.fromstring(r.content)
    except Exception as e:
        print("[research] google news failed:", e)
        return []
    items = []
    for it in root.iter("item"):
        items.append({
            "title": html.unescape(it.findtext("title", "")),
            "link": it.findtext("link", ""),
            "date": it.findtext("pubDate", ""),
            "source": (it.find("source").text if it.find("source") is not None else ""),
        })
        if len(items) >= limit:
            break
    return items


def app_news(limit=15):
    """Associated Press of Pakistan keeps a tag page for each city."""
    try:
        r = requests.get(config.NEWS_TAG_URL, headers=UA, timeout=30)
    except Exception as e:
        print("[research] APP failed:", e)
        return []
    out = []
    for m in re.finditer(r'<h3[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', r.text, re.S):
        out.append({"title": html.unescape(re.sub("<[^>]+>", "", m.group(2))).strip(),
                    "link": m.group(1), "source": "APP"})
        if len(out) >= limit:
            break
    return out


def page_text(url, max_chars=6000):
    try:
        r = requests.get(url, headers=UA, timeout=30, allow_redirects=True)
        t = re.sub(r"(?is)<(script|style|nav|footer|header).*?</\1>", " ", r.text)
        t = re.sub(r"<[^>]+>", " ", t)
        t = html.unescape(re.sub(r"\s+", " ", t))
        return t[:max_chars]
    except Exception:
        return ""


def wikipedia(topic, sentences_chars=5000):
    """Search English Wikipedia and return the best page's plain-text extract."""
    api = "https://en.wikipedia.org/w/api.php"
    try:
        s = requests.get(api, params={"action": "query", "list": "search", "srsearch": topic,
                                      "format": "json", "srlimit": 1}, headers=UA, timeout=30).json()
        hits = s["query"]["search"]
        if not hits:
            return None
        title = hits[0]["title"]
        p = requests.get(api, params={"action": "query", "prop": "extracts", "explaintext": 1,
                                      "titles": title, "format": "json"}, headers=UA, timeout=30).json()
        page = next(iter(p["query"]["pages"].values()))
        return {"title": title, "url": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
                "text": page.get("extract", "")[:sentences_chars]}
    except Exception as e:
        print("[research] wikipedia failed:", e)
        return None


def commons_images(query, limit=8):
    """Free-licence photos from Wikimedia Commons (fallback visuals)."""
    api = "https://commons.wikimedia.org/w/api.php"
    try:
        r = requests.get(api, params={
            "action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query}",
            "gsrnamespace": 6, "gsrlimit": limit, "prop": "imageinfo",
            "iiprop": "url|extmetadata|size", "iiurlwidth": 1600, "format": "json"},
            headers=UA, timeout=30).json()
    except Exception as e:
        print("[research] commons failed:", e)
        return []
    out = []
    for p in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        artist = re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
        out.append({"url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl"),
                    "title": p.get("title"), "author": artist[:60] or "Wikimedia Commons",
                    "license": meta.get("LicenseShortName", {}).get("value", "")})
    return out


def web_search(query, limit=6):
    """Free web search (DuckDuckGo HTML) -> [{title, url, snippet}]."""
    try:
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": query, "kl": "pk-en"},
                          headers=UA, timeout=30)
    except Exception as e:
        print("[research] web search failed:", e)
        return []
    out = []
    for m in re.finditer(r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
                         r.text, re.S):
        url = m.group(1)
        if "uddg=" in url:
            url = urllib.parse.unquote(url.split("uddg=")[1].split("&")[0])
        clean = lambda x: html.unescape(re.sub("<[^>]+>", "", x)).strip()
        out.append({"title": clean(m.group(2)), "url": url, "snippet": clean(m.group(3))})
        if len(out) >= limit:
            break
    return out


def gather_sources(topic, pages=3):
    """Wikipedia + web search snippets + text of the top pages, as one SOURCES block."""
    parts = []
    wiki = wikipedia(f"{topic} {config.CITY_NAME}")
    if wiki and config.CITY_NAME.lower() in wiki.get("text", "").lower():
        parts.append(f"WIKIPEDIA ({wiki['url']}):\n{wiki['text'][:4000]}")
    hits = web_search(f"{topic} {config.CITY_NAME}")
    for h in hits:
        parts.append(f"SEARCH RESULT: {h['title']} ({h['url']})\n{h['snippet']}")
    for h in hits[:pages]:
        t = page_text(h["url"], 3500)
        if config.CITY_NAME.lower() in t.lower():
            parts.append(f"PAGE ({h['url']}):\n{t}")
    for n in google_news(f"{topic} {config.CITY_NAME}")[:5]:
        parts.append(f"NEWS: {n['title']} ({n['source']})")
    return "\n\n".join(parts)
