"""Finished reels and contact sheets go into a private draft release: only people who can write to this repository see it, and the
branches stay small. Nothing is ever replaced or removed: every file carries the number of the run that made it.

  python -m pipeline.pages.private save              everything in output/ to the page's draft release
  python -m pipeline.pages.private voice FOLDER NAME the newest saved reading of a script, so a new edit needs no new voice request
"""
import os, shutil, sys, tempfile, zipfile
from pathlib import Path
import requests
from .. import config

NAME = f"{config.PAGE_NAME} (private, not posted)"
TAG = f"private-{config.CITY}"
BASE = f"https://api.github.com/repos/{os.getenv('GITHUB_REPOSITORY', '')}"
HEAD = {"Authorization": f"Bearer {os.getenv('PRIVATE_TOKEN', '')}", "Accept": "application/vnd.github+json"}


def release(make=False):
    for page in range(1, 11):
        r = requests.get(f"{BASE}/releases", params={"per_page": 100, "page": page}, headers=HEAD, timeout=60)
        r.raise_for_status()
        for x in r.json():
            if x["draft"] and x["tag_name"] == TAG:
                return x
        if len(r.json()) < 100:
            break
    if not make:
        return None
    r = requests.post(f"{BASE}/releases", headers=HEAD, timeout=60, json={"tag_name": TAG, "name": NAME, "draft": True,
                      "body": "Samples and finished reels, waiting to be watched. This draft is private: don't press Publish."})
    r.raise_for_status()
    return r.json()


def assets(rel):
    out, page = [], 1
    while True:
        r = requests.get(f"{BASE}/releases/{rel['id']}/assets", params={"per_page": 100, "page": page}, headers=HEAD, timeout=60)
        r.raise_for_status()
        out += r.json()
        if len(r.json()) < 100:
            return out
        page += 1


def save():
    rel, run = release(make=True), os.getenv("GITHUB_RUN_NUMBER", "0")
    up = rel["upload_url"].split("{")[0]

    def put(path, name):
        with open(path, "rb") as f:
            r = requests.post(up, params={"name": name}, data=f, headers={**HEAD, "Content-Type": "application/octet-stream"}, timeout=900)
        r.raise_for_status()
        print(f"[private] {name} {Path(path).stat().st_size / 1e6:.1f} MB", flush=True)

    for o in sorted(p for p in config.OUT.iterdir() if p.is_dir()):
        video = [p for p in o.glob("*.mp4")]
        for v in video:
            put(v, f"{o.name}_r{run}.mp4")
        z = Path(tempfile.mkdtemp()) / "x.zip"                # sheets, report, script, caption and the clean reading
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for p in sorted(o.rglob("*")):
                if p.is_file() and p not in video:
                    f.write(p, p.relative_to(o))
        put(z, f"{o.name}_r{run}_files.zip")


def voice(folder, name):
    """name: how the reel's files start. The reading is used only if its words are still the script's (voice.narrate checks that)."""
    rel = release()
    got = sorted((a for a in assets(rel) if a["name"].startswith(name + "_r") and a["name"].endswith("_files.zip")),
                 key=lambda a: a["created_at"], reverse=True) if rel else []
    for a in got:
        r = requests.get(a["url"], headers={**HEAD, "Accept": "application/octet-stream"}, timeout=300)
        r.raise_for_status()
        z = Path(tempfile.mkdtemp()) / "x.zip"
        z.write_bytes(r.content)
        with zipfile.ZipFile(z) as f:
            if {"voice_full.mp3", "voice.txt"} <= set(f.namelist()):
                folder.mkdir(parents=True, exist_ok=True)
                for n in ("voice_full.mp3", "voice.txt"):
                    with f.open(n) as src, open(folder / n, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                print(f"[private] found the reading in {a['name']}", flush=True)
                return True
    return False


if __name__ == "__main__":
    {"save": save}[sys.argv[1]]() if sys.argv[1] == "save" else voice(Path(sys.argv[2]), sys.argv[3])
