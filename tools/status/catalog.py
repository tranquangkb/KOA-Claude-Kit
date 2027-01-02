"""What the project's gates and CI are, read from the files that run them, for the progress page.

gates/run_gates.sh gives the order, the commands per stack and when a gate runs (every run, a full run, or only when
a task asks); gates/gates.yaml gives what each gate checks and whether CI runs it; tools/orchestrator/run_task.py names
the gates the orchestrator handles itself; .github/workflows/ci.yml gives the CI jobs, their steps, the gates each job
runs and its artifact; gates/koa-gate-map.yaml gives the KOA gate each Kit gate stands for. Read-only, no YAML library:
these files are written by cpk_init, so their shape is known. Anything not found is left out, never guessed.
"""

from __future__ import annotations

import json
import pathlib
import re
import shlex

STACK = re.compile(r"^for_stack\s+([\w-]+)\s*&&\s*")
OUT_FILE = re.compile(r'(?:"?\$OUT"?|evidence/\$\{TASK[^}]*\})/([\w.-]+)')
ORCH_TEXT = {  # what the orchestrator's own gates check, when gates.yaml does not say
    "GT-IN": "the task brief is approved and has the 7 COMPACT_V3 fields",
    "GT-SCOPE": "every file the task branch changes is inside the role's write scope and outside the protected paths",
    "GT-REVIEW": "the reviewer agent (read-only session) passes the change; security-reviewer too for sensitive files, and the reviewers roles.yaml declares",
    "GT-HUMAN": "a person approves before the merge",
}
ORCH_OUT = {"GT-IN": [], "GT-SCOPE": ["evidence/{task}/summary.md"], "GT-REVIEW": ["evidence/{task}/review.json"],
            "GT-HUMAN": ["OPEN.md", "DECISIONS.md"]}
MODE_TEXT = {"every": "every run", "full": "full run only (skipped with --quick unless the task requires it)",
             "task": "only when a task requires it (or --all)"}


def _read(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def _unquote(v: str):
    v = v.strip()
    if not v:
        return ""
    if v[0] in "[\"":
        try:
            return json.loads(v)
        except ValueError:
            return v.strip('"')
    return v


def gates_yaml(root: pathlib.Path) -> dict:
    """gates/gates.yaml as {gate: {what, check, run: [..], when, ci, who}}."""
    out: dict = {}
    cur = key = None
    for line in _read(root / "gates/gates.yaml").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^(GT-[A-Z0-9-]+):\s*$", line)
        if m:
            cur = out.setdefault(m.group(1), {})
            key = None
            continue
        if cur is None:
            continue
        m = re.match(r"^\s{2}(\w+):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2)
            cur[key] = _unquote(val) if val else []
            continue
        m = re.match(r"^\s{4}-\s*(.*)$", line)
        if m and key and isinstance(cur.get(key), list):
            cur[key].append(_unquote(m.group(1)))
    return out


def run_gates(root: pathlib.Path) -> list[dict]:
    """The gates run_gates.sh runs, in its order: name, mode, commands [{stack, command}]."""
    gates = []
    for line in _read(root / "gates/run_gates.sh").splitlines():
        m = re.match(r"^if selected (GT-[A-Z0-9-]+); then (.*)$", line)
        if not m:
            continue
        name, rest = m.groups()
        i = rest.find(f"run {name} ")
        cmds = []
        if i >= 0:
            lex = shlex.shlex(rest[i + len(name) + 5:], posix=True, punctuation_chars=";")
            lex.whitespace_split = True
            try:
                for tok in lex:
                    if tok == ";":
                        break
                    cmds.append(tok)
            except ValueError:
                cmds = []
        mode = "full" if re.search(r'"\$QUICK" -eq 0 \] \|\| wanted', rest) else "task" if re.search(r"\bif wanted\b", rest) else "every"
        commands = []
        for c in cmds:
            s = STACK.match(c)
            commands.append({"stack": s.group(1) if s else "", "command": STACK.sub("", c, count=1)})
        gates.append({"name": name, "mode": mode, "commands": commands})
    return gates


def orchestrator_gates(root: pathlib.Path) -> list[str]:
    m = re.search(r"^ORCH_GATES\s*=\s*\{([^}]*)\}", _read(root / "tools/orchestrator/run_task.py"), re.M)
    return re.findall(r'"(GT-[A-Z0-9-]+)"', m.group(1)) if m else []


def _step_name(step: dict) -> str:
    """The name GitHub shows for a step: its name, else 'Run <first line of run>' or 'Run <action>'."""
    if step.get("name"):
        return step["name"]
    if step.get("run"):
        return "Run " + step["run"].strip().splitlines()[0]
    if step.get("uses"):
        return "Run " + step["uses"]
    return ""


def ci_workflow(root: pathlib.Path) -> dict:
    """The CI workflow: its name, and each job with needs, condition, matrix, timeout, steps, gates and artifact."""
    text = _read(root / ".github/workflows/ci.yml")
    if not text:
        return {"file": "", "name": "", "jobs": []}
    name = next((m.group(1).strip().strip('"') for m in [re.search(r"^name:\s*(.+)$", text, re.M)] if m), "")
    jobs: list[dict] = []
    job = step = None
    in_jobs = in_steps = in_with = in_run = False
    run_indent = 0
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        ind = len(line) - len(line.lstrip())
        if in_run and ind > run_indent:
            step["run"] += line.strip() + "\n"
            continue
        in_run = False
        if re.match(r"^jobs:\s*$", line):
            in_jobs = True
            continue
        if not in_jobs:
            continue
        if ind == 0:
            in_jobs = False
            continue
        m = re.match(r"^  ([\w-]+):\s*$", line)
        if m:
            job = {"id": m.group(1), "needs": [], "if": "", "matrix": [], "timeout": None, "steps": [], "gates": [],
                   "artifact": "", "stack_only": False}
            jobs.append(job)
            in_steps = in_with = False
            continue
        if job is None:
            continue
        s = line.strip()
        if ind == 4:
            in_steps = s == "steps:"
            m = re.match(r"^needs:\s*(.+)$", s)
            if m:
                job["needs"] = [x.strip() for x in m.group(1).strip("[]").split(",") if x.strip()]
            m = re.match(r"^if:\s*(.+)$", s)
            if m:
                job["if"] = m.group(1).strip()
            m = re.match(r"^timeout-minutes:\s*(\d+)", s)
            if m:
                job["timeout"] = int(m.group(1))
            continue
        m = re.match(r"^(\w+):\s*\$\{\{\s*fromJSON\(needs\.(\w+)\.outputs\.(\w+)\)\s*\}\}$", s)
        if m:
            job["matrix"] = [m.group(1), f"{m.group(2)}.{m.group(3)}"]
            continue
        if not in_steps:
            continue
        m = re.match(r"^- (\w[\w-]*):\s*(.*)$", s)
        if m and ind == 6:
            step = {"name": "", "uses": "", "run": "", "if": "", "with": {}}
            job["steps"].append(step)
            in_with = False
            s = f"{m.group(1)}: {m.group(2)}"
        if step is None:
            continue
        m = re.match(r"^(name|uses|if|run):\s*(.*)$", s)
        if m and ind <= 8:
            k, v = m.group(1), m.group(2).strip()
            in_with = False
            if k == "run":
                step["run"] = "" if v == "|" else v.strip('"') + "\n"
                in_run, run_indent = v == "|", ind
                continue
            step[k] = v.split(" #")[0].strip().strip('"')
            continue
        if s == "with:":
            in_with = True
            continue
        m = re.match(r"^([\w-]+):\s*(.*)$", s)
        if m and in_with:
            step["with"][m.group(1)] = m.group(2).strip().strip('"')
    for j in jobs:
        for st in j["steps"]:
            st["display"] = _step_name(st)
            only = re.search(r"--only\s+([\w,-]+)", st["run"])
            if only:
                j["gates"] += [g for g in only.group(1).split(",") if g not in j["gates"]]
            stacks = re.search(r"--stacks\s+(\S+)", st["run"])
            if stacks:
                j["stacks"] = "each changed stack" if "${{" in stacks.group(1) else stacks.group(1)
            if "upload-artifact" in st["uses"] and st["with"].get("name"):
                j["artifact"] = re.sub(r"\$\{\{\s*matrix\.(\w+)\s*\}\}", r"<\1>", st["with"]["name"])
            st.pop("with", None)
    return {"file": ".github/workflows/ci.yml", "name": name, "jobs": jobs}


def koa_map(root: pathlib.Path) -> dict:
    """Kit gate -> [KOA gate code and name] from gates/koa-gate-map.yaml."""
    out: dict = {}
    for m in re.finditer(r'^\s+(G\d+):\s*\{\s*koa:\s*"([^"]+)",\s*cpk:\s*([\w-]+)', _read(root / "gates/koa-gate-map.yaml"), re.M):
        out.setdefault(m.group(3), []).append(f"{m.group(1)} {m.group(2)}")
    return out


def protected(root: pathlib.Path) -> list[str]:
    return [x.strip() for x in _read(root / ".claude/protected-paths.txt").splitlines() if x.strip() and not x.startswith("#")]


def program_of(cmd: str) -> list[str]:
    """The programs a command runs, in order (for a command chained with &&)."""
    out = []
    for part in re.split(r"&&|\|\||;", cmd):
        words = [w for w in part.strip().split() if w not in ("!", "then", "else", "elif", "if", "fi")]
        if not words or words[0] in ("need", "need_py", "for_stack", "grep", "[", "echo", "test", "exit"):
            continue
        w = words[0].strip('"')
        if re.search(r"(python3?|\$\{PYTHON[^}]*\}|py|npx|uvx?|poetry|pnpm|npm|yarn|bash|sh)$", w):
            rest = [x for x in words[1:] if not x.startswith("-") and x not in ("run", "exec")]
            w = rest[0] if rest else w
        name = re.sub(r"\.py$", "", pathlib.PurePosixPath(w).name.split("@")[0])
        if re.match(r"^[\w.-]+$", name) and name not in out:
            out.append(name)
    return out


def catalog(root: pathlib.Path) -> dict:
    """Every gate in the order the machine runs it, then the orchestrator's; each with what it checks, where and when
    it runs, its commands per stack, the files it writes and its KOA gate; and the CI workflow."""
    yml, koa, ci = gates_yaml(root), koa_map(root), ci_workflow(root)
    in_ci = {g: [j["id"] for j in ci["jobs"] if g in j["gates"]] for g in yml}
    gates = []
    for i, g in enumerate(run_gates(root)):
        y = yml.get(g["name"], {})
        outs = ["evidence/{task}/{stamp}.log", "evidence/{task}/summary.md"]
        for c in g["commands"]:
            c["programs"] = program_of(c["command"])
            outs += [f"evidence/{{task}}/{f}" for f in OUT_FILE.findall(c["command"]) if f"evidence/{{task}}/{f}" not in outs]
        gates.append({"name": g["name"], "order": i + 1, "by": "run_gates.sh", "what": y.get("what") or (y["run"] if isinstance(y.get("run"), str) else "") or y.get("check", ""),
                      "mode": g["mode"], "when": MODE_TEXT[g["mode"]], "ci": in_ci.get(g["name"]) or [],
                      "ci_flag": str(y.get("ci", "")), "commands": g["commands"], "outputs": outs,
                      "koa": koa.get(g["name"], []),
                      "protected": protected(root) if g["name"] == "GT-GUARD" else []})
    for name in orchestrator_gates(root):
        y = yml.get(name, {})
        who = y.get("who", "")
        gates.append({"name": name, "order": len(gates) + 1, "by": "orchestrator", "what": y.get("check") or ORCH_TEXT.get(name, ""),
                      "mode": "orchestrator", "when": {"GT-IN": "before the coder starts", "GT-SCOPE": "after the coder, before the gates",
                                                        "GT-REVIEW": "after the gates pass", "GT-HUMAN": "before the merge, when the task or workflow asks"}.get(name, "run_task.py"),
                      "ci": [], "ci_flag": "no", "who": who if isinstance(who, str) else "",
                      "approves": y.get("when") if isinstance(y.get("when"), list) else [],
                      "commands": [], "outputs": ORCH_OUT.get(name, []), "koa": koa.get(name, []), "protected": []})
    return {"gates": gates, "ci": ci,
            "rules": ["A gate with any failing command is FAIL; a missing tool makes it NOT_RUN, which never counts as PASS.",
                      "With --require (the orchestrator passes the task's required gates), only those gates and GT-GUARD "
                      "fail the run, and a required gate that is NOT_RUN fails.",
                      "The orchestrator merges only when every required gate passed in a run for the exact commit.",
                      "In CI each job runs run_gates.sh without --require, so any FAIL fails the job."]}
