"""Optional agent voiceover with a cloned voice (Chatterbox, MIT licence, free, runs on the CPU here).

Off unless BOTH are given: a link to a 10 to 20 second recording the agent made themselves, and the
consent box ticked. The consent record (who ticked it, when, which recording) goes into info.json.
Chatterbox marks its audio with an inaudible watermark (Resemble AI's PerTh) so it can be identified as AI.
The script is written by Gemini from what the photos show, kept Fair Housing safe, or you can pass your own.
"""
import hashlib, os, subprocess, sys, time
from pathlib import Path

SCRIPT_PROMPT = """Write a voiceover script for a {sec:.0f}-second Instagram listing reel, spoken by the listing agent
in the first person. About {words} words. Warm, confident, natural, short sentences, no hashtags or emoji.
Order: a hook about the best room, then a quick walk through the rooms shown, then price and a call to action.
Rooms in order: {rooms}.
Facts: {facts}.
Call to action: "{cta}".
US Fair Housing rules: describe only the property. Never mention or imply who should live there (families,
couples, kids, age, religion, disability, nationality), never mention schools, safety, crime or the
neighbourhood's people. No claims beyond the facts and the rooms listed.
Return JSON: {{"script": ""}}"""


def write_script(rooms, facts, cta, sec):
    from pipeline import gemini
    words = int(sec * 2.3)
    f = ", ".join(f"{k}: {v}" for k, v in facts.items() if v and k in ("price", "beds", "baths", "sqft", "street", "city_line"))
    r = gemini.ask_json(SCRIPT_PROMPT.format(sec=sec, words=words, rooms=", ".join(rooms), facts=f, cta=cta), temperature=0.6)
    return " ".join(str(r.get("script", "")).split())


def _install():
    try:
        import chatterbox  # noqa: F401
        return True
    except Exception:
        pass
    print("[voice] installing Chatterbox (CPU)...", flush=True)
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "chatterbox-tts", "torchaudio",
                        "--extra-index-url", "https://download.pytorch.org/whl/cpu"], capture_output=True, text=True)
    if r.returncode:
        print("[voice] install failed:", (r.stdout + r.stderr)[-400:])
        return False
    return True


def make(sample_url, consent, script, rooms, facts, cta, sec, workdir, agent_name=""):
    """Returns (wav_path or None, record dict for info.json)."""
    rec = {"enabled": False}
    if not sample_url:
        return None, rec
    if not consent:
        rec["skipped"] = "voice sample given but the consent box was not ticked, so no voiceover"
        print("[voice]", rec["skipped"])
        return None, rec
    from . import photos as P
    work = Path(workdir) / "voice"; work.mkdir(parents=True, exist_ok=True)
    try:
        raw = P.download([sample_url], work / "in")
        if not raw:
            raise RuntimeError("could not download the voice sample")
        ref = work / "ref.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw[0]), "-t", "20", "-ac", "1", "-ar", "24000",
                        "-af", "silenceremove=start_periods=1:start_threshold=-45dB,loudnorm", str(ref)], check=True)
        rec.update({"enabled": True, "agent": agent_name, "consent_ticked_by": os.getenv("GITHUB_ACTOR", "local"),
                    "consent_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "sample_sha256": hashlib.sha256(Path(raw[0]).read_bytes()).hexdigest()[:16],
                    "model": "Chatterbox (Resemble AI, MIT), audio carries the PerTh AI watermark"})
        text = script or write_script(rooms, facts, cta, sec - 2.5)
        if not text:
            raise RuntimeError("no script")
        rec["script"] = text
        if not _install():
            raise RuntimeError("Chatterbox could not be installed")
        import torch, torchaudio as ta
        from chatterbox.tts import ChatterboxTTS
        torch.set_num_threads(os.cpu_count() or 4)
        model = ChatterboxTTS.from_pretrained(device="cpu")
        # one sentence at a time keeps the pacing natural and the CPU memory low
        import re
        parts = [p for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        wavs = []
        for p in parts:
            w = model.generate(p, audio_prompt_path=str(ref), exaggeration=0.45, cfg_weight=0.5)
            wavs.append(w)
            wavs.append(torch.zeros(1, int(model.sr * 0.18)))
        out = work / "voice.wav"
        ta.save(str(out), torch.cat(wavs, dim=1), model.sr)
        # keep it inside the reel: speed up slightly if it runs long
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True).stdout or 0)
        room = sec - 1.5
        if dur > room:
            fast = work / "voice_fit.wav"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-af", f"atempo={min(1.25, dur / room):.3f}", str(fast)], check=True)
            out = fast
        rec["seconds"] = round(dur, 1)
        print(f"[voice] voiceover ready ({dur:.1f}s)")
        return out, rec
    except Exception as e:
        rec["enabled"] = False
        rec["error"] = f"{e!s:.200}"
        print("[voice] skipped:", rec["error"])
        return None, rec
