"""Keeps a city's unposted footage and test reels out of public view, although this repository is public.

Everything goes, encrypted, to the branch <city>-private: approved clips (library/), search results and finished reels
(out/). One random key locks it all. That key is stored twice: once for Claude (keys/claude.enc, opened with the private
key kept in the project's files, never here) and once for GitHub Actions (keys/ci.enc, opened with a value worked out
from a repository secret). The branch is always one commit, so removed files don't pile up.

On GitHub:  python -m pipeline.vault open            unpack the approved clips into work/private/library
            python -m pipeline.vault save            lock everything in output/ and publish it to the branch
Claude:     python -m pipeline.vault list
            python -m pipeline.vault get NAME DIR --key KEY.pem
            python -m pipeline.vault put SLUG DIR --key KEY.pem     save approved clips + library.json for a place
            python -m pipeline.vault drop NAME                      remove a result that is no longer needed
"""
import argparse, hashlib, hmac, os, shutil, subprocess, tempfile
from pathlib import Path
from . import config

BRANCH = f"{config.CITY}-private"
PUB = config.ROOT / "cities" / config.CITY / "vault.pub.pem"
MAX_MB = 95                                     # GitHub refuses files over 100 MB


def sh(*cmd, cwd=None, ok=False, **kw):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, **kw)
    if r.returncode and not ok:
        raise RuntimeError(f"{cmd[0]} {cmd[1]} failed: {r.stderr.decode(errors='ignore')[-300:]}")
    return r


def remote():
    if os.getenv("VAULT_TOKEN"):
        return f"https://x-access-token:{os.environ['VAULT_TOKEN']}@github.com/{os.environ['GITHUB_REPOSITORY']}.git"
    return sh("git", "remote", "get-url", "origin", cwd=config.ROOT).stdout.decode().strip()


def checkout():
    d = Path(tempfile.mkdtemp())
    sh("git", "init", "-q", cwd=d)
    sh("git", "remote", "add", "origin", remote(), cwd=d)
    if sh("git", "fetch", "-q", "--depth", "1", "origin", BRANCH, cwd=d, ok=True).returncode == 0:
        sh("git", "reset", "-q", "--hard", "FETCH_HEAD", cwd=d)
        old = sh("git", "rev-parse", "HEAD", cwd=d).stdout.decode().strip()
    else:
        old = ""
    return d, old


def publish(d, old, what):
    """One fresh commit with everything in it; refuses to overwrite a change someone else just made."""
    sh("git", "checkout", "-q", "--orphan", "fresh", cwd=d)
    sh("git", "add", "-A", cwd=d)
    sh("git", "-c", "user.name=city-bot", "-c", "user.email=city-bot@users.noreply.github.com", "commit", "-qm", what, cwd=d)
    sh("git", "push", "-q", f"--force-with-lease={BRANCH}:{old}", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=d)


def _enc(src, dst, keyfile):
    sh("openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt", "-pass", f"file:{keyfile}", "-in", src, "-out", dst)


def _dec(src, dst, keyfile, ok=False):
    return sh("openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-pass", f"file:{keyfile}", "-in", src, "-out", dst, ok=ok)


def _ci_pass(d):
    secret = os.getenv("VAULT_SECRET", "")
    if not secret:
        raise SystemExit("[vault] no secret to open the private clips with")
    f = d.parent / (d.name + ".pass")
    f.write_text(hmac.new(secret.encode(), f"{config.CITY}-vault-v1".encode(), hashlib.sha256).hexdigest())
    return f


def ci_key(d, make=False):
    """The vault key on GitHub. If the secret was changed, or this is the first run, a new key is made on request."""
    k, p = d.parent / (d.name + ".key"), _ci_pass(d)
    enc = d / "keys" / "ci.enc"
    if enc.exists() and _dec(enc, k, p, ok=True).returncode == 0 and k.stat().st_size == 65:
        return k
    if not make:
        return None
    (d / "keys").mkdir(exist_ok=True)
    k.write_text(os.urandom(32).hex() + "\n")
    _enc(k, enc, p)
    sh("openssl", "pkeyutl", "-encrypt", "-pubin", "-inkey", PUB, "-in", k, "-out", d / "keys" / "claude.enc")
    shutil.rmtree(d / "library", ignore_errors=True)          # locked with a key that no longer exists
    shutil.rmtree(d / "out", ignore_errors=True)
    print("[vault] new key made; approved clips have to be saved again")
    return k


def my_key(d, pem):
    k = d.parent / (d.name + ".key")
    sh("openssl", "pkeyutl", "-decrypt", "-inkey", pem, "-in", d / "keys" / "claude.enc", "-out", k)
    return k


def _pack(folder, members, dst, key, spare=False):
    """spare: a search result that may be left out when it is too big; a reel or a clip set may not."""
    t = Path(tempfile.mkdtemp()) / "x.tar"
    sh("tar", "-C", folder, "-cf", t, *members)
    if t.stat().st_size > MAX_MB * 1e6:
        said = f"[vault] {dst.name} is {t.stat().st_size / 1e6:.0f} MB, too big to save"
        if not spare:
            raise SystemExit(said)
        print(said + "; skipped")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    _enc(t, dst, key)
    t.unlink()


def _unpack(src, dest, key):
    t = Path(tempfile.mkdtemp()) / "x.tar"
    _dec(src, t, key)
    Path(dest).mkdir(parents=True, exist_ok=True)
    sh("tar", "-C", dest, "-xf", t)
    t.unlink()


def cmd_open():
    d, _ = checkout()
    key = ci_key(d)
    names = sorted((d / "library").glob("*.enc")) if key else []
    for f in names:
        _unpack(f, config.LIBRARY / f.stem, key)
    print(f"[vault] {len(names)} place(s) with approved clips: " + (", ".join(f.stem for f in names) or "none"))


def cmd_save(keep=8):
    d, old = checkout()
    key = ci_key(d, make=True)
    done = []
    for o in sorted(p for p in config.OUT.iterdir() if p.is_dir()):
        for f in (d / "out").glob(f"{o.name}.enc"):
            f.unlink()
        for f in (d / "out").glob(f"{o.name}--*.enc"):
            f.unlink()
        rest = [p.name for p in o.iterdir() if p.name != "src"]
        if rest:
            _pack(o, rest, d / "out" / f"{o.name}.enc", key)
        for v in sorted((o / "src").glob("*")) if (o / "src").exists() else []:
            _pack(o, [f"src/{v.name}"], d / "out" / f"{o.name}--{v.stem}.enc", key, spare=True)
        done.append(o.name)
    if not done:
        print("[vault] nothing to save")
        return
    reels = sorted(p for p in (d / "out").glob("20*.enc"))    # finished reels: keep the newest few
    for p in reels[:-keep]:
        p.unlink()
    publish(d, old, "Private results")
    print("[vault] saved, locked: " + ", ".join(done))


def cmd_list():
    d, _ = checkout()
    for f in sorted(d.glob("*/*.enc")):
        print(f"{f.stat().st_size / 1e6:8.1f} MB  {f.relative_to(d)}")


def cmd_get(name, dest, pem):
    d, _ = checkout()
    key = my_key(d, pem)
    files = [d / "out" / f"{name}.enc"] + sorted((d / "out").glob(f"{name}--*.enc")) + [d / "library" / f"{name}.enc"]
    files = [f for f in files if f.exists()]
    for f in files:
        _unpack(f, dest, key)
    print(f"[vault] {len(files)} bundle(s) opened into {dest}")


def cmd_put(pem, *pairs):
    """put SLUG DIR [SLUG DIR ...]"""
    todo = list(zip(pairs[::2], pairs[1::2]))
    for slug, folder in todo:
        if not (Path(folder) / "library.json").exists():
            raise SystemExit(f"library.json is missing in {folder}")
    d, old = checkout()
    for slug, folder in todo:
        _pack(folder, sorted(p.name for p in Path(folder).iterdir()), d / "library" / f"{slug}.enc", my_key(d, pem))
        for f in d.glob(f"out/scout_{slug}*.enc"):           # the search it came from is done with
            f.unlink()
    publish(d, old, "Private results")
    print("[vault] approved clips saved for " + ", ".join(s for s, _ in todo))


def cmd_drop(*names):
    d, old = checkout()
    gone = [f for f in d.glob("out/*.enc") if any(f.stem == n or f.stem.startswith(n + "--") for n in names)]
    for f in gone:
        f.unlink()
    if gone:
        publish(d, old, "Private results")
    print(f"[vault] removed {len(gone)} bundle(s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["open", "save", "list", "get", "put", "drop"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--key")
    a = ap.parse_args()
    if config.CITY == "bahawalpur":
        raise SystemExit("[vault] set CITY first; Bahawalpur does not use this")
    {"open": cmd_open, "save": cmd_save, "list": cmd_list, "get": lambda: cmd_get(*a.args, a.key),
     "put": lambda: cmd_put(a.key, *a.args), "drop": lambda: cmd_drop(*a.args)}[a.cmd]()
