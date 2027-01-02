#!/usr/bin/env python3
"""Put the Kit's part into a file the project already has, without losing a line of the project's.

combine(name, current, kit's version) returns the new text, or None when the file cannot be merged safely (then the
caller writes <name>.cpk-new). Text files get one marked block, replaced on the next run; settings.json gets the hooks
and deny rules it lacks. Nothing here calls an AI. Python standard library only.
"""
from __future__ import annotations

import copy
import json
import pathlib
import re
import subprocess

SETTINGS, IGNORE, ATTRS = ".claude/settings.json", ".gitignore", ".gitattributes"
CLAUDE_MD, PRECOMMIT = "CLAUDE.md", ".pre-commit-config.yaml"
ALWAYS = (SETTINGS, IGNORE, ATTRS)  # init merges these by itself: they only add what the hooks and scripts need
ASKED = (CLAUDE_MD, PRECOMMIT)  # only after a person saw the change
NOTES = ("OPEN.md", "state/TRIED.md")  # every task adds lines at the end: git keeps the lines of both sides
BEGIN, END = ">>> KOA Kit: this block is the Kit's, apply replaces it", "<<< KOA Kit"
KIT_DIRS = (".claude", ".cpk", "gates", "tools/cpk", "tools/orchestrator", "tools/status", "tools/delivery", "tools/kb", "tools/koa")


def has_block(text: str) -> bool:
    return BEGIN in text


def without_block(text: str) -> str:
    return re.sub(rf"^[^\n]*{re.escape(BEGIN)}.*?{re.escape(END)}[^\n]*\n?", "", text, flags=re.S | re.M)


def block(lines: list[str], indent: str = "", html: bool = False) -> str:
    a, b = (f"<!-- {BEGIN} -->", f"<!-- {END} -->") if html else (f"{indent}# {BEGIN}", f"{indent}# {END}")
    return "\n".join([a, *lines, b]) + "\n"


def ignore(cur: str, kit: str, target: pathlib.Path) -> str:
    """The Kit's lines go first: in .gitignore the last match wins, so the project's own exceptions still hold."""
    own = without_block(cur)
    have = {ln.strip() for ln in own.splitlines()}
    lines = [ln for ln in kit.splitlines() if ln.strip() and ln.strip() not in have and not tracked_by(ln, target)]
    return block(lines) + own if lines else own


def tracked_by(pattern: str, target: pathlib.Path) -> bool:
    """A pattern that matches a file the project commits is left out."""
    r = subprocess.run(["git", "ls-files", "-i", "-c", "-x", pattern], cwd=target, capture_output=True, text=True)
    return bool(r.stdout.strip())


def attributes(cur: str) -> str:
    """LF for the Kit's own folders only; `* text=auto` would rewrite the project's files."""
    return block([f"/{d}/** text=auto eol=lf" for d in KIT_DIRS] + [f"/{f} merge=union" for f in NOTES]) + without_block(cur)


def claude_md(cur: str, kit: str) -> str:
    m = re.search(r"^## How we work\n(.*?)(?=^## |\Z)", kit, re.S | re.M)
    how = m.group(1).strip().splitlines() if m else []
    lines = ["## Work with the Kit", "- The rules above win over this block where they differ; write the difference in `OPEN.md`.",
             "- All gates: `bash gates/run_gates.sh`. Roles, stacks and commands: `.claude/roles.yaml`.", *how]
    return without_block(cur).rstrip("\n") + "\n\n" + block(lines, html=True)


def precommit(cur: str, kit: str) -> str | None:
    """The Kit's shared hooks (secrets, context, commit message). The project keeps its own linters."""
    own = without_block(cur)
    lines = own.splitlines()
    top = next((i for i, ln in enumerate(lines) if re.match(r"repos:\s*(#.*)?$", ln)), None)
    item = next((m for ln in lines[(top or 0) + 1:] if (m := re.match(r"(\s*)- +repo:", ln))), None)
    if top is None or item is None:
        return None
    end = next((i for i in range(top + 1, len(lines)) if re.match(r"[^\s#-]", lines[i])), len(lines))
    while end > top and not lines[end - 1].strip():
        end -= 1
    hooks = re.split(r"(?m)^(?=      - id: )", kit)[1:]
    have = set(re.findall(r"- id:\s*[\"']?([\w-]+)", own))
    want = [h for h in hooks if (i := re.match(r"\s*- id: ([\w-]+)", h)) and i.group(1) in ("gitleaks", "context-budget", "commit-msg")
            and i.group(1) not in have]
    if not want:
        return own
    ind = item.group(1)
    body = [ind + ln[2:] if ln.strip() else ln for ln in ["  - repo: local", "    hooks:", *"".join(want).rstrip("\n").splitlines()]]
    out = lines[:end] + block(body, ind).rstrip("\n").splitlines() + lines[end:]
    return "\n".join(out) + "\n"


def scripts(entries: object) -> set[str]:
    return set(re.findall(r"([\w.-]+\.(?:py|sh))", json.dumps(entries)))


def settings(cur: str, kit: str) -> str | None:
    """Hooks and deny rules the project lacks. Every key of the project stays; what it does not allow is not allowed."""
    try:
        own, new = json.loads(cur), json.loads(kit)
        out = copy.deepcopy(own)
        deny = out.setdefault("permissions", {}).setdefault("deny", [])
        deny += [d for d in new["permissions"]["deny"] if d not in deny]
        hooks = out.setdefault("hooks", {})
        for event, entries in new["hooks"].items():
            mine = hooks.setdefault(event, [])
            for e in entries:
                left = [h for h in e["hooks"] if not scripts([h]) <= scripts(mine)]
                if left:
                    mine.append({**e, "hooks": left})
        for k, v in new.items():
            out.setdefault(k, v)
    except (json.JSONDecodeError, AttributeError, TypeError, KeyError):
        return None
    return cur if out == own else json.dumps(out, indent=2, ensure_ascii=cur.isascii()) + "\n"


def not_allowed(cur: str, kit: str) -> list[str]:
    """Commands the Kit would allow without asking and this project does not."""
    have = json.loads(cur).get("permissions", {}).get("allow", [])
    return [a for a in json.loads(kit)["permissions"]["allow"] if a not in have]


def combine(rel: str, cur: str, kit: str, target: pathlib.Path) -> str | None:
    crlf = "\r\n" in cur
    cur, kit = cur.replace("\r\n", "\n"), kit.replace("\r\n", "\n")
    if rel == SETTINGS:
        out = settings(cur, kit)
    elif rel == IGNORE:
        out = ignore(cur, kit, target)
    elif rel == ATTRS:
        out = attributes(cur)
    elif rel == CLAUDE_MD:
        out = claude_md(cur, kit)
    elif rel == PRECOMMIT:
        out = precommit(cur, kit)
    else:
        return None
    return out.replace("\n", "\r\n") if out is not None and crlf else out
