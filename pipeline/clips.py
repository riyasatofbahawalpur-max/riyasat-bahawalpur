"""Footage for one reel at a time. Nothing is kept: each place gets its own throwaway branch "clips-<place>".

The scout run fills the branch, Claude adds library.json to it, the reel run reads it, and it is deleted once the reel is
approved. The daily run also deletes any that were forgotten. Clips never go on main or on the reels branch, because
git keeps every file ever committed there.

python -m pipeline.clips publish   # after a scout: put output/scout_* on their branches
python -m pipeline.clips clean     # delete the branches that are no longer needed
"""
import datetime, json, os, subprocess, sys
import requests
from . import config

PREFIX = "clips-"
KEEP_DAYS = 3          # a forgotten branch goes after this, unless its script is still waiting


def _git(*args, cwd=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")
    return r


def _origin():
    if os.getenv("TOKEN") and os.getenv("GITHUB_REPOSITORY"):
        return f"https://x-access-token:{os.environ['TOKEN']}@github.com/{os.environ['GITHUB_REPOSITORY']}.git"
    return _git("remote", "get-url", "origin", cwd=config.ROOT).stdout.strip()


def fetch(place):
    """The folder with this place's approved clips, or None if there are none."""
    d = config.WORK / "clips" / place
    if (d / "library.json").exists():
        return d
    found = _git("ls-remote", "--heads", _origin(), PREFIX + place)
    if not found.stdout.strip():
        return None
    _git("clone", "-q", "--depth", "1", "--single-branch", "-b", PREFIX + place, _origin(), str(d))
    return d if (d / "library.json").exists() else None


def publish(folder, place):
    """Put a scouted folder on its own branch, with no history. A newer scout of the same place replaces the older one."""
    _git("init", "-q", cwd=folder)
    _git("add", "-A", cwd=folder)
    _git("-c", "user.name=riyasat-bot", "-c", "user.email=riyasat-bot@users.noreply.github.com",
         "commit", "-qm", f"Clips to choose from: {place}", cwd=folder)
    _git("push", "-q", "-f", _origin(), f"HEAD:refs/heads/{PREFIX}{place}", cwd=folder)
    print(f"[clips] {place} is on branch {PREFIX}{place}", flush=True)


def expired(place, committed, waiting, now):
    return place not in waiting and now - committed > datetime.timedelta(days=KEEP_DAYS)


def clean():
    from .footage import _slug
    waiting = {_slug(json.loads(f.read_text()).get("topic")) for f in config.QUEUE.glob("*.json")}
    api = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}"
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {os.environ['TOKEN']}"

    def call(method, path):
        r = s.request(method, api + path, timeout=60)
        r.raise_for_status()
        return r
    now = datetime.datetime.now(datetime.timezone.utc)
    for ref in call("GET", f"/git/matching-refs/heads/{PREFIX}?per_page=100").json():
        place = ref["ref"].removeprefix("refs/heads/" + PREFIX)
        when = call("GET", f"/git/commits/{ref['object']['sha']}").json()["committer"]["date"]
        if expired(place, datetime.datetime.fromisoformat(when.replace("Z", "+00:00")), waiting, now):
            call("DELETE", f"/git/{ref['ref']}")
            print(f"[clips] deleted the clips of {place}", flush=True)
        else:
            print(f"[clips] kept the clips of {place} for now", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["publish"]:
        for d in sorted(config.OUT.glob("scout_*")):
            from .footage import _slug
            publish(d, _slug(json.loads((d / "index.json").read_text())["topic"]))
    elif sys.argv[1:] == ["clean"]:
        clean()
    else:
        raise SystemExit(__doc__)
