#!/usr/bin/env python3
"""Draw the workflow a project already has, before or after the Kit is installed: cpk_init.py redraw --target DIR.

1. Facts, without tokens: the agents in .claude/agents/, the CI jobs, the people in CODEOWNERS.
2. One read-only AI call finds the order: every step names a file and a quote, and the Kit looks the quote up. A step
   whose quote is not there is not drawn; the report lists it.
3. Two drawings in .cpk/redraw/: as-is.bpmn (the whole process, to look at) and workflow.bpmn (the part the Kit's
   orchestrator can run, to edit and import). report.md says what differs. Nothing else in the project changes.

The project's own agent files stay as they are: a role with "own_file": true in roles.yaml only tells the Kit what the
agent may do. Python standard library only.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent / "delivery"))  # last: both folders have a propose.py
import ai  # noqa: E402
import delivery_flow as df  # noqa: E402
import describe  # noqa: E402

OUT = ".cpk/redraw"
WRITES = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
LANG = {"vi": "Vietnamese", "en": "English"}


def agents_of(target: pathlib.Path) -> dict[str, dict]:
    """The project's agent files: name -> description, tools, model, and whether it may change files."""
    out = {}
    for f in sorted((target / ".claude/agents").glob("**/*.md")):
        text = f.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        if not text.startswith("---\n") or "KOA Kit" in text[:600] or "Kit layer: generated" in text:
            continue  # no agent, or one the Kit made
        front = dict(re.findall(r"^([\w-]+):[ \t]*(.*)$", text.split("\n---", 1)[0], re.M))
        name = front.get("name", f.stem).strip("\"' ")
        tools = [t.strip(" \"'[]") for t in front.get("tools", "").split(",") if t.strip(" \"'[]")]
        out[name] = {"file": f.relative_to(target).as_posix(), "description": front.get("description", "").strip("\"' ")[:300],
                     "tools": tools, "model": front.get("model", "").strip("\"' "),
                     "writes": not tools or bool(WRITES & set(tools))}  # no list of tools means all of them
    return out


def facts(target: pathlib.Path) -> dict:
    owners = next((target / p for p in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS") if (target / p).is_file()), None)
    text = owners.read_text(encoding="utf-8", errors="replace") if owners else ""
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    return {"agents": agents_of(target), "ci_jobs": df.ci_jobs(target) or [],
            "owners": sorted(set(re.findall(r"(?<!\S)@[\w./-]+", "\n".join(lines)))),
            "commands": [f.relative_to(target).as_posix() for d in (".claude/commands", ".claude/skills")
                         for f in sorted((target / d).glob("**/*.md"))][:60]}


def squeeze(s: str) -> str:
    return " ".join(re.sub(r"[`*_]", "", s).split()).lower()


def proven(step: dict, target: pathlib.Path) -> str:
    """Empty when the quote is in the file; else why the step is not drawn."""
    rel = str(step.get("file", "")).replace("\\", "/")
    f = (target / rel).resolve()
    if not rel or not f.is_relative_to(target) or not f.is_file():
        return f"the file {rel or '(none)'} is not in the repository"
    quote = squeeze(str(step.get("quote", "")))
    if len(quote) < 12 or quote not in squeeze(f.read_text(encoding="utf-8", errors="replace")):
        return f"its quote is not in {rel}"
    return ""


def sort_steps(raw: dict, fx: dict, target: pathlib.Path) -> tuple[list[dict], list[tuple[dict, str]]]:
    """(steps that are proven, steps that are not with the reason)."""
    good, bad = [], []
    for s in raw.get("steps", []):
        s = {**s, "label": " ".join(str(s.get("label", "")).split())[:60] or "Do the step", "name": str(s.get("name", "")).strip()}
        why = proven(s, target)
        if not why and s["kind"] == "agent" and s["name"] not in fx["agents"]:
            why = "no agent file has this name"
        (bad.append((s, why)) if why else good.append(s))
    return good, bad


def split(steps: list[dict], fx: dict) -> dict:
    """What the Kit's orchestrator can run of it: writers, gates, read-only reviewers, CI, approval before the merge."""
    agent = [i for i, s in enumerate(steps) if s["kind"] == "agent"]
    writing = [i for i in agent if fx["agents"][steps[i]["name"]]["writes"]]
    always = [i for i in writing if not steps[i].get("when")] or writing
    first = always[0] if always else len(steps)
    writers, reviewers, left = [], [], []
    for i, s in enumerate(steps):
        if s["kind"] == "agent" and i in writing:
            if i not in always:
                left.append((s, "it writes only for some work; the Kit would run it on every task"))
            elif s["name"] in [w["name"] for w in writers]:
                left.append((s, "the agent writes a second time; the Kit calls a writer once, then for repairs"))
            else:
                writers.append(s)
        elif s["kind"] == "agent" and i < first:
            left.append((s, "it runs before the first writing agent; the Kit starts with writing"))
        elif s["kind"] == "agent":
            needs = [n for n in s.get("needs_output_of") or [] if n in fx["agents"] and n != s["name"] and not fx["agents"][n]["writes"]]
            if needs:
                left.append((s, f"it needs the output of {', '.join(needs)}, which the Kit does not hand over"))
            elif s["name"] in [r["name"] for r in reviewers]:
                left.append((s, "the same agent reviews a second time; the Kit calls it once"))
            else:
                reviewers.append(s)
        elif s["kind"] == "approve" and i < first:
            left.append((s, "an approval before the work starts: in the Kit the person approves the task brief"))
    approvals = [s for i, s in enumerate(steps) if s["kind"] == "approve" and i > first]
    left += [(s, "the Kit asks once before the merge") for s in approvals[1:]]
    return {"writers": writers, "reviewers": reviewers, "approve": approvals[:1], "left": left,
            "checks": [s for s in steps if s["kind"] == "check"], "ci": [s for s in steps if s["kind"] == "ci"]}


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")[:30] or "check"


def as_is(steps: list[dict], jobs: list[str], repair: str) -> str:
    seq = [({"check": "gate"}.get(s["kind"], s["kind"]), "CI" if s["kind"] == "ci" else s["name"] if s["kind"] == "agent" else slug(s["name"]),
            s["label"] + (" (sometimes)" if s.get("when") or s.get("when_files") else "")) for s in steps]
    person = next((ref for p, ref, _ in seq if p == "approve"), "approver")
    seq = [(p, person if p == "approve" else ref, lab) for p, ref, lab in seq]
    return df.build("as-is", seq, {}, person, "", jobs, repair)


def runnable(parts: dict, root: pathlib.Path) -> str:
    """The Kit's drawing of it, from the roles and gates the Kit has in this project."""
    gl, rl = df.gates(root), df.roles(root)
    person = rl["people"][0] if rl["people"] else "approver"
    usable = [g for g in gl if gl[g]]
    picked = [g for g in ("GT-BUILD", "GT-CLEAN", "GT-SEC") if g in usable] or usable[:1]
    coder = next((a for a in rl["agents"] if a not in rl["read_only"]), "coder")
    writers = [("agent", s["name"], s["label"]) for s in parts["writers"]] or [("agent", coder, "Write the change")]
    jobs = df.ci_jobs(root)
    seq = writers + [("gate", g, df.GATE_LABEL.get(g, "Run the gate")) for g in picked] \
        + [("agent", s["name"], s["label"]) for s in parts["reviewers"]] \
        + ([("ci", "CI", "Run the pipeline")] if jobs else []) \
        + [("approve", person, "Approve the merge")]  # also when the project has none: a person takes it out, not the Kit
    return df.build("redrawn", seq, gl, person, writers[0][1], jobs)


def to_roles(parts: dict, fx: dict, roles: dict, target: pathlib.Path, cpk) -> tuple[list[dict], list[str]]:
    """roles.yaml entries for the project's own agents in the drawing. Commands are the Kit's, never the AI's."""
    have = {a["name"] for a in roles["agents"]}
    kit_writers = [a for a in roles["agents"] if not a.get("read_only") and a["name"] != "tester"]
    allow = sorted({c for a in roles["agents"] if not a.get("read_only") for c in a.get("allow", [])})
    stacks = [s["id"] for s in roles.get("stack", [])]
    tester = next((a for a in roles["agents"] if a["name"] == "tester"), None)
    out, notes = [], []
    for s in parts["writers"] + parts["reviewers"]:
        name, a = s["name"], fx["agents"][s["name"]]
        if name in have:
            notes.append(f"{name}: roles.yaml already has this role; it is used as it is there")
            continue
        role = {"name": name, "description": " ".join(a["description"].split())[:200].replace(": ", " - ") or s["label"],
                "own_file": True, "stacks": stacks, "model": a["model"] if a["model"] in ("opus", "sonnet", "haiku") else "sonnet",
                "keep_model": True}
        if a["writes"]:
            write = [g for g in s.get("write") or [] if isinstance(g, str)]
            wrong = describe.problems(name, {"description": "x", "job": "x", "write": write}, False, target)
            fine = [g for g in write if not describe.problems(name, {"description": "x", "job": "x", "write": [g]}, False, target)]
            if wrong and fine:
                write = fine
                notes.append(f"{name}: left out of its files: {'; '.join(wrong)[:200]}")
            elif wrong:
                src = tester if tester and "test" in name else None
                write = list((src or {"write": dict.fromkeys(g for w in kit_writers for g in w["write"])})["write"])
                notes.append(f"{name}: its files were not clear ({'; '.join(wrong)[:160]}), so it gets the Kit's for this stack: {', '.join(write)}")
            role |= {"write": write, "tools": list(cpk.WRITE_TOOLS), "effort": "medium", "max_turns": 40, "allow": allow}
        else:
            rv = {"focus": f"{s['label']}, as your own instructions say."}
            globs = [g for g in s.get("when_files") or [] if isinstance(g, str) and g.strip()]
            if globs:
                rv["when"] = globs
            role |= {"read_only": True, "write": [], "tools": list(cpk.READ_ONLY_TOOLS), "effort": "high", "max_turns": 30,
                     "allow": [], "review": rv}
        out.append(role)
        have.add(name)
    return out, notes


def report(raw: dict, fx: dict, good: list[dict], bad: list, parts: dict) -> str:
    runs = {id(s) for k in ("writers", "reviewers", "approve", "ci") for s in parts[k]}
    left = {id(s): why for s, why in parts["left"]}
    cell = lambda s: str(s).replace("|", "/").replace("\n", " ")  # noqa: E731
    L = ["# The workflow this project has", "", "Written by `cpk_init.py redraw`. `as-is.bpmn` draws every step below; "
         "`workflow.bpmn` draws what the Kit's orchestrator can run.", "",
         "| # | Step | Found in | Runs in the Kit |", "|---|---|---|---|"]
    for i, s in enumerate(good, 1):
        cond = s.get("when") or (", ".join(s.get("when_files") or []))
        how = "yes" if id(s) in runs else left.get(id(s), "")
        if s["kind"] == "check":
            how = "the Kit's gates run instead; move your own command into `roles.yaml` or keep it in CI"
        elif id(s) in runs and s["kind"] == "agent":
            if cond and not s.get("when_files"):
                how = "yes, but on every task"
            if s.get("input"):
                how += f"; it also needs: {s['input']}"
        L.append(f"| {i} | {s['kind']}: **{cell(s['name'])}** {cell(s['label'])}{' (when: ' + cell(cond) + ')' if cond else ''} "
                 f"| `{s['file']}`: \"{cell(s['quote'])[:160]}\" | {cell(how)} |")
    if raw.get("max_rounds"):
        L += ["", f"Repair rounds today: {raw['max_rounds']}. The Kit's number is `max_repair_rounds` in `tools/orchestrator/state.json`."]
    if bad:
        L += ["", "## Not drawn: no proof in the repository", ""] + [f"- {s['kind']}: {s['name']} {s['label']}: {why}" for s, why in bad]
    placed = {s["name"] for s in good if s["kind"] == "agent"}
    why_not = {x.get("name"): x.get("why", "") for x in raw.get("not_in_flow", [])}
    rest = [a for a in fx["agents"] if a not in placed]
    if rest:
        L += ["", "## Agents that are no step of this flow", ""] + [f"- {a}: {why_not.get(a) or 'the AI did not say why; check it'}" for a in rest]
    if raw.get("questions"):
        L += ["", "## Questions for you", ""] + [f"- {q}" for q in raw["questions"]]
    return "\n".join(L) + "\n"


def find(target: pathlib.Path, lang: str, budget: float, fresh: bool) -> dict:
    """The AI's answer, kept in .cpk/redraw/answer.json so a second run costs nothing."""
    out = target / OUT
    saved = out / "answer.json"
    if saved.is_file() and not fresh:
        print(f"Uses the answer of the last run ({OUT}/answer.json); --fresh asks again")
        return json.loads(saved.read_text(encoding="utf-8"))
    fx = facts(target)
    print(f"Found: {len(fx['agents'])} agents, {len(fx['ci_jobs'])} CI jobs, {len(fx['owners'])} code owners. One AI call reads how they work together…")
    raw = ai.claude_json(target, ai.load_prompt(HERE / "redraw_prompt.md", lang=LANG.get(lang, lang)), HERE / "redraw_schema.json",
                         fx, max_turns=40, budget_usd=budget)
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8")  # a draft: nothing of it is committed
    saved.write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return raw


def draw(target: pathlib.Path, lang: str = "en", budget: float = 3.0, fresh: bool = False) -> dict:
    """Write as-is.bpmn and report.md; returns the parts for the Kit's drawing."""
    target = target.resolve()
    raw, fx = find(target, lang, budget, fresh), facts(target)
    good, bad = sort_steps(raw, fx, target)
    parts = split(good, fx)
    out = target / OUT
    (out / "report.md").write_text(report(raw, fx, good, bad, parts), encoding="utf-8")
    if good:
        (out / "as-is.bpmn").write_text(as_is(good, fx["ci_jobs"], parts["writers"][0]["name"] if parts["writers"] else ""), encoding="utf-8")
    cost = f", {raw['_cost_usd']:.2f} USD" if isinstance(raw.get("_cost_usd"), (int, float)) else ""
    print(f"{len(good)} steps with proof, {len(bad)} without{cost}:")
    for i, s in enumerate(good, 1):
        print(f"  {i:2} {s['kind']:8} {s['name']}: {s['label']}{' (sometimes)' if s.get('when') or s.get('when_files') else ''}  [{s['file']}]")
    for s, why in bad:
        print(f"  not drawn: {s['name']} {s['label']}: {why}")
    for s, why in parts["left"]:
        print(f"  the Kit cannot run: {s['name']} {s['label']}: {why}")
    for q in raw.get("questions", []):
        print(f"  Question: {q}")
    return {"parts": parts, "facts": fx, "found": len(good)}


def install(target: pathlib.Path, got: dict, cpk) -> int:
    """After the Kit is in the project: its own agents become roles, and workflow.bpmn is drawn and checked. Not imported."""
    target = target.resolve()
    roles = cpk.load_roles(target / ".claude/roles.yaml")
    new, notes = to_roles(got["parts"], got["facts"], roles, target, cpk)
    for n in notes:
        print(f"  {n}")
    if new and not describe.save(new, roles, target):
        return 1
    f = target / OUT / "workflow.bpmn"
    f.write_text(runnable(got["parts"], target), encoding="utf-8")
    wrong, _ = df.check(f, target)
    print(f"Added to roles.yaml: {', '.join(r['name'] for r in new) or 'nothing'}. Your agent files are unchanged.")
    for p in wrong:
        print(f"  FAIL {p['text']}")
    print(f"Read {OUT}/report.md, edit {OUT}/workflow.bpmn in bpmn.io if needed, then a person imports it:\n"
          f'  python3 tools/delivery/delivery_flow.py import {OUT}/workflow.bpmn --by "<your name>"\n'
          "Until then new tasks run without a workflow.")
    return 1 if wrong else 0
