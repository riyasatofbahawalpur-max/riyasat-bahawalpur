"""Find the beat grid of the music so cuts, transitions and pushes land on the beat.

The code-made bed writes its tempo next to it (bed.wav.bpm), so its grid is exact.
For your own tracks, librosa finds the beats. Returns (beat_times, start_offset):
start the music at start_offset seconds so that beat_times[0] lands at 0 in the video.
"""
from pathlib import Path


def _regular(bpm, seconds, first=0.0):
    p = 60.0 / bpm
    n = int((seconds + 4) / p) + 1
    return [first + i * p for i in range(n)]


def grid(track, seconds):
    track = Path(track)
    side = Path(str(track) + ".bpm")
    if side.exists():
        return _regular(float(side.read_text()), seconds), 0.0, float(side.read_text())
    try:
        import librosa, numpy as np
        y, sr = librosa.load(str(track), sr=22050, mono=True, duration=seconds + 30)
        tempo, frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
        tempo = float(np.atleast_1d(tempo)[0])
        times = librosa.frames_to_time(frames, sr=sr)
        if tempo > 150:                      # too busy to cut on every beat: use every other one
            times, tempo = times[::2], tempo / 2
        elif tempo < 70 and len(times) > 2:  # very slow: add the half-beats
            mids = (times[:-1] + times[1:]) / 2
            times, tempo = np.sort(np.concatenate([times, mids])), tempo * 2
        # skip a quiet intro: start where the music has energy
        rms = librosa.feature.rms(y=y)[0]
        loud = librosa.frames_to_time(np.argmax(rms > 0.5 * rms.max()), sr=sr)
        times = [float(t) for t in times if t >= max(0.0, loud - 0.3)]
        if len(times) < 8:
            raise ValueError("too few beats")
        start = times[0]
        beats = [t - start for t in times]
        # pad past the end of the track's detected beats with the average period
        per = (beats[-1] - beats[0]) / (len(beats) - 1)
        while beats[-1] < seconds + 4:
            beats.append(beats[-1] + per)
        print(f"[beats] {track.name}: about {tempo:.0f} bpm, music starts at {start:.2f}s")
        return beats, start, tempo
    except Exception as e:
        print(f"[beats] could not read beats ({e!s:.80}); using a steady 100 bpm grid")
        return _regular(100, seconds), 0.0, 100.0
