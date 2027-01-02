#!/usr/bin/env python3
"""PreToolUse hook: blocks edits to protected paths and banned commands.

Claude Code sends JSON on stdin (tool_name, tool_input). Exit code 2 with a message on stderr
blocks the call; Claude reads the reason.
Protected paths come from .claude/protected-paths.txt (one prefix per line); without the file, PROTECTED is used.
Add project-specific banned command patterns to BANNED (a rule that must hold 100% belongs in a hook).
"""
import json
import pathlib
import re
import sys

PROTECTED = ("data/golden/", "tests/fixtures/", "gates/", ".claude/rules/",
             ".claude/settings.json", ".github/workflows/")
_cfg = pathlib.Path(__file__).resolve().parents[1] / "protected-paths.txt"
if _cfg.exists():
    PROTECTED = tuple(l.strip() for l in _cfg.read_text(encoding="utf-8").splitlines()
                      if l.strip() and not l.strip().startswith("#"))
BANNED = [r"\bgit\s+push\b", r"\bgit\s+merge\b", r"\bcurl\b", r"\bwget\b", r"rm\s+-rf\s+/",
          # only a person records a workflow approval (KOA: never record an approval for someone)
          r"workflow\.py\b.*\b(approve|reject)\b",
          # only a person changes the delivery workflow (import, init, on, off) or writes in .claude/delivery/
          r"delivery_flow\.py\b.*\b(import|init)\b", r"delivery_flow\.py[\"']?\s+[\"']?(on|off)\b",
          # only a person proposes a workflow with its gates and CI in a pull request
          r"delivery/propose\.py\b", r"\bcd\b[^;&|]*\bdelivery\b.*\bpropose\.py\b",
          # only a person describes a new role
          r"delivery/describe\.py\b", r"\bcd\b[^;&|]*\bdelivery\b.*\bdescribe\.py\b",
          r"(>|\bcp\b|\bmv\b|\btee\b|\bsed\s+-i\b|\bln\b|\brm\b).*\.claude/delivery/"]
# Files that only a Kit script writes: Claude records workflow steps with tools/koa/workflow.py.
TOOL_ONLY = {"07_Assurance/WORKFLOW_LOG.md": "python3 tools/koa/workflow.py start|done|block <step>"}

try:
    data = json.load(sys.stdin)
except Exception:
    print("Blocked: cannot read the hook input", file=sys.stderr)
    sys.exit(2)

tool = data.get("tool_name", "")
inp = data.get("tool_input", {}) or {}

if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
    path = (inp.get("file_path") or inp.get("notebook_path") or "").replace("\\", "/")
    for p in PROTECTED:
        if f"/{p}" in f"/{path}" :
            print(f"Blocked: {path} is a protected path ({p}). Write a proposal in OPEN.md.", file=sys.stderr)
            sys.exit(2)
    for p, use in TOOL_ONLY.items():
        if path.endswith(p):
            print(f"Blocked: {path} is written only by a script; use: {use}", file=sys.stderr)
            sys.exit(2)

if tool == "Bash":
    cmd = inp.get("command", "")
    for pat in BANNED:
        if re.search(pat, cmd):
            print(f"Blocked: the command matches the banned pattern '{pat}'.", file=sys.stderr)
            sys.exit(2)

sys.exit(0)
