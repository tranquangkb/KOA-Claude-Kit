#!/usr/bin/env python3
"""Find the stacks with changed files so CI runs only those. Prints `stacks=[...]` for $GITHUB_OUTPUT.

Changes to shared files (gates/, .claude/roles.yaml, .github/, tools/cpk/, .cpk/) or no base (first push, manual
run) run every stack. A stack with "ci": {"skip": ...} in the library (e.g. MQL5) does not run in CI.
"""
import argparse
import fnmatch
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from stacks import load_library, read_data  # noqa: E402

SHARED = ("gates/", ".claude/roles.yaml", ".github/", "tools/cpk/", ".cpk/")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    o = ap.parse_args()
    root = pathlib.Path.cwd()
    roles = read_data(root / ".claude/roles.yaml")
    lib = load_library(root)["stacks"]
    runnable = [s for s in roles.get("stack", []) if s["id"] in lib and not lib[s["id"]].get("ci", {}).get("skip")
                and not lib[s["id"]].get("skeleton")]
    base = o.base.strip()
    files = None
    if base and set(base) != {"0"}:
        r = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], capture_output=True, text=True)
        if r.returncode == 0:
            files = [f for f in r.stdout.splitlines() if f]
    if files is None or any(f.startswith(SHARED) for f in files):
        picked = runnable
    else:
        picked = [s for s in runnable if any(
            f.startswith(s["root"].rstrip("/") + "/") or s["root"] == "." and any(fnmatch.fnmatch(f, p) for p in s["paths"])
            for f in files)]
    ids = list(dict.fromkeys(s["id"] for s in picked))
    print("stacks=" + json.dumps(ids))
    return 0


if __name__ == "__main__":
    sys.exit(main())
