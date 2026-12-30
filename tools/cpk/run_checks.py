#!/usr/bin/env python3
"""Run a gate's list of checks (performance, pentest), with target scope checks.

  python tools/cpk/run_checks.py perf/budgets.yaml --gate GT-PERF [--targets security/targets.yaml]

Checks file: {"checks": [{"name", "run", "target"?}]}. "target" is a target name in the targets file;
{url} in the command becomes the target's address. Targets with env "prod" run only with approved_by,
approved_on and expires (YYYY-MM-DD) not expired: that is where the approver approves each time.
Each check logs to $OUT/<gate>-<name>.log. Exit 0 when every check passes, 1 when one fails or is refused,
99 (NOT_RUN) when no check is filled in yet.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys


def read_data(path: pathlib.Path) -> dict:
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")) or "{}")


def target_ok(t: dict) -> tuple[bool, str]:
    if t.get("env") != "prod":
        return True, ""
    exp = t.get("expires", "")
    if not (t.get("approved_by") and t.get("approved_on") and exp):
        return False, "production target without approved_by, approved_on, expires"
    try:
        if dt.date.fromisoformat(exp) < dt.date.today():
            return False, f"the production approval expired on {exp}"
    except ValueError:
        return False, f"expires is not YYYY-MM-DD: {exp}"
    return True, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("checks")
    ap.add_argument("--gate", required=True)
    ap.add_argument("--targets", default="security/targets.yaml")
    o = ap.parse_args()
    path = pathlib.Path(o.checks)
    if not path.exists():
        print(f"NOT_RUN: {path} does not exist")
        return 99
    checks = [c for c in read_data(path).get("checks", []) if not str(c.get("name", "")).startswith("TODO")]
    if not checks:
        print(f"NOT_RUN: {path} has no checks yet (remove the TODO prefix once filled in)")
        return 99
    tpath = pathlib.Path(o.targets)
    targets = {t["name"]: t for t in read_data(tpath).get("targets", [])} if tpath.exists() else {}
    out = pathlib.Path(os.environ.get("OUT", "evidence/adhoc"))
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for c in checks:
        cmd = c["run"]
        if c.get("target"):
            t = targets.get(c["target"])
            if not t:
                print(f"{c['name']}: REFUSED, target '{c['target']}' is not in {tpath}")
                failed += 1
                continue
            ok, why = target_ok(t)
            if not ok:
                print(f"{c['name']}: TỪ CHỐI, {why}")
                failed += 1
                continue
            if "TODO" in t.get("url", ""):
                print(f"{c['name']}: REFUSED, the address of target '{t['name']}' is still TODO")
                failed += 1
                continue
            cmd = cmd.replace("{url}", t["url"])
        log = out / f"{o.gate}-{c['name']}.log"
        with log.open("w", encoding="utf-8") as f:
            rc = subprocess.run(cmd, shell=True, stdout=f, stderr=subprocess.STDOUT).returncode
        print(f"{c['name']}: {'passed' if rc == 0 else f'failed (exit {rc})'}, log {log}")
        failed += rc != 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
