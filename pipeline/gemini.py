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


_dead = set()


def _models(preferred):
    seq = [preferred or config.GEMINI_MODEL, config.GEMINI_MODEL] + list(config.GEMINI_FALLBACKS)
    out = []
    for m in seq:
        if m and m not in out and m not in _dead:
            out.append(m)
    return out


def ask_json(prompt, images=None, temperature=0.4, retries=4, model=None):
    """Send a prompt (+ optional list of (bytes, mime)) and parse a JSON reply.
    Tries the preferred model; if Google has retired it (404), moves to the next one automatically."""
    from google.genai import types
    parts = [prompt]
    for data, mime in images or []:
        parts.append(types.Part.from_bytes(data=data, mime_type=mime))
    last = None
    for m in _models(model):
        for attempt in range(retries):
            try:
                r = client().models.generate_content(
                    model=m, contents=parts,
                    config=types.GenerateContentConfig(response_mime_type="application/json",
                                                       temperature=temperature))
                txt = re.sub(r"^```(?:json)?|```$", "", (r.text or "").strip(), flags=re.M).strip()
                return json.loads(txt)
            except Exception as e:
                last = e
                msg = str(e)
                if "NOT_FOUND" in msg or "no longer available" in msg or "not found" in msg.lower():
                    print(f"[gemini] model {m} not available, trying next")
                    _dead.add(m)
                    hint = re.search(r"use models/([A-Za-z0-9.\-]+)", msg)
                    if hint and hint.group(1) not in config.GEMINI_FALLBACKS:
                        config.GEMINI_FALLBACKS.insert(0, hint.group(1))
                    break
                if isinstance(e, json.JSONDecodeError):
                    print("[gemini] reply was not valid JSON, asking again")
                    continue
                wait = 20 * (attempt + 1)
                print(f"[gemini] {m} attempt {attempt + 1} failed: {e!s:.200} — waiting {wait}s")
                time.sleep(wait)
    raise RuntimeError(f"Gemini failed on all models: {last}")
