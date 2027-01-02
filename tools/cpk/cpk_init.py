#!/usr/bin/env python3
"""Install the KOA Kit in a repo, keep it up to date, or check what is missing.

  python tools/cpk/cpk_init.py start   --target ../my-project [--preview] [--yes]   # AI-guided setup, see start.py
  python tools/cpk/cpk_init.py init    --target ../my-project [--name n] [--type code|doc] [--stack ...] [--yes]
  python tools/cpk/cpk_init.py check   --target .
  python tools/cpk/cpk_init.py apply   --target .      # regenerate agents, stack rules and gates from .claude/roles.yaml
  python tools/cpk/cpk_init.py upgrade --target .      # take a newer Kit: replace the Kit layer, keep the project layer
  python tools/cpk/cpk_init.py propose --target .      # Claude (read-only) proposes a configuration for an existing repo
  python tools/cpk/cpk_init.py library                 # list stacks and packs

Two layers of instructions and files:
- Kit layer: the Kit's own rules (.claude/rules/kit/), generated agents, gates, CI, hooks, tools, skills and prompt
  templates. You do not edit these; `apply` and `upgrade` replace them. If someone did edit one, the old copy is saved
  under .cpk/backup/<date>/ before it is replaced.
- Project layer: CLAUDE.md, .claude/rules/project/, .claude/roles.yaml, protected paths, DECISIONS.md, OPEN.md,
  state/, tasks/, kb/, PLAN.md and your code. The Kit creates them once and never overwrites them. On a repo that
  already has such a file, `init` writes its proposal next to it as <name>.cpk-new for you to merge.

Tech stacks come from the library (tools/cpk/library, ~/.cpk, <project>/.cpk); .claude/roles.yaml records stacks,
agent roles per stack (write scope, tools, model) and the people (approver, merger, report_to).

Standard library only; runs on Windows, macOS and Linux (Python 3.9+). Gates and hooks use bash: on Windows use Git Bash
(part of Git for Windows).
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ci_gen import gen_ci  # noqa: E402
import merge  # noqa: E402
import models  # noqa: E402
import redraw  # noqa: E402
import reviewers  # noqa: E402
import propose  # noqa: E402
import setup_ai  # noqa: E402
from stacks import READ_ONLY_TOOLS, WRITE_TOOLS, library_dirs, load_library, read_data, skeleton_stack  # noqa: E402

KIT = pathlib.Path(__file__).resolve().parents[2]
TODAY = dt.date.today().isoformat()
KIT_VERSION = "0.7.0"  # raise when the generated file layout changes; recorded in <project>/.cpk/kit.json
EXAMPLE_NAME = "invoice-reader"   # name of the example project in the Kit, replaced by the new project's name
KIT_RULES = ".claude/rules/kit"
PROJECT_RULES = ".claude/rules/project"
LANGS = {"en": "English", "vi": "Vietnamese"}

# Shared Kit files, copied as they are (example name replaced). "all": every project; "code": code projects only.
COPY = {
    "all": [
        ".claude/hooks/block_protected.py", ".claude/hooks/gate_on_stop.py", ".claude/hooks/enforce_roles.py",
        ".claude/README-settings.md", "tools/cpk/py.sh", "tools/cpk/ai.py", "tools/cpk/propose.py",
        "tools/cpk/proposal_schema.json", "tools/cpk/propose_prompt.md", "tools/cpk/redraw.py", "tools/cpk/redraw_prompt.md", "tools/cpk/redraw_schema.json", "tools/cpk/merge.py",
        "tools/cpk/setup_ai.py", "tools/cpk/setup_prompt.md", "tools/cpk/setup_schema.json", "tools/cpk/stack_prompt.md",
        "tools/cpk/start.py", "tools/cpk/plan_schema.json", "tools/cpk/plan_prompt.md",
        "tools/cpk/stacks.py", "tools/cpk/run_checks.py", "tools/cpk/library/",
        "tools/cpk/context_budget.py", "tools/cpk/models.py", "tools/cpk/agent_audit.py", ".claude/hooks/trim_output.py", "tools/cpk/ci_gen.py",
        "tools/cpk/ci_changes.py", "tools/cpk/ci_summary.py", "tools/cpk/check_commit_msg.py", "tools/cpk/log_filter.py", "tools/cpk/known.py",
        "tools/cpk/worktree_paths.py", "tools/cpk/reviewers.py", "tools/cpk/selftest.py",
        "tools/koa/koa.py", "tools/koa/knowledge_schema.json", "tools/koa/extract_prompt.md",
        "tools/koa/koa_pack.py", "tools/koa/check_knowledge.py", "tools/koa/koa_bpmn.py", "tools/koa/workflow.py",
        "tools/koa/standard/", "templates/koa-output/",
        ".claude/skills/cpk-stack/SKILL.md", ".claude/skills/run-gates/SKILL.md",
        ".claude/skills/write-task-brief/SKILL.md", ".claude/skills/write-task-brief/template.md",
        ".claude/skills/cpk-init/SKILL.md", ".claude/skills/cpk-init/interview.md",
        ".claude/skills/cpk-kb/SKILL.md", "tools/kb/build_kb.py",
        "templates/mcp/README.md", "templates/mcp/workiq.mcp.json",
        "templates/README.md", "templates/task-brief.md", "templates/handoff.md", "templates/copilot-spec.md",
        "evidence/README.md", "agent-memory/README.md", "deliverables/README.md", "kb/README.md",
        "state/README.md", "tools/status/build_status.py", "tools/cpk/cpk_init.py",
        "tools/status/serve.py", "tools/status/live.py", "tools/status/redact.py", "tools/status/catalog.py",
        "tools/status/web/",
        ".claude/hooks/log_agent.py", "tools/delivery/delivery_flow.py", "tools/delivery/propose.py", "tools/delivery/describe.py", "templates/workflows/",
        "gates/koa-gate-map.yaml",
    ],
    "code": [
        ".claude/workflows/fix-failing-tests.js",
        "templates/prompts/coder.md", "templates/prompts/repair.md", "templates/prompts/reviewer.md",
        "templates/prompts/security-reviewer.md",
        "tools/orchestrator/run_task.py", "tools/orchestrator/run_queue.py", "tools/orchestrator/usage_limit.py",
        "tools/orchestrator/review_schema.json",
        "tools/orchestrator/README.md", ".github/workflows/claude.yml", ".github/dependabot.yml",
    ],
}
# Copied Kit files that belong to the project once written (the project fills them in).
PROJECT_OWNED_COPIES = {"kb/README.md", "evidence/README.md", "agent-memory/README.md", "deliverables/README.md",
                        "state/README.md"}

# Files `check` requires.
REQUIRED = {
    "all": ["CLAUDE.md", f"{KIT_RULES}/00-core.md", f"{PROJECT_RULES}/10-protected-paths.md",
            ".claude/protected-paths.txt", ".claude/settings.json", ".claude/hooks/block_protected.py",
            ".claude/hooks/gate_on_stop.py", ".claude/roles.yaml", "gates/gates.yaml",
            "gates/run_gates.sh", "DECISIONS.md", "OPEN.md", "state/STATE.md", "state/TRIED.md",
            "state/effort.csv", "tasks/README.md", "templates/handoff.md", "tools/status/build_status.py",
            "tools/koa/koa.py"],
    "code": ["templates/prompts/coder.md", "templates/prompts/reviewer.md",
             "tools/orchestrator/run_task.py", "tools/orchestrator/state.json", ".github/workflows/ci.yml"],
}

DEFAULTS = {
    "code": {"protected": "tests/fixtures/", "build": "", "measure": ""},
    "doc": {"protected": "sources/,approved/", "build": "", "measure": ""},
}
# Everything the orchestrator, the gates and Claude Code load or run by themselves: an agent that could edit these
# could loosen its own rules. kb/knowledge.json and kb/sources/: only a person approves knowledge.
ALWAYS_PROTECTED = ["gates/", ".cpk/", ".claude/", "tools/", "templates/prompts/", "CLAUDE.md", ".mcp.json",
                    ".pre-commit-config.yaml", ".gitattributes", ".github/workflows/",
                    ".claude/rules/", ".claude/hooks/", ".claude/settings.json", ".claude/protected-paths.txt",
                    ".claude/roles.yaml", "kb/knowledge.json", "kb/sources/",
                    "kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn"]

KIT_REASONS = {
    "gates/": "the checks that decide whether work passes", ".cpk/": "the Kit's record of what it wrote; the stack library",
    ".claude/": "roles, rules, hooks and settings of every agent", "tools/": "the Kit's scripts and the project's own checks",
    "templates/prompts/": "prompts unattended runs use", "CLAUDE.md": "rules loaded in every session", ".mcp.json": "servers agents can reach",
    ".pre-commit-config.yaml": "checks before a commit", ".gitattributes": "line ends the scripts depend on", ".github/workflows/": "CI",
    ".claude/rules/": "rules loaded in every session", ".claude/hooks/": "hold agents to their files", ".claude/settings.json": "permissions and hooks",
    ".claude/protected-paths.txt": "this list, as the hooks read it", ".claude/roles.yaml": "who may change what",
    "kb/knowledge.json": "a person approves knowledge", "kb/sources/": "sources knowledge is checked against",
    "kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn": "a person approves the workflow",
    "tests/fixtures/": "data the tests compare with", "sources/": "the originals", "approved/": "what a person approved",
}


def git_user(target: pathlib.Path) -> str:
    try:
        r = subprocess.run(["git", "config", "user.name"], cwd=target, capture_output=True, text=True)
        return r.stdout.strip()
    except OSError:
        return ""


# ---------- project layer: written once ----------

def gen_project_files(o) -> dict[str, str]:
    """Files that belong to the project. init creates them; apply and upgrade never touch them."""
    prot = o.protected
    is_code = o.type == "code"
    who = o.approver
    files: dict[str, str] = {}
    lang_line = (f"- Write to people (reports, OPEN.md, DECISIONS.md, task briefs, kb summaries) in "
                 f"{LANGS.get(o.lang, o.lang)}. Code, identifiers and commit messages stay in English.\n")
    files["CLAUDE.md"] = f"""# {o.name}

<!-- Project layer: yours to edit, the Kit never overwrites it. Created by cpk_init on {TODAY}.
     Keep it under 200 lines: detailed rules go in .claude/rules/project/, repeatable procedures in .claude/skills/.
     The Kit's own rules are in .claude/rules/kit/ and are replaced when the Kit is upgraded. -->

TODO: what this project does, for whom, and what it delivers.

## Common commands
{f"- Build and test: `{o.build}` (gate GT-BUILD); code health: GT-CLEAN" if o.build else "- TODO: main check command"}
{f"- Measure: `{o.measure}`" if o.measure else "- Measure: none set (roles.yaml project.measure)"}
- All gates: `bash gates/run_gates.sh`
- Status page: `python tools/status/build_status.py`, then open `status/index.html`

## Tech stack and roles
{stack_table(o.roles)}

The source of truth is `.claude/roles.yaml`; edit it, then run `python tools/cpk/cpk_init.py apply --target .`.

## Knowledge and plan
- Sourced knowledge is in `kb/` (start at `kb/summary.md`); every item points to a source. See `docs/koa.md` in the Kit.
- The plan is in `PLAN.md`; tasks are in `tasks/`.

## How we work
- Every piece of work starts from a file in `tasks/` (skill /write-task-brief). No task, no work.
{"- Work in a worktree or branch, never directly on `main`." if is_code else "- Drafts stay in the working folder; they move to `deliverables/` only after the gates pass."}
- Work is done when the gates in `gates/gates.yaml` pass, with evidence in `evidence/<task>/`.
- When a gate fails: fix it from the actual log, at most 3 times, then stop and write it in `OPEN.md`.
- Before trying a new idea, read `state/TRIED.md`. At the end of a session, update `state/STATE.md`.
- Decisions of the approver ({who}) are in `DECISIONS.md`; questions waiting for them are in `OPEN.md`.
{lang_line}"""
    why = {**KIT_REASONS, **getattr(o, "reasons", {})}
    rows = "\n".join(f"| `{p}{'**' if p.endswith('/') else ''}` | {why.get(p, 'TODO: reason')} |" for p in prot)
    files[f"{PROJECT_RULES}/10-protected-paths.md"] = f"""{front([p + "**" if p.endswith("/") else p for p in prot])}# Protected paths

<!-- Project layer, loaded when such a file is opened. The hooks enforce .claude/protected-paths.txt; this table explains why. -->

| Path | Reason |
|---|---|
{rows}
"""
    files[f"{PROJECT_RULES}/00-project.md"] = """# Project rules

<!-- Project layer: your own rules, loaded in every session. The Kit never overwrites this file.
     A rule that must hold 100% needs a hook too (.claude/hooks/block_protected.py); text here is guidance. -->

- TODO: rules specific to this project (domain limits, naming, things never to do).
"""
    files[".claude/protected-paths.txt"] = (
        "# Protected paths: one path prefix per line, from the repo root. Hooks read this file.\n"
        f"# Keep it in line with \"deny\" in .claude/settings.json. Changing this file needs the approver ({who}).\n"
        + "\n".join(prot) + "\n")
    files["DECISIONS.md"] = f"""# Decisions

<!-- Only what the approver ({who}) HAS decided. Claude's proposals go in OPEN.md. Never delete old rows. -->

| ID | Date | Decision | Reason | Decided by |
|---|---|---|---|---|
"""
    files["OPEN.md"] = """# Open items and questions for the approver

| ID | Date | Question or item | Claude's suggestion | Status |
|---|---|---|---|---|
""" + ("" if o.roles.get("models", {}).get("confirmed") else models.open_row(o.roles["models"]["profile"]) + "\n")
    files["state/STATE.md"] = f"""# Current state

Updated: {TODAY}

- **Working on:** no task yet
- **Blocked:** no
- **Next step:** write the first task with /write-task-brief (or approve the drafts in tasks/)
"""
    files["state/TRIED.md"] = """# Tried

| Date | Task | Idea tried | Result | Evidence | Conclusion |
|---|---|---|---|---|---|
"""
    files["state/effort.csv"] = "date,task,agent,runs,input_tokens,output_tokens,cost_usd,duration_min,result\n"
    files["state/RESULTS/.gitkeep"] = ""
    files["tasks/README.md"] = f"""# tasks/

One file per piece of work, `T###-short-name.md`, written with the skill /write-task-brief from
`.claude/skills/write-task-brief/template.md`. Status: draft -> approved ({who}) -> doing -> done.
"""
    files[".gitignore"] = ("/status/\n/.claude/worktrees/\n/state/attempts.txt\n/evidence/adhoc/\n__pycache__/\n*.cpk-new\n/.cpk-runs/\n"
                           "/cpk-proposal.json\n/.cpk/start/\n/.cpk/backup/\n/.cpk/live/\n.coverage\n.coverage.*\ncoverage.out\n")
    if is_code:
        files["tools/orchestrator/state.json"] = json.dumps(
            {"updated": "", "max_parallel": 3, "max_repair_rounds": 3, "tasks": {}}, indent=2) + "\n"
    return files


def gen_settings(o) -> str:
    prot = o.protected
    allow = [f"Bash({a})" for ag in o.roles["agents"] for a in ag.get("allow", [])]
    allow += [f"Bash({a})" for pid in o.roles.get("packs", []) for a in PACKS.get(pid, {}).get("allow", [])]
    if o.measure:
        allow.append(f"Bash({o.measure})")  # the exact measure command, not "python *"
    allow.append("Bash(bash gates/run_gates.sh *)")
    settings = {
        "permissions": {
            "deny": [f"Edit(./{p}**)" if p.endswith("/") else f"Edit(./{p})" for p in prot]
                    + ["Read(./.env)", "Bash(git push *)", "Bash(git merge *)", "Bash(curl *)", "Bash(wget *)"],
            "allow": sorted(set(allow)),
        },
        "hooks": {
            "PreToolUse": [{"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash", "hooks": [
                {"type": "command", "onFailure": "block", "command": f'{o.python} "$CLAUDE_PROJECT_DIR/.claude/hooks/block_protected.py"'},
                {"type": "command", "onFailure": "block", "command": f'{o.python} "$CLAUDE_PROJECT_DIR/.claude/hooks/enforce_roles.py"'}]}],
            "Stop": [{"hooks": [{"type": "command", "timeout": 900,
                                 "command": f'{o.python} "$CLAUDE_PROJECT_DIR/.claude/hooks/gate_on_stop.py"'}]}],
            "SubagentStop": [{"hooks": [{"type": "command", "timeout": 900,
                                         "command": f'{o.python} "$CLAUDE_PROJECT_DIR/.claude/hooks/gate_on_stop.py"'}]}],
            # Sub-agent runs for the progress page (tools/status/serve.py): plain files, no model call, never blocks.
            "PostToolUse": [{"matcher": "Task|Agent", "hooks": [
                {"type": "command", "timeout": 10, "command": f'{o.python} "$CLAUDE_PROJECT_DIR/.claude/hooks/log_agent.py"'}]}],
        },
    }
    pdeny, phooks = pack_settings(o.roles, o.python)
    settings["permissions"]["deny"] += pdeny
    settings["hooks"]["PreToolUse"] += phooks
    settings["hooks"]["PreToolUse"].append({"matcher": "Task|Agent", "hooks": [
        {"type": "command", "timeout": 10, "command": f'{o.python} "$CLAUDE_PROJECT_DIR/.claude/hooks/log_agent.py"'}]})
    settings.update(pack_keys(o.roles))
    if o.sandbox:
        # Interactive sessions: sandbox on, Bash commands cannot ask to leave it; no sandbox on this machine -> warn, go on.
        settings["sandbox"] = {"enabled": True, "failIfUnavailable": False, "allowUnsandboxedCommands": False,
                               "network": {"allowedDomains": o.roles.get("sandbox", {}).get("allowed_domains", [])}}
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def core_rules(roles: dict) -> str:
    """Kit layer: core rules for every session. Regenerated from roles.yaml by apply."""
    is_code = roles["project"].get("type", "code") == "code"
    who = roles["humans"]["approver"]
    lang = LANGS.get(roles["project"].get("lang", "en"), roles["project"].get("lang", "en"))
    return f"""# Core rules (Kit layer, loaded in every session)

<!-- Kit layer: generated from .claude/roles.yaml by cpk_init; replaced on apply and upgrade, do not edit.
     Add your own rules in .claude/rules/project/00-project.md. -->

1. Do not edit protected paths listed in `.claude/protected-paths.txt`.
2. Do not change thresholds or commands in `gates/` yourself. To propose a change, write it in `OPEN.md`.
3. {"Do not merge into `main`. The orchestrator merges after the gates pass." if is_code else f"Do not send or publish a deliverable before the approver ({who}) approves it."}
4. Never write keys, passwords or customer data into the repo.
5. Call a result "better" only with evidence in `state/RESULTS/` or `evidence/`.
6. When you do not know, write it in `OPEN.md`; do not guess. A claim without a source is marked "Claude's inference".
7. Knowledge in `kb/` comes from sources (KOA rules): cite the item ID (REQ-001...) in task briefs; never edit
   `kb/knowledge.json` or `kb/sources/`, and never approve knowledge items yourself.
8. Write to people (reports, OPEN.md, DECISIONS.md, task briefs) in {lang}.
9. Reports, decisions, designs and work documents follow `templates/koa-output/KOA_OUTPUT_STANDARD.md`: pick the
   mode (Brief for management, Working by default, Audit when asked), use its template, end with the `QA:` line.
10. If `kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn` exists, follow that workflow: run
   `python3 tools/koa/workflow.py status`, do only the current step, record it with `workflow.py start|done`, and
   stop at an approval step for a person. This follows the file; it is not a BPMN engine.
"""


# ---------- tech stacks, quality packs and roles ----------

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".claude", "evidence", ".cpk",
             "status", "kb", "deliverables", "templates", "tools", "gates", "state", "tasks", "agent-memory", "target",
             "vendor", "bin", "obj"}
LIB: dict = load_library()
STACKS: dict = LIB["stacks"]
PACKS: dict = LIB["packs"]


def use_library(target: pathlib.Path) -> None:
    """Reload the library, including the project's own stacks in <target>/.cpk/."""
    global LIB, STACKS, PACKS
    LIB = load_library(target)
    STACKS, PACKS = LIB["stacks"], LIB["packs"]


def slug(name: str) -> str:
    s = name.lower().replace("c++", "cpp").replace("c#", "csharp").replace("#", "sharp").replace("+", "p")
    return "".join(ch if ch.isalnum() else "-" for ch in s).strip("-")


def detect_stacks(target: pathlib.Path) -> list[dict]:
    """Find stacks by the marker files in the library, up to 3 folder levels. Returns [{"id", "root"}].
    Files of a language the library has no stack for give {"id", "root", "skeleton": {"name", "exts"}}."""
    found: list[dict] = []
    other: dict[str, list[str]] = {}  # extension no stack claims -> folders that have it
    globs = [g.rsplit("/", 1)[-1] for st in STACKS.values() for g in st.get("globs", [])]
    globs = [g for g in globs if g not in ("*", "**")]

    def add(sid, root):
        if not any(f["id"] == sid and (root == f["root"] or root.startswith(f["root"].rstrip("/") + "/")
                                      or f["root"] == ".") for f in found):
            found.append({"id": sid, "root": root})

    for dirpath, dirnames, filenames in os.walk(target):
        rel = pathlib.Path(dirpath).relative_to(target).as_posix()
        depth = 0 if rel == "." else rel.count("/") + 1
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and depth < 3]
        for sid, st in STACKS.items():
            det = st.get("detect", {})
            if det.get("only_if_no_code"):
                continue
            hit = any(f in filenames for f in det.get("files", [])) or any(
                fnmatch.fnmatch(f, g) for f in filenames for g in det.get("globs", []))
            if hit and "package.json" in det.get("files", []):
                try:
                    pkg = json.loads((pathlib.Path(dirpath) / "package.json").read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    pkg = {}
                deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                if any(d not in deps for d in det.get("package_has", [])) or any(d in deps for d in det.get("package_lacks", [])):
                    hit = False
            if hit:
                add(sid, rel)
        for f in filenames:
            ext = f.rsplit(".", 1)[-1].lower() if "." in f else ""
            if ext in LIB["languages"] and not any(fnmatch.fnmatch(f, g) for g in globs):
                other.setdefault(ext, []).append(rel)
    # Stacks found by extension merge into their common parent, e.g. MQL5/Experts + MQL5/Include -> MQL5.
    merged: list[dict] = []
    for sid in dict.fromkeys(f["id"] for f in found):
        roots = [f["root"] for f in found if f["id"] == sid]
        if len(roots) > 1 and "globs" in STACKS[sid].get("detect", {}):
            common = os.path.commonpath([r if r != "." else "" for r in roots]) if "." not in roots else ""
            merged.append({"id": sid, "root": common.replace(os.sep, "/") or "."})
        else:
            merged += [{"id": sid, "root": r} for r in roots]
    # Languages with no library stack: group extensions by language name; needs at least 2 files.
    by_lang: dict[str, dict] = {}
    for ext, dirs in other.items():
        name = LIB["languages"][ext]
        g = by_lang.setdefault(name, {"exts": [], "dirs": []})
        g["exts"].append(ext)
        g["dirs"] += dirs
    for name, g in by_lang.items():
        if len(g["dirs"]) < 2:
            continue
        root = os.path.commonpath([d if d != "." else "" for d in g["dirs"]]) if "." not in g["dirs"] else ""
        merged.append({"id": slug(name), "root": root.replace(os.sep, "/") or ".",
                       "skeleton": {"name": name, "exts": sorted(g["exts"])}})
    if not merged:
        merged.append({"id": "docs", "root": "."})
    return merged


def make_skeletons(target: pathlib.Path, stacks: list[dict], report: dict, dry: bool) -> None:
    """Create .cpk/stacks/<id>/ skeletons for languages the library lacks, then reload the library."""
    made = False
    for s in stacks:
        if s.get("skeleton") and s["id"] not in STACKS:
            for fname, text in skeleton_stack(s["id"], s["skeleton"]["name"], s["skeleton"]["exts"]).items():
                place(target, f".cpk/stacks/{s['id']}/{fname}", text.encode("utf-8"), report, dry, layer="project")
            made = True
    if made and not dry:
        use_library(target)
    elif made:  # dry run: load the skeletons in memory to preview them
        for s in stacks:
            if s.get("skeleton") and s["id"] not in STACKS:
                files = skeleton_stack(s["id"], s["skeleton"]["name"], s["skeleton"]["exts"])
                item = json.loads("\n".join(l for l in files["stack.yaml"].splitlines() if not l.startswith("#")))
                STACKS[s["id"]] = {**item, "id": s["id"], "rules": files["rules.md"]}


def parse_stack_flag(text: str) -> list[dict]:
    out = []
    for part in [x.strip() for x in text.split(",") if x.strip()]:
        sid, _, root = part.partition(":")
        if sid not in STACKS:
            sys.exit(f"Unknown stack '{sid}'. Library has: {', '.join(sorted(STACKS))}. Add a stack with /cpk-stack.")
        out.append({"id": sid, "root": (root or ".").strip("/") or "."})
    return out


def parse_packs(text: str) -> list[str]:
    ids = [x.strip() for x in text.split(",") if x.strip()]
    bad = [x for x in ids if x not in PACKS]
    if bad:
        sys.exit(f"Unknown pack '{', '.join(bad)}'. Library has: {', '.join(sorted(PACKS))}")
    return ids


def scoped(root: str, pattern: str) -> str:
    return pattern if root in (".", "") else f"{root}/{pattern}"


def in_root(entry: dict, cmds: list[str]) -> str:
    cmds = [c for c in cmds if c]
    if not cmds:
        return ""
    inner = " && ".join(cmds)
    return inner if entry["root"] == "." else f"( cd {entry['root']} && {inner} )"


def stack_command(entry: dict) -> str:
    return in_root(entry, list(entry.get("commands", {}).values()))


def had_code(target: pathlib.Path) -> bool:
    """Committed source code from before the Kit."""
    r = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=target, capture_output=True, text=True)
    return r.returncode == 0 and not (target / ".cpk/kit.json").exists() and bool(detect_stacks(target))


def use_uv(roles: dict, target: pathlib.Path) -> None:
    """A Python project on uv: a task's worktree gets its packages, and the writers may run its tests through uv."""
    for st in roles["stack"]:
        if st["id"] != "python" or not (target / st["root"] / "uv.lock").is_file():
            continue
        st["worktree_setup"] = st.get("worktree_setup") or "uv sync --frozen"
        for a in roles["agents"]:
            if not a.get("read_only") and ("python" in a.get("stacks", []) or a["name"] == "tester"):
                a["allow"] = list(dict.fromkeys(a.get("allow", []) + [f"uv run {f}{t} *" for t in ("pytest", "ruff", "mypy") for f in ("", "--frozen ")]))


def stack_entry(s: dict) -> dict:
    st = STACKS[s["id"]]
    return {"id": s["id"], "name": st["name"], "root": s["root"],
            "paths": [scoped(s["root"], g) for g in st["globs"]], "commands": dict(st.get("commands", {})),
            "clean": dict(st.get("clean", {})), "coverage": st.get("coverage", ""), "needs": list(st.get("needs", [])),
            "worktree_setup": st.get("worktree_setup", "")}


def add_stack_agent(agents: dict, s: dict, entry: dict) -> None:
    st = STACKS[s["id"]]
    r = st["role"]
    ag = agents.setdefault(r["name"], {"name": r["name"], "description": r["description"], "stacks": [],
                                       "write": [], "tools": list(WRITE_TOOLS), "model": "sonnet", "effort": "medium",
                                       "max_turns": 40, "allow": []})
    if s["id"] not in ag["stacks"]:
        ag["stacks"].append(s["id"])
    ag["write"] = list(dict.fromkeys(ag["write"] + ([scoped(s["root"], "**")] if s["root"] != "."
                                                   else entry["paths"] + ["tests/**"])))
    ag["allow"] += [a for a in st.get("allow", []) if a not in ag["allow"]]
    for extra in st.get("extra_roles", []):
        agents.setdefault(extra["name"], {"name": extra["name"], "description": extra["description"],
                                          "stacks": [s["id"]], "write": [], "tools": list(READ_ONLY_TOOLS),
                                          "model": "sonnet", "effort": "medium", "max_turns": 20, "allow": [], "read_only": True})


def pack_agent(pid: str, stack_ids: list[str]) -> dict | None:
    a = PACKS[pid].get("agent")
    if not a:
        return None
    out = {k: v for k, v in a.items() if k != "body"}
    out.update(stacks=stack_ids, pack=pid, write=list(a.get("write", [])), allow=list(a.get("allow", [])))
    return out


def build_roles(o, stacks: list[dict], packs: list[str]) -> dict:
    is_code = o.type == "code"
    entries, agents = [], {}
    for s in stacks:
        entry = stack_entry(s)
        entries.append(entry)
        add_stack_agent(agents, s, entry)
    ids = [s["id"] for s in stacks]
    if is_code:
        agents["tester"] = {"name": "tester", "description": "Adds tests and runs all gates; edits test folders only.",
                            "stacks": ids, "write": ["tests/**", "**/tests/**", "**/*_test.go", "**/*.test.ts",
                            "**/*.test.tsx", "**/src/test/**"], "tools": list(WRITE_TOOLS), "model": "haiku",
                            "effort": "low", "max_turns": 25,
                            "allow": sorted({a for ag in list(agents.values()) for a in ag.get("allow", [])})}
    agents["reviewer"] = {"name": "reviewer", "description": "Reviews one task's changes in a separate session; read-only.",
                          "stacks": ids, "write": [], "tools": list(READ_ONLY_TOOLS) + ["Bash"],
                          "model": "opus", "effort": "high", "max_turns": 20,
                          "allow": ["git diff *", "git log *", "git show *"], "read_only": True}
    agents["workflow-reviewer"] = workflow_reviewer(ids)
    for pid in packs:
        pa = pack_agent(pid, ids)
        if pa:
            agents.setdefault(pa["name"], pa)
    profile = getattr(o, "models", None) or "balanced"
    models.apply_profile(list(agents.values()), profile)
    derive_scripts(o, stacks, agents)
    project = {"name": o.name, "type": o.type, "lang": getattr(o, "lang", None) or "en"}
    if getattr(o, "measure", None):
        project["measure"] = o.measure
    if getattr(o, "build_override", None):
        project["build"] = o.build_override
    roles = {
        "project": project,
        "stack": entries,
        "packs": packs,
        "agents": list(agents.values()),
        "shared_write": ["OPEN.md", "state/TRIED.md"],
        "enforce": {"main_session": "allow", "unknown_role": "read_only"},
        "sandbox": {"enabled": is_code, "allowed_domains": sorted({d for s in stacks for d in STACKS[s["id"]].get("sandbox_domains", [])})},
        "humans": {"approver": o.approver, "merger": "orchestrator" if is_code else o.approver,
                   "report_to": o.approver},
        "models": {"profile": profile, "confirmed": bool(getattr(o, "models_confirmed", False))},
    }
    apply_pack_defaults(roles)
    return roles


def derive_scripts(o, stacks: list[dict], agents: dict) -> None:
    """Allowed commands use the exact script names in the project's package.json (npm run lint...), never `npm run *`."""
    target = pathlib.Path(getattr(o, "target", ".")).resolve()
    for s in stacks:
        pj = target / (s["root"] if s["root"] != "." else "") / "package.json"
        if not pj.exists():
            continue
        try:
            scripts = json.loads(pj.read_text(encoding="utf-8")).get("scripts", {})
        except (OSError, json.JSONDecodeError):
            continue
        role = STACKS[s["id"]]["role"]["name"]
        if role in agents:
            for name in scripts:
                cmd = "npm test" if name == "test" else f"npm run {name}"
                if cmd not in agents[role]["allow"] and not name.startswith(("pre", "post", "publish", "deploy", "release")):
                    agents[role]["allow"].append(cmd)


BROAD = ["python *", "python3 *", "python -m *", "python3 -m *", "node *", "bash *", "sh *", "uv *", "pip *", "npm *",
         "npm run *", "npx *", "npx --yes *", "docker *", "make *", "*"]


OLD_BROAD = ["pip install -e *", "npm run *", "npm test*", "npx tsc *", "npx playwright test *", "npx knip*", "npx depcruise *",
             "./mvnw *", "./gradlew *", "mvn *", "gradle *", "terraform plan *", "npx bpmnlint *", "npx markdownlint-cli2 *"]


def narrow_allows(roles: dict) -> set:
    """Older projects: replace broad command patterns in stack roles with the library's current exact commands."""
    removed = set()
    for ag in roles.get("agents", []):
        lib = [STACKS[x]["allow"] for x in ag.get("stacks", []) if x in STACKS]
        if not lib or not ag.get("allow"):
            continue
        exact = {c for al in lib for c in al}
        bad = [c for c in ag["allow"] if (c in BROAD or c in OLD_BROAD) and c not in exact]
        if bad:
            removed.update(bad)
            ag["allow"] = [c for c in ag["allow"] if c not in bad] + sorted(exact - set(ag["allow"]))
    return removed


def apply_pack_defaults(roles: dict) -> None:
    """Packs with roles_defaults (e.g. token) add missing keys to roles; existing values stay."""
    for pid in roles.get("packs", []):
        for key, val in PACKS.get(pid, {}).get("roles_defaults", {}).items():
            cur = roles.setdefault(key, {})
            for k, v in val.items():
                cur.setdefault(k, v)


def pack_keys(roles: dict) -> dict:
    """settings.json keys set by enabled packs (e.g. bashOutputMaxChars from the token pack)."""
    out = {}
    for pid in roles.get("packs", []):
        out.update(PACKS.get(pid, {}).get("settings", {}).get("keys", {}))
    return out


# Read rules the Kit wrote before. The sandbox turns a pattern like these into one rule per file it finds, so a test could
# not read its packages whatever the orchestrator allows. Now every stack folder has its own plain path.
OLD_DENY = ("Read(./**/node_modules/**)", "Read(./**/*.min.js)", "Read(./**/*.map)")


def pack_settings(roles: dict, py: str) -> tuple[list[str], list[dict]]:
    """Read-deny rules and PreToolUse hooks that enabled packs add to settings.json. A folder is denied in every stack root."""
    roots = list(dict.fromkeys(["", *(f"{s['root']}/" for s in roles.get("stack", []) if s.get("root", ".") != ".")]))
    deny, hooks = [], []
    for pid in roles.get("packs", []):
        st = PACKS.get(pid, {}).get("settings", {})
        deny += [f"Read(./{r}{d}**)" if d.endswith("/") else f"Read(./{d})" for d in st.get("deny_read", [])
                 for r in (roots if d.endswith("/") else [""])]
        hooks += [{"matcher": h["matcher"], "hooks": [{"type": "command", "command": f'{py} "$CLAUDE_PROJECT_DIR/{h["script"]}"'}]}
                  for h in st.get("pre_tool_use", [])]
    return deny, hooks


def add_detected(roles: dict, found: list[dict]) -> list[str]:
    """Add newly found stacks to roles (existing entries unchanged). Returns the names added."""
    have = {(s["id"], s["root"]) for s in roles["stack"]} | {(s["id"], None) for s in roles["stack"]}
    agents = {a["name"]: a for a in roles["agents"]}
    added = []
    for s in found:
        if (s["id"], None) in have or s["id"] not in STACKS or (s["id"] == "docs" and roles["stack"]):
            continue
        # node and typescript-react both start from package.json: a folder that has one does not get the other
        js = {"node", "typescript-react"}
        if s["id"] in js and any(x["id"] in js and x["root"] == s["root"] for x in roles["stack"]):
            continue
        entry = stack_entry(s)
        roles["stack"].append(entry)
        add_stack_agent(agents, s, entry)
        for a in agents.values():
            if a["name"] in ("tester", "reviewer") or a.get("pack") or "review" in a:
                if s["id"] not in a["stacks"]:
                    a["stacks"].append(s["id"])
        added.append(f"{entry['name']} ({s['root']})")
    roles["agents"] = list(agents.values())
    return added


ROLES_HEADER = """# Project layer: the source of truth for tech stacks, quality packs and roles. Edit, then run
#   python tools/cpk/cpk_init.py apply --target .
# to regenerate the Kit layer (agents, Kit rules, gates, permissions); apply also adds stacks that appear in the repo.
# Kept as JSON (also valid YAML) so scripts read it without libraries; with PyYAML installed, plain YAML works too.
# project: name, type, lang (language for people: en, vi...); measure = measure command; build = GT-BUILD command
#   replacing the one built from the stacks (if needed); coverage_min = GT-COVERAGE threshold.
# stack: each technology, its root folder, its files (paths), commands for GT-BUILD, clean for GT-CLEAN,
#   needs = tools to install. Stack templates come from the library (tools/cpk/library, ~/.cpk, the project's .cpk).
# packs: quality packs on (token, security, performance, pentest, license, accessibility, observability,
#   reliability, privacy); each adds rules, a gate and sometimes a role.
# agents: roles; write = folders it may edit, tools, model = haiku | sonnet | opus | inherit,
#   effort = low | medium | high | xhigh | max, max_turns, allow = Bash commands it may run.
#   review (read-only roles) = an extra reviewer: {"focus": what it looks at, "when": [file patterns that call it]};
#   no "when" = every task. keep_model = true keeps its model when a model profile is applied.
# token: limits of the token pack: claude_md_lines, always_loaded_tokens (GT-CONTEXT), trim_lines (output filter hook),
#   max_turns and max_budget_usd per unattended run, task_budget_usd per task (the orchestrator stops, writes OPEN.md).
#   queue_budget_usd per run of run_queue.py (default 20); wait_for_limit: false = stop at the account's usage limit
#   instead of waiting for its reset. audit_every_runs: the orchestrator writes the agent audit (cost, retries, suggestions) every N runs; 0 = off.
# sandbox: enabled = Claude Code sandbox for the orchestrator's unattended runs (macOS, Linux, WSL2):
#   Bash writes only to the role's folders, network only to allowed_domains (package registries). Windows: use WSL2.
# security_review: the orchestrator calls security-reviewer when changed files match triggers (security pack on).
# shared_write: files every role may edit (tried ideas, open items).
# enforce: the hook .claude/hooks/enforce_roles.py blocks a role writing outside "write". main_session = allow | read_only
#   for a session with no role (a person is there); unknown_role = read_only | allow for subagents not listed here.
# humans: approver approves (GT-HUMAN, knowledge, task briefs), merger merges into main, report_to gets reports.
# models: profile (save | balanced | quality) and whether the approver confirmed it; change with `cpk_init.py models`.
"""


def roles_text(roles: dict) -> str:
    return ROLES_HEADER + json.dumps(roles, indent=2, ensure_ascii=False) + "\n"


def load_roles(path: pathlib.Path) -> dict:
    return read_data(path)


def roles_is_json(path: pathlib.Path) -> bool:
    try:
        json.loads("\n".join(l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")))
        return True
    except json.JSONDecodeError:
        return False


def stack_table(roles: dict) -> str:
    rows = ["| Stack | Folder | Agent role | Check commands |", "|---|---|---|---|"]
    for st in roles["stack"]:
        who = ", ".join(a["name"] for a in roles["agents"] if st["id"] in a["stacks"] and not a.get("read_only")
                        and a["name"] != "tester" and not a.get("pack"))
        cmd = " && ".join(c for c in st["commands"].values() if c).replace("|", "\\|")
        rows.append(f"| {st['name']} | `{st['root']}` | {who} | `{cmd}` |")
    if roles.get("packs"):
        rows.append("")
        rows.append("Quality packs: " + ", ".join(PACKS[p]["name"] if p in PACKS else p for p in roles["packs"]) + ".")
    h = roles["humans"]
    rows.append("")
    rows.append(f"People: approves **{h['approver']}**, merges into main **{h['merger']}**, receives reports **{h['report_to']}**.")
    return "\n".join(rows)


def rule_name(roles: dict, st: dict) -> str:
    """Rule file name of a stack; the same stack in two folders gets the folder name so files do not collide."""
    same = [x for x in roles["stack"] if x["id"] == st["id"]]
    if len(same) > 1 and st["root"] != ".":
        return f"stack-{st['id']}-{slug(st['root'])}.md"
    return f"stack-{st['id']}.md"


def code_paths(roles: dict) -> list[str]:
    return [p for st in roles["stack"] if st["id"] != "docs" for p in st["paths"]]


def front(paths: list[str]) -> str:
    return "---\npaths:\n" + "\n".join(f'  - "{p}"' for p in paths) + "\n---\n" if paths else ""


KIT_NOTE = ("<!-- Kit layer: generated by cpk_init from .claude/roles.yaml and the library{src}. Replaced on apply and\n"
            "     upgrade; do not edit. Project additions go in .claude/rules/project/{proj}. -->\n")


def gen_from_roles(roles: dict) -> tuple[dict[str, str], dict[str, str]]:
    """Returns (Kit-layer files, regenerated every time; project-layer seeds, created only when missing)."""
    files: dict[str, str] = {}
    seeds: dict[str, str] = {}
    stacks = {s["id"]: s for s in roles["stack"]}
    cpaths = code_paths(roles)
    files[f"{KIT_RULES}/00-core.md"] = core_rules(roles)
    if cpaths and LIB["base"]:
        files[f"{KIT_RULES}/15-clean-code.md"] = front(cpaths) + KIT_NOTE.format(src="", proj="00-project.md") + LIB["base"]
    for st in roles["stack"]:
        lib = STACKS.get(st["id"], {})
        cmds = "\n".join(f"- {k}: `{v}`" for k, v in st["commands"].items() if v)
        clean = "\n".join(f"- {k}: `{v}`" for k, v in st.get("clean", {}).items() if v)
        needs = ", ".join(st.get("needs", [])) or "none"
        name = rule_name(roles, st)
        files[f"{KIT_RULES}/{name}"] = f"""{front(st['paths'])}# {st['name']} (folder `{st['root']}`)

{KIT_NOTE.format(src=f" ({pathlib.Path(lib.get('dir', 'unknown')).name})", proj=name)}Follows the base rules in `.claude/rules/kit/15-clean-code.md`; where this file is stricter, this file wins.

## Check commands (run in `{st['root']}`)
GT-BUILD:
{cmds or "- TODO: check command"}
GT-CLEAN:
{clean or "- (none yet)"}
Tools to install: {needs}.

{lib.get('rules', '').strip()}
"""
        seeds[f"{PROJECT_RULES}/{name}"] = f"""{front(st['paths'])}# {st['name']}: project rules (folder `{st['root']}`)

<!-- Project layer: your additions to the Kit's {st['name']} rules. The Kit never overwrites this file. -->

- TODO: conventions specific to this project (or delete this file).
"""
    for pid in roles.get("packs", []):
        p = PACKS.get(pid)
        if not p:
            continue
        g = p.get("gate", {})
        gate = (f"Gate {g['name']}" + (" (runs only when a task brief asks for it)" if g.get("on_demand") else "")
                if g else "This pack has rules only, no gate")
        files[f"{KIT_RULES}/pack-{pid}.md"] = f"""{front(cpaths)}# Pack {p['name']}

{KIT_NOTE.format(src=f" (pack {pid})", proj="00-project.md")}{p['description']} {gate}.

{p.get('rules', '').strip()}
"""
        for dest, src in p.get("files", {}).items():
            sp = pathlib.Path(p["dir"]) / src
            if sp.exists():
                seeds[dest] = sp.read_text(encoding="utf-8")
    h = roles["humans"]
    for ag in roles["agents"]:
        if ag.get("own_file"):  # the project wrote this agent itself
            continue
        ro = ag.get("read_only")
        tools = ", ".join(ag["tools"])
        st_names = ", ".join(stacks[s]["name"] for s in ag["stacks"] if s in stacks)
        rules = ", ".join(f"`.claude/rules/kit/{rule_name(roles, st)}` (+ project/{rule_name(roles, st)})"
                          for st in roles["stack"] if st["id"] in ag["stacks"])
        packs_rules = ", ".join(f"`.claude/rules/kit/pack-{p}.md`" for p in roles.get("packs", []))
        cmds = "\n".join(f"- `{stack_command(stacks[s])}`" for s in ag["stacks"] if s in stacks and stack_command(stacks[s]))
        if ag.get("pack"):
            body = PACKS.get(ag["pack"], {}).get("agent", {}).get("body", "")
            body = f"Pack {ag['pack']}. Rules: `.claude/rules/kit/pack-{ag['pack']}.md`.\n\n{body}"
            if "review" in ag:
                body += f"\n\nYour focus: {ag['review']['focus'].strip()}"
            if not ro and ag.get("write"):
                body += "\n\nYou may write only: " + ", ".join(f"`{w}`" for w in ag["write"]) + "."
        elif ag["name"] == "reviewer":
            body = f"""You review one task's changes in a separate, read-only session. Use Bash only for `git diff`, `git log`, `git show`.

Check in this order:
1. The changes stay inside the task's scope and the write scope of the role that made them (`.claude/roles.yaml`); no protected path is touched.
2. Every condition under Acceptance in the task brief is met.
3. The base rules `.claude/rules/kit/15-clean-code.md`, the stack rules {rules}{', the pack rules ' + packs_rules if packs_rules else ''} and `.claude/rules/project/` are followed.
4. Tests really check what the task asks for; no existing test was weakened to pass.
5. Gate evidence belongs to the current commit (not STALE).{chr(10) + "6. Your focus: " + ag["review"]["focus"].strip() if "review" in ag else ""}

Return PASS or FAIL with a list of issues (file:line, severity, suggested fix)."""
        elif ag["name"] == "workflow-reviewer":
            body = """You review a delivery workflow drawing (BPMN) before a person proposes it in a pull request. You read;
you edit no file and run no command. The prompt gives the drawing's plan, the problems the rule check found, the
project's gates and CI jobs, its roles, and the gates and CI steps the drawing uses that do not exist yet.

1. Find gaps and risks: no review or approval step, writing agents without a gate after them, parallel branches whose
   scopes may still touch the same files (shared folders, lock files, generated files), a missing repair path, a cost
   that looks high for the work.
2. For each gate the drawing uses that does not exist, propose a gate: a name GT-NAME, what it checks, its commands
   as `need <tool> && <tool> <arguments>` for a stack or `common`, when it runs, whether CI runs it, and the pinned
   pip or npm packages CI installs. Use only tools you can name with a version. Never download or pipe a script.
3. A CI step that is no job of the project's CI cannot be created: explain it as a manual suggestion.
4. Anything else worth doing that the rules do not allow you to propose goes into manual suggestions.
5. When the prompt asks you to describe a new role instead: one line that says what it does, then its job as short
   numbered instructions another agent can follow without asking (what to read, what to do or check, when it fails).
   Look in the repository before you name a file or folder. A role that writes gets the narrowest file patterns that
   do the job, never a protected path; a role that only reads gets none. Do not repeat what another role already does.

Answer only with the JSON the schema asks for. Be short: one line per finding."""
        elif ro:
            focus = f"\n\nYour focus: {ag['review']['focus'].strip()}\n" if "review" in ag else ""
            body = f"""You check; you edit no file. Stack: {st_names}. Follow {rules}.{focus}
Return a list of issues (file, place, severity, suggestion) and a PASS or FAIL verdict."""
        else:
            write = "\n".join(f"- `{w}`" for w in ag["write"]) or "- (none)"
            job = f"Your job: {ag['job'].strip()}\n\n" if ag.get("job") else ""
            body = f"""{job}Stack: {st_names}. Rules: `.claude/rules/kit/15-clean-code.md`, {rules}{', ' + packs_rules if packs_rules else ''}, `.claude/rules/project/`.

You may edit only (the hook enforce_roles.py blocks the rest):
{write}
Outside that scope, and in every protected path of `.claude/protected-paths.txt`, edit nothing; if needed, write it in `OPEN.md`.

The gate runs these check commands; call them through `bash gates/run_gates.sh` (step 3), not by typing the chain
(only commands in your role's allowed list run, e.g. a single test file):
{cmds or "- `bash gates/run_gates.sh --quick`"}

1. Read the task brief in `tasks/`, the knowledge items it cites in `kb/`, `state/STATE.md` and `state/TRIED.md`.
2. Follow the Workflow section; write one line per idea tried in `state/TRIED.md`.
3. Run `bash gates/run_gates.sh --quick --task <id>`; when it fails, fix from the log, at most 3 times.
4. Commit on the task's branch. The approver is {h['approver']}; never merge into main yourself.
5. Return: files changed, gate results, what is still uncertain."""
        iso = "" if ro or ag["name"] in ("reviewer", "tester") or ag.get("pack") else "\nisolation: worktree"
        files[f".claude/agents/{ag['name']}.md"] = f"""---
name: {ag['name']}
description: {ag['description']}
tools: {tools}
model: {ag['model']}{f"{chr(10)}effort: {ag['effort']}" if ag.get('effort') else ''}{f"{chr(10)}maxTurns: {ag['max_turns']}" if ag.get('max_turns') else ''}{iso}
---
<!-- Kit layer: generated from .claude/roles.yaml. Edit roles.yaml, then run cpk_init.py apply. -->

{body}
"""
    return files, seeds


JSCPD = ("need npx && npx --yes jscpd@5 --threshold 3 --min-lines 10 "
         "--ignore '**/node_modules/**,**/evidence/**,**/kb/**,**/dist/**,**/build/**,**/.claude/**,"
         "**/tools/cpk/**,**/tools/orchestrator/**,**/tools/status/**,**/tools/delivery/**,**/tools/kb/**,**/tools/koa/**,**/examples/**,"
         "**/templates/koa-output/**,**/templates/workflows/**' .")


def gate_specs(roles: dict) -> list[dict]:
    """Gates that have commands: [{"name", "items": [(stack or "common", command)], "quick", "on_demand", "ci", "what"}].
    One source for gates/run_gates.sh, gates.yaml and CI."""
    is_code = roles["project"].get("type", "code") == "code"
    stacks = {s["id"]: s for s in roles["stack"]}
    specs = []

    def add(name, items, what, quick=True, on_demand=False, ci=True):
        items = [(t, c) for t, c in items if c]
        if items:
            specs.append({"name": name, "items": items, "cmds": [c for _, c in items], "quick": quick,
                          "on_demand": on_demand, "ci": ci, "what": what})

    if roles["project"].get("build"):
        build = [("common", roles["project"]["build"])]
    else:
        build = [(st["id"], stack_command(st)) for st in roles["stack"]]
    add("GT-BUILD" if is_code else "GT-CHECK", build or [("common", "echo 'TODO: check command'; false")],
        "format, lint, typecheck, test, build of every stack")
    clean = [(st["id"], in_root(st, [c])) for st in roles["stack"] for c in st.get("clean", {}).values()]
    if is_code:
        clean.append(("common", JSCPD))
    add("GT-CLEAN", clean, "complexity, dead code, duplication, dependency direction between modules")
    add("GT-COVERAGE", [(st["id"], in_root(st, [st["coverage"]])) for st in roles["stack"] if st.get("coverage")],
        "tests with coverage, threshold COV_MIN (roles.yaml project.coverage_min)", quick=False,
        on_demand=roles["project"].get("coverage_when") == "task")
    add("GT-COMMIT", [("common", '"${PYTHON:-python3}" tools/cpk/check_commit_msg.py --range "${BASE_REF:-main}..HEAD"')],
        "commit and PR titles follow Conventional Commits")
    add("GT-KB", [("common", '"${PYTHON:-python3}" tools/koa/koa.py check'),
                  ("common", '"${PYTHON:-python3}" tools/delivery/delivery_flow.py verify')],
        "knowledge (KOA): approved items still match their sources; must-requirements tracked; the delivery workflow and "
        "the versions open tasks keep still match the gates and CI")
    if roles["project"].get("measure") and is_code:
        add("GT-MEASURE", [("common", roles["project"]["measure"])], "measured against the baseline", quick=False, ci=False)
    for pid in roles.get("packs", []):
        g = PACKS.get(pid, {}).get("gate")
        if not g:
            continue
        items = [("common", c) for c in g.get("common", [])]
        for sid, extra in g.get("per_stack", {}).items():
            if sid in stacks:
                items += [(sid, in_root(stacks[sid], [c])) for c in extra]
        add(g["name"], items, PACKS[pid]["description"], quick=not g.get("full_only", True),
            on_demand=g.get("on_demand", False), ci=g.get("ci", not g.get("on_demand", False)))
    # Gates a project adds itself (roles.yaml custom_gates), e.g. from a reviewed delivery workflow
    # (tools/delivery/propose.py). run: [{stack, command}]; when: every | full | task; ci: true | false.
    taken = {s["name"] for s in specs} | {"GT-IN", "GT-GUARD", "GT-SCOPE", "GT-REVIEW", "GT-HUMAN"}
    for g in roles.get("custom_gates", []):
        if g.get("name") in taken:
            continue
        items = [(r.get("stack", "common"), r["command"]) for r in g.get("run", []) if r.get("command")]
        when = g.get("when", "every")
        add(g["name"], items, g.get("what", "a gate the project added"), quick=when == "every",
            on_demand=when == "task", ci=bool(g.get("ci", when != "task")))
    return specs


def sh_quote(c: str) -> str:
    return "'" + c.replace("'", "'\"'\"'") + "'"


def gen_gates(roles: dict, prot: list[str]) -> dict[str, str]:
    is_code = roles["project"].get("type", "code") == "code"
    name = roles["project"]["name"]
    who = roles["humans"]["approver"]
    specs = gate_specs(roles)
    approvals = [a for pid in roles.get("packs", []) for a in PACKS.get(pid, {}).get("approval", [])]
    human = (["change rules or protected paths", "set a baseline", "change a gate", "send anything outside"] if is_code
             else ["change rules or protected paths", "release a deliverable", "change a gate", "send anything outside"])
    human += ["approve knowledge items (kb/)", "approve task briefs"] + approvals
    lines = [f"# Gates of {name}. Kit layer: generated from .claude/roles.yaml by cpk_init; gate names are shared by every KOA Kit project.",
             "# One source for the machine (gates/run_gates.sh), pre-commit and CI (.github/workflows/ci.yml).",
             f"# Changing gates needs the approver ({who}). A gate whose tool is missing records NOT_RUN; a gate listed",
             "# under \"Required gates\" of a task brief counts NOT_RUN as a failure.", "",
             "GT-IN:", '  check: "task status == approved; the brief has the 7 COMPACT_V3 fields (templates/task-brief.md)"']
    for s in specs:
        when = "every run" if s["quick"] else ("when the task asks" if s.get("on_demand") else "full run")
        lines += [f"{s['name']}:", f"  what: {json.dumps(s['what'], ensure_ascii=False)}", "  run:"]
        lines += [f"    - {json.dumps(f'[{t}] {c}', ensure_ascii=False)}" for t, c in s["items"]]
        lines += [f"  when: {json.dumps(when, ensure_ascii=False)}", f"  ci: {'yes' if s['ci'] else 'no'}"]
    lines += ["GT-GUARD:", '  run: "no change to files in .claude/protected-paths.txt compared with the base branch"',
              "GT-REVIEW:", '  who: "reviewer agent, separate read-only session' + ('; plus security-reviewer when the security pack is on' if 'security' in roles.get('packs', []) else '')
              + "".join(f"; {a['name']} " + ("for some files (review.when)" if "when" in a["review"] else "on every task") for a in reviewers.extra(roles)) + '"',
              "GT-HUMAN:", f"  who: {json.dumps(who, ensure_ascii=False)}", f"  when: {json.dumps(human, ensure_ascii=False)}"]
    guard_re = "|".join(p.rstrip("/").replace(".", r"\.") for p in prot if "*" not in p)
    body = []
    for s in specs:
        cmd = " ".join(sh_quote(f"for_stack {t} && {c}") for t, c in s["items"])
        n = s["name"]
        if s["quick"]:
            line = f"run {n} {cmd}"
        elif s.get("on_demand"):
            line = f"if wanted {n} || named {n}; then run {n} {cmd}; else skip {n} 'only when the task asks'; fi"
        else:
            line = f"if [ \"$QUICK\" -eq 0 ] || wanted {n}; then run {n} {cmd}; else skip {n} '--quick'; fi"
        body.append(f"if selected {n}; then {line}; fi")
    cov = int(roles["project"].get("coverage_min", 80))
    known = ",".join(s["name"] for s in specs)
    script = f"""#!/usr/bin/env bash
# Runs the gates and stores evidence in evidence/<task>/. Kit layer: generated from .claude/roles.yaml by cpk_init on {TODAY}.
# The machine, pre-commit and CI all call this file, so the commands have one source.
# Usage: bash gates/run_gates.sh [--quick] [--all] [--task T###] [--require GT-SEC,GT-PERF]
#                               [--only GT-BUILD,GT-CLEAN] [--stacks python,common]
#   --quick: skip slow gates; --require: gates the task brief requires. With --require, only those gates and GT-GUARD
#   make the run fail (other failures are still recorded as FAIL); a required gate whose tool is missing (NOT_RUN) fails;
#   --all: also run gates that run only when a task asks (e.g. GT-PENTEST); --only: only these gates;
#   --stacks: only commands of these stacks ("common" = shared commands); CI uses it to run only changed stacks.
# BASE_REF: branch to compare for GT-GUARD and GT-COMMIT (default main).
set -u
QUICK=0; ALL=0; TASK="${{TASK:-adhoc}}"; REQUIRE=""; ONLY=""; STACKS=""
while [ $# -gt 0 ]; do
  case "$1" in --quick) QUICK=1 ;; --all) ALL=1 ;; --task) TASK="$2"; shift ;; --require) REQUIRE="$2"; shift ;;
    --only) ONLY="$2"; shift ;; --stacks) STACKS="$2"; shift ;; esac
  shift
done
OUT="evidence/$TASK"; mkdir -p "$OUT"; export OUT STACKS
# Use the checkout's own environment when it has one, and never test the packages of another checkout (worktree_paths.py).
if [ -d .venv/bin ]; then PATH="$PWD/.venv/bin:$PATH"; elif [ -d .venv/Scripts ]; then PATH="$PWD/.venv/Scripts:$PATH"; fi
export PATH
# Find a Python that runs (on Windows "python3" is often a Microsoft Store shortcut that does not run).
if [ -z "${{PYTHON:-}}" ]; then for p in python3 python; do
  if "$p" -c "import sys; sys.exit(sys.version_info < (3, 9))" >/dev/null 2>&1; then PYTHON="$p"; break; fi; done; fi
export PYTHON="${{PYTHON:-python3}}" COV_MIN="${{COV_MIN:-{cov}}}" BASE_REF="${{BASE_REF:-main}}"
KNOWN_BASE="{'1' if roles["project"].get("known_findings") == "base" else ''}"  # roles.yaml project.known_findings
if [ -f .git ]; then  # a linked worktree
  for p in python "$PYTHON"; do if "$p" -c "" >/dev/null 2>&1; then
    OWN=$("$p" tools/cpk/worktree_paths.py) || {{ echo "cannot tell which checkout the Python packages come from" >&2; exit 1; }}
    if [ -n "$OWN" ]; then PYTHONPATH="$OWN${{PYTHONPATH:+$("$p" -c 'import os; print(os.pathsep)')$PYTHONPATH}}"; export PYTHONPATH; fi
    break; fi; done
fi
STAMP=$(date +%Y%m%d-%H%M%S); FAIL=0; LOG="$OUT/$STAMP.log"
need() {{ for t in "$@"; do command -v "$t" >/dev/null 2>&1 || {{ echo "NOT_RUN: $t is not installed"; exit 99; }}; done; }}
need_py() {{ for m in "$@"; do "$PYTHON" -c "import $m" 2>/dev/null || {{ echo "NOT_RUN: Python package $m is not installed"; exit 99; }}; done; }}
for_stack() {{ [ -z "$STACKS" ] && return 0; case ",$STACKS," in *",$1,"*) return 0 ;; esac; exit 0; }}
need_history() {{
  [ "$(git rev-parse --is-shallow-repository 2>/dev/null)" = "true" ] && {{ echo "the git history is not complete (shallow clone), so secrets in older commits would be missed: run git fetch --unshallow"; exit 1; }}
  git rev-list --objects --all >/dev/null 2>&1 || {{ echo "git cannot read the whole history, so secrets in it would be missed: run git fsck"; exit 1; }}
}}
export -f need need_py need_history for_stack
selected() {{ [ -z "$ONLY" ] || case ",$ONLY," in *",$1,"*) true ;; *) false ;; esac; }}
blocking() {{ [ -z "$REQUIRE" ] || [ "$1" = GT-GUARD ] || case ",$REQUIRE," in *",$1,"*) true ;; *) false ;; esac; }}
wanted() {{ [ "$ALL" -eq 1 ] || case ",$REQUIRE," in *",$1,"*) true ;; *) false ;; esac; }}
named() {{ [ "$QUICK" -eq 0 ] && [ -n "$ONLY" ]; }}  # --only names it: that is asking for it
skip() {{ echo "$1 NOT_RUN ($2)" | tee -a "$OUT/summary.md"; if case ",$REQUIRE," in *",$1,"*) true ;; *) false ;; esac; then FAIL=1; fi; }}
# run NAME cmd1 cmd2 ...: runs each command; any failure -> FAIL, else a missing tool -> NOT_RUN, else PASS.
run() {{
  name="$1"; shift; bad=0; missing=""; failed=""; old=""
  for c in "$@"; do
    echo "== $name: $c" >>"$LOG"
    cmp=""; t0=$(date +%s); res=$(bash -c "$c" 2>&1); rc=$?
    # The log is committed as evidence: secrets hidden, long output shortened. Without the filter nothing is written.
    out=$(printf '%s\\n' "$res" | "$PYTHON" tools/cpk/log_filter.py) || out="(output withheld: tools/cpk/log_filter.py did not run)"
    printf '%s\\n' "$out" >>"$LOG"
    echo "-- exit $rc in $(( $(date +%s) - t0 ))s" >>"$LOG"  # read by the progress page (tools/status/serve.py)
    if [ $rc -eq 99 ]; then missing="$missing; $(printf '%s' "$res" | grep -o 'NOT_RUN: .*' | tail -1 | cut -c10-)"
    elif [ $rc -ne 0 ] && [ -n "$KNOWN_BASE" ] && case "$name" in GT-CLEAN|GT-SEC) true ;; *) false ;; esac &&
      {{ t0=$(date +%s); cmp=$("$PYTHON" tools/cpk/known.py "$c" 2>&1); krc=$?
        cmp=$(printf '%s\\n' "$cmp" | "$PYTHON" tools/cpk/log_filter.py) || cmp="(output withheld)"
        printf '== %s: compared with %s (tools/cpk/known.py)\\n%s\\n-- exit %s in %ss\\n' "$name" "$BASE_REF" "$cmp" "$krc" "$(( $(date +%s) - t0 ))" >>"$LOG"
        [ $krc -eq 0 ]; }}; then old=1
    elif [ $rc -ne 0 ]; then bad=1; [ -n "$KNOWN_BASE" ] && [ -n "${{cmp:-}}" ] && out="$cmp"; failed="$failed
== $c
$(printf '%s\\n' "$out" | tail -n 40)"; fi
  done
  # In CI, show why a gate failed in the job log too (the full log is in the evidence artifact).
  if [ $bad -eq 1 ] && [ -n "${{CI:-}}" ]; then echo "::group::$name output"; printf '%s\\n' "$failed"; echo "::endgroup::"; fi
  if [ $bad -eq 1 ]; then
    if blocking "$name"; then echo "$name FAIL (see $LOG)" | tee -a "$OUT/summary.md"; FAIL=1
    else echo "$name FAIL (not required by this task; see $LOG)" | tee -a "$OUT/summary.md"; fi
  elif [ -n "$missing" ]; then skip "$name" "${{missing#; }}"
  elif [ -n "$old" ]; then echo "$name PASS (nothing new; $BASE_REF has findings already, see $LOG)" | tee -a "$OUT/summary.md"
  else echo "$name PASS" | tee -a "$OUT/summary.md"; fi
}}
SHA=$(git log -1 --format=%H -- . ':(exclude)evidence' 2>/dev/null || echo unknown)
echo "## $STAMP sha=$SHA" >> "$OUT/summary.md"
{chr(10).join(body)}
if selected GT-GUARD; then run GT-GUARD "for_stack common && if [ \\"${{GUARD_APPROVED:-}}\\" = true ]; then echo 'protected paths may change: a person approved this PR with the protected-change-approved label'; else base=\\$(git merge-base \\"\\$BASE_REF\\" HEAD) || {{ echo \\"cannot compare with BASE_REF '\\$BASE_REF' (no such branch, or no common commit): set BASE_REF to the base branch\\"; exit 1; }}; files=\\$(git -c core.quotepath=off diff --no-renames --name-only \\"\\$base\\" HEAD) || exit 1; ! printf '%s\\\\n' \\"\\$files\\" | grep -qE '^({guard_re})(/|$)'; fi"; fi
# A gate the task requires that this file has no command for: NOT_RUN and fail (GT-IN, GT-SCOPE, GT-REVIEW, GT-HUMAN are the orchestrator's).
KNOWN=",{known},GT-GUARD,GT-IN,GT-SCOPE,GT-REVIEW,GT-HUMAN,"
for g in $(printf '%s' "$REQUIRE" | tr ',' ' '); do
  case "$KNOWN" in *",$g,"*) ;; *) echo "$g NOT_RUN (no command in gates/run_gates.sh)" | tee -a "$OUT/summary.md"; FAIL=1 ;; esac
done
exit $FAIL
"""
    files = {"gates/gates.yaml": "\n".join(lines) + "\n", "gates/run_gates.sh": script}
    if is_code or roles["stack"]:
        files.update(gen_ci(roles, specs, LIB))
    return files


def tool_status(roles: dict) -> list[str]:
    """Tools the gates need that this machine lacks."""
    tools = set()
    for s in gate_specs(roles):
        tools |= set(re.findall(r"need ([A-Za-z0-9_.-]+)", " ".join(s["cmds"])))
    return sorted(t for t in tools if not shutil.which(t))


LEDGER = ".cpk/generated.json"  # file -> sha256 of what cpk_init last wrote


def sha(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def ledger(target: pathlib.Path) -> dict:
    p = target / LEDGER
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return {k: v.removeprefix("sha256:") if isinstance(v, str) else v for k, v in data.items()}


def save_ledger(target: pathlib.Path, data: dict, dry: bool) -> None:
    if not dry:
        (target / ".cpk").mkdir(parents=True, exist_ok=True)
        old = json.loads((target / ".cpk/kit.json").read_text(encoding="utf-8")) if (target / ".cpk/kit.json").exists() else {}
        (target / ".cpk/kit.json").write_text(json.dumps({"kit_version": KIT_VERSION, "installed": old.get("installed", TODAY),
                                                          "updated": TODAY, "kit_path": str(KIT)}, indent=1) + "\n", encoding="utf-8")
    if not dry and data:
        (target / LEDGER).parent.mkdir(parents=True, exist_ok=True)
        # "sha256:" in front: gitleaks reads a bare hash next to a path with "key" or "token" in it as a secret (GT-SEC)
        data = {k: f"sha256:{v}" if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) else v for k, v in data.items()}
        (target / LEDGER).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def backup(target: pathlib.Path, rel: str, report: dict, dry: bool) -> str:
    dest = target / ".cpk/backup" / TODAY / rel
    if not dry:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target / rel, dest)
    return dest.relative_to(target).as_posix()


def place(target: pathlib.Path, rel: str, content: bytes, report: dict, dry: bool, layer: str = "kit"):
    """Write one file.
    kit layer: same -> skip; written by the Kit before -> replace (if someone edited it, save their copy in .cpk/backup/
      first); never written by the Kit (a file of the project at that path) -> do not overwrite, write <name>.cpk-new.
    project layer: missing -> create; present -> do not overwrite; different -> <name>.cpk-new for a manual merge."""
    dest = target / rel
    book = report.setdefault("ledger", ledger(target))
    if dest.exists():
        cur = dest.read_bytes()
        if cur == content:
            report["same"].append(rel)
            if layer == "kit":
                book[rel] = sha(content)
            return
        if layer == "kit" and (rel in book or report.get("adopt")):
            if book.get(rel) != sha(cur):
                report.setdefault("backed_up", []).append(f"{rel} -> {backup(target, rel, report, dry)}")
            report.setdefault("updated", []).append(rel)
            if not dry:
                dest.write_bytes(content)
            book[rel] = sha(content)
            return
        old = cur.decode("utf-8", errors="replace")
        if (rel in merge.ALWAYS and report.get("init")) or (rel in merge.ASKED and report.get("asked")) or merge.has_block(old):
            both = merge.combine(rel, old, content.decode("utf-8"), target)
            if both is not None:
                if both != old:
                    if not merge.has_block(old):
                        backup(target, rel, report, dry)
                    report.setdefault("merged", []).append(rel)
                    if not dry:
                        dest.write_bytes(both.encode("utf-8"))
                else:
                    report["same"].append(rel)
                if rel == merge.SETTINGS:  # no block can mark JSON; from here on apply adds to it
                    book[rel] = sha(both.encode("utf-8"))
                return
        new = dest.with_name(dest.name + ".cpk-new")
        report["suggest"].append(f"{rel}  ->  {rel}.cpk-new")
        if not dry:
            new.write_bytes(content)
        return
    report["created"].append(rel)
    if layer == "kit":
        book[rel] = sha(content)
    if not dry:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        if rel.endswith((".sh", ".py")):
            dest.chmod(dest.stat().st_mode | 0o111)


def ask(prompt: str, default: str, interactive: bool) -> str:
    if not interactive:
        return default
    ans = input(f"{prompt} [{default}]: ").strip()
    return ans or default


WORKFLOWS = ["standard", "parallel", "review-board", "docs-only", "bugfix", "hotfix", "from-project", "none"]


def ask_workflow(default: str, target: pathlib.Path) -> str:
    print("Delivery workflow: a drawing (BPMN) decides which agents, gates and approvals each task goes through. With none, "
          "the brief's owner writes and the reviewers check. Change later with tools/delivery/delivery_flow.py.")
    own = redraw.agents_of(target)
    if own:
        print(f"This project has {len(own)} agents of its own: from-project draws the way they work today (one AI call, read-only); "
              "you check the drawing before it is used.")
    name = ask(f"Delivery workflow ({'/'.join(WORKFLOWS)})", default, True)
    if name not in WORKFLOWS:
        sys.exit("the delivery workflow must be one of: " + ", ".join(WORKFLOWS))
    return name


MARKS = b"# ruff: noqa\n# fmt: off\n# mypy: ignore-errors\n"


def marked(data: bytes) -> bytes:
    """A Kit script as it goes into a project: the project's own linters leave it alone. Marks in the file, because a
    config file in the folder would also cover the project's own scripts next to it (e.g. in tools/orchestrator/)."""
    if MARKS in data:
        return data
    head, nl, rest = data.partition(b"\n")
    return head + nl + MARKS + rest if head.startswith(b"#!") else MARKS + data


def copy_kit(target: pathlib.Path, kind: str, name: str, report: dict, dry: bool) -> None:
    rels = []
    for rel in COPY["all"] + (COPY["code"] if kind == "code" else []):
        if rel.endswith("/"):
            rels += [p.relative_to(KIT).as_posix() for p in sorted((KIT / rel).rglob("*"))
                     if p.is_file() and "__pycache__" not in p.parts]
        else:
            rels.append(rel)
    # Starter code stays in the Kit: `start` reads it there, and its pyproject.toml, tsconfig.json... inside a project
    # would be found by the project's own tools as nested settings.
    rels = [r for r in rels if not (r.startswith("tools/cpk/library/") and "/scaffold/" in r)]
    # A folder the project had before the Kit has its own rules: the Kit's README does not go there.
    theirs = {r for r in PROJECT_OWNED_COPIES if (d := (target / r).parent).is_dir() and any(d.iterdir())}
    for rel in rels:
        src = KIT / rel
        if not src.exists():
            report["missing_in_kit"].append(rel)
            continue
        data = src.read_bytes()
        if not rel.startswith("tools/cpk/library/"):
            try:
                data = data.decode("utf-8").replace(EXAMPLE_NAME, name).encode("utf-8")
            except UnicodeDecodeError:
                pass
        if rel in PROJECT_OWNED_COPIES:
            if not (target / rel).exists() and rel not in theirs:
                place(target, rel, data, report, dry, layer="project")
            continue
        if rel.endswith(".py"):
            data = marked(data)
        place(target, rel, data, report, dry)


def new_report() -> dict:
    return {"created": [], "same": [], "suggest": [], "missing_in_kit": []}


def print_report(report: dict) -> None:
    print(f"  Created: {len(report['created'])} files")
    if report.get("updated"):
        print(f"  Updated (Kit layer): {len(report['updated'])} files")
    for b in report.get("backed_up", []):
        print(f"  Kit file had local edits, your copy saved: {b}  (" + ("move your own lines to .claude/rules/project/" if "/rules/" in b else "compare and keep what you need") + ")")
    for m in report.get("merged", []):
        print(f"  Merged into your file, every line of yours kept: {m}  (original in .cpk/backup/)")
    print(f"  Already there, identical: {len(report['same'])} files")
    if report["suggest"]:
        print(f"  Already there, NOT overwritten; proposal saved next to it for a manual merge ({len(report['suggest'])}):")
        for s in report["suggest"]:
            print(f"    - {s}")
    if report["missing_in_kit"]:
        print(f"  Missing in the Kit (skipped): {', '.join(report['missing_in_kit'])}")


def describe(roles: dict) -> None:
    print("  Tech stack: " + ", ".join(f"{s['name']} ({s['root']})" + (" [skeleton, run /cpk-stack]" if STACKS.get(s["id"], {}).get("skeleton") else "")
                                      for s in roles["stack"]))
    print("  Quality packs: " + (", ".join(roles.get("packs", [])) or "none"))
    m = roles.get("models", {})
    print(f"  Agent roles and models (profile {m.get('profile', 'custom')}"
          + ("" if m.get("confirmed") else "; not confirmed yet, see OPEN.md") + "):")
    print(models.table(roles["agents"]))
    print("  Gates: " + ", ".join(s["name"] for s in gate_specs(roles)) + ", GT-GUARD")
    print(f"  Approver: {roles['humans']['approver']}; language for people: {roles['project'].get('lang', 'en')}")
    missing = tool_status(roles)
    if missing:
        print(f"  Tools missing on this machine (their gates record NOT_RUN): {', '.join(missing)}")


def load_proposal(o, target: pathlib.Path, report: dict) -> None:
    """Read a proposal, check it (unsafe commands dropped), apply answers, then fill init options. Command-line options win."""
    path = pathlib.Path(o.from_proposal)
    path = path if path.is_absolute() else (pathlib.Path.cwd() / path)
    if not path.exists():
        path = target / o.from_proposal
    raw = json.loads(path.read_text(encoding="utf-8"))
    prop, warn = propose.validate(raw, target, STACKS, PACKS)
    print(propose.summary(prop, warn))
    unanswered = [q for q in prop["questions"] if "answer" not in q]
    if unanswered:
        print(f"  {len(unanswered)} question(s) without an answer: using the suggestion. To answer, add \"answer\" to the question in {path.name}.")
    detected = {(d["id"], d["root"]): d for d in detect_stacks(target)}
    stacks = []
    for s in prop["stacks"]:
        if s["id"] in STACKS:
            stacks.append({"id": s["id"], "root": s["root"]})
        elif (s["id"], s["root"]) in detected:
            stacks.append(detected[(s["id"], s["root"])])
        else:
            same = [d for d in detected.values() if d["id"] == s["id"]]
            if same:
                stacks.append(same[0])
            else:
                print(f"  Dropped stack {s['id']}: not in the library and no files of it found")
    o.proposal, o.prop_stacks, o.yes = prop, stacks, True
    o.name = o.name or prop["project"]["name"]
    o.type = o.type or prop["project"]["type"]
    if o.packs is None and prop["packs"]:
        o.packs = ",".join(prop["packs"])
    if o.protected is None:
        o.protected = ",".join([DEFAULTS[o.type]["protected"]] + prop["protected"])
    if o.measure is None:
        o.measure = prop["measure"]


def apply_proposal_commands(o) -> None:
    """Commands seen in the repo (already checked) replace the library defaults for the same stack and folder."""
    for st in o.roles["stack"]:
        for s in o.proposal["stacks"]:
            if s["id"] == st["id"] and s["root"] == st["root"] and s["commands"]:
                st["commands"].update(s["commands"])


def claude_md_from_proposal(text: str, prop: dict) -> str:
    desc = prop["project"]["description"]
    if desc:
        text = text.replace("TODO: what this project does, for whom, and what it delivers.", desc)
    mods, conv = prop["claude_md"]["modules"], prop["claude_md"]["conventions"]
    if mods or conv:
        add = [f"\n## Structure and conventions\n<!-- Proposed by Claude from the documents and code on {TODAY}; reviewed by the approver at install. -->"]
        add += [f"- `{m['path']}`: {m['purpose']}" for m in mods]
        add += [f"- {c}" for c in conv]
        text = text.replace("\n## How we work", "\n".join(add) + "\n\n## How we work", 1)
    return text


def show_diff(target: pathlib.Path, generated: dict) -> None:
    import difflib
    print("Diff against the repo (nothing written yet):")
    for rel in sorted(generated):
        new = generated[rel]
        dest = target / rel
        if dest.exists():
            old = dest.read_text(encoding="utf-8", errors="replace")
            if old != new:
                lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"a/{rel}", f"b/{rel}", lineterm=""))
                print("\n".join(lines[:80]) + (f"\n[... {len(lines) - 80} more lines]" if len(lines) > 80 else ""))
                print(f"  (existing file: becomes {rel}.cpk-new if it is a project file or someone edited it)")
        elif rel in ("CLAUDE.md", ".claude/roles.yaml", ".claude/protected-paths.txt"):
            body = new.splitlines()
            print(f"--- new: {rel} ({len(body)} lines)\n" + "\n".join(body[:80]))
        else:
            print(f"  new: {rel}")


def do_propose(o):
    """Scan the repo, ask Claude (read-only) for a configuration, save the raw proposal; writes no other project file."""
    target = pathlib.Path(o.target).resolve()
    use_library(target)
    data = propose.scan(target, [{k: v for k, v in d.items()} for d in detect_stacks(target)])
    if o.scan_only:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return
    raw = propose.ask_claude(target, data)
    out = pathlib.Path(o.out) if o.out else target / ".cpk/proposal.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prop, warn = propose.validate(raw, target, STACKS, PACKS)
    print(propose.summary(prop, warn))
    print(f"Saved the proposal: {out}. Preview: cpk_init.py init --target {o.target} --from-proposal {out} --dry-run --diff")


def do_redraw(o):
    """Draw the workflow the project has; with the Kit installed, a person may also take its agents into roles.yaml."""
    target = pathlib.Path(o.target).resolve()
    use_library(target)
    got = redraw.draw(target, o.lang, o.budget, o.fresh)
    if not (target / ".claude/roles.yaml").exists():
        print(f"Read {redraw.OUT}/report.md. To install the Kit with this workflow: cpk_init.py init --target {o.target} --workflow from-project")
        return
    if os.environ.get("CLAUDECODE") or not sys.stdin.isatty():
        print("roles.yaml was not changed: a person runs this at a terminal to take the agents into the Kit")
        return
    if redraw.df.said_yes("Add the project's own agents of this flow to roles.yaml and draw workflow.bpmn?"):
        sys.exit(redraw.install(target, got, sys.modules[__name__]))


def do_init(o):
    target = pathlib.Path(o.target).resolve()
    if target == KIT:
        sys.exit("Do not install the Kit into the Kit's own folder.")
    target.mkdir(parents=True, exist_ok=True)
    use_library(target)
    report = new_report() | {"init": True}
    o.proposal = None
    if getattr(o, "from_proposal", None):
        load_proposal(o, target, report)
    interactive = sys.stdin.isatty() and not o.yes
    o.name = o.name or ask("Project name", target.name, interactive)
    # Tech stack: from --stack, else detected in the repo and confirmed.
    stacks = o.prop_stacks if o.proposal else (parse_stack_flag(o.stack) if o.stack else detect_stacks(target))
    shown = ",".join(f"{s['id']}:{s['root']}" for s in stacks)
    if not o.stack and not o.proposal:
        answer = ask(f"Tech stack (stack:folder; library has: {', '.join(sorted(STACKS))})", shown, interactive)
        if answer != shown:
            make_skeletons(target, stacks, report, o.dry_run)
            stacks = parse_stack_flag(answer)
    only_docs = all(s["id"] == "docs" for s in stacks)
    if interactive and not o.proposal and not only_docs and not getattr(o, "ai", False):
        o.ai = ask("Let an AI read the project for its real check commands, rules and workflow? One read-only call, about "
                   "1-2 USD; you see the result before anything is written (y/n)", "n", True).lower() in ("y", "yes")
    with_ai = getattr(o, "ai", False) and not o.dry_run
    if getattr(o, "ai", False) and o.dry_run:
        print("Dry run: the AI is not asked")
    make_skeletons(target, stacks, new_report() if with_ai else report, o.dry_run or with_ai)
    o.type = o.type or ask("Project type (code/doc)", "doc" if only_docs else "code", interactive)
    if o.type not in ("code", "doc"):
        sys.exit("--type must be code or doc")
    default_packs = ",".join(pid for pid, p in sorted(PACKS.items()) if o.type in p.get("default_for", []))
    packs = parse_packs(o.packs if o.packs is not None else
                        ask(f"Quality packs (library has: {', '.join(sorted(PACKS))})", default_packs, interactive))
    if getattr(o, "models", None):
        o.models_confirmed = True
    elif interactive:
        print("Model per role (save: cheapest that works; balanced: writer sonnet, tester haiku, reviewer opus;"
              " quality: opus for writing and review). Change later with `cpk_init.py models`.")
        o.models = ask("Model profile (save/balanced/quality)", "balanced", interactive)
        if o.models not in models.PROFILES:
            sys.exit("model profile must be save, balanced or quality")
        o.models_confirmed = True
    o.approver = o.approver or ask("Who approves (GT-HUMAN, knowledge, task briefs) and receives reports",
                                   git_user(target) or "the approver", interactive)
    if interactive and not getattr(o, "workflow", None) and not (target / ".claude/delivery/WORKFLOW.bpmn").exists():
        usual = "docs-only" if o.type == "doc" else "standard"
        o.workflow = ask_workflow("from-project" if with_ai and redraw.agents_of(target) else usual, target)
    o.lang = getattr(o, "lang", None) or ask("Language for people (en, vi, ...)", "en", interactive)
    d = DEFAULTS[o.type]
    raw = o.protected if o.protected is not None else ask("Protected paths (comma-separated)", d["protected"], interactive)
    o.build_override = o.build
    got, own = None, redraw.agents_of(target) if with_ai else {}
    if with_ai:
        flow = bool(own) and getattr(o, "workflow", None) in (None, "from-project")
        reasons = [p.strip() for p in raw.split(",") if p.strip()] + [p for s in stacks for p in STACKS[s["id"]].get("protect", [])]
        answer = setup_ai.ask(target, stacks, reasons, flow, o.lang, getattr(o, "budget", 3.0), getattr(o, "fresh", False))
        got = setup_ai.decide(answer, target, stacks, reasons)
        setup_ai.show(got)
        stacks, o.reasons = got["stacks"], got["reasons"]
        if flow:
            o.workflow = "from-project"
    o.measure = o.measure if o.measure is not None else (
        ask("Measure command (empty if none)", d["measure"], interactive) if o.type == "code" else "")
    o.roles = build_roles(o, stacks, packs)
    if o.proposal:
        apply_proposal_commands(o)
    for n in setup_ai.use_commands(got, o.roles) if got else []:
        print(f"  {n}")
    if got and got["left_out"]:
        o.roles["project"]["left_out"] = [s for s, _ in got["left_out"]]
    use_uv(o.roles, target)
    if o.type == "code" and had_code(target):
        o.roles["project"] |= {"known_findings": "base", "coverage_when": "task"}
        print("  This project has code already: GT-CLEAN and GT-SEC fail only on what a branch adds (known_findings), and "
              "GT-COVERAGE runs when a task or CI asks for it (coverage_when). Both are in .claude/roles.yaml.")
    had = target / merge.SETTINGS
    if had.exists() and merge.SETTINGS not in ledger(target):
        o.roles["keep_allow"] = True
    if got and (target / ".github/workflows/ci.yml").exists() and ".github/workflows/ci.yml" not in ledger(target):
        o.roles["project"]["own_ci"] = True
    o.build = o.build or " && ".join(c for c in (stack_command(st) for st in o.roles["stack"]) if c)
    prot = [p.strip().replace("\\", "/") for p in raw.split(",") if p.strip()]
    prot = [p if "." in p.rsplit("/", 1)[-1] or p.endswith("/") else p + "/" for p in prot]
    extra = [p for st in o.roles["stack"] for p in STACKS[st["id"]].get("protect", [])]
    extra += [p for pid in packs for p in PACKS[pid].get("protect", [])]
    o.protected = list(dict.fromkeys(prot + extra + (got["protect"] if got else []) + ALWAYS_PROTECTED))
    o.python = "python" if sys.platform.startswith("win") else "python3"

    drawn = None
    if getattr(o, "workflow", None) == "from-project":  # before the Kit's own files are there
        if o.dry_run:
            print("Dry run: the project's workflow is not read (that is an AI call); cpk_init.py redraw does it alone")
        else:
            drawn = redraw.draw(target, o.lang)
    project = gen_project_files(o)
    project[".claude/roles.yaml"] = roles_text(o.roles)
    if o.proposal:
        project["CLAUDE.md"] = claude_md_from_proposal(project["CLAUDE.md"], o.proposal)
    if got:
        rules = got["rules"] or (["The rules of this project are in `CLAUDE.md`."] if (target / "CLAUDE.md").exists() else [])
        if rules:
            rel = f"{PROJECT_RULES}/00-project.md"
            project[rel] = project[rel].split("- TODO:")[0] + "\n".join(f"- {r}" for r in rules) + "\n"
        if not o.proposal and got["project"].get("description"):
            project["CLAUDE.md"] = claude_md_from_proposal(project["CLAUDE.md"], propose.validate(
                {"project": got["project"], "claude_md": got["project"]}, target, STACKS, PACKS)[0])
    kit, seeds = gen_from_roles(o.roles)
    kit.update(gen_gates(o.roles, o.protected))
    kit[".claude/settings.json"] = gen_settings(o)
    kit[".gitattributes"] = (KIT / ".gitattributes").read_text(encoding="utf-8") if (KIT / ".gitattributes").exists() else \
        "* text=auto\n*.sh text eol=lf\n*.py text eol=lf\n"
    if getattr(o, "diff", False):
        show_diff(target, {**project, **kit})
    if got:
        show_merges(target, {**project, **kit})
        if interactive and not redraw.df.said_yes("Write all of this?") or not interactive and not o.yes:
            print(f"Nothing written outside {setup_ai.OUT}/ and {redraw.OUT}/. Run again with --yes to write it; the AI's answer is reused.")
            return
        report["asked"] = True
        use_library(target)
        make_skeletons(target, stacks, report, False)
    copy_kit(target, o.type, o.name, report, o.dry_run)
    for rel, text in project.items():
        place(target, rel, text.encode("utf-8"), report, o.dry_run, layer="project")
    for rel, text in kit.items():
        place(target, rel, text.encode("utf-8"), report, o.dry_run)
    for rel, text in seeds.items():
        if not (target / rel).exists():
            place(target, rel, text.encode("utf-8"), report, o.dry_run, layer="project")
    seed_workflow(target, getattr(o, "workflow", None) or ("docs-only" if o.type == "doc" else "standard"),
                  o.roles.get("humans", {}).get("approver", "approver"), report, o.dry_run)

    save_ledger(target, report.get("ledger", {}), o.dry_run)
    mode = " (dry run, nothing written)" if o.dry_run else ""
    print(f"Installed KOA Kit in {target}{mode}: project {o.name}, type {o.type}")
    describe(o.roles)
    print(f"  Protected paths: {', '.join(o.protected)}")
    print_report(report)
    if drawn:
        redraw.install(target, drawn, sys.modules[__name__])
    print("Next: look for 'TODO' in CLAUDE.md and .claude/rules/project/; merge any .cpk-new files;"
          " run `python tools/cpk/cpk_init.py check --target .`")


def show_merges(target: pathlib.Path, generated: dict) -> None:
    """What changes in files the project already has, line by line, before a person says yes."""
    import difflib  # noqa: PLC0415
    for rel in (*merge.ALWAYS, *merge.ASKED):
        f = target / rel
        if rel not in generated or not f.exists():
            continue
        old = f.read_bytes().decode("utf-8", errors="replace")
        new = merge.combine(rel, old, generated[rel], target)
        if new is None:
            print(f"  {rel}: cannot be merged safely; the Kit's version goes to {rel}.cpk-new")
            continue
        for line in difflib.unified_diff(old.splitlines(), new.splitlines(), f"now/{rel}", f"new/{rel}", lineterm="", n=1):
            print("  " + line)
        if rel == merge.SETTINGS and (left := merge.not_allowed(old, generated[rel])):
            print(f"  {rel}: {len(left)} commands the Kit usually allows stay as you have them (Claude Code asks): {', '.join(left[:4])}...")


def seed_workflow(target: pathlib.Path, name: str, by: str, report: dict, dry: bool) -> None:
    """A project with no delivery workflow gets one from a template, built from its own roles and gates."""
    rel = ".claude/delivery/WORKFLOW.bpmn"
    if name in ("none", "from-project") or (target / rel).exists():
        return
    sys.path.insert(0, str(KIT / "tools/delivery"))
    import delivery_flow  # noqa: PLC0415
    text = delivery_flow.template(name, target)
    place(target, rel, text.encode("utf-8"), report, dry, layer="project")
    if dry:
        return
    ver = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    place(target, f".claude/delivery/versions/{ver}.bpmn", text.encode("utf-8"), report, dry, layer="project")
    stamp = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    place(target, ".claude/delivery/APPROVALS.md", (
        "# Delivery workflow approvals\n\nWritten by tools/delivery/delivery_flow.py; a person runs `import` or `init`. "
        "Each row is a version of .claude/delivery/WORKFLOW.bpmn.\n\n| Date | Version | By | From | Note |\n|---|---|---|---|---|\n"
        f"| {stamp} | {ver} | {by} | template {name} | set up by cpk_init |\n").encode("utf-8"), report, dry, layer="project")


def warn_not_drawn(target: pathlib.Path) -> None:
    """The drawing decides who reviews, so a reviewer added to roles.yaml only does nothing until it is drawn."""
    cur = target / ".claude/delivery/WORKFLOW.bpmn"
    sys.path.insert(0, str(KIT / "tools/delivery"))
    import delivery_flow  # noqa: PLC0415
    if not delivery_flow.is_on(target):
        return
    try:
        left = delivery_flow.plan(cur, target)["stages"]["not_drawn"]
    except Exception:  # noqa: BLE001  (a broken drawing is GT-KB's and the orchestrator's to report)
        return
    if left:
        print(f"WARN not in the delivery workflow, so they will not run: {', '.join(left)}. Draw them, or start from "
              "`delivery_flow.py show-template review-board`; a person imports it.")


def merged_settings(target: pathlib.Path, roles: dict) -> str | None:
    """The current settings.json plus Bash permissions and hooks roles.yaml needs; only broad patterns no longer used go."""
    path = target / ".claude/settings.json"
    if not path.exists():
        return None
    s = json.loads(path.read_text(encoding="utf-8"))
    py = "python" if sys.platform.startswith("win") else "python3"
    allow = s.setdefault("permissions", {}).setdefault("allow", [])
    want = [f"Bash({a})" for ag in roles["agents"] for a in ag.get("allow", [])]
    want += [f"Bash({a})" for pid in roles.get("packs", []) for a in PACKS.get(pid, {}).get("allow", [])]
    if not roles.get("keep_allow"):  # the project had settings of its own: what it allows is its decision
        allow += [a for a in dict.fromkeys(want) if a not in allow]
    # Only one kind of entry is removed: broad patterns (run any code) that roles.yaml no longer needs.
    allow = [a for a in allow if roles.get("keep_allow") or a in want or not (a.startswith("Bash(") and (a[5:-1] in BROAD or a[5:-1] in OLD_BROAD))]
    s["permissions"]["allow"] = sorted(allow)
    pre = s.setdefault("hooks", {}).setdefault("PreToolUse", [])
    pdeny, phooks = pack_settings(roles, py)
    deny = s["permissions"].setdefault("deny", [])
    deny[:] = [d for d in deny if not (d in OLD_DENY and "token" in roles.get("packs", []))]
    deny += [d for d in pdeny if d not in deny]
    for h in phooks:
        script = h["hooks"][0]["command"].split("/")[-1].strip('"')
        if script not in json.dumps(pre):
            pre.append(h)
    if "enforce_roles.py" not in json.dumps(pre):
        pre.append({"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash", "hooks": [
            {"type": "command", "onFailure": "block", "command": f'{py} "$CLAUDE_PROJECT_DIR/.claude/hooks/enforce_roles.py"'}]})
    for entry in pre:
        for h in entry.get("hooks", []):
            if any(x in h.get("command", "") for x in ("enforce_roles.py", "block_protected.py")):
                h.setdefault("onFailure", "block")
    # Sub-agent runs for the progress page (tools/status/serve.py): plain files, no model call, never blocks.
    log_hook = {"type": "command", "timeout": 10, "command": f'{py} "$CLAUDE_PROJECT_DIR/.claude/hooks/log_agent.py"'}
    for ev in ("PreToolUse", "PostToolUse"):
        entries = s["hooks"].setdefault(ev, [])
        if "log_agent.py" not in json.dumps(entries):
            entries.append({"matcher": "Task|Agent", "hooks": [dict(log_hook)]})
    for k, v in pack_keys(roles).items():
        s.setdefault(k, v)
    return json.dumps(s, indent=2, ensure_ascii=False) + "\n"


PROJECT_HEADINGS = ("## Riêng dự án", "## Project-specific", "## Project rules")


def migrate_layout(target: pathlib.Path, report: dict, dry: bool) -> list[str]:
    """Kits before 0.7 kept every rule in .claude/rules/. Move them to the two layers:
    - 10-protected-paths.md is project content -> .claude/rules/project/;
    - a stack rule's project section ("Riêng dự án" / "Project-specific") -> .claude/rules/project/<same name>;
    - other old Kit rules: unchanged since the Kit wrote them -> removed (apply writes the new ones in kit/);
      edited -> moved to .claude/rules/project/<name>-old.md so no line is lost. Every old file is backed up first."""
    rules = target / ".claude/rules"
    if not rules.is_dir():
        return []
    book = report.setdefault("ledger", ledger(target))
    moved = []
    old = [p for p in sorted(rules.glob("*.md"))
           if p.name in ("00-core.md", "10-protected-paths.md", "15-clean-code.md")
           or p.name.startswith(("stack-", "pack-"))]
    for p in old:
        rel = p.relative_to(target).as_posix()
        text = p.read_text(encoding="utf-8")
        backup(target, rel, report, dry)
        dest = None
        if p.name == "10-protected-paths.md":
            dest, body = f"{PROJECT_RULES}/{p.name}", text
        elif p.name.startswith("stack-"):
            head = next((h for h in PROJECT_HEADINGS if h in text), None)
            own = text.split(head, 1)[1].strip() if head else ""
            own_lines = [l for l in own.splitlines() if l.strip() and l.strip() not in ("- TODO", "- TODO:")]
            if own_lines:
                fm = text.split("---\n", 2)
                fm_text = f"---\n{fm[1]}---\n" if text.startswith("---\n") and len(fm) > 2 else ""
                dest = f"{PROJECT_RULES}/{p.name}"
                body = (fm_text + f"# Project rules for {p.stem[6:]}\n\n<!-- Project layer: moved from {rel} by "
                        f"cpk_init upgrade on {TODAY}. The Kit never overwrites this file. -->\n\n" + "\n".join(own_lines) + "\n")
        elif p.name != "00-core.md" and rel not in book:
            dest = None  # no record of what the Kit wrote: the backup keeps it; the new Kit rule replaces it
            moved.append(f"{rel} -> removed (Kit rule, now in {KIT_RULES}/; if you had edited it, compare with "
                         f".cpk/backup/{TODAY}/{rel})")
            if not dry:
                p.unlink()
            continue
        elif book.get(rel) != sha(text.encode("utf-8")):
            dest, body = f"{PROJECT_RULES}/{p.stem}-old.md", (
                f"<!-- Project layer: your edited copy of the old Kit rule {rel}, moved by cpk_init upgrade on {TODAY}.\n"
                "     Keep only your own lines; the Kit's rules are now in .claude/rules/kit/. -->\n" + text)
        if dest and not (target / dest).exists():
            if not dry:
                (target / dest).parent.mkdir(parents=True, exist_ok=True)
                (target / dest).write_text(body, encoding="utf-8")
            moved.append(f"{rel} -> {dest}")
        elif not dest:
            moved.append(f"{rel} -> removed (unchanged Kit rule, now in {KIT_RULES}/)")
        else:
            moved.append(f"{rel} -> removed ({dest} already exists; old copy in .cpk/backup/{TODAY}/)")
        if not dry:
            p.unlink()
        book.pop(rel, None)
    return moved


def workflow_reviewer(ids: list[str]) -> dict:
    """The read-only role tools/delivery/propose.py calls once per proposed delivery workflow."""
    return {"name": "workflow-reviewer",
            "description": "Reviews a delivery workflow drawing before a person proposes it; read-only, no Bash.",
            "stacks": list(ids), "write": [], "tools": list(READ_ONLY_TOOLS), "model": "sonnet", "effort": "medium",
            "max_turns": 8, "allow": [], "read_only": True}


def do_apply(o):
    """Regenerate the Kit layer from .claude/roles.yaml; add stacks newly found in the repo. Project files untouched."""
    target = pathlib.Path(o.target).resolve()
    path = target / ".claude/roles.yaml"
    if not path.exists():
        sys.exit("No .claude/roles.yaml yet: run init (or start) first")
    use_library(target)
    roles = load_roles(path)
    wrong = reviewers.problems(roles)
    if wrong:
        sys.exit("roles.yaml has wrong review settings, nothing written:\n- " + "\n- ".join(wrong))
    reviewers.fill_defaults(roles, READ_ONLY_TOOLS)
    report = getattr(o, "report", None) or new_report()
    changed = []
    roles["project"].setdefault("lang", "en")
    if o.add_pack:
        for pid in parse_packs(o.add_pack):
            if pid not in roles.setdefault("packs", []):
                roles["packs"].append(pid)
                pa = pack_agent(pid, [s["id"] for s in roles["stack"]])
                if pa and roles.get("models", {}).get("profile") in models.PROFILES:
                    models.apply_profile([pa], roles["models"]["profile"])
                if pa and pa["name"] not in {a["name"] for a in roles["agents"]}:
                    roles["agents"].append(pa)
                changed.append(f"pack {pid}")
    if "workflow-reviewer" not in {a["name"] for a in roles["agents"]}:  # added in 0.8: older projects get it here
        wr = workflow_reviewer([s["id"] for s in roles["stack"]])
        if roles.get("models", {}).get("profile") in models.PROFILES:
            models.apply_profile([wr], roles["models"]["profile"])
        roles["agents"].append(wr)
        changed.append("role workflow-reviewer")
    if not o.no_detect:
        found = [d for d in detect_stacks(target) if f"{d['id']}:{d['root']}" not in roles["project"].get("left_out", [])]
        make_skeletons(target, [f for f in found if f["id"] not in {s["id"] for s in roles["stack"]}], report, o.dry_run)
        changed += [f"stack {x}" for x in add_detected(roles, found)]
    narrowed = narrow_allows(roles)
    if narrowed:
        changed.append("narrowed allowed commands (removed " + ", ".join(sorted(narrowed)) + ")")
    before = json.dumps(roles, sort_keys=True)
    apply_pack_defaults(roles)
    roles.setdefault("sandbox", {"enabled": roles["project"].get("type", "code") == "code",
                                 "allowed_domains": sorted({d for st in roles["stack"] for d in STACKS.get(st["id"], {}).get("sandbox_domains", [])})})
    if json.dumps(roles, sort_keys=True) != before and not changed:
        changed.append("pack default limits")
    unknown = [s["id"] for s in roles["stack"] if s["id"] not in STACKS]
    if unknown:
        sys.exit(f"roles.yaml has stacks not in the library: {', '.join(unknown)}. Add them with /cpk-stack.")
    if changed:
        if roles_is_json(path):
            if not o.dry_run:
                path.write_text(roles_text(roles), encoding="utf-8")
            print("Added to roles.yaml: " + ", ".join(changed))
        else:
            place(target, ".claude/roles.yaml", roles_text(roles).encode("utf-8"), report, o.dry_run, layer="project")
            print("roles.yaml is plain YAML, so it is not edited in place; the version with " + ", ".join(changed) + " is in .cpk-new")
    # Protected paths only grow: add straight to protected-paths.txt.
    pp = target / ".claude/protected-paths.txt"
    prot = [l.strip() for l in pp.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")] if pp.exists() else []
    add = [p for st in roles["stack"] for p in STACKS[st["id"]].get("protect", [])]
    add += [p for pid in roles.get("packs", []) for p in PACKS.get(pid, {}).get("protect", [])]
    add = [p for p in dict.fromkeys(add + ALWAYS_PROTECTED) if p not in prot]
    if add and pp.exists() and not o.dry_run:
        pp.write_text(pp.read_text(encoding="utf-8").rstrip("\n") + "\n" + "\n".join(add) + "\n", encoding="utf-8")
        print("Added protected paths: " + ", ".join(add))
    prot += add
    files, seeds = gen_from_roles(roles)
    files.update(gen_gates(roles, prot))
    st = merged_settings(target, roles)
    if st:
        files[".claude/settings.json"] = st
    for rel, text in files.items():
        place(target, rel, text.encode("utf-8"), report, o.dry_run)
    for rel, text in seeds.items():
        if not (target / rel).exists():
            place(target, rel, text.encode("utf-8"), report, o.dry_run, layer="project")
    # Only when this Kit brings the delivery workflow for the first time: a missing one was removed or not wanted.
    if "tools/delivery/delivery_flow.py" not in ledger(target) and (KIT / "tools/delivery/delivery_flow.py").exists():
        seed_workflow(target, "docs-only" if roles["project"].get("type") == "doc" else "standard",
                      roles.get("humans", {}).get("approver", "approver"), report, o.dry_run)
    save_ledger(target, report.get("ledger", {}), o.dry_run)
    print(f"Generated from roles.yaml{' (dry run)' if o.dry_run else ''}:")
    describe(roles)
    warn_not_drawn(target)
    print_report(report)


def do_upgrade(o):
    """Take this Kit's version: replace the Kit layer (tools, hooks, skills, Kit rules, agents, gates, CI), move rules of
    an older layout into the two layers, keep every project file."""
    target = pathlib.Path(o.target).resolve()
    if not (target / ".claude/roles.yaml").exists():
        sys.exit("No .claude/roles.yaml: this repo has no Kit yet; run start or init")
    if target == KIT:
        sys.exit("Run upgrade from the new Kit against the project, not inside the Kit itself.")
    roles = load_roles(target / ".claude/roles.yaml")
    old = json.loads((target / ".cpk/kit.json").read_text(encoding="utf-8")).get("kit_version", "?") \
        if (target / ".cpk/kit.json").exists() else "?"
    print(f"Upgrading the Kit in {target}: {old} -> {KIT_VERSION}{' (dry run)' if o.dry_run else ''}")
    report = new_report()
    if not ledger(target):
        # Installed before the Kit kept a ledger (or the ledger was deleted): files at the Kit's own paths are taken as
        # the Kit's. Each one that differs is saved in .cpk/backup/ before it is replaced, so nothing is lost.
        report["adopt"] = True
        print("  No record of what the Kit wrote before: Kit files that differ are backed up in .cpk/backup/, then replaced")
    moved = migrate_layout(target, report, o.dry_run)
    for m in moved:
        print(f"  Moved rule: {m}")
    use_library(target)
    copy_kit(target, roles["project"].get("type", "code"), roles["project"]["name"], report, o.dry_run)
    o.report, o.add_pack, o.no_detect = report, None, True
    do_apply(o)


def old_layout(target: pathlib.Path) -> bool:
    rules = target / ".claude/rules"
    return rules.is_dir() and ((rules / "00-core.md").exists() or bool(list(rules.glob("stack-*.md"))))


def do_check(o):
    target = pathlib.Path(o.target).resolve()
    use_library(target)
    kind = o.type or ("code" if (target / "tools/orchestrator").exists() or (target / "src").exists() else "doc")
    need = REQUIRED["all"] + (REQUIRED["code"] if kind == "code" else [])
    missing = [r for r in need if not (target / r).exists()]
    notes = []
    cm = target / "CLAUDE.md"
    alt = target / ".claude/CLAUDE.md"
    if not cm.exists() and alt.exists():
        missing = [m for m in missing if m != "CLAUDE.md"]
        cm = alt
    if old_layout(target):
        notes.append("rules use the layout before Kit 0.7 (all in .claude/rules/): run `cpk_init.py upgrade --target .` "
                     "to split them into .claude/rules/kit/ and .claude/rules/project/")
        missing = [m for m in missing if m not in (f"{KIT_RULES}/00-core.md", f"{PROJECT_RULES}/10-protected-paths.md")]
    if cm.exists():
        n = len(cm.read_text(encoding="utf-8", errors="replace").splitlines())
        if n > 200:
            notes.append(f"{cm.relative_to(target)} has {n} lines, keep it under 200: move detail to .claude/rules/project/ or a skill")
    if (target / ".claude/.mcp.json").exists():
        notes.append(".mcp.json is inside .claude/: it must be at the repo root")
    for old in ("RULES.md", "rules.md"):
        if (target / old).exists():
            notes.append(f"{old} at the root: better as files in .claude/rules/project/")
    st = target / ".claude/settings.json"
    if st.exists():
        try:
            s = json.loads(st.read_text(encoding="utf-8"))
            if not s.get("permissions", {}).get("deny"):
                notes.append("settings.json has no permissions.deny for protected paths")
            hooks = s.get("hooks", {})
            broad = [a for a in s.get("permissions", {}).get("allow", []) if a.startswith("Bash(") and a[5:-1] in BROAD]
            if broad:
                notes.append("settings.json allows commands that run any code: " + ", ".join(broad) + " (narrow them to exact commands)")
            if "enforce_roles.py" not in json.dumps(hooks.get("PreToolUse", [])):
                notes.append("settings.json does not attach the enforce_roles.py hook: roles are not kept in their write scope")
            for ev in ("PreToolUse", "Stop"):
                if ev not in hooks:
                    notes.append(f"settings.json has no {ev} hook (protected paths / gates when a session stops)")
        except json.JSONDecodeError as e:
            notes.append(f"settings.json cannot be read: {e}")
    pp = target / ".claude/protected-paths.txt"
    if pp.exists() and not [l for l in pp.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]:
        notes.append(".claude/protected-paths.txt is empty")
    todo_files = [str(p.relative_to(target)) for p in (target / "CLAUDE.md", target / "gates/gates.yaml")
                  if p.exists() and "TODO" in p.read_text(encoding="utf-8", errors="replace")]
    if todo_files:
        notes.append("TODO left in: " + ", ".join(todo_files))
    rp = target / ".claude/roles.yaml"
    if rp.exists():
        try:
            roles = load_roles(rp)
            if roles.get("humans", {}).get("approver") in (None, "", "the approver"):
                notes.append("roles.yaml humans.approver is not set to a person: set it, then run apply")
            notes += [f"roles.yaml review settings: {p}" for p in reviewers.problems(roles)]
            for ag in roles.get("agents", []):
                if not (target / f".claude/agents/{ag['name']}.md").exists():
                    missing.append(f".claude/agents/{ag['name']}.md (role in roles.yaml)")
            for stk in roles.get("stack", []):
                if not old_layout(target) and not (target / f"{KIT_RULES}/{rule_name(roles, stk)}").exists():
                    missing.append(f"{KIT_RULES}/{rule_name(roles, stk)} (stack in roles.yaml; run apply)")
                if STACKS.get(stk["id"], {}).get("skeleton"):
                    notes.append(f"stack {stk['name']} is only a skeleton: run /cpk-stack to write its commands and rules")
                elif stk["id"] not in STACKS:
                    notes.append(f"stack {stk['id']} is not in the library: add it with /cpk-stack")
            for pid in roles.get("packs", []):
                if not old_layout(target) and not (target / f"{KIT_RULES}/pack-{pid}.md").exists() and PACKS.get(pid, {}).get("rules"):
                    missing.append(f"{KIT_RULES}/pack-{pid}.md (pack in roles.yaml; run apply)")
            have = {stk["id"] for stk in roles.get("stack", [])}
            js = {"node", "typescript-react"}
            js_roots = {stk["root"] for stk in roles.get("stack", []) if stk["id"] in js}
            new = [f"{d['id']}:{d['root']}" for d in detect_stacks(target) if d["id"] not in have and d["id"] != "docs"
                   and f"{d['id']}:{d['root']}" not in roles["project"].get("left_out", [])
                   and not (d["id"] in js and d["root"] in js_roots)]
            if new:
                notes.append("the repo has stacks not in roles.yaml: " + ", ".join(new) + " (run apply to add them)")
            cl = shutil.which("claude")
            if cl:
                v = subprocess.run([cl, "--version"], capture_output=True, text=True).stdout
                m = re.search(r"(\d+)\.(\d+)\.(\d+)", v)
                if not m or tuple(int(x) for x in m.groups()) < (2, 1, 295):
                    missing.append(f"Claude Code 2.1.295 or newer (found {v.strip() or 'unknown'}): older versions ignore the hooks' onFailure; run claude update")
            else:
                notes.append("no `claude` command on this machine")
            if sys.platform.startswith("win"):
                gb = [c for c in [shutil.which("bash") or "", r"C:\Program Files\Git\bin\bash.exe"]
                      if c and pathlib.Path(c).exists() and "system32" not in c.lower()]
                if not gb:
                    missing.append("Git Bash (install Git for Windows): gates, hooks and the orchestrator need Git's bash, not WSL's")
            if roles.get("sandbox", {}).get("enabled"):
                if sys.platform.startswith("win"):
                    notes.append("sandbox is on in roles.yaml but Windows has no sandbox: run the orchestrator in WSL2")
                elif sys.platform.startswith("linux") and not (shutil.which("bwrap") and shutil.which("socat")):
                    notes.append("the sandbox needs bubblewrap and socat on Linux and WSL2 (apt install bubblewrap socat); without them unattended runs stop at once")
            if roles.get("stack"):
                tools = tool_status(roles)
                if tools:
                    notes.append("tools for the gates are not installed here (they record NOT_RUN): " + ", ".join(tools))
        except Exception as e:  # noqa: BLE001
            notes.append(f".claude/roles.yaml cannot be read: {e}")
    if not (target / "kb/knowledge.json").exists():
        notes.append("kb/ has no knowledge yet: run `cpk_init.py start` or the skill /cpk-kb")
    leftovers = sorted(p.relative_to(target).as_posix() for p in target.rglob("*.cpk-new"))
    try:
        written = json.loads((target / ".cpk/generated.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        written = {}
    for f in (x.removesuffix(".cpk-new") for x in leftovers):
        if f.startswith("tools/") and f.endswith(".py") and f not in written:
            missing.append(f"{f}: the project has a file of its own at this path, so the Kit's program that needs it cannot run; "
                           f"move the project's file, then run upgrade")
    if leftovers:
        notes.append(f"{len(leftovers)} .cpk-new file(s) not merged: " + ", ".join(leftovers[:5]))

    print(f"Checked {target} (type {kind}): {len(need) - len(missing)}/{len(need)} required files present")
    for m in missing:
        print(f"  MISSING  {m}")
    for n in notes:
        print(f"  FIX      {n}")
    if not missing and not notes:
        print("  All good.")
    if missing:
        print(f"Add what is missing without overwriting project files: python {pathlib.Path(__file__)} upgrade --target {o.target}")
    sys.exit(1 if missing else 0)


def do_adopt(o):
    """Accept a stack draft written by /cpk-stack (approved by the approver) into the project's or the user's library."""
    src = pathlib.Path(o.src).resolve()
    data = read_data(src / "stack.yaml")
    if data.get("skeleton"):
        sys.exit("stack.yaml still has \"skeleton\": true; finish it first")
    for k in ("name", "detect", "globs", "commands", "role"):
        if k not in data:
            sys.exit(f"stack.yaml is missing {k}")
    if not (src / "rules.md").exists():
        sys.exit("rules.md is missing")
    base = pathlib.Path("~/.cpk").expanduser() if o.user else pathlib.Path(o.target).resolve() / ".cpk"
    dest = base / "stacks" / src.name
    dest.mkdir(parents=True, exist_ok=True)
    for f in ("stack.yaml", "rules.md"):
        (dest / f).write_text((src / f).read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Added stack {src.name} to {dest}. Run apply to regenerate roles, rules and gates.")


def do_library(o):
    """List stacks and packs in the library with the library each comes from."""
    use_library(pathlib.Path(o.target).resolve())
    print("Libraries (first wins): " + ", ".join(str(d) for d in library_dirs(pathlib.Path(o.target).resolve())))
    for sid, st in sorted(STACKS.items()):
        starter = " [starter code]" if (pathlib.Path(st.get("dir", "")) / "scaffold").is_dir() else ""
        print(f"  stack {sid:18} {st['name']}{' [skeleton]' if st.get('skeleton') else ''}{starter}  <- {st.get('origin')}")
    for pid, p in sorted(PACKS.items()):
        g = p.get("gate", {}).get("name", "rules only")
        print(f"  pack  {pid:18} {p['name']} ({g})  <- {p.get('origin')}")


def do_audit(o):
    import agent_audit  # noqa: PLC0415
    agent_audit.run(pathlib.Path(o.target).resolve(), since=o.since, min_runs=o.min_runs, write_open=not o.no_open)


def do_start(o):
    import start  # noqa: PLC0415
    start.run(o, sys.modules[__name__])


def main():
    ap = argparse.ArgumentParser(description="Install, upgrade or check KOA Kit in a repo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help="AI-guided setup: knowledge from documents (and code), stack, starter code, plan")
    s.add_argument("--target", default=".")
    s.add_argument("--docs", action="append", default=[], help="folder of source documents (repeatable); default: found in the repo")
    s.add_argument("--stack", help='override the stack choice, e.g. "python:backend,typescript-react:frontend"')
    s.add_argument("--approver", help="person who approves; default: git user.name")
    s.add_argument("--lang", choices=sorted(LANGS), default=None, help="language for people (default en)")
    s.add_argument("--preview", action="store_true", help="convert documents and ask Claude, show the result; write nothing else")
    s.add_argument("--yes", action="store_true", help="apply without asking (after a preview, reuses its answers)")
    s.add_argument("--fresh", action="store_true", help="ask Claude again instead of reusing .cpk/start/ answers")
    s.add_argument("--plan", action="store_true", help="existing projects: also draft a plan and first tasks")
    s.add_argument("--no-plan", action="store_true", help="new projects: skip the plan")
    s.add_argument("--generator", action="store_true", help="use the stack's official generator (downloads packages) instead of the offline starter")
    s.add_argument("--models", choices=sorted(models.PROFILES), help="model per role: save, balanced (default) or quality")
    s.add_argument("--budget", type=float, default=3.0, help="USD cap for each Claude call (default 3)")
    rd = sub.add_parser("redraw", help="draw the workflow a project already has (one read-only AI call); works before the Kit is installed")
    rd.add_argument("--target", default=".")
    rd.add_argument("--lang", choices=sorted(LANGS), default="en", help="language of the questions and conditions")
    rd.add_argument("--budget", type=float, default=3.0, help="USD cap for the AI call (default 3)")
    rd.add_argument("--fresh", action="store_true", help="ask again instead of using .cpk/redraw/answer.json")
    i = sub.add_parser("init", help="install the Kit; never overwrites project files")
    i.add_argument("--target", required=True)
    i.add_argument("--name")
    i.add_argument("--type", choices=["code", "doc"])
    i.add_argument("--protected", help="protected paths, comma-separated")
    i.add_argument("--build", help="GT-BUILD command replacing the one built from the stacks")
    i.add_argument("--measure", help="measure command (code only)")
    i.add_argument("--stack", help='tech stacks, e.g. "python:backend,typescript-react:frontend"; empty = detect')
    i.add_argument("--packs", help='quality packs, e.g. "security,performance"; empty = defaults for the project type')
    i.add_argument("--approver", help="person who approves and receives reports (default: git user.name)")
    i.add_argument("--lang", choices=sorted(LANGS), help="language for people (default en)")
    i.add_argument("--sandbox", action="store_true", help="turn the sandbox on (macOS, Linux, WSL2)")
    i.add_argument("--models", choices=sorted(models.PROFILES), help="model per role: save, balanced (default) or quality")
    for x in (s, i):
        x.add_argument("--workflow", choices=WORKFLOWS, help="delivery workflow template when the project has none "
                       "(default: standard; docs-only for doc projects); from-project: drawn from the project's own agents and scripts; none: do not use one")
    i.add_argument("--ai", action="store_true", help="one read-only AI call fills in the project's commands, rules, reasons and workflow; "
                   "shows the result first, --yes writes it")
    i.add_argument("--budget", type=float, default=3.0, help="USD cap for the AI call (default 3)")
    i.add_argument("--fresh", action="store_true", help="ask the AI again instead of using .cpk/setup/answer.json")
    i.add_argument("--yes", action="store_true", help="do not ask, use defaults")
    i.add_argument("--dry-run", action="store_true", help="list only, write nothing")
    i.add_argument("--from-proposal", help="use Claude's proposal (cpk_init.py propose), e.g. .cpk/proposal.json")
    i.add_argument("--diff", action="store_true", help="print the diff of changed files and the new CLAUDE.md, roles.yaml")
    pr = sub.add_parser("propose", help="scan the repo, Claude (read-only) proposes a configuration; writes no project file")
    pr.add_argument("--target", default=".")
    pr.add_argument("--out", help="where to save the proposal (default <target>/.cpk/proposal.json)")
    pr.add_argument("--scan-only", action="store_true", help="print the scan only, do not call Claude")
    c = sub.add_parser("check", help="list what the Kit is missing")
    c.add_argument("--target", default=".")
    c.add_argument("--type", choices=["code", "doc"])
    a = sub.add_parser("apply", help="regenerate the Kit layer from .claude/roles.yaml; add new stacks found in the repo")
    a.add_argument("--target", default=".")
    a.add_argument("--add-pack", help="turn on another pack, e.g. pentest")
    a.add_argument("--no-detect", action="store_true", help="do not look for new stacks")
    a.add_argument("--dry-run", action="store_true")
    u = sub.add_parser("upgrade", help="take this Kit's version: replace the Kit layer, keep the project layer")
    u.add_argument("--target", default=".")
    u.add_argument("--dry-run", action="store_true")
    ad = sub.add_parser("adopt-stack", help="accept a stack draft (from /cpk-stack) into .cpk/ or ~/.cpk/")
    ad.add_argument("src", help="draft folder, e.g. stacks-draft/rust")
    ad.add_argument("--target", default=".")
    ad.add_argument("--user", action="store_true", help="write to ~/.cpk/ to use it in every project")
    md = sub.add_parser("models", help="show the model per role; change it with --profile or --set, then --yes")
    md.add_argument("--target", default=".")
    md.add_argument("--profile", choices=sorted(models.PROFILES), help="apply a profile to every role")
    md.add_argument("--set", action="append", help="one role, e.g. coder=haiku:low (repeatable); kept by later profiles")
    md.add_argument("--by", help="who confirms (default: the approver)")
    md.add_argument("--yes", action="store_true", help="write roles.yaml and regenerate the agents")
    au = sub.add_parser("audit", help="agent audit: cost, retries and gate fails per role; suggestions to OPEN.md")
    au.add_argument("--target", default=".")
    au.add_argument("--since", help="only runs on or after this date (YYYY-MM-DD)")
    au.add_argument("--min-runs", type=int, default=5, help="runs a role needs before the audit suggests a change")
    au.add_argument("--no-open", action="store_true", help="write the report only, not the OPEN.md rows")
    lb = sub.add_parser("library", help="list the stacks and packs in the library")
    lb.add_argument("--target", default=".")
    o = ap.parse_args()
    {"init": do_init, "check": do_check, "apply": do_apply, "upgrade": do_upgrade, "adopt-stack": do_adopt,
     "library": do_library, "propose": do_propose, "redraw": do_redraw, "start": do_start,
     "models": lambda o: models.do_models(o, sys.modules[__name__]), "audit": do_audit}[o.cmd](o)


if __name__ == "__main__":
    main()
