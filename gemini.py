"""Small wrapper around the free Gemini API (text + images in, JSON out)."""
import json, time, re
from . import config

_client = None


def client():
    global _client
    if _client is None:
        if not config.GEMINI_KEY:
            raise RuntimeError("GEMINI_API_KEY secret is missing")
        from google import genai
        _client = genai.Client(api_key=config.GEMINI_KEY)
    return _client


def ask_json(prompt, images=None, temperature=0.4, retries=4):
    """Send a prompt (+ optional list of (bytes, mime)) and parse a JSON reply."""
    from google.genai import types
    parts = [prompt]
    for data, mime in images or []:
        parts.append(types.Part.from_bytes(data=data, mime_type=mime))
    last = None
    for attempt in range(retries):
        try:
            r = client().models.generate_content(
                model=config.GEMINI_MODEL,
                contents=parts,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", temperature=temperature),
            )
            txt = r.text or ""
            txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip()
            return json.loads(txt)
        except Exception as e:  # rate limits on the free tier: back off and retry
            last = e
            msg = str(e)
            if "NOT_FOUND" in msg or "no longer available" in msg:
                m = re.search(r"use models/([A-Za-z0-9.\-]+)", msg)
                if m and m.group(1) != config.GEMINI_MODEL:
                    print(f"[gemini] model {config.GEMINI_MODEL} retired, switching to {m.group(1)}")
                    config.GEMINI_MODEL = m.group(1)
                    continue
                raise
            wait = 20 * (attempt + 1)
            print(f"[gemini] attempt {attempt + 1} failed: {e!s:.200} — waiting {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"Gemini failed after {retries} tries: {last}")
