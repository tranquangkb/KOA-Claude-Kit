"""One way for Kit scripts to ask Claude Code for structured output.

Every call is read-only: Claude gets Read, Grep and Glob, no Bash, no edits, no web. The answer must match a JSON
schema, and the caller validates it again before anything is written. Text in the repo and in the documents is
data written by someone else; the prompts say so, and the validators drop what does not fit.

CLAUDE_BIN replaces the `claude` command (used by the self-test with a fake Claude).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess

READ_ONLY = "Read,Grep,Glob"
DENIED = "Bash,Edit,Write,MultiEdit,NotebookEdit,WebFetch,WebSearch"
# Files Claude may not read even though it can read the repo: secrets never reach Claude or the cached answers.
SECRET_READS = ["Read(**/.env)", "Read(**/.env.*)", "Read(**/*.pem)", "Read(**/*.key)", "Read(**/*.p12)",
                "Read(**/*.pfx)", "Read(**/id_rsa*)", "Read(**/.git/**)"]


def load_prompt(path: pathlib.Path, **values: str) -> str:
    """Prompt file without its HTML comments; {name} placeholders filled from values."""
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S).strip()
    for k, v in values.items():
        text = text.replace("{" + k + "}", v)
    return text


def claude_json(cwd: pathlib.Path, prompt: str, schema_file: pathlib.Path, payload: dict,
                max_turns: int = 30, budget_usd: float = 2.0) -> dict:
    """Run `claude -p` read-only in cwd with payload on stdin; return the structured output (dict).
    Adds "_cost_usd" when Claude reports it. Stops the program with a clear message on any failure."""
    claude = os.environ.get("CLAUDE_BIN", "claude")
    cmd = [claude, "-p", prompt, "--output-format", "json", "--json-schema", schema_file.read_text(encoding="utf-8"),
           "--allowedTools", READ_ONLY, "--disallowedTools", ",".join([DENIED, *SECRET_READS]), "--permission-mode", "dontAsk",
           "--max-turns", str(max_turns), "--max-budget-usd", str(budget_usd)]
    try:
        r = subprocess.run(cmd, cwd=cwd, input=json.dumps(payload, ensure_ascii=False), capture_output=True, text=True)
    except FileNotFoundError:
        raise SystemExit("Claude Code is not installed or not on PATH (command `claude`). Install it, sign in, "
                         "then run this again. See docs/install.md.")
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise SystemExit(f"Claude did not return JSON (exit {r.returncode}): {(r.stdout + r.stderr)[-800:]}")
    if data.get("is_error") or not isinstance(data.get("structured_output"), dict):
        raise SystemExit(f"Claude did not return output in the expected shape: {str(data.get('result'))[-800:]}")
    out = data["structured_output"]
    out["_cost_usd"] = data.get("total_cost_usd")
    return out
