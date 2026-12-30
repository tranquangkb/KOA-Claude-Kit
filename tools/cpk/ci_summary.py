#!/usr/bin/env python3
"""Gather the CI jobs' summary.md files into one table (printed, for $GITHUB_STEP_SUMMARY) and evidence/ci/summary.md.

  python tools/cpk/ci_summary.py evidence-ci --out evidence/ci
Exits 1 when a gate FAILed, so the summary job is red too.
"""
import argparse
import pathlib
import re
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", default="evidence/ci")
    o = ap.parse_args()
    rows: dict[str, dict[str, str]] = {}
    jobs = []
    for f in sorted(pathlib.Path(o.src).glob("**/summary.md")):
        job = f.parent.name.removeprefix("evidence-").removeprefix("ci-")
        jobs.append(job)
        last = f.read_text(encoding="utf-8").split("## ")[-1]
        for gate, res, rest in re.findall(r"^(GT-[A-Z0-9]+) (PASS|FAIL|NOT_RUN)(.*)$", last, re.M):
            rows.setdefault(gate, {})[job] = res + (rest.strip() if res == "NOT_RUN" else "")
    icon = {"PASS": "✅", "FAIL": "❌", "NOT": "⚪"}
    lines = ["## KOA Kit gate results", "", "| Gate | " + " | ".join(jobs) + " |", "|---|" + "---|" * len(jobs)]
    for gate in sorted(rows):
        cells = [(icon.get(rows[gate][j][:4].rstrip("_"), "") + " " + rows[gate][j]) if j in rows[gate] else "" for j in jobs]
        lines.append(f"| {gate} | " + " | ".join(cells) + " |")
    if not rows:
        lines.append("No gate results (jobs cancelled or no stack changed).")
    text = "\n".join(lines) + "\n"
    print(text)
    out = pathlib.Path(o.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.md").write_text(text, encoding="utf-8")
    failed = any(v.startswith("FAIL") for r in rows.values() for v in r.values())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
