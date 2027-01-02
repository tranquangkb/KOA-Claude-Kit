#!/usr/bin/env python3
"""Did this branch add a finding, or was it on the base branch already? Used by gates/run_gates.sh.

A project that gets the Kit late has findings in GT-CLEAN and GT-SEC that no task made. With `known_findings: "base"`
under project in .claude/roles.yaml, a check that fails is run again on the commit the branch started from, and only what
the branch adds makes the gate fail. Nothing is stored: there is no list of exceptions to keep or to edit.

  python tools/cpk/known.py "<the gate command that failed>"     # exit 0: nothing new; anything else: the check failed

Only the tools in TOOLS are compared. Every other check stays as strict as before: a secret (gitleaks) or a vulnerable
package (trivy, pip-audit, npm audit) always fails. So does a tool that broke, or an answer this script cannot read.
A finding is its rule, its file and the text of its line: it stays known when lines above it move, and it is new when
its own line changes. Duplication (jscpd) is compared by its share of the code.
Python standard library only.
"""
import collections
import concurrent.futures
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

# tool: (what to find in the command, what to put there, exit codes that mean "it ran and may have findings")
TOOLS = {
    "ruff": (r"\bruff check\b", "ruff check --output-format json", (0, 1)),
    "semgrep": (r"\bsemgrep scan\b", "semgrep scan --json", (0, 1)),
    "bandit": (r"\bbandit -r\b", "bandit -f json -r", (0, 1)),
    "vulture": (r"\bvulture \.", "vulture .", (0, 3)),
    "jscpd": (r"\bjscpd@(\d+)", r"jscpd@\1 --reporters json --output {out}", (0, 1)),
}
SHOWN = 50


class Strict(Exception):
    """The comparison is not possible: the failure of the check stands."""


def pick(cmd: str) -> str:
    hits = [t for t, (find, _, _) in TOOLS.items() if len(re.findall(find, cmd)) == 1]
    if len(hits) != 1:
        raise Strict("this check is not compared with the base branch")
    return hits[0]


def git(*args: str, env: dict | None = None) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, **(env or {})})
    if r.returncode != 0:
        raise Strict(f"git {args[0]}: {r.stderr.strip()[:200]}")
    return r.stdout


def checkout(commit: str, to: pathlib.Path) -> None:
    """The files of a commit in a folder, without a worktree and without touching this checkout's index."""
    index = {"GIT_INDEX_FILE": str(to.parent / "index")}
    git("read-tree", commit, env=index)
    git("checkout-index", "-a", f"--prefix={to.as_posix()}/", env=index)


def line_of(root: pathlib.Path, rel: str, n: int) -> str:
    try:
        return root.joinpath(rel).read_text(encoding="utf-8", errors="replace").splitlines()[n - 1].strip()
    except (OSError, IndexError):
        return ""


def inside(root: pathlib.Path, name: str) -> str:
    """The path as the project writes it: a tool may print it absolute, or with ./ in front."""
    p = pathlib.Path(name)
    if p.is_absolute():
        for base in (root, root.resolve()):
            if p.is_relative_to(base):
                return p.relative_to(base).as_posix()
    return p.as_posix()


def read(tool: str, text: str, root: pathlib.Path, out: pathlib.Path) -> list[tuple[str, str, int, str]]:
    """(rule, file, line, message) of every finding."""
    if tool == "ruff":
        return [(str(f["code"]), inside(root, f["filename"]), f["location"]["row"], f["message"]) for f in json.loads(text)]
    if tool == "semgrep":
        return [(f["check_id"], inside(root, f["path"]), f["start"]["line"], f["extra"].get("message", "")) for f in json.loads(text)["results"]]
    if tool == "bandit":
        return [(f["test_id"], inside(root, f["filename"]), f["line_number"], f["issue_text"]) for f in json.loads(text)["results"]]
    found = []
    for ln in text.splitlines():
        m = re.match(r"(.+?):(\d+): (.+)$", ln)
        if not m:
            raise Strict(f"cannot read this line of {tool}: {ln[:120]}")
        found.append(("dead-code", inside(root, m[1]), int(m[2]), m[3]))
    return found


def run(tool: str, cmd: str, root: pathlib.Path, out: pathlib.Path):
    find, put, codes = TOOLS[tool]
    out.mkdir(parents=True)
    r = subprocess.run(["bash", "-c", re.sub(find, put.replace("{out}", f"'{out.as_posix()}'"), cmd)], cwd=root,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in codes:
        raise Strict(f"{tool} ended with exit {r.returncode}: {(r.stderr or r.stdout).strip()[-300:]}")
    try:
        if tool == "jscpd":
            return float(json.loads((out / "jscpd-report.json").read_text(encoding="utf-8"))["statistics"]["total"]["percentage"])
        found = read(tool, r.stdout, root, out)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Strict(f"cannot read the answer of {tool}: {type(e).__name__}") from e
    if r.returncode != 0 and not found:
        raise Strict(f"{tool} failed without a finding")
    return found


def compare(cmd: str) -> tuple[int, str]:
    tool = pick(cmd)
    here = pathlib.Path.cwd()
    base = git("merge-base", os.environ.get("BASE_REF") or "main", "HEAD").strip()
    moved = {}
    for ln in git("diff", "-M", "--diff-filter=R", "--name-status", base).splitlines():
        _, old, new = ln.split("\t")
        moved[old] = new
    with tempfile.TemporaryDirectory(prefix="cpk-known-") as tmp:
        t = pathlib.Path(tmp).resolve()
        before = t / "base"
        before.mkdir()
        checkout(base, before)
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            jobs = ex.submit(run, tool, cmd, here, t / "o1"), ex.submit(run, tool, cmd, before, t / "o2")
            now, was = (j.result() for j in jobs)
        if tool == "jscpd":
            word = "more" if now > was else "not more"
            return int(now > was), f"{now}% of the code is duplicated, {word} than the {was}% at {base[:12]}"
        old = collections.Counter((rule, moved.get(f, f), line_of(before, f, n)) for rule, f, n, _ in was)
    new = []
    for rule, f, n, text in sorted(now, key=lambda x: (x[1], x[2], x[0])):
        key = (rule, f, line_of(here, f, n))
        if old[key] > 0:
            old[key] -= 1
        else:
            new.append(f"{f}:{n}: {rule} {' '.join(text.split())[:300]}")
    head = f"{tool}: {len(new)} new, {len(now) - len(new)} were there already at {base[:12]}"
    more = [f"... and {len(new) - SHOWN} more"] if len(new) > SHOWN else []
    return int(bool(new)), "\n".join([head, *new[:SHOWN], *more])


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        code, text = compare(sys.argv[1])
    except Strict as e:
        code, text = 2, f"not compared: {e}"
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
