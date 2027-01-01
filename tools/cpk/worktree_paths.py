#!/usr/bin/env python3
"""Make a gate that runs in a git worktree test the worktree's code, not the code of another checkout.

An environment made in the main checkout (`pip install -e`, `uv sync`) points at the main checkout's packages. Used from
a worktree, `import mypackage` would load the old code, and a gate could pass without testing the change. This prints
the same package folders inside the current checkout, for PYTHONPATH, which Python searches first. Nothing is printed
when the environment does not point at another checkout. Run it with the Python whose environment the gate uses.
Python standard library only.
"""
import importlib.metadata as md
import json
import os
import pathlib
import subprocess
import sys
import urllib.parse
import urllib.request


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout


def checkouts() -> tuple[pathlib.Path, list[pathlib.Path]]:
    top = pathlib.Path(git("rev-parse", "--show-toplevel").strip() or ".").resolve()
    every = [pathlib.Path(line[9:]).resolve() for line in git("worktree", "list", "--porcelain").splitlines()
             if line.startswith("worktree ")]
    return top, sorted(every, key=lambda p: -len(p.parts))  # the deepest first: a worktree may lie inside the main one


def installed_from() -> list[pathlib.Path]:
    """Folders the environment imports packages from: entries of .pth files, and projects installed as editable."""
    env = pathlib.Path(sys.prefix).resolve()
    here = pathlib.Path(__file__).resolve().parent
    found = [p for p in (pathlib.Path(x).resolve() for x in sys.path[1:] if x) if env not in (p, *p.parents) and p != here]
    for dist in md.distributions():
        try:
            info = json.loads(dist.read_text("direct_url.json") or "{}")
        except (OSError, ValueError):
            continue
        url = urllib.parse.urlparse(info.get("url", ""))
        if url.scheme == "file" and info.get("dir_info", {}).get("editable"):
            project = pathlib.Path(urllib.request.url2pathname(url.path)).resolve()
            found += [project / "src", project]
    return found


def main() -> int:
    top, every = checkouts()
    out: list[str] = []
    for path in installed_from():
        owner = next((c for c in every if c == path or c in path.parents), None)
        if owner is None or owner == top:
            continue
        mine = top / path.relative_to(owner)
        if mine.is_dir() and str(mine) not in out:
            out.append(str(mine))
    print(os.pathsep.join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
