#!/usr/bin/env python3
"""Extra reviewers declared in .claude/roles.yaml: a read-only role with a "review" key.

  {"name": "arch-reviewer", "description": "...", "read_only": true, "model": "sonnet",
   "review": {"focus": "Module boundaries and ADRs.", "when": ["src/**", "docs/adr/**"]}}

focus: what this reviewer looks at first. when: the orchestrator calls it only when a changed file matches one of the
patterns; without "when" it reviews every task. The role "reviewer" may have a focus too, but no "when": it is the
general review. Used by cpk_init.py (apply, check) and by the orchestrator. Python standard library only.
"""
from __future__ import annotations

KEYS = {"focus", "when"}


def problems(roles: dict) -> list[str]:
    """What is wrong in the "review" settings. A wrong one must stop the run: otherwise a reviewer that is never
    called looks the same as one that had nothing to review."""
    out = []
    security = roles.get("security_review", {}).get("agent", "security-reviewer")
    for a in roles.get("agents", []):
        if "review" not in a:
            continue
        name, rv = a.get("name", "?"), a["review"]
        if not isinstance(rv, dict):
            out.append(f"{name}: review must be an object with focus and, if wanted, when")
            continue
        if not a.get("read_only"):
            out.append(f"{name}: a reviewer needs \"read_only\": true")
        if set(rv) - KEYS:
            out.append(f"{name}: unknown key in review: {', '.join(sorted(map(str, set(rv) - KEYS)))} (known: focus, when)")
        if not isinstance(rv.get("focus"), str) or not rv["focus"].strip():
            out.append(f"{name}: review.focus must say what this reviewer looks at")
        when = rv.get("when")
        if "when" in rv and not (isinstance(when, list) and when and all(isinstance(g, str) and g.strip() for g in when)):
            out.append(f"{name}: review.when must be a list of file patterns, e.g. [\"src/**\"]; leave it out to review every task")
        if name == "reviewer" and "when" in rv:
            out.append("reviewer: the general reviewer takes no review.when")
        if name == security:
            out.append(f"{name}: is called through security_review.triggers; remove its review key")
    return out


def fill_defaults(roles: dict, tools: list[str]) -> None:
    """Fields a hand-written reviewer may leave out."""
    for a in roles.get("agents", []):
        if "review" in a:
            a.setdefault("description", "Reviews one task's changes for one concern; read-only.")
            a.setdefault("stacks", [s["id"] for s in roles.get("stack", [])])
            a.setdefault("tools", list(tools))
            a.setdefault("model", "opus")
            a.setdefault("write", [])


def extra(roles: dict) -> list[dict]:
    """The declared reviewers besides the general one, in the order of roles.yaml."""
    return [a for a in roles.get("agents", []) if "review" in a and a.get("name") != "reviewer"]


def focus_text(roles: dict, name: str) -> str:
    """What is added to the review prompt of a reviewer with a focus."""
    rv = next((a.get("review") for a in roles.get("agents", []) if a.get("name") == name), None)
    if not rv:
        return ""
    return ("\n\nYour focus: " + rv["focus"].strip() + "\nCheck this first and in depth; other reviewers may not cover it. "
            "Still report any high issue you see elsewhere.")
