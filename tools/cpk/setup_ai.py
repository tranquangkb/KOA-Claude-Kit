#!/usr/bin/env python3
"""The AI part of cpk_init.py init --ai (and start on existing code): one read-only call fills in what templates cannot know.

It proposes the project's real check commands, which stacks are no stacks, why paths are protected, rules from other
documents and, when the project has agents, the order they work in (redraw.py draws it). The Kit looks every quote up
and checks every command; what has no proof is listed, not used. The AI cannot remove a gate, loosen what
the project denies or add a command the repository does not run. Python standard library only.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai  # noqa: E402
import propose  # noqa: E402
import redraw  # noqa: E402

OUT = ".cpk/setup"
RUNNER = re.compile(r"^(uv|poetry|pdm|pipenv) run((?: --(?:frozen|locked|offline|no-sync))*) ")
CHANGES = re.compile(r"\s--(fix|write|unsafe-fixes|update-snapshots?)\b|\s-u\b")
KIT_RULES = ["at most 3 repair rounds, then the work stops for a person", "one task, one branch; an agent never merges into main",
             "reviewers are read-only and run in a session of their own", "writing agents stay inside their own files",
             "commit and PR titles follow Conventional Commits"]


def git_files(target: pathlib.Path) -> list[str]:
    return subprocess.run(["git", "ls-files"], cwd=target, capture_output=True, text=True).stdout.splitlines()


def command_problem(c: dict, target: pathlib.Path, root: str) -> str:
    """Empty when the repository runs this command itself and it is a known kind of check."""
    why = redraw.proven(c, target)
    if why:
        return why
    cmd = " ".join(str(c.get("command", "")).split())
    if not cmd or len(cmd) > 300 or propose.BAD.search(cmd):
        return "has characters or programs that run arbitrary commands"
    if CHANGES.search(cmd):
        return "changes files; a check only reads"
    text = redraw.squeeze((target / c["file"]).read_text(encoding="utf-8", errors="replace"))
    for part in (p.strip() for p in cmd.split("&&")):
        bare = RUNNER.sub("", part)
        words = bare.split() or [""]
        if words[0] not in ("npm", "pnpm", "yarn", "bun", "make") and redraw.squeeze(bare) not in text:
            return f"'{bare}' is not written in {c['file']}"
        if words[0] in ("python", "python3") and len(words) > 1 and words[1].endswith(".py"):
            rel = words[1] if root == "." else f"{root}/{words[1]}"
            if rel not in git_files(target):
                return f"{rel} is not a file of the repository"
            continue
        good, why = propose.safe_command(bare, target, root, set())
        if not good:
            return why
    return ""


def ask(target: pathlib.Path, stacks: list[dict], reasons: list[str], with_flow: bool, lang: str, budget: float, fresh: bool) -> dict:
    """The answer, kept in .cpk/setup/answer.json: looking first and writing later costs one call."""
    out = target / OUT
    saved = out / "answer.json"
    if saved.is_file() and not fresh:
        raw = json.loads(saved.read_text(encoding="utf-8"))
        if "workflow" in raw or not with_flow:
            print(f"Uses the answer of the last run ({OUT}/answer.json); --fresh asks again")
            return raw
    prompt = ai.load_prompt(HERE / "setup_prompt.md", lang=redraw.LANG.get(lang, lang))
    schema = json.loads((HERE / "setup_schema.json").read_text(encoding="utf-8"))
    facts = {"stacks": stacks, "needs_reason": reasons, "kit_rules": KIT_RULES, "has_claude_md": (target / "CLAUDE.md").exists()}
    if with_flow:
        flow = json.loads((HERE / "redraw_schema.json").read_text(encoding="utf-8"))
        schema["properties"]["workflow"] = {k: v for k, v in flow.items() if k != "title"}
        schema["required"].append("workflow")
        prompt += "\n\nThe field workflow is a second job, with these instructions:\n\n" + ai.load_prompt(
            HERE / "redraw_prompt.md", lang=redraw.LANG.get(lang, lang))
        facts |= redraw.facts(target)
    print("One AI call (read-only) reads the project" + (" and the way its agents work" if with_flow else "") + "…")
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "schema.json"
        f.write_text(json.dumps(schema), encoding="utf-8")
        raw = ai.claude_json(target, prompt, f, facts, max_turns=60, budget_usd=budget)
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8")
    saved.write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if with_flow:  # redraw.py finds its own answer there and asks nothing
        rd = target / redraw.OUT
        rd.mkdir(parents=True, exist_ok=True)
        (rd / ".gitignore").write_text("*\n", encoding="utf-8")
        (rd / "answer.json").write_text(json.dumps(raw["workflow"], indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return raw


def decide(raw: dict, target: pathlib.Path, stacks: list[dict], reasons: list[str]) -> dict:
    """What of the answer is used. got: stacks, commands, reasons, protect, rules, project, dropped, questions."""
    files = git_files(target)
    got: dict = {"stacks": [], "left_out": [], "commands": {}, "reasons": {}, "protect": [], "rules": [], "dropped": [],
                 "project": raw.get("project") or {}, "questions": [propose.clean_text(q, 400) for q in raw.get("questions", [])],
                 "cost": raw.get("_cost_usd")}
    said = {(s.get("id"), s.get("root")): s for s in raw.get("stacks", [])}
    for st in stacks:
        s = said.get((st["id"], st["root"]), {})
        cmds: dict[str, str] = {}
        for c in s.get("commands", []):
            why = command_problem(c, target, st["root"])
            cmd = " ".join(str(c.get("command", "")).split())
            if why:
                got["dropped"].append(f"command `{cmd[:120]}`: {why}")
            elif cmd not in cmds.values():
                kind, n = c["kind"], 1
                while kind in cmds:
                    n += 1
                    kind = f"{c['kind']}-{n}"
                cmds[kind] = cmd
        if st.get("skeleton") and (s.get("real") is False or not cmds):  # the library has no checks for it either
            got["left_out"].append((f"{st['id']}:{st['root']}", propose.clean_text(s.get("why"), 200)))
            continue
        got["stacks"].append(st)
        if cmds:
            got["commands"][(st["id"], st["root"])] = cmds
    for p in raw.get("protected", []):
        path = str(p.get("path", "")).replace("\\", "/").lstrip("/").removesuffix("**")
        why = redraw.proven(p, target)
        if path not in reasons and not why:
            under = [f for f in files if f == path or f.startswith(path.rstrip("/") + "/")]
            if not path or ".." in path.split("/") or re.search(r"[*?\[\]\s]", path) or not under:
                why = "no such file or folder"
            elif len(under) * 3 > len(files):
                why = "holds more than a third of the project's files"
            else:
                path = path.rstrip("/") + ("" if under == [path] else "/")
        if why:
            got["dropped"].append(f"protected path {path}: {why}")
            continue
        got["reasons"][path] = propose.clean_text(p.get("reason"), 160).replace("|", "/").replace("\n", " ") + f" (`{p['file']}`)"
        if path not in reasons and path not in got["protect"]:
            got["protect"].append(path)
    for r in raw.get("rules", []):
        why = redraw.proven(r, target)
        text = " ".join(propose.clean_text(r.get("rule"), 300).split())
        if why or r["file"] in ("CLAUDE.md", ".claude/CLAUDE.md"):
            got["dropped"].append(f"rule '{text[:80]}': {why or 'CLAUDE.md is loaded anyway'}")
        else:
            got["rules"].append(f"{text} (`{r['file']}`)")
    return got


def show(got: dict) -> None:
    cost = f" ({got['cost']:.2f} USD)" if isinstance(got["cost"], (int, float)) else ""
    print(f"What the AI found, with proof in the repository{cost}:")
    for s, why in got["left_out"]:
        print(f"  {s}: neither the Kit nor the project has a check for it, so no gate covers these files; /cpk-stack adds one. {why}")
    for (sid, root), cmds in got["commands"].items():
        for k, c in cmds.items():
            print(f"  check  {sid} ({root}) {k}: {c}")
    for p in got["protect"]:
        print(f"  protect {p}: {got['reasons'][p]}")
    for r in got["rules"]:
        print(f"  rule   {r}")
    for d in got["dropped"]:
        print(f"  not used: {d}")
    for q in got["questions"]:
        print(f"  Question: {q}")


def use_commands(got: dict, roles: dict) -> list[str]:
    """The project's commands replace the Kit's of the same kind; a check the project does not have stays. Returns notes."""
    notes = []
    for st in roles["stack"]:
        cmds = got["commands"].get((st["id"], st["root"]))
        if not cmds:
            continue
        kept = {k: v for k, v in st["commands"].items() if v and k not in cmds}
        if "lint" in cmds and "format" in kept:  # style, not a defect: old files would fail every task
            del kept["format"]
            notes.append(f"{st['name']}: your project lints but does not check the format, so the Kit does not either; add `format` in roles.yaml to change that")
        order = ["format", "lint", "typecheck", "check", "test", "build"]
        st["commands"] = dict(sorted({**kept, **cmds}.items(), key=lambda kv: order.index(k) if (k := kv[0].split("-")[0]) in order else len(order)))
        notes += [f"{st['name']}: your project does not run `{k}`; the Kit's stays: {v}" for k, v in kept.items()]
        runner = {m.group(1) for c in cmds.values() if (m := RUNNER.match(c))}
        st["needs"] = list(dict.fromkeys(st.get("needs", []) + sorted(runner)))
        parts = [p.strip() for c in cmds.values() for p in c.split("&&")]
        for a in roles["agents"]:
            if not a.get("read_only") and st["id"] in a["stacks"]:  # the exact commands, no pattern
                a["allow"] = list(dict.fromkeys(a.get("allow", []) + parts))
    return notes
