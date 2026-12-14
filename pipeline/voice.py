"""Urdu narration with the free Microsoft neural voice (edge-tts), with word timings for subtitles."""
import asyncio, os, json, subprocess
from . import config


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


async def _tts(text, path):
    import edge_tts
    com = edge_tts.Communicate(text, config.VOICE, rate=config.VOICE_RATE, boundary="WordBoundary")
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
    """Local test mode: silent audio sized like real speech (~2.6 words/sec)."""
    ws = text.split()
    dur = max(2.0, len(ws) / 2.6)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=24000:cl=mono", "-t", f"{dur:.2f}", "-c:a", "libmp3lame", str(path)], check=True)
    step = dur / len(ws)
    return [{"text": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(ws)]


def narrate(scenes, workdir):
    workdir.mkdir(parents=True, exist_ok=True)
    for sc in scenes:
        path = workdir / f"vo_{sc['n']:02d}.mp3"
        if os.getenv("SILENT_VOICE"):
            words = _silent(sc["vo"], path)
        else:
            for attempt in range(3):
                try:
                    words = asyncio.run(_tts(sc["vo"], path))
                    break
                except Exception as e:
                    print(f"[voice] retry {attempt + 1}: {e}")
            else:
                raise RuntimeError("Voice generation failed")
        sc["audio"] = str(path)
        sc["audio_dur"] = _duration(path)
        sc["words"] = words
    (workdir / "voice.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    return scenes
