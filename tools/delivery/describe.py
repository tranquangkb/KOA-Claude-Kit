#!/usr/bin/env python3
"""Describe the roles a delivery workflow drawing uses and .claude/roles.yaml does not have. A person runs it.

  python3 tools/delivery/describe.py my.bpmn

For each such role it says where the drawing uses it and asks what the agent does. Who cannot describe it types ? and
writes a few lines of notes: one AI call (the read-only workflow-reviewer role) drafts the description, and the person
keeps it, adds notes for a new draft, or drops it. Nothing is written before the person types yes.

Where a role sits decides what it may do: before the first gate it writes files, after the gates it only reads. Its
tools and commands come from the Kit, never from the draft. Then roles.yaml gets the role and `cpk_init.py apply`
makes the agent file; the workflow itself is imported as always (delivery_flow.py import).

The hook blocks Claude from running this script. Python standard library only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.append(str(HERE))
import delivery_flow as df  # noqa: E402

# By path: tools/cpk has a propose.py too, and cpk_init.py loads this module next to it.
_spec = importlib.util.spec_from_file_location("delivery_propose", HERE / "propose.py")
propose = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(propose)

NAME = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
GLOB = re.compile(r"^[\w.*{},\[\]@+/-]+$")
MAX_TEXT = 4000
SCHEMA = {
    "title": "role-description", "type": "object", "required": ["description", "job", "write", "questions"],
    "properties": {
        "description": {"type": "string", "description": "one line: what the agent does"},
        "job": {"type": "string", "description": "its instructions: what to do or check, in order, and when it fails"},
        "write": {"type": "array", "items": {"type": "string"}, "description": "file globs it may change; [] when it only reads"},
        "questions": {"type": "array", "items": {"type": "string"}, "description": "what only the person can answer"},
    },
}



def lines(ask) -> str:
    """Text of several lines; an empty line ends it."""
    out = []
    while True:
        s = ask("> ").rstrip()
        if not s:
            return "\n".join(out).strip()
        out.append(s)
        if s == "?":
            return "?"


def protected(root: pathlib.Path) -> list[str]:
    f = root / ".claude/protected-paths.txt"
    text = f.read_text(encoding="utf-8") if f.is_file() else ""
    return [ln.strip().rstrip("/") for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]


def problems(name: str, draft: dict, reads: bool, root: pathlib.Path) -> list[str]:
    """Why a description cannot be used; the same check for a person's text and for an AI draft."""
    out = []
    if not NAME.match(name):
        out.append(f"the name '{name}' must be small letters, digits and '-'; change it in the drawing")
    for key in ("description", "job"):
        if not str(draft.get(key) or "").strip():
            out.append(f"{key} is empty")
    if len(str(draft.get("job") or "")) > MAX_TEXT:
        out.append(f"job is longer than {MAX_TEXT} characters")
    write = draft.get("write") or []
    if reads and write:
        out.append("it sits after the gates, so it only reads; it cannot have files to change")
    if not reads and not write:
        out.append("it writes files: say which, e.g. src/export/**")
    for g in write:
        bare = df._lit(str(g)).rstrip("/")
        if not GLOB.match(str(g)) or str(g).startswith("/") or ".." in str(g).split("/"):
            out.append(f"'{g}' is not a file pattern inside the repository")
        elif str(g).strip("*/") == "":
            out.append(f"'{g}' is the whole repository; name folders or file types")
        elif any(bare == p or bare.startswith(p + "/") for p in protected(root)):
            out.append(f"'{g}' is a protected path")
    return out


def to_role(name: str, draft: dict, reads: bool, roles: dict, cpk) -> dict:
    """The roles.yaml entry. Tools, commands, model and limits are the Kit's; the draft gives words and file patterns."""
    role = {"name": name, "description": " ".join(draft["description"].split())[:200].replace(": ", " - ").replace("#", "").strip("\"'[]{}>|*&!%@` "),
            "stacks": [s["id"] for s in roles.get("stack", [])]}
    job = draft["job"].strip()
    if reads:
        role |= {"read_only": True, "write": [], "tools": list(cpk.READ_ONLY_TOOLS), "model": "sonnet", "effort": "high",
                 "max_turns": 20, "allow": [], "review": {"focus": job}}
    else:
        allow = sorted({c for a in roles["agents"] if not a.get("read_only") for c in a.get("allow", [])})
        role |= {"write": list(draft["write"]), "tools": list(cpk.WRITE_TOOLS), "model": "sonnet", "effort": "medium",
                 "max_turns": 40, "allow": allow, "job": job}
    if roles.get("models", {}).get("profile") in cpk.models.PROFILES:
        cpk.models.apply_profile([role], roles["models"]["profile"])
    return role


def prompt_for(item: dict, notes: str, before: dict | None, roles: dict, root: pathlib.Path) -> str:
    r = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True)
    folders = sorted({"/".join(p.split("/")[:2][:-1] or ["."]) if p.count("/") < 2 else "/".join(p.split("/")[:2])
                      for p in r.stdout.splitlines()})[:80]
    info = {
        "role": item["role"], "steps_in_the_drawing": item["steps"],
        "kind": "only reads: it reviews the change after the gates" if item["reads"] else "writes files, before the gates",
        "notes_of_the_person": notes, "earlier_draft": before,
        "project": {k: roles.get("project", {}).get(k) for k in ("name", "type")},
        "stacks": [s["id"] for s in roles.get("stack", [])], "folders": folders, "protected_paths": protected(root),
        "other_roles": [{"name": a["name"], "description": a.get("description", ""), "write": a.get("write", [])}
                        for a in roles["agents"]],
    }
    return ("Describe one new role of this project, as your role's instructions say. Write in the language of the notes. "
            "Keep to what the notes, the drawing and the repository say; what you would have to guess goes into questions.\n\n"
            "```json\n" + json.dumps(info, indent=1, ensure_ascii=False) + "\n```\n")


def draft_with_ai(prompt: str, root: pathlib.Path) -> tuple[dict | None, str]:
    rt = propose.load("run_task", root / "tools/orchestrator/run_task.py")
    rt.ROOT = root
    res = rt.call_claude(prompt, root, agent="workflow-reviewer", allowed=["Read", "Grep", "Glob"],
                         disallowed=["Bash", "Edit", "Write"], mode="dontAsk", schema=json.dumps(SCHEMA))
    rt.log_run("describe-role", "workflow-reviewer", res, "draft" if res.ok else "draft_failed")
    if not res.ok or not isinstance(res.structured, dict):
        return None, res.error or "no readable answer"
    return res.structured, f"{res.cost or 0:.2f} USD"


def show(name: str, d: dict, reads: bool) -> None:
    print(f"\n  {name}: {d.get('description', '')}\n  " + str(d.get("job", "")).replace("\n", "\n  "))
    print("  Files it may change: " + ("none, it only reads" if reads else ", ".join(d.get("write") or []) or "(none yet)"))
    for x in d.get("questions") or []:
        print(f"  Open question: {x}")


def describe(item: dict, roles: dict, root: pathlib.Path, ask) -> dict | None:
    """Ask until the person keeps a description that passes the check; None when they leave the role out."""
    name, reads = item["role"], item["reads"]
    print(f"\nThe drawing uses '{name}', and roles.yaml does not describe it.")
    print("  Steps: " + "; ".join(item["steps"]))
    print("  It sits " + ("after the gates, so it only reads and reviews." if reads else "before the gates, so it writes files."))
    print("What does this agent do, and what must it look at? End with an empty line. Type ? for help from AI.")
    text, draft, notes = lines(ask), None, ""
    if text not in ("", "?"):
        draft = {"description": text.splitlines()[0], "job": text, "write": []}
        if not reads:
            draft["write"] = [g.strip() for g in ask("Files it may change, with commas (e.g. src/export/**, docs/**): ").split(",") if g.strip()]
    want_ai = draft is None
    while True:
        if want_ai:
            print("Write a few lines of notes: what it is for, what worries you, an example. End with an empty line.")
            more = lines(ask)
            if more in ("", "?"):
                print(f"No notes, so '{name}' stays undescribed.")
                return None
            notes = f"{notes}\n{more}".strip()
            print("One AI call drafts the description…")
            new, info = draft_with_ai(prompt_for(item, notes, draft, roles, root), root)
            if new is None:
                print(f"The AI call did not work: {info[:300]}")
            else:
                print(f"Draft ready ({info}).")
                draft = new
        if draft is None:
            answer = ask("Type ai to try again, or no to leave it: ").strip().lower()
        else:
            show(name, draft, reads)
            wrong = problems(name, draft, reads, root)
            for p in wrong:
                print(f"  Cannot be used yet: {p}")
            if wrong and not reads and not want_ai:
                draft["write"] = [g.strip() for g in ask("Files it may change, with commas: ").split(",") if g.strip()]
                if not draft["write"]:
                    return None
                if not problems(name, draft, reads, root):
                    continue
            answer = ask(("" if wrong else "Type yes to keep it, ") + "ai to add notes for a new draft, no to leave it: ").strip().lower()
            if answer == "yes" and not wrong:
                return draft
        if answer == "no":
            return None
        want_ai = answer == "ai"


def save(new: list[dict], roles: dict, root: pathlib.Path) -> bool:
    """Write the roles and let the Kit generate the agents; on a failure roles.yaml is as it was."""
    path = root / ".claude/roles.yaml"
    old = path.read_bytes()
    head = "".join(ln + "\n" for ln in old.decode("utf-8").splitlines() if ln.lstrip().startswith("#"))
    path.write_text(head + json.dumps({**roles, "agents": roles["agents"] + new}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "tools/cpk/cpk_init.py", "apply", "--target", ".", "--no-detect"], cwd=root,
                       capture_output=True, text=True)
    if r.returncode:
        path.write_bytes(old)
        print(f"apply refused the new roles; roles.yaml is unchanged:\n{(r.stdout + r.stderr)[-800:]}")
    return r.returncode == 0


def main(argv: list[str] | None = None, ask=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", nargs="?", default=str(df.CURRENT))
    a = ap.parse_args(argv)
    if os.environ.get("CLAUDECODE"):
        print("describe.py is run by a person, not from a Claude Code session; nothing was changed")
        return 2
    root, src = pathlib.Path(".").resolve(), pathlib.Path(a.file)
    if not src.is_file():
        print(f"no file {a.file}")
        return 1
    _, m = df.check(src, root)
    if m is None:
        print(f"{a.file} cannot be read; run delivery_flow.py check first")
        return 1
    todo = df.undescribed(m, df.roles(root))
    if not todo:
        print("Every agent of the drawing is described in roles.yaml.")
        return 0
    both = [x["role"] for x in todo if x["reads"] is None]
    if both:
        print(f"{', '.join(both)}: used both before and after the gates. One role either writes or reviews; draw two names.")
        return 1
    if ask is None and not sys.stdin.isatty():
        print("Not described yet: " + ", ".join(x["role"] for x in todo) + ". Run this at a terminal to describe them.")
        return 1
    try:
        roles = propose.read_roles(root)
    except ValueError:
        print("roles.yaml is plain YAML, which this script does not edit; add the role by hand (docs/configuration.md)")
        return 1
    cpk = propose.load("cpk_init", root / "tools/cpk/cpk_init.py")
    new = []
    for item in todo:
        draft = describe(item, roles, root, ask or input)
        if draft:
            new.append(to_role(item["role"], draft, item["reads"], roles, cpk))
    if not new:
        print("Nothing was changed.")
        return 1
    if not save(new, roles, root):
        return 1
    print("\nAdded to .claude/roles.yaml: " + ", ".join(r["name"] for r in new) + " (agent files are in .claude/agents/).")
    left, _ = df.check(src, root)
    for p in left:
        print(f"  FAIL {p['text']}")
    print("Fix the drawing, then check it again." if left else
          "The drawing passes. Commit .claude/ (a protected change), then import the drawing:\n"
          f'  python3 tools/delivery/delivery_flow.py import {a.file} --by "<your name>"')
    return 1 if left or len(new) < len(todo) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nStopped; nothing was changed.")
        sys.exit(1)
