#!/usr/bin/env python3
"""Check commit messages and PR titles against Conventional Commits (https://www.conventionalcommits.org/).

  python tools/cpk/check_commit_msg.py --editmsg            # pre-commit commit-msg hook
  python tools/cpk/check_commit_msg.py --file message.txt
  python tools/cpk/check_commit_msg.py --range main..HEAD            # gate GT-COMMIT; PR_TITLE in the environment is checked too
Valid: `type(scope)!: description`, type in TYPES; orchestrator commits `T001: ...` are accepted too.
"""
import argparse
import os
import re
import subprocess
import sys

TYPES = "feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert"
OK = re.compile(rf"^(({TYPES})(\([\w./-]+\))?!?: \S.{{0,99}}|T\d{{3,}}: \S.*|Merge .*|Revert .*)$")


def bad(subject: str) -> bool:
    return not OK.match(subject.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--editmsg", action="store_true", help="the message git is about to commit (commit-msg hook)")
    ap.add_argument("--range")
    o = ap.parse_args()
    subjects = []
    if o.editmsg:
        o.file = subprocess.run(["git", "rev-parse", "--git-path", "COMMIT_EDITMSG"], capture_output=True, text=True).stdout.strip()
    if o.file:
        lines = [l for l in open(o.file, encoding="utf-8").read().splitlines() if l.strip() and not l.startswith("#")]
        subjects = lines[:1]
    if o.range:
        r = subprocess.run(["git", "log", "--no-merges", "--format=%s", o.range], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"Cannot read {o.range}; commit check skipped")
            return 0
        subjects += r.stdout.splitlines()
    if os.environ.get("PR_TITLE"):
        subjects.append(os.environ["PR_TITLE"])
    wrong = [s for s in subjects if bad(s)]
    for s in wrong:
        print(f"Wrong format: {s!r}. Expected e.g. 'feat(api): add date filter' (types: {TYPES.replace('|', ', ')})")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
