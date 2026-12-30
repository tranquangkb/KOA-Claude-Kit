#!/usr/bin/env python3
"""PreToolUse hook (Bash): long test, build and lint runs give Claude only the end of the output.

The full output goes to a temp file whose path is printed at the end; the exit code is kept. Commands that already
have a pipe (|) or redirect (>) are left alone. Lines kept: .claude/roles.yaml token.trim_lines, default 80.
Follows the test-output filter example at https://code.claude.com/docs/en/costs (returns updatedInput).
"""
import json
import pathlib
import re
import sys

PATTERN = re.compile(r"^\s*(pytest|python3? -m pytest|npm (test|run (test|build|lint))|npx (tsc|jest|vitest|eslint|playwright)|"
                     r"go (test|build|vet)|cargo (test|build|clippy)|\./mvnw|mvn|\./gradlew|gradle|ruff|mypy|tsc|make)\b")


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        print("{}")
        return
    cmd = (data.get("tool_input") or {}).get("command", "")
    if not PATTERN.match(cmd) or re.search(r"[|>]|\btail\b|\bhead\b", cmd) or "\n" in cmd:
        print("{}")
        return
    n = 80
    roles = pathlib.Path(__file__).resolve().parents[1] / "roles.yaml"
    try:
        body = "\n".join(l for l in roles.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#"))
        n = int(json.loads(body).get("token", {}).get("trim_lines", n))
    except Exception:  # noqa: BLE001
        pass
    new = (f"f=$(mktemp /tmp/cpk-out.XXXXXX); ( {cmd} ) >\"$f\" 2>&1; rc=$?; tail -n {n} \"$f\"; "
           f"echo \"[cpk: showing the last {n} lines; full output in $f; exit code $rc]\"; exit $rc")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "updatedInput": {**data["tool_input"], "command": new}}}))


if __name__ == "__main__":
    main()
