"""One file for each edit. An edit is a module with scene(sc, ctx) -> (shots, picture(f), close, title_y or None).
picture(f) gives frame f without anything of ours on it; brand.py puts that on top, the same in every edit.
ctx: first (the reel's first scene), k (which scene), start (seconds into the reel), mem (what the next scene should know).

Built so far: asli_manzar, aamne_saamne. A new edit needs a sample that Zee has seen before it is used in a reel."""
from pathlib import Path

BUILT = tuple(sorted(p.stem for p in Path(__file__).parent.glob("*.py") if p.stem != "__init__"))
