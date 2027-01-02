"""`cpk_init.py start`: set up a project with Claude in one command.

The script looks at the repo and picks the flow:
- new project (documents only, no code): build sourced knowledge from the documents (KOA) -> Claude proposes the
  tech stack from that knowledge -> you confirm or change it -> offline starter code for each stack -> install the Kit
  -> Claude drafts a plan (milestones) and the first task briefs.
- existing project (code found): knowledge from the documents and the code -> stack detected from the code and
  checked by Claude -> you confirm -> install the Kit (nothing of yours overwritten). Add --plan for a plan.

  python tools/cpk/cpk_init.py start --target ../my-project --preview   # ask Claude, show everything, write only kb/sources and .cpk/start
  python tools/cpk/cpk_init.py start --target ../my-project --yes       # apply, reusing the preview's answers
  python tools/cpk/cpk_init.py start --target ../my-project             # in a terminal: asks the questions, then asks before writing

Claude only reads (Read, Grep, Glob); its answers follow JSON schemas and are checked before anything is written:
knowledge quotes must be found in the sources (koa.py), commands must be real (propose.py), plan owners, gates and
requirement ids must exist (here). Answers are cached in .cpk/start/ so a preview and the apply cost one set of calls.
"""
from __future__ import annotations

import argparse
import fnmatch
import datetime as dt
import hashlib
import json
import pathlib
import re
import shlex
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "koa"))
sys.path.insert(0, str(HERE.parent / "kb"))
import ai  # noqa: E402
import build_kb  # noqa: E402
import koa  # noqa: E402
import propose  # noqa: E402

CACHE = ".cpk/start"
PLAN_SCHEMA = HERE / "plan_schema.json"
PLAN_PROMPT = HERE / "plan_prompt.md"
DOC_DIRS = ["docs", "doc", "documents", "documentation", "requirements", "specs", "spec", "sources", "design"]
TODAY = dt.date.today().isoformat()
SKIP_SCAFFOLD = {".ruff_cache", ".pytest_cache", "__pycache__", "node_modules", ".git", ".mypy_cache", "dist", "target"}


def say(step: str) -> None:
    print(f"\n== {step}")


def fingerprint(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def cached(target: pathlib.Path, name: str, fresh: bool, fp: str, fn) -> dict:
    """Claude's answer from .cpk/start/<name> when its inputs did not change, else a new call (saved there)."""
    path = target / CACHE / name
    if path.exists() and not fresh:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("_fp") == fp:
            print(f"  Reusing {CACHE}/{name} (inputs unchanged; --fresh asks Claude again)")
            return data
    data = fn()
    data["_fp"] = fp
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if data.get("_cost_usd") is not None:
        print(f"  Claude call cost: ${data['_cost_usd']:.2f}")
    return data


def find_docs(target: pathlib.Path, given: list[str], flow: str) -> list[str]:
    if given:
        return given
    def has_docs(d: pathlib.Path) -> bool:
        return any(p.is_file() and p.suffix.lower() in build_kb.SUPPORTED for p in d.rglob("*"))
    dirs = [d for d in DOC_DIRS if (target / d).is_dir() and has_docs(target / d)]
    if dirs or flow == "existing":
        return dirs
    files, _ = build_kb.list_sources(["."], target, [])
    return ["."] if files else []


# ---------- starter code ----------

def placeholders(name: str, description: str) -> dict[str, str]:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"
    pkg = slug.replace("-", "_")
    pkg = pkg if pkg[0].isalpha() else f"app_{pkg}"
    camel = "".join(w.capitalize() for w in re.split(r"[^A-Za-z0-9]+", name) if w) or "App"
    javapkg = "com.example." + re.sub(r"[^a-z0-9]", "", pkg)
    return {"name": slug, "package": pkg, "Name": camel, "NAME": camel.upper(), "module": f"example.com/{slug}",
            "javapkg": javapkg, "javapkgpath": javapkg.replace(".", "/"), "description": description.replace('"', "'")}


def fill(text: str, values: dict[str, str]) -> str:
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def scaffold(target: pathlib.Path, prop: dict, ci, use_generator: bool) -> list[str]:
    """Starter code for each chosen stack, from tools/cpk/library/stacks/<id>/scaffold/. Never overwrites a file.
    Returns the follow-up commands (install dependencies...)."""
    values = placeholders(prop["project"]["name"], prop["project"]["description"])
    nxt = []
    for s in prop["stacks"]:
        st = ci.STACKS.get(s["id"])
        if not st:
            continue
        root = target / (s["root"] if s["root"] != "." else "")
        starter = st.get("starter", {})
        gen = starter.get("generator")
        if use_generator and gen:
            cmd = shlex.split(gen.replace("{root}", s["root"]))
            print(f"  {s['id']}: running the official generator: {' '.join(cmd)}")
            r = subprocess.run(cmd, cwd=target)
            if r.returncode == 0:
                nxt += [f"(in {s['root']}) {c}" for c in starter.get("next", [])]
                continue
            print(f"  {s['id']}: the generator failed (exit {r.returncode}); using the offline starter instead")
        src = pathlib.Path(st["dir"]) / "scaffold"
        root.mkdir(parents=True, exist_ok=True)
        if not src.is_dir():
            print(f"  {s['id']}: no starter code in the library; folder {s['root']} created empty")
            continue
        made, kept = 0, 0
        for f in sorted(src.rglob("*")):
            if not f.is_file() or set(f.relative_to(src).parts) & SKIP_SCAFFOLD:
                continue
            rel = fill(f.relative_to(src).as_posix(), values)
            rel = rel.removesuffix(".tmpl")  # test files are stored as .tmpl so test runners skip the library copy
            dest = root / rel
            if dest.exists():
                kept += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                dest.write_text(fill(f.read_text(encoding="utf-8"), values), encoding="utf-8")
            except UnicodeDecodeError:
                dest.write_bytes(f.read_bytes())  # binary file (an icon...): copied as it is
            made += 1
        print(f"  {s['id']} in {s['root']}: {made} starter file(s) written" + (f", {kept} already there (kept)" if kept else ""))
        nxt += [f"(in {s['root']}) {c}" for c in starter.get("next", [])]
    return nxt


# ---------- plan ----------

def clean(s, limit: int) -> str:
    return koa.clean(s, limit)


def in_scope(path: str, pattern: str) -> bool:
    """Can a role whose write scope has this glob edit something under this path? Compares the glob's fixed
    folder part (before its first wildcard) with the path; "**/*.py" has none, so it matches anywhere."""
    if fnmatch.fnmatch(path, pattern):
        return True
    fixed = re.split(r"[*?\[]", pattern, maxsplit=1)[0]
    fixed = fixed[: fixed.rfind("/") + 1]
    p = path.rstrip("/") + "/"
    return fixed == "" or p.startswith(fixed) or fixed.startswith(p)


def validate_plan(raw: dict, roles: dict, gates: list[str], ids: dict[str, dict]) -> tuple[dict, list[str]]:
    warn: list[str] = []
    owners = [a["name"] for a in roles["agents"] if not a.get("read_only") and not a.get("pack")]
    default_owner = owners[0] if owners else "coder"
    is_code = roles["project"].get("type", "code") == "code"
    build_gate = "GT-BUILD" if is_code else "GT-CHECK"
    ms = []
    for i, m in enumerate((raw.get("milestones") or [])[:8], 1):
        reqs = [r for r in (m.get("requirements") or []) if r in ids]
        ms.append({"id": f"M{i}", "title": clean(m.get("title"), 100), "goal": clean(m.get("goal"), 400),
                   "requirements": reqs, "exit_criteria": clean(m.get("exit_criteria"), 400),
                   "was": clean(m.get("id"), 8)})
    remap = {m["was"]: m["id"] for m in ms}
    tasks = []
    for i, t in enumerate((raw.get("tasks") or [])[:15], 1):
        owner = clean(t.get("owner"), 40)
        if owner not in owners:
            warn.append(f"task {i}: owner {owner!r} is not a role here, set to {default_owner}")
            owner = default_owner
        allowed = [clean(a, 120).replace("\\", "/") for a in (t.get("allowed") or [])]
        allowed = [a for a in allowed if a and not a.startswith("/") and ".." not in a.split("/")]
        scope = next((a.get("write") or [] for a in roles["agents"] if a["name"] == owner), [])
        outside = [a for a in allowed if not any(in_scope(a, w) for w in scope)]
        if outside:
            warn.append(f"task {i}: {', '.join(outside)} outside what {owner} may edit ({', '.join(scope) or 'nothing'}); "
                        "the hook will block it, fix the brief before approving")
        g = [x for x in (t.get("gates") or []) if x in gates]
        dropped = [x for x in (t.get("gates") or []) if x not in gates]
        if dropped:
            warn.append(f"task {i}: unknown gates dropped: {', '.join(dropped)}")
        for need in (build_gate, "GT-REVIEW"):
            if need not in g:
                g.append(need)
        reqs = [r for r in (t.get("requirements") or []) if r in ids]
        bad = [r for r in (t.get("requirements") or []) if r not in ids]
        if bad:
            warn.append(f"task {i}: unknown knowledge ids dropped: {', '.join(bad)}")
        tasks.append({
            "title": clean(t.get("title"), 100) or f"Task {i}", "milestone": remap.get(clean(t.get("milestone"), 8), "M1"),
            "owner": owner, "objective": clean(t.get("objective"), 400), "allowed": allowed or ["TODO: files this task may edit"],
            "evidence": [clean(x, 200) for x in (t.get("evidence") or [])], "requirements": reqs,
            "workflow": [clean(x, 200) for x in (t.get("workflow") or [])] or ["TODO"],
            "deliverables": [clean(x, 200) for x in (t.get("deliverables") or [])] or ["TODO"],
            "gates": g, "acceptance": [clean(x, 200) for x in (t.get("acceptance") or [])] or ["TODO: pass condition"],
            "unknowns": [clean(x, 200) for x in (t.get("unknowns") or [])],
            "depends_on": [d for d in (t.get("depends_on") or []) if isinstance(d, int) and 1 <= d < i]})
    plan = {"milestones": ms, "tasks": tasks, "risks": [clean(r, 200) for r in (raw.get("risks") or [])[:10]],
            "questions": [{"question": clean(q.get("question"), 300), "suggested": clean(q.get("suggested"), 300)}
                          for q in (raw.get("questions") or [])[:8] if clean(q.get("question"), 300)]}
    return plan, warn


def next_task_number(target: pathlib.Path) -> int:
    nums = [int(m.group(1)) for p in (target / "tasks").glob("T*.md") if (m := re.match(r"T(\d+)", p.name))]
    return max(nums, default=0) + 1


def task_slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "task"


def brief_text(tid: str, t: dict, ms: dict, ids: dict, approver: str, deps: list[str]) -> str:
    req = ", ".join(f"{r} ({ids[r]['title']})" for r in t["requirements"]) or "none (see evidence)"
    m = ms.get(t["milestone"], {})
    return f"""---
id: {tid}
title: {t['title']}
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: {t['owner']}
created: {TODAY}
milestone: {t['milestone']}
contract: COMPACT_V3
---

## Objective
{t['objective'] or 'TODO'}

## Lifecycle phases
{t['milestone']}: {m.get('title', '')}

## Scope
- Allowed: {', '.join(f'`{a}`' for a in t['allowed'])}
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: {req}
""" + "".join(f"- {e}\n" for e in t["evidence"]) + """- Tried (state/TRIED.md): nothing yet

## Workflow
""" + "".join(f"{i}. {w}\n" for i, w in enumerate(t["workflow"], 1)) + """
## Deliverables
""" + "".join(f"- {d}\n" for d in t["deliverables"]) + """
## Acceptance
### Required gates
""" + "".join(f"- {g}\n" for g in t["gates"]) + """### Pass conditions
""" + "".join(f"- {a}\n" for a in t["acceptance"]) + f"""
## When needed (authority, rollback, unknowns)
- Who decides: {approver}
- Rollback: drop the branch `task/{tid}`
- Unknowns: {'; '.join(t['unknowns']) or 'none'}
- Depends on: {', '.join(deps) or 'nothing'}
"""


def write_plan(target: pathlib.Path, plan: dict, warn: list[str], approver: str, ids: dict) -> list[str]:
    """PLAN.md (project layer; an existing one gets PLAN.md.cpk-new) and draft task briefs. Returns task ids."""
    ms = {m["id"]: m for m in plan["milestones"]}
    n = next_task_number(target)
    tids = [f"T{n + i:03d}" for i in range(len(plan["tasks"]))]
    (target / "tasks").mkdir(exist_ok=True)
    for tid, t in zip(tids, plan["tasks"]):
        deps = [tids[d - 1] for d in t["depends_on"]]
        p = target / "tasks" / f"{tid}-{task_slug(t['title'])}.md"
        p.write_text(brief_text(tid, t, ms, ids, approver, deps), encoding="utf-8")
    by_m = {m: [(tid, t) for tid, t in zip(tids, plan["tasks"]) if t["milestone"] == m] for m in ms}
    cover = {}
    for tid, t in zip(tids, plan["tasks"]):
        for r in t["requirements"]:
            cover.setdefault(r, []).append(tid)
    in_ms = {r: m["id"] for m in plan["milestones"] for r in m["requirements"]}
    reqs = [i for i in ids.values() if i["type"] == "requirement"]
    lines = [f"# Plan\n\n<!-- Project layer: drafted by Claude on {TODAY} from kb/ (cpk_init.py start); yours to edit.\n"
             f"     Tasks are drafts until the approver ({approver}) sets status: approved in each brief. -->\n",
             "## Milestones\n", "| Milestone | Goal | Requirements | Exit criteria | Tasks |", "|---|---|---|---|---|"]
    for m in plan["milestones"]:
        lines.append(f"| {m['id']} {koa.cell(m['title'])} | {koa.cell(m['goal'])} | {', '.join(m['requirements']) or '-'} | "
                     f"{koa.cell(m['exit_criteria'])} | {', '.join(t for t, _ in by_m.get(m['id'], [])) or 'later'} |")
    lines += ["", "## Tasks drafted\n", "| Task | Title | Owner | Milestone | Depends on |", "|---|---|---|---|---|"]
    for tid, t in zip(tids, plan["tasks"]):
        lines.append(f"| {tid} | {koa.cell(t['title'])} | {t['owner']} | {t['milestone']} | "
                     f"{', '.join(tids[d - 1] for d in t['depends_on']) or '-'} |")
    lines += ["", "## Requirement coverage\n", "| Requirement | Priority | Milestone | Tasks |", "|---|---|---|---|"]
    for r in reqs:
        lines.append(f"| {r['id']} {koa.cell(r['title'])} | {r.get('priority', '')} | {in_ms.get(r['id'], '**none**')} | "
                     f"{', '.join(cover.get(r['id'], [])) or '-'} |")
    uncovered = [r["id"] for r in reqs if r.get("priority") == "must" and r["id"] not in in_ms]
    if uncovered:
        lines += ["", f"**Must-requirements in no milestone:** {', '.join(uncovered)}. Add them or record why in DECISIONS.md."]
    lines += ["", "## Risks\n"] + [f"- {koa.cell(r)}" for r in plan["risks"]] + (["- none listed"] if not plan["risks"] else [])
    lines += ["", "## Questions for the approver\n"] + [f"- {koa.cell(q['question'])} Suggested: {koa.cell(q['suggested'])}"
                                                       for q in plan["questions"]] + (["- none"] if not plan["questions"] else [])
    if warn:
        lines += ["", "## Corrected by the script\n"] + [f"- {w}" for w in warn]
    out = target / "PLAN.md"
    (out if not out.exists() else target / "PLAN.md.cpk-new").write_text("\n".join(lines) + "\n", encoding="utf-8")
    op = target / "OPEN.md"
    if op.exists() and plan["questions"]:
        text = op.read_text(encoding="utf-8")
        rows = []
        for q in plan["questions"]:
            qid = "PQ-" + hashlib.sha1(koa.norm(q["question"]).encode(), usedforsecurity=False).hexdigest()[:6]
            if qid not in text:
                rows.append(f"| {qid} | {TODAY} | {koa.cell(q['question'])} | {koa.cell(q['suggested'])} | open |")
        if rows:
            op.write_text(text.rstrip("\n") + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return tids


def make_plan(target: pathlib.Path, ci, flow: str, lang: str, fresh: bool, budget: float) -> list[str]:
    roles = ci.load_roles(target / ".claude/roles.yaml")
    gates = [s["name"] for s in ci.gate_specs(roles)] + ["GT-GUARD", "GT-REVIEW", "GT-HUMAN"]
    data = koa.load(target)
    ids = {i["id"]: i for i in data["items"] if i["status"] in ("candidate", "approved")}
    payload = {"knowledge": koa.brief(data), "flow": flow, "lang": lang, "gates": gates,
               "roles": [{"name": a["name"], "stacks": a["stacks"], "write": a["write"]}
                         for a in roles["agents"] if not a.get("read_only") and not a.get("pack")]}
    fp = fingerprint(payload)
    raw = cached(target, "plan.json", fresh, fp, lambda: ai.claude_json(
        target, ai.load_prompt(PLAN_PROMPT), PLAN_SCHEMA, payload, max_turns=40, budget_usd=budget))
    plan, warn = validate_plan(raw, roles, gates, ids)
    for w in warn:
        print(f"  Corrected: {w}")
    tids = write_plan(target, plan, warn, roles["humans"]["approver"], ids)
    print(f"  PLAN.md: {len(plan['milestones'])} milestones; draft tasks {', '.join(tids) or 'none'} in tasks/")
    return tids


# ---------- the command ----------

def override_stacks(raw: dict, text: str) -> dict:
    raw = json.loads(json.dumps(raw))
    raw["stacks"] = [{"id": p.partition(":")[0].strip(), "root": (p.partition(":")[2].strip() or ".").strip("/") or ".",
                      "commands": {}, "guess": False, "why": "chosen with --stack"}
                     for p in text.split(",") if p.strip()]
    return raw


def ask_questions(raw: dict, prop: dict) -> None:
    """In a terminal: each question with its suggestion; Enter keeps the suggestion. Answers go into raw."""
    qs = raw.get("questions") or []
    for i, q in enumerate(prop["questions"]):
        if "answer" in q or i >= len(qs):
            continue
        ans = input(f"  {q['question']} [{q['suggested']}]: ").strip()
        qs[i]["answer"] = ans or q["suggested"]


def run(o: argparse.Namespace, ci) -> None:
    target = pathlib.Path(o.target).resolve()
    if target == ci.KIT:
        sys.exit("Run start against your project folder, not the Kit itself.")
    target.mkdir(parents=True, exist_ok=True)
    ci.use_library(target)
    lang = o.lang or "en"
    if (target / ".claude/roles.yaml").exists():
        if o.plan:
            say("Plan (Kit already installed)")
            make_plan(target, ci, "existing", lang, o.fresh, o.budget)
            return
        sys.exit("This repo already has the Kit. Use check, apply or upgrade; refresh knowledge with "
                 "`python tools/koa/koa.py extract --code` then `write`; draft a plan with `start --plan`.")
    code = [d for d in ci.detect_stacks(target) if d["id"] != "docs"]
    flow = "existing" if code else "new"
    print(f"Project folder: {target}")
    print("Flow: " + ("existing project, code found: " + ", ".join(f"{d['id']} in {d['root']}" for d in code)
                      if flow == "existing" else "new project, documents only (no code found)"))

    say("1. Knowledge (KOA): convert documents, extract sourced items")
    docs = find_docs(target, o.docs, flow)
    if docs:
        files, _ = build_kb.list_sources(docs, target, [])
        if any(p.suffix.lower() in build_kb.CONVERT for _, p in files) and not build_kb.has_converter():
            sys.exit('Some documents are PDF or Office files. Install the converter first:\n'
                     '  pip install "markitdown[pdf,docx,pptx,xlsx]"\nthen run this again.')
        print(f"  Document folders: {', '.join(docs)}")
        build_kb.build(target, docs)
    elif flow == "new":
        sys.exit("No documents found. Put the project's documents in docs/ (or anywhere in this folder), "
                 "or pass --docs <folder> (e.g. a OneDrive folder synced from SharePoint).")
    else:
        print("  No document folder found (docs/, specs/...); knowledge comes from the code. Pass --docs to add one.")
    code_scan = propose.scan(target, code) if flow == "existing" else None
    man = (target / "kb/sources/manifest.json")
    fp_k = fingerprint(man.read_text(encoding="utf-8") if man.exists() else "", code_scan and code_scan["files_by_ext"], lang)
    raw_k = cached(target, "knowledge.raw.json", o.fresh, fp_k, lambda: koa.extract(target, code_scan, lang, o.budget))
    know, kwarn = koa.validate(raw_k, target, allow_code=flow == "existing")
    print(koa.summary_text(know, kwarn))
    preview_k = koa.merge(koa.load(target), know)
    kbrief = koa.brief(preview_k)

    say("2. Tech stack")
    if flow == "existing":
        scan = dict(code_scan, knowledge=kbrief)
        fp_p = fingerprint(fp_k, scan["files_by_ext"], scan["manifests"])
        raw_p = cached(target, "proposal.json", o.fresh, fp_p, lambda: propose.ask_claude(target, scan, budget=o.budget))
    else:
        lib = [{"id": sid, "name": st["name"], "role": st["role"]["name"],
                "starter_code": (pathlib.Path(st["dir"]) / "scaffold").is_dir()}
               for sid, st in sorted(ci.STACKS.items()) if not st.get("skeleton")]
        payload = {"knowledge": kbrief, "library": lib, "lang": lang}
        fp_p = fingerprint(fp_k, [x["id"] for x in lib])
        raw_p = cached(target, "proposal.json", o.fresh, fp_p, lambda: propose.ask_claude(
            target, payload, propose.STACK_PROMPT_FILE, budget=o.budget))
    if o.stack:
        raw_p = override_stacks(raw_p, o.stack)
    prop, pwarn = propose.validate(raw_p, target, ci.STACKS, ci.PACKS, new_roots=flow == "new")
    if flow == "new":
        pwarn = [w for w in pwarn if "init creates a skeleton" not in w]
        for s in [s for s in prop["stacks"] if s["id"] not in ci.STACKS]:
            pwarn.append(f"stack {s['id']} is not in the library, so there is no starter code or rules for it; "
                         "add it with /cpk-stack, then run start again with --stack")
        prop["stacks"] = [s for s in prop["stacks"] if s["id"] in ci.STACKS]
    print(propose.summary(prop, pwarn))
    if not prop["stacks"]:
        sys.exit("No usable stack. Pass one with --stack, e.g. --stack python:. (library: "
                 + ", ".join(sorted(ci.STACKS)) + ")")

    if flow == "existing":  # the same reading init --ai does; init reuses the answer
        st = [s for s in prop["stacks"]]
        rs = [p for s in st for p in ci.STACKS.get(s["id"], {}).get("protect", [])]
        flow_too = bool(ci.redraw.agents_of(target)) and o.workflow in (None, "from-project")
        keys = [{"id": s["id"], "root": s["root"]} for s in st]
        ci.setup_ai.show(ci.setup_ai.decide(ci.setup_ai.ask(target, keys, rs, flow_too, lang, o.budget, o.fresh), target, keys, rs))

    say("3. What will be written")
    print("  kb/knowledge.json and kb/*.md (requirements, constraints, glossary, summary); questions to OPEN.md")
    if flow == "new":
        print("  starter code: " + ", ".join(f"{s['id']} in {s['root']}" for s in prop["stacks"]) + " (existing files kept)")
    print("  the Kit (rules, roles, gates, hooks, CI); project files that already exist get a .cpk-new proposal instead")
    if (flow == "new" and not o.no_plan) or o.plan:
        print("  then Claude drafts PLAN.md and draft task briefs in tasks/ (one more Claude call)")
    if o.preview:
        print(f"\nPreview only: nothing else written (kb/sources/ and {CACHE}/ hold the converted documents and Claude's answers).")
        print(f"Apply with: python tools/cpk/cpk_init.py start --target {o.target} --yes"
              + (f" --stack {o.stack}" if o.stack else "") + "   (reuses these answers)")
        return
    interactive = sys.stdin.isatty() and not o.yes
    if interactive:
        if prop["questions"]:
            print("\nQuestions (Enter keeps the suggestion):")
            ask_questions(raw_p, prop)
            prop, pwarn = propose.validate(raw_p, target, ci.STACKS, ci.PACKS, new_roots=flow == "new")
            prop["stacks"] = [s for s in prop["stacks"] if s["id"] in ci.STACKS] if flow == "new" else prop["stacks"]
        approver = o.approver or input(f"Who approves knowledge, plans and merges? [{ci.git_user(target) or 'the approver'}]: ").strip() \
            or ci.git_user(target) or "the approver"
        if not o.models:
            print("Model per role (save: cheapest that works; balanced: writer sonnet, tester haiku, reviewer opus;"
                  " quality: opus for writing and review). Change later with `cpk_init.py models`.")
            o.models = input("Model profile (save/balanced/quality) [balanced]: ").strip() or "balanced"
            if o.models not in ci.models.PROFILES:
                sys.exit("model profile must be save, balanced or quality")
        if not o.workflow and not (target / ".claude/delivery/WORKFLOW.bpmn").exists():
            o.workflow = ci.ask_workflow("docs-only" if all(s["id"] == "docs" for s in prop["stacks"]) else "standard", target)
        if input("Write all of this? [y/N]: ").strip().lower() not in ("y", "yes"):
            print("Nothing written. Answers kept in .cpk/start/.")
            return
    elif not o.yes:
        print("\nNot run in a terminal: check the above, then run again with --yes (it reuses Claude's answers).")
        return
    else:
        approver = o.approver or ci.git_user(target) or "the approver"

    say("4. Writing")
    nxt = scaffold(target, prop, ci, o.generator) if flow == "new" else []
    final = target / CACHE / "proposal.final.json"
    final.write_text(json.dumps({**raw_p, "stacks": [{**s, "commands": s["commands"]} for s in prop["stacks"]]},
                                indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    ns = argparse.Namespace(target=str(target), name=None, type=None, protected=None, build=None, measure=None,
                            stack=None, packs=None, approver=approver, lang=lang, sandbox=False, yes=True,
                            ai=flow == "existing", budget=o.budget, fresh=False, dry_run=False, from_proposal=str(final), diff=False, models=o.models, workflow=o.workflow)
    ci.do_init(ns)
    data = koa.write(target, know)
    print(f"  Knowledge: {len(data['items'])} items in kb/knowledge.json; start reading at kb/summary.md")
    tids = []
    if (flow == "new" and not o.no_plan) or o.plan:
        say("5. Plan")
        tids = make_plan(target, ci, flow, lang, o.fresh, o.budget)

    say("Check")
    try:
        ci.do_check(argparse.Namespace(target=str(target), type=None))
    except SystemExit:
        pass
    print("\nNext steps for the approver (" + approver + "):")
    print("  1. Read kb/summary.md; answer the questions in OPEN.md; approve knowledge items you agree with:")
    cands = [i["id"] for i in koa.load(target).get("items", []) if i.get("status") == "candidate"]
    if cands:
        shown = " ".join(cands[:4]) + (" ..." if len(cands) > 4 else "")
        print(f"     python tools/koa/koa.py approve {shown} --by \"{approver}\"   (python tools/koa/koa.py list shows all)")
    if tids:
        print(f"  2. Read PLAN.md and the draft briefs ({', '.join(tids)}); set status: approved in the ones to start.")
    for c in nxt:
        print(f"  -  {c}")
    print("  3. Install the tools the gates need (see check above), then: bash gates/run_gates.sh --quick")
    if (target / "tools/orchestrator/run_task.py").exists() and tids:
        print(f"  4. Run the first task: python tools/orchestrator/run_task.py {tids[0]}  (or work on it in Claude Code)")
