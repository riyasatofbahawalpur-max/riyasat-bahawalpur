"""Urdu narration.

Default engine: Gemini speech (free with the Gemini key), directed to sound like a native Pakistani storyteller.
Backup engine: Microsoft edge-tts (used automatically if Gemini speech is unavailable).
Subtitle word timings: from edge-tts when it is used; for Gemini, estimated from the audio itself
(speech/silence detection + word lengths), which keeps the gold word-by-word highlight in sync.
"""
import shutil
import asyncio, os, json, re, subprocess, time, wave
from pathlib import Path
from . import config

C = config
STYLE = os.getenv("VOICE_STYLE") or (
    f"Narrate this in natural, native Pakistani Urdu, {C.STORYTELLER} "
    "Pronounce every word the Pakistani Urdu way — not Hindi, and no English accent. "
    "Leave a clear one-second pause between paragraphs. Say only the text, nothing else:")
TTS_MODELS = [m for m in [os.getenv("GEMINI_TTS_MODEL"), "gemini-3.1-flash-tts-preview",
                          "gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"] if m]


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


# ---------------- Gemini speech ----------------

_dead_models = set()


def _write_audio(raw, mime, rate, path):
    """Save whatever Gemini returned (wav/mp3/raw PCM) as a trimmed mp3."""
    import base64
    data = base64.b64decode(raw) if isinstance(raw, str) else raw
    mime = (mime or "").lower()
    tmp = str(path) + (".wav" if ("wav" in mime or "pcm" in mime or "l16" in mime or not mime) else ".bin")
    if "wav" in mime or "mp3" in mime or "mpeg" in mime or "ogg" in mime or "flac" in mime or "aac" in mime:
        open(tmp, "wb").write(data)
    else:                                   # raw 16-bit PCM
        m = re.search(r"rate=(\d+)", mime)
        with wave.open(tmp, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(int(m.group(1)) if m else (rate or 24000))
            w.writeframes(data)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-af",
                    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
                    "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.15,areverse",
                    "-c:a", "libmp3lame", "-q:a", "2", str(path)], check=True)
    os.remove(tmp)


API = "https://generativelanguage.googleapis.com/v1beta"


def _find_audio(obj):
    """Find the first {data, mime_type} audio block anywhere in a JSON reply."""
    if isinstance(obj, dict):
        d = obj.get("data")
        mime = obj.get("mime_type") or obj.get("mimeType") or ""
        if isinstance(d, str) and len(d) > 1000 and ("audio" in mime or obj.get("type") == "audio"):
            return d, mime, obj.get("sample_rate") or obj.get("sampleRate")
        for v in obj.values():
            r = _find_audio(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_audio(v)
            if r:
                return r
    return None


def _tts_request(model, text, voice_name, read_timeout):
    """Plain HTTPS call (no hidden SDK retries), so a slow request fails fast with a real reason."""
    import requests
    key = {"x-goog-api-key": C.GEMINI_KEY}
    prompt = f"{STYLE}\n\n{text}"
    if model.startswith("gemini-2.5"):
        url = f"{API}/models/{model}:generateContent"
        body = {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}}}}
    else:
        url = f"{API}/interactions"
        body = {"model": model, "input": prompt, "response_modalities": ["audio"],
                "generation_config": {"speech_config": [{"voice": voice_name, "language": "ur-PK"}]}}
    r = requests.post(url, headers=key, json=body, timeout=(15, read_timeout))
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    found = _find_audio(r.json())
    if not found:
        raise RuntimeError(f"no audio in reply: {r.text[:300]}")
    return found


def gemini_tts(text, path, voice_name, read_timeout=None):
    read_timeout = read_timeout or int(60 + len(text) * 0.4)
    last = None
    for model in TTS_MODELS:
        if model in _dead_models:
            continue
        for attempt in range(5):
            t0 = time.time()
            try:
                print(f"[voice] asking {model} ({voice_name}, {len(text)} chars)", flush=True)
                data, mime, rate = _tts_request(model, text, voice_name, read_timeout)
                _write_audio(data, mime, rate, path)
                dur = _duration(path)
                words = len(text.split())
                if dur < words / 4.5:            # far too short: the model skipped part of the text
                    raise RuntimeError(f"audio too short ({dur:.1f}s for {words} words)")
                print(f"[voice]   ok in {time.time() - t0:.0f}s ({dur:.1f}s audio)", flush=True)
                # keep one model for the whole reel so the voice never changes mid-video
                for m in TTS_MODELS:
                    if m != model:
                        _dead_models.add(m)
                return model
            except Exception as e:
                last = e
                msg = str(e)
                print(f"[voice]   {model} failed after {time.time() - t0:.0f}s: {msg[:220]}", flush=True)
                if "too short" in msg:
                    break
                if any(k in msg for k in ("HTTP 400", "HTTP 404", "HTTP 403")):
                    _dead_models.add(model)
                    break
                if "HTTP 429" in msg:
                    m = re.search(r"retry in ([\d.]+)s", msg) or re.search(r'"retryDelay": "(\d+)s"', msg)
                    wait = min(65, float(m.group(1)) + 2) if m else 35   # per-minute limit: wait it out
                    if "PerDay" in msg or "per day" in msg.lower():
                        _dead_models.add(model)  # daily limit used up: skip this model for the rest of the run
                        break
                    time.sleep(wait)
                else:
                    if attempt >= 1:
                        break                    # a second non-quota failure: try the next model
                    time.sleep(5)
    raise RuntimeError(f"Gemini speech unavailable: {last}")


def estimate_words(text, path, dur):
    """Word timings from the audio: find voiced stretches, then spread words by length,
    with extra weight for pauses at punctuation."""
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                          "silencedetect=noise=-38dB:d=0.22", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    # voiced segments between silences
    segs, cur = [], 0.0
    for s, e in zip(starts, ends + [dur] * (len(starts) - len(ends))):
        if s - cur > 0.15:
            segs.append((cur, s))
        cur = e
    if dur - cur > 0.15:
        segs.append((cur, dur))
    if not segs:
        segs = [(0.0, dur)]
    words = text.split()
    # phrases split at punctuation; if they match the speech stretches 1:1, place each phrase in its own stretch
    phrases, cur_p = [], []
    for w in words:
        cur_p.append(w)
        if re.search(r"[…،۔؟,.!?]$", w):
            phrases.append(cur_p)
            cur_p = []
    if cur_p:
        phrases.append(cur_p)
    if len(phrases) == len(segs) and len(segs) > 1:
        out = []
        for ph, (a, b) in zip(phrases, segs):
            wts = [max(1, len(w)) for w in ph]
            t = a
            for w, wt in zip(ph, wts):
                span = (b - a) * wt / sum(wts)
                out.append({"text": w, "start": round(t, 3), "end": round(t + span, 3)})
                t += span
        return out
    weights = [max(1, len(w)) for w in words]
    total_voiced = sum(b - a for a, b in segs)
    total_w = sum(weights)
    out, wi, acc = [], 0, 0.0
    # walk the voiced timeline, placing words proportionally
    timeline = []
    for a, b in segs:
        timeline.append((a, b, acc, acc + (b - a)))
        acc += b - a

    def at(voiced_t):
        for a, b, v0, v1 in timeline:
            if voiced_t <= v1:
                return a + (voiced_t - v0)
        return timeline[-1][1]
    pos = 0.0
    for w, wt in zip(words, weights):
        span = total_voiced * wt / total_w
        out.append({"text": w, "start": round(at(pos), 3), "end": round(at(pos + span), 3)})
        pos += span
    return out


# ---------------- Microsoft backup ----------------

async def _edge(text, path):
    import edge_tts
    com = edge_tts.Communicate(text, C.VOICE, rate=C.VOICE_RATE, boundary="WordBoundary")
    words = []
    with open(path, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"text": chunk["text"], "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


def _silent(text, path):
    ws = text.split()
    dur = max(2.0, len(ws) / 2.6)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=24000:cl=mono", "-t", f"{dur:.2f}", "-c:a", "libmp3lame", str(path)], check=True)
    step = dur / len(ws)
    return [{"text": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(ws)]


_gemini_off = [False]
_fails = [0]


def pick_voice():
    """Rotate through the chosen voices by posting date, so consecutive days always differ."""
    if C.GEMINI_VOICE:
        return C.GEMINI_VOICE
    import datetime as _d
    day = (os.getenv("FOR_DATE") or "").strip() or (_d.datetime.utcnow() + _d.timedelta(hours=5)).strftime("%Y-%m-%d")
    n = _d.date.fromisoformat(day).toordinal()
    return C.GEMINI_VOICES[n % len(C.GEMINI_VOICES)].strip()


def _run_limited(fn, limit, *a):
    """Run fn in a daemon thread with a hard time limit (a stuck request can never hold up the run or its exit)."""
    import threading
    box = {}

    def go():
        try:
            box["ok"] = fn(*a)
        except Exception as e:
            box["err"] = e
    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(limit)
    if t.is_alive():
        raise RuntimeError(f"Gemini speech timed out after {limit}s")
    if "err" in box:
        raise box["err"]
    return box["ok"]


def speak(text, path, voice_name=None):
    """Returns (words, engine)."""
    voice_name = voice_name or pick_voice()
    if os.getenv("SILENT_VOICE"):
        return _silent(text, path), "silent"
    if C.VOICE_ENGINE == "gemini" and C.GEMINI_KEY and not _gemini_off[0]:
        try:
            model = _run_limited(gemini_tts, 400, text, path, voice_name)
            return estimate_words(text, path, _duration(path)), f"gemini:{model}:{voice_name}"
        except Exception as e:
            _fails[0] += 1
            if _fails[0] >= 2:
                _gemini_off[0] = True
            print(f"[voice] Gemini speech failed, using Microsoft voice: {e!s:.200}", flush=True)
    for attempt in range(3):
        try:
            return asyncio.run(_edge(text, path)), "edge"
        except Exception as e:
            print(f"[voice] retry {attempt + 1}: {e}")
    raise RuntimeError("Voice generation failed")


def _silences(path, noise="-38dB", d=0.35):
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                          f"silencedetect=noise={noise}:d={d}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return [(a, b) for a, b in zip(st, en)]


def _cuts_by_clause(scenes, listen, dur):
    """The pauses that end each scene, found by laying every clause of the words (… ، ۔) on the pauses in order.
    A scene can end on a shorter pause than the ones inside it, so the longest pauses alone are not enough.
    listen(noise) gives the pauses heard at that level. None when the reading has fewer pauses than scenes.
    Two clauses of one scene may be read in one breath, with no pause between them."""
    import math, re
    JOIN = 0.25                                  # the price of two clauses read in one breath
    clauses, ends = [], []
    for sc in scenes:
        clauses += [len(c.strip()) for c in re.split(r"[…،۔؟!]+", sc["vo"]) if c.strip()]
        ends.append(len(clauses) - 1)
    n, INF, found = len(clauses), float("inf"), None
    first = [next(e for e in [-1] + ends[:-1] if e < i and not any(e < f < i for f in ends)) + 1 for i in range(n)]
    for noise in ("-38dB", "-34dB", "-30dB", "-27dB"):
        gaps = listen(noise)
        m = len(gaps)
        if m < len(scenes) - 1:
            continue
        quiet = sum(y - x for x, y in gaps)
        rate = (dur - quiet) / sum(clauses)
        starts, stops = [0.0] + [y for _, y in gaps], [x for x, _ in gaps] + [dur]
        fit = lambda c, a, b: math.log(max(0.05, stops[b] - starts[a]) / (c * rate + 0.1)) ** 2
        cost = [[INF] * (m + 1) for _ in range(n)]               # clause i ends at pause j (m: the end of the recording)
        back = [[None] * (m + 1) for _ in range(n)]
        for i in range(n):
            for h in range(first[i], i + 1):                     # clauses h to i, all of one scene, read without a pause
                size, join = sum(clauses[h:i + 1]), JOIN * (i - h)
                for j in range(m + 1):
                    for k in range(-1 if h == 0 else 0, 0 if h == 0 else j):
                        before = 0 if h == 0 else cost[h - 1][k] - 0.3 * (gaps[k][1] - gaps[k][0])
                        c = before + join + fit(size, k + 1, j)
                        if c < cost[i][j]:
                            cost[i][j], back[i][j] = c, (h - 1, k)
        if cost[n - 1][m] < INF and (found is None or cost[n - 1][m] < found[0]):
            at, i, j = {}, n - 1, m
            while i >= 0:
                at[i] = j
                i, j = back[i][j]
            found = (cost[n - 1][m], [gaps[at[e]] for e in ends[:-1]])
    return found and found[1]


def narrate_whole(scenes, workdir, voice_name, saved=None):
    """One Gemini request for the whole reel (free-tier speech has a small daily request limit),
    then cut it into scenes at the longest pauses. Returns True if it worked."""
    full = workdir / "vo_full.mp3"
    text = "\n\n".join(sc["vo"].strip() for sc in scenes)
    t0 = time.time()
    if saved:                                    # the same words were read before: a new edit costs no voice request
        shutil.copy(saved, full)
        model = "saved"
    else:
        model = _run_limited(gemini_tts, 600, text, full, voice_name)
    dur = _duration(full)
    print(f"[voice] whole narration in one request: {dur:.1f}s audio in {time.time() - t0:.0f}s", flush=True)
    n = len(scenes)
    inside = lambda found: [g for g in found if g[0] > 0.3 and g[1] < dur - 0.3]
    gaps = inside(_silences(full, d=0.25))
    if C.CITY != "bahawalpur":                   # some readings have a breath or hiss in the pauses: use the level that hears them best
        nth = lambda gs: sorted((y - x for x, y in gs), reverse=True)[n - 2] if len(gs) >= n - 1 else 0
        gaps = max([gaps] + [inside(_silences(full, noise=f"{db}dB", d=0.25)) for db in (-34, -30, -27)], key=nth)
    chars = [max(1, len(sc["vo"])) for sc in scenes]
    by_clause = C.CITY != "bahawalpur" and _cuts_by_clause(scenes, lambda noise: inside(_silences(full, noise=noise, d=0.15)), dur)
    import math
    # pick the n-1 pauses that are long (paragraph breaks) AND give each scene a length that fits its text
    m = len(gaps)
    if m < n - 1:
        raise RuntimeError("could not find scene pauses")
    mid = [(x + y) / 2 for x, y in gaps]
    exp = [dur * c / sum(chars) for c in chars]
    INF = float("inf")
    best = [[INF] * m for _ in range(n - 1)]
    back = [[-1] * m for _ in range(n - 1)]
    for j in range(m):
        best[0][j] = 2.5 * math.log(mid[j] / exp[0]) ** 2 - (gaps[j][1] - gaps[j][0])
    for i in range(1, n - 1):
        for j in range(i, m):
            for k in range(i - 1, j):
                if best[i - 1][k] == INF:
                    continue
                c = best[i - 1][k] + 2.5 * math.log((mid[j] - mid[k]) / exp[i]) ** 2 - (gaps[j][1] - gaps[j][0])
                if c < best[i][j]:
                    best[i][j], back[i][j] = c, k
    last = min(range(m), key=lambda j: best[n - 2][j] + (2.5 * math.log(max(0.01, dur - mid[j]) / exp[-1]) ** 2
                                                         if best[n - 2][j] < INF else INF))
    idx = [last]
    for i in range(n - 2, 0, -1):
        idx.append(back[i][idx[-1]])
    cuts = [gaps[j] for j in sorted(idx)]
    length = lambda gs: sum(y - x for x, y in gs)
    def off(gs):                                                  # how far the worst scene is from the length its words need
        t = [0.0] + [(x + y) / 2 for x, y in gs] + [dur]
        return max(abs(math.log(max(0.05, t[i + 1] - t[i]) / exp[i])) for i in range(n))
    # clearly longer pauses elsewhere, or much better scene lengths without them, mean the clauses were laid wrong
    if by_clause and length(cuts) < 1.5 * length(by_clause) and off(by_clause) < off(cuts) + 0.2:
        cuts = by_clause
    if len(cuts) != n - 1:
        raise RuntimeError("could not find scene pauses")
    print("[voice] pauses used: " + ", ".join(f"{(x + y) / 2:.1f}s({y - x:.2f})" for x, y in cuts), flush=True)
    bounds = [0.0] + [(a + b) / 2 for a, b in cuts] + [dur]
    for i, sc in enumerate(scenes):
        a, b = bounds[i], bounds[i + 1]
        share, want = (b - a) / dur, chars[i] / sum(chars)
        if share < want * 0.4 or share > want * 2.5:
            raise RuntimeError(f"scene {sc['n']} split looks wrong ({share:.2f} vs {want:.2f})")
    for i, sc in enumerate(scenes):
        path = workdir / f"vo_{sc['n']:02d}.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{bounds[i]:.3f}", "-to", f"{bounds[i + 1]:.3f}",
                        "-i", str(full), "-af",
                        "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
                        "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.15,areverse",
                        "-c:a", "libmp3lame", "-q:a", "2", str(path)], check=True)
        sc["audio"] = str(path)
        sc["audio_dur"] = _duration(path)
        sc["words"] = estimate_words(sc["vo"], path, sc["audio_dur"])
    return f"gemini:{model}:{voice_name}"


def _no_backup():
    if os.getenv("ALLOW_BACKUP_VOICE") != "1" and C.VOICE_ENGINE == "gemini" and not os.getenv("SILENT_VOICE"):
        raise SystemExit("[voice] STOPPED: Gemini speech is not available right now (free daily limit used up — it "
                         "resets around 1 PM Pakistan time). Not making the reel with the Microsoft voice. Run it again later.")


def spoken(scenes):
    return "\n".join(sc["vo"].strip() for sc in scenes)


def narrate(scenes, workdir, voice_name=None, saved=None):
    """saved: a folder that may hold voice_full.mp3 and voice.txt from an earlier version with exactly the same words."""
    workdir.mkdir(parents=True, exist_ok=True)
    reel_voice = voice_name or pick_voice()
    old = saved and (saved / "voice_full.mp3").exists() and (saved / "voice.txt").exists() and saved / "voice_full.mp3"
    if old and (saved / "voice.txt").read_text(encoding="utf-8").strip() != spoken(scenes).strip():
        old = None
    if C.ONLY_RECORDED and not os.getenv("SILENT_VOICE"):
        if not old:
            raise RuntimeError("no recording for these words: save voice_full.mp3 and voice.txt next to the clips")
        engine = narrate_whole(scenes, workdir, reel_voice, old)      # if it can't be cut into scenes, the reel stops here
        print(f"[voice] engine: {engine}", flush=True)
        (workdir / "voice.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
        return scenes
    if old or C.VOICE_ENGINE == "gemini" and C.GEMINI_KEY and not os.getenv("SILENT_VOICE"):
        try:
            engine = narrate_whole(scenes, workdir, reel_voice, old)
            print(f"[voice] engine: {engine}", flush=True)
            (workdir / "voice.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
            return scenes
        except Exception as e:
            print(f"[voice] one-request narration failed ({e!s:.200}); trying line by line", flush=True)
    engines = set()
    for sc in scenes:
        path = workdir / f"vo_{sc['n']:02d}.mp3"
        words, engine = speak(sc["vo"], path, reel_voice)
        sc["audio"], sc["audio_dur"], sc["words"], sc["_engine"] = str(path), _duration(path), words, engine
    bad = [sc for sc in scenes if sc["_engine"] == "edge"]
    if bad and len(bad) < len(scenes):
        # one voice per reel: give Gemini another go for the missing lines, else read everything with the backup voice
        time.sleep(60)
        _gemini_off[0] = False
        _fails[0] = 0
        for sc in bad:
            words, engine = speak(sc["vo"], Path(sc["audio"]), reel_voice)
            sc["audio_dur"], sc["words"], sc["_engine"] = _duration(sc["audio"]), words, engine
        if any(sc["_engine"] == "edge" for sc in scenes):
            _no_backup()
            print("[voice] Gemini could not read every line; using the backup voice for the whole reel", flush=True)
            for sc in scenes:
                if sc["_engine"] != "edge":
                    sc["words"] = asyncio.run(_edge(sc["vo"], sc["audio"]))
                    sc["audio_dur"], sc["_engine"] = _duration(sc["audio"]), "edge"
    if all(sc["_engine"] == "edge" for sc in scenes):
        _no_backup()
    for sc in scenes:
        engines.add(sc.pop("_engine"))
    print(f"[voice] engine: {', '.join(sorted(engines))}", flush=True)
    (workdir / "voice.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    return scenes


SAMPLE = ("ذرا سوچیے… آپ کسی کے لیے ایک محل بنوائیں… اور وہ صرف ایک رات رہ کر چلا جائے۔ "
          "یہ کہانی ہے بہاولپور کے نور محل کی۔")


def discover_tts_models():
    """Ask Google which speech models this key can use, and try those first."""
    try:
        from .gemini import client
        names = [m.name.split("/")[-1] for m in client().models.list()]
        tts = [n for n in names if "tts" in n.lower() or "speech" in n.lower() or "audio" in n.lower()]
        print(f"[voice] speech-capable models for this key: {tts}", flush=True)
        for n in sorted(tts, key=lambda n: ("pro" in n, "native-audio" in n)):
            if n not in TTS_MODELS:
                TTS_MODELS.insert(0, n)
    except Exception as e:
        print(f"[voice] could not list models: {e!s:.150}", flush=True)


def samples(outdir, voices=("Kore", "Aoede", "Sulafat", "Charon", "Orus")):
    outdir.mkdir(parents=True, exist_ok=True)
    discover_tts_models()
    for v in voices:
        try:
            _, engine = speak(SAMPLE, outdir / f"voice_{v}.mp3", v)
            print(f"[voice] sample {v}: {engine}", flush=True)
        except Exception as e:
            print(f"[voice] sample {v} failed: {e}", flush=True)
    asyncio.run(_edge(SAMPLE, outdir / "voice_OLD_microsoft.mp3"))
