#!/usr/bin/env python3
"""Orchestrator: one task goes coder -> gates (at most 3 repair rounds) -> reviewer -> sequential merge.

Usage: python tools/orchestrator/run_task.py T001            # from the start
       python tools/orchestrator/run_task.py T001 --resume   # after a crash: keeps finished steps and valid reviews
Several tasks in order of their dependencies: tools/orchestrator/run_queue.py.

- With a delivery workflow (.claude/delivery/WORKFLOW.bpmn, the version the task started with), the agent steps run
  as drawn: writing agents one after another, or one parallel split where each branch has its own worktree
  `../wt-T###-partN`, branch and files (koa:scope), joined into the task branch before the gates (a conflict stops
  the task); a failed gate goes back to the agent its fail path names; the drawn read-only roles review; gates and
  approvals of the drawing are required. Without a workflow: the brief's owner writes, the reviewer reviews.
- The coder works in its own worktree `../wt-T###`, branch `task/T###`.
- Repair rounds continue the coder's own session (`--resume <session_id>`) and repeat the task file,
  so the agent does not lose its work.
- Prompts come from templates/prompts/*.md, filled with the scope, protected paths and gates of the task file.
- The reviewer runs in a separate read-only session (no edit tools) and answers JSON per
  tools/orchestrator/review_schema.json.
- Unattended: allowed tools are declared up front with --allowedTools; commands outside the list are refused
  instead of hanging, and refusals are recorded in the evidence.
- Claude errors (no JSON, is_error, out of turns, out of budget) are recorded; transient errors are retried once,
  everything else stops and writes OPEN.md. At the usage limit of the account the task waits for the reset
  (token.wait_for_limit in roles.yaml, on unless false) and goes on.

Try it on a small task first. `claude -p` uses the Claude account signed in on this machine.
"""
from __future__ import annotations

import contextlib
import csv
import dataclasses
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/status"))
try:
    import live  # live logs for the progress page (tools/status/serve.py); plain files, no model call
except ImportError:  # an older Kit layer without tools/status/live.py
    live = None
sys.path.insert(0, str(ROOT / "tools/cpk"))
import reviewers  # noqa: E402  (the extra reviewers of roles.yaml)
sys.path.insert(0, str(ROOT / "tools/orchestrator"))
import usage_limit  # noqa: E402
STATE = ROOT / "tools/orchestrator/state.json"
SCHEMA = ROOT / "tools/orchestrator/review_schema.json"
CLAUDE = os.environ.get("CLAUDE_BIN", "claude")

MAX_ROUNDS = 3          # repair rounds at most
MAX_TURNS = 40          # turns per claude -p call (roles.yaml token.max_turns overrides)
MAX_BUDGET_USD = 3.0    # USD per call (roles.yaml token.max_budget_usd overrides)
TASK_BUDGET_USD = 10.0  # USD per task, summed from state/effort.csv (token.task_budget_usd)
TRANSIENT_RETRY_WAIT = int(os.environ.get("RETRY_WAIT", "30"))  # seconds to wait before a retry

ROLES = ROOT / ".claude/roles.yaml"   # source of truth for stacks and roles (written by cpk_init.py)

# Tools the coder may use unattended (when there is no roles.yaml). Protected paths stay blocked by hooks and settings.json deny.
CODER_TOOLS = [
    "Read", "Grep", "Glob", "Edit", "Write", "MultiEdit",
    "Bash(pytest *)", "Bash(ruff *)", "Bash(python -m invoice_reader *)",
    "Bash(bash gates/run_gates.sh *)",
    "Bash(git status *)", "Bash(git diff *)", "Bash(git add *)", "Bash(git commit *)", "Bash(git log *)",
]
# The reviewer has no Bash: the orchestrator passes the diff and log as input (git diff --output, -c, --ext-diff can write files).
REVIEW_TOOLS = ["Read", "Grep", "Glob"]
REVIEW_DIFF_MAX = 200_000  # max diff characters passed in; longer diffs are cut with a note
ORCH_GATES = {"GT-IN", "GT-SCOPE", "GT-REVIEW", "GT-HUMAN"}  # gates the orchestrator handles itself, not in run_gates.sh
BUSY = 75  # exit code: another run of the orchestrator is at work in this project
WAIT_FOR_LIMIT = True   # roles.yaml token.wait_for_limit
LIMIT_WAITS = 50        # waits for one call at most
MIN_CLAUDE = (2, 1, 295)  # the hooks' onFailure needs this version or newer
EDIT_TOOLS = ["Edit", "Write", "MultiEdit", "NotebookEdit"]


# ---------- helpers ----------

def sh(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"Error: {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")
    return r


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


LOCK = threading.RLock()  # parallel branches write the same state and log files


def read_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"tasks": {}}


def _write_state(st: dict) -> None:
    """In one step, so that a crash in the middle leaves the old file and not half of the new one."""
    st["updated"] = now()
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, STATE)


def update_state(task, **fields):
    with LOCK:
        st = read_state()
        st.setdefault("tasks", {}).setdefault(task, {}).update(fields)
        _write_state(st)
    seen = {k: v for k, v in fields.items() if k in ("status", "rounds", "review", "security_review", "blocked_reason", "agent")}
    if seen:
        live_event(task, "state", **seen)


def update_top(**fields):
    """Fields of the whole project next to "tasks": the queue, the usage limit. None takes a field away."""
    with LOCK:
        st = read_state()
        st.update(fields)
        _write_state({k: v for k, v in st.items() if v is not None})


@contextlib.contextmanager
def only_one(name: str):
    """True for one process at a time in this project, False for the next. The system frees it when the process ends,
    also after a crash."""
    f = ROOT / f".cpk-runs/{name}.lock"
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a+", encoding="utf-8") as h:
        try:
            if sys.platform.startswith("win"):
                import msvcrt  # noqa: PLC0415
                h.seek(0)
                msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl  # noqa: PLC0415
                fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def live_event(task, kind, **fields):
    """A step for the progress page; a failure here never stops the task."""
    try:
        if live:
            live.event(ROOT, task, kind, **fields)
    except Exception:  # noqa: BLE001
        pass


def approver() -> str:
    """The approver's name from roles.yaml (humans.approver)."""
    try:
        return load_roles().get("humans", {}).get("approver") or "the approver"
    except Exception:  # noqa: BLE001
        return "the approver"


def open_item(task, text, proposal):
    text = " ".join(str(text).split()).replace("|", "/")  # one table row, keeps OPEN.md intact
    f = ROOT / "OPEN.md"
    if any(ln.startswith(f"| O-{task} |") and f"| {text} |" in ln and "| waiting for " in ln
           for ln in (f.read_text(encoding="utf-8").splitlines() if f.exists() else [])):
        return  # the same point is open already
    with open(ROOT / "OPEN.md", "a", encoding="utf-8") as f:
        f.write(f"| O-{task} | {dt.date.today()} | {text} | {proposal} | waiting for {approver()} |\n")


def close_items(task):
    """The task is merged: what the orchestrator asked about it in OPEN.md is done. Rows of people stay as they are."""
    f = ROOT / "OPEN.md"
    if f.exists():
        text = f.read_text(encoding="utf-8")
        new = re.sub(rf"(?m)^(\| O-{task} \|.*\| )waiting for [^|]*( \|)[ \t]*$", r"\1done\2", text)
        if new != text:
            f.write_text(new, encoding="utf-8")


def merged_by_hand(st: dict) -> bool:
    """A person merged the task that waited for it: its code is in main now."""
    head = str(st.get("head_sha", ""))
    return bool(re.fullmatch(r"[0-9a-f]{7,64}", head)) and sh(["git", "merge-base", "--is-ancestor", head, "main"],
                                                              check=False).returncode == 0


def stop(task, text, proposal, status="blocked"):
    open_item(task, text, proposal)
    update_state(task, status=status, blocked_reason=text)
    raise SystemExit(f"{task}: {text} (written to OPEN.md)")


# ---------- roles from roles.yaml ----------

def load_roles() -> dict:
    if not ROLES.exists():
        return {}
    text = ROLES.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")))


def apply_limits(roles: dict) -> None:
    global MAX_TURNS, MAX_BUDGET_USD, TASK_BUDGET_USD, MAX_ROUNDS, WAIT_FOR_LIMIT
    t = roles.get("token", {})
    WAIT_FOR_LIMIT = bool(t.get("wait_for_limit", WAIT_FOR_LIMIT))
    MAX_ROUNDS = int(t.get("max_rounds", MAX_ROUNDS))
    MAX_TURNS = int(t.get("max_turns", MAX_TURNS))
    MAX_BUDGET_USD = float(t.get("max_budget_usd", MAX_BUDGET_USD))
    TASK_BUDGET_USD = float(t.get("task_budget_usd", TASK_BUDGET_USD))


def spent(task: str) -> float:
    f = ROOT / "state/effort.csv"
    if not f.exists():
        return 0.0
    return sum(float(r.get("cost_usd") or 0) for r in csv.DictReader(f.open(encoding="utf-8")) if r.get("task") == task)


def check_budget(task: str) -> None:
    used = spent(task)
    if used >= TASK_BUDGET_USD:
        stop(task, f"Spent {used:.2f} USD, reaching the cap of {TASK_BUDGET_USD:.2f} USD per task",
             "See evidence/<task>/claude-runs.jsonl; split the task or raise token.task_budget_usd in roles.yaml")


def glob_re(pattern: str) -> re.Pattern:
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"; i += 3; continue
        if pattern.startswith("**", i):
            out += ".*"; i += 2; continue
        c = pattern[i]
        out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
        i += 1
    return re.compile(out + r"\Z")


def branch_files(wt) -> list[str]:
    """Files the branch changed against main. A rename counts as two files, so moving a file away is seen too."""
    return sh(["git", "-c", "core.quotepath=off", "diff", "--no-renames", "--name-only", "main...HEAD"],
              cwd=wt, check=False).stdout.splitlines()


def uncommitted(wt) -> bool:
    """Changes not committed yet. evidence/ does not count: the Stop hook writes its own gate logs there (adhoc/)."""
    return bool(sh(["git", "status", "--porcelain", "--", ".", ":(exclude)evidence"], cwd=wt).stdout.strip())


def check_scope(task: str, wt, agent, roles: dict) -> None:
    """GT-SCOPE: every file the task branch changes must be inside the write scope of the roles that wrote it
    (catches writes the hook cannot see). agent: one role, or the roles of a workflow's writing steps."""
    names = [agent] if isinstance(agent, str) else list(agent)
    ags = [a for a in roles.get("agents", []) if a["name"] in names]
    if not ags:
        return
    agent = ", ".join(names)
    allowed = [w for a in ags for w in a.get("write", [])] + list(roles.get("shared_write", [])) + [f"evidence/{task}/**", "state/**"]
    pats = [glob_re(p) for p in allowed]
    changed = branch_files(wt)
    out = [f for f in changed if not any(p.match(f) for p in pats)]
    prot = protected_list()
    out += [f for f in changed if f not in out and any(f == q.rstrip("/") or f.startswith(q.rstrip("/") + "/") for q in prot)]
    ev = wt / "evidence" / task  # next to the other gate results, committed with the code
    ev.mkdir(parents=True, exist_ok=True)
    with open(ev / "summary.md", "a", encoding="utf-8") as f:
        f.write(f"GT-SCOPE {'FAIL' if out else 'PASS'}" + (f" ({', '.join(out[:5])})" if out else "") + "\n")
    if out:
        stop(task, f"Role {agent} changed files outside its scope: {', '.join(out[:5])}", "Check the task branch diff; widen the scope in roles.yaml if it must be wider")


SENSITIVE_DEFAULT = ["**/auth/**", "**/*auth*", "**/*login*", "**/*session*", "**/*token*", "**/*crypt*",
                     "**/*secret*", "**/*password*", "**/*.tf", "**/Dockerfile", "**/compose.yaml", "**/docker-compose*.yml",
                     ".github/workflows/**", "**/requirements*.txt", "**/package.json", "**/pyproject.toml", "**/go.mod",
                     "**/pom.xml", "**/*.sql", "**/iam*", "**/k8s/**", "**/helm/**"]


INSTALLED = (".venv", "venv", "node_modules")  # packages
BUILT = ("dist", "build", "target", "coverage", ".next", ".terraform")  # what builds and tests write
SCRATCH = (".vite", ".vite-temp", ".vitest-cache", ".cache")  # where web tools write inside node_modules
CACHES = {"UV_CACHE_DIR": "uv", "PIP_CACHE_DIR": "pip", "npm_config_cache": "npm", "GOCACHE": "go-build",
          "RUFF_CACHE_DIR": "ruff", "MYPY_CACHE_DIR": "mypy"}  # in the worktree an earlier run may have left these read-only


def role_settings(wt, roles: dict, agent: str, task: str) -> dict | None:
    """Settings passed with --settings for unattended runs: Claude Code's sandbox blocks Bash writes outside the role's
    scope at the OS level; Edit deny rules block Edit and Write. Windows without WSL2 has no sandbox."""
    sb = roles.get("sandbox", {})
    if not sb.get("enabled", False):
        return None
    if sys.platform.startswith("win"):
        print("Warning: Windows has no Claude Code sandbox; run the orchestrator in WSL2 to get this layer.")
        return None
    ag = next((a for a in roles.get("agents", []) if a["name"] == agent), {})
    wt = pathlib.Path(wt).resolve()
    keep = {"OPEN.md", "state", "evidence", ".git"}
    prefixes = set()
    for w in ag.get("write", []) + roles.get("shared_write", []):
        head = w.split("/")[0]
        if "*" in head:
            prefixes = None  # patterns like **/*.py: no folder-level block, only protected paths
            break
        prefixes.add(head)
    deny = []
    if prefixes is not None:
        deny += [str(p) for p in wt.iterdir() if p.name not in keep and p.name not in prefixes]
    deny += [str(wt / d) for d in (".venv", "venv") if (wt / d).is_dir()]  # installed packages: not the agent's to change
    prot = ROOT / ".claude/protected-paths.txt"
    for line in (prot.read_text(encoding="utf-8").splitlines() if prot.exists() else []):
        line = line.strip()
        if line and not line.startswith("#") and "*" not in line:
            deny.append(str(wt / line.rstrip("/")))
    deny = sorted(set(deny))
    git_dir = sh(["git", "rev-parse", "--git-common-dir"], cwd=wt, check=False).stdout.strip()
    allow = [str((wt / git_dir).resolve())] if git_dir else []
    # The deny rules for Read keep installed packages and build output out of the context. In the sandbox they also hide
    # those folders from the tools, and a test finds no package: the tools may read them, Read still may not.
    roots = {"."} | {st.get("root", ".") for st in roles.get("stack", [])}
    read = sorted(str(wt / r / d) for r in roots for d in INSTALLED + BUILT)
    write = [str(wt / r / d) for r in roots for d in BUILT]  # a folder opened for reading is read-only unless named here
    for mods in (wt / r / "node_modules" for r in roots):
        if mods.is_dir():
            for d in SCRATCH:
                (mods / d).mkdir(exist_ok=True)  # the sandbox can only open a folder that is there
                write.append(str(mods / d))
    allow += sorted(w for w in write if not any(w == d or w.startswith(d + "/") for d in deny if not d.endswith("node_modules")))
    # Package tools need a cache they can write. It is this task's own: what an agent puts there reaches nobody else.
    cache = ROOT / f".cpk-runs/{task}/cache"
    cache.mkdir(parents=True, exist_ok=True)
    env = {k: str(cache / v) for k, v in CACHES.items()}
    if (wt / ".venv").is_dir():
        env["UV_NO_SYNC"] = "1"  # the packages are there, and the agent may not change them
    return {
        "env": env,
        "sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                    "autoAllowBashIfSandboxed": False,
                    "filesystem": {"denyWrite": deny, "allowWrite": allow + [str(cache)], "allowRead": read},
                    "network": {"allowedDomains": sb.get("allowed_domains", [])}},
        "permissions": {"deny": [f"Edit(/{d}/**)" if pathlib.Path(d).is_dir() else f"Edit(/{d})" for d in deny]},
    }


def sensitive_changes(wt, roles: dict) -> list[str]:
    """Files changed by the task branch that match security_review.triggers (or the default list)."""
    cfg = roles.get("security_review", {})
    pats = [glob_re(p) for p in cfg.get("triggers", SENSITIVE_DEFAULT)]
    changed = branch_files(wt)
    return [f for f in changed if any(p.match(f) for p in pats)]


def protected_list() -> list[str]:
    """Protected paths read from main (trusted), not from the worktree the agent can edit."""
    f = ROOT / ".claude/protected-paths.txt"
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    return [x.strip() for x in lines if x.strip() and not x.strip().startswith("#")] or [
        "gates/", ".claude/", "tools/", ".github/workflows/", "templates/prompts/", "CLAUDE.md", ".mcp.json"]


def changed_files(wt) -> list[str]:
    """Files the task branch changed against main, plus uncommitted and untracked files."""
    out = branch_files(wt)
    for line in sh(["git", "-c", "core.quotepath=off", "status", "--porcelain", "--no-renames", "--untracked-files=all"],
                   cwd=wt, check=False).stdout.splitlines():
        path = line[3:].strip().strip('"')
        if path:
            out.append(path)
    return sorted(set(out))


def work_state(wt) -> str:
    """Worktree fingerprint: last commit, changed files and their content; different after a call = the agent changed something."""
    st = sh(["git", "status", "--porcelain", "--untracked-files=all"], cwd=wt, check=False).stdout
    st = "\n".join(l for l in st.splitlines() if "evidence/" not in l)
    diff = sh(["git", "diff", "HEAD", "--", ".", ":(exclude)evidence"], cwd=wt, check=False).stdout
    return sh(["git", "rev-parse", "HEAD"], cwd=wt, check=False).stdout + st + str(hash(diff))


def guard_protected(task: str, wt, who: str, record: bool = True) -> None:
    """Stop before gates or merge if the branch touches a protected path: gates run scripts from the worktree,
    so an agent that could edit gates/ or tools/ would be writing its own checks."""
    prot = protected_list()
    hit = [f for f in changed_files(wt) if any(f == p.rstrip("/") or f.startswith(p.rstrip("/") + "/") for p in prot)]
    ev = wt / "evidence" / task
    ev.mkdir(parents=True, exist_ok=True)
    if record or hit:  # after the evidence commit, write only on failure so the worktree stays clean for the rebase
        with open(ev / "summary.md", "a", encoding="utf-8") as f:
            f.write(f"GT-GUARD-ORCH {'FAIL' if hit else 'PASS'}" + (f" ({', '.join(hit[:5])})" if hit else "") + "\n")
    if hit:
        stop(task, f"{who} touched protected paths: {', '.join(hit[:5])}",
             f"Not merged. Check the task branch diff; changes to protected paths are made by {approver()} on main by hand")


def bash_bin() -> str:
    """Bash for the gates. Windows: Git Bash, never the WSL bash.exe in System32."""
    if not sys.platform.startswith("win"):
        return "bash"
    cands = [os.environ.get("CPK_BASH", "")]
    git = shutil.which("git")
    if git:
        g = pathlib.Path(git).resolve()
        cands += [str(g.parent.parent / "bin" / "bash.exe"), str(g.parent.parent.parent / "bin" / "bash.exe")]
    cands += [r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash") or ""]
    for c in cands:
        if c and pathlib.Path(c).exists() and "system32" not in c.lower() and "windowsapps" not in c.lower():
            return c
    raise SystemExit("Git Bash not found. Install Git for Windows or set CPK_BASH to Git's bash.exe.")


def check_claude_version() -> None:
    """Older versions ignore unknown keys such as onFailure: a failing hook would let the command through. Require a minimum."""
    if os.environ.get("CLAUDE_BIN"):
        return  # fake Claude in tests
    r = subprocess.run([CLAUDE, "--version"], capture_output=True, text=True)
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", r.stdout)
    if not m or tuple(int(x) for x in m.groups()) < MIN_CLAUDE:
        raise SystemExit(f"Claude Code {'.'.join(map(str, MIN_CLAUDE))} or newer is needed (found: {r.stdout.strip() or 'unknown'}). "
                         "Run: claude update")


def required_gates_passed(task: str, wt, gates: str) -> list[str]:
    """Re-read summary.md: every gate the task requires (except the orchestrator's own) must PASS in a run for this exact commit."""
    f = wt / "evidence" / task / "summary.md"
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    sha = code_sha(wt)
    blocks = [b for b in text.split("## ") if b.strip()]
    last = next((b for b in reversed(blocks) if f"sha={sha}" in b.splitlines()[0]), "")
    bad = []
    for g in (x.strip() for x in gates.split(",") if x.strip()):
        if g in ORCH_GATES:
            continue
        if not re.search(rf"^{re.escape(g)} PASS\b", last, re.M):
            bad.append(g)
    return bad


# What the coverage gate leaves behind (pytest-cov, go, jest). Exact names, so no source folder is hidden.
GATE_LEFTOVERS = (".coverage", ".coverage.*", "coverage.out", "**/coverage/lcov-report/", "**/coverage/lcov.info",
                  "**/coverage/clover.xml", "**/coverage/coverage-final.json")


def ignore_leftovers(wt) -> None:
    """Keep them out of every task branch, also when the project's .gitignore does not name them: an agent would commit
    them, or the task would stop on a worktree that is not clean. Written to this clone's info/exclude, no project file."""
    f = pathlib.Path(wt, sh(["git", "rev-parse", "--git-path", "info/exclude"], cwd=wt).stdout.strip())
    have = f.read_text(encoding="utf-8") if f.is_file() else ""
    new = [p for p in GATE_LEFTOVERS if p not in have.splitlines()]
    if new:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(have + ("" if not have or have.endswith("\n") else "\n") + "\n".join(new) + "\n", encoding="utf-8")


def worktree_path(name: str) -> pathlib.Path:
    """Where the worktree of a task goes: ../wt-T001. Another project next to this one may have its own T001 there; then
    this project's name goes in front. A folder that is not a worktree of this repository is never used."""
    def ours(p: pathlib.Path) -> bool:
        common = [sh(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=d, check=False).stdout.strip()
                  for d in (ROOT, p)]
        return bool(common[0]) and common[0] == common[1] and (p / ".git").is_file()
    tries = [ROOT.parent / f"wt-{name}", ROOT.parent / f"{ROOT.name}-wt-{name}"]
    for p in tries:
        if not p.exists() or ours(p):
            return p
    raise SystemExit(f"{tries[0]} and {tries[1]} both belong to something else: move one away, then run again")


def setup_worktree(wt, roles: dict) -> None:
    """Run the stack's setup command in a new worktree (e.g. npm ci), because a worktree has no node_modules."""
    ignore_leftovers(wt)
    for st in roles.get("stack", []):
        cmd = st.get("worktree_setup")
        if cmd:
            d = wt if st["root"] == "." else wt / st["root"]
            subprocess.run(cmd, shell=True, cwd=d, capture_output=True, text=True)


def pick_agent(owner: str, roles: dict) -> tuple[str, list[str]]:
    """Role for the task: the brief's owner if roles.yaml has it, else the first code-writing role.
    Returns the role name and the tools declared up front for claude -p."""
    agents = {a["name"]: a for a in roles.get("agents", [])}
    writers = [a for a in agents.values() if not a.get("read_only") and a["name"] != "tester"]
    ag = agents.get(owner) or (writers[0] if writers else None)
    if not ag:
        return owner or "coder", CODER_TOOLS
    tools = [t for t in ag.get("tools", []) if t != "Bash"]
    tools += [f"Bash({a})" for a in ag.get("allow", [])]
    tools += ["Bash(bash gates/run_gates.sh *)", "Bash(git status *)", "Bash(git diff *)", "Bash(git add *)",
              "Bash(git commit *)", "Bash(git log *)"]
    return ag["name"], list(dict.fromkeys(tools))


# ---------- reading the task file ----------

@dataclasses.dataclass
class Brief:
    path: pathlib.Path
    task_id: str
    title: str
    status: str
    goal: str
    allowed: str
    forbidden: str
    gates: str
    acceptance: str
    deliverables: str
    owner: str


# Brief headings: English (default template) or Vietnamese (older briefs and the Vietnamese template).
HEADINGS = {"objective": ("Objective", "Mục tiêu"), "phases": ("Lifecycle phases", "Giai đoạn"),
            "scope": ("Scope", "Phạm vi"), "evidence": ("Evidence", "Bằng chứng đã có"),
            "workflow": ("Workflow", "Cách làm"), "deliverables": ("Deliverables", "Đầu ra"),
            "acceptance": ("Acceptance", "Nghiệm thu"), "gates": ("Required gates", "Gate phải qua"),
            "conditions": ("Pass conditions", "Điều kiện đạt")}


def sections(text: str, level: str = "##") -> dict[str, str]:
    """Sections by heading, without a trailing part in brackets: "Mục tiêu (objective)" -> "Mục tiêu"."""
    pat = rf"^{level} (.+?)\n(.*?)(?=^{level} |\Z)"
    return {re.sub(r"\s*\(.*\)\s*$", "", m.group(1)).strip(): m.group(2).strip()
            for m in re.finditer(pat, text, re.M | re.S)}


def sec_get(sec: dict, key: str) -> str:
    return next((sec[h] for h in HEADINGS[key] if sec.get(h)), "")


def front_matter(text: str) -> tuple[dict, str]:
    """The fields at the top of a brief, and the rest."""
    if not text.startswith("---"):
        return {}, text
    _, head, body = (text.split("---", 2) + ["", ""])[:3]
    return dict(re.findall(r"^(\w+):\s*(.+?)\s*(?:#.*)?$", head, re.M)), body


def depends_on(front: dict, body: str) -> list[str]:
    """The tasks that must be merged first: `depends_on:` at the top, or the line "- Depends on: T001, T002"."""
    line = re.search(r"(?im)^\s*[-*]?\s*(?:Depends on|Phụ thuộc(?: vào)?)\s*:\s*(.+)$", body)
    return list(dict.fromkeys(re.findall(r"\bT\d{3,}\b", front.get("depends_on", "") + " " + (line[1] if line else ""))))


def parse_brief(task) -> Brief:
    """Read a COMPACT_V3 task brief (templates/task-brief.md). A missing required field fails GT-IN."""
    files = list((ROOT / "tasks").glob(f"{task}-*.md"))
    if len(files) != 1:
        raise SystemExit(f"GT-IN: need exactly one file tasks/{task}-*.md, found {len(files)}")
    path = files[0]
    text = path.read_text(encoding="utf-8")
    front, _ = front_matter(text)
    sec = sections(text)
    sub = sections(sec_get(sec, "acceptance"), "###")
    scope = sec_get(sec, "scope")
    allowed = re.search(r"(?:Allowed|Được sửa):\s*(.+)", scope)
    forbidden = re.search(r"(?:Forbidden|Không được sửa):\s*(.+)", scope)
    gates = re.findall(r"^-\s*(GT-[A-Z0-9]+)", sec_get(sub, "gates"), re.M)
    b = Brief(path, front.get("id", task), front.get("title", ""), front.get("status", ""),
              sec_get(sec, "objective"), allowed.group(1).strip() if allowed else "",
              forbidden.group(1).strip() if forbidden else "", ", ".join(gates),
              sec_get(sub, "conditions"), sec_get(sec, "deliverables"), front.get("owner", ""))
    required = {"title": "title", "goal": "Objective", "allowed": "Scope / Allowed", "gates": "Required gates",
                "acceptance": "Pass conditions", "deliverables": "Deliverables"}
    missing = [label for k, label in required.items() if not getattr(b, k)]
    for key in ("phases", "evidence", "workflow"):
        if not sec_get(sec, key):
            missing.append(HEADINGS[key][0])
    if missing:
        raise SystemExit(f"GT-IN: the task brief is missing {', '.join(missing)} (COMPACT_V3)")
    if front.get("workflow", "on") not in ("on", "off"):
        raise SystemExit(f"GT-IN: the brief's workflow is '{front['workflow']}', needs on or off (or no such line)")
    if b.status not in ("approved", "doing"):
        raise SystemExit(f"GT-IN: {task} has status '{b.status}', needs 'approved' or 'doing'")
    return b


def code_sha(cwd) -> str:
    """Last commit that changed files outside evidence/: tells whether evidence and review still match the code."""
    r = sh(["git", "log", "-1", "--format=%H", "--", ".", ":(exclude)evidence"], cwd=cwd, check=False)
    return r.stdout.strip()


def fill(name, **values) -> str:
    text = (ROOT / "templates/prompts" / f"{name}.md").read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
    return text.format_map(values)


# ---------- calling Claude ----------

@dataclasses.dataclass
class Result:
    ok: bool
    text: str = ""
    structured: dict | None = None
    session_id: str | None = None
    cost: float | None = None
    usage: dict = dataclasses.field(default_factory=dict)
    duration_ms: int = 0
    error: str = ""
    transient: bool = False
    denials: list = dataclasses.field(default_factory=list)


def call_claude(prompt, cwd, *, agent, allowed, disallowed=(), mode="acceptEdits",
                resume=None, schema=None, settings=None, stdin=None, probe=None) -> Result:
    cmd = [CLAUDE, "-p", prompt, "--output-format", "json", "--agent", agent,
           "--permission-mode", mode, "--max-turns", str(MAX_TURNS),
           "--max-budget-usd", str(MAX_BUDGET_USD), "--allowedTools", ",".join(allowed)]
    if disallowed:
        cmd += ["--disallowedTools", ",".join(disallowed)]
    if resume:
        cmd += ["--resume", resume]
    if schema:
        cmd += ["--json-schema", schema]
    if settings:
        cmd += ["--settings", json.dumps(settings)]
    # CPK_ROLE: used by the enforce_roles.py hook when Claude Code sends no agent_type.
    # CPK_HOOK_PROBE: the enforce_roles.py hook touches this file on every run, proving the hook really runs.
    env = {**os.environ, "CPK_ROLE": agent, **({"CPK_HOOK_PROBE": str(probe)} if probe else {})}
    task = os.environ.get("CPK_TASK", "")
    run_id = f"{dt.datetime.now():%Y%m%d-%H%M%S}"
    live_agent(task, agent, run_id, "running", prompt)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env,
                       input=stdin if stdin is not None else "")  # never let claude -p wait on the terminal's stdin
    try:
        out = json.loads(r.stdout)
        out["total_cost_usd"] = cost = run_cost(task, out, bool(resume))
        live_agent(task, agent, run_id, "done" if not out.get("is_error") else "failed", prompt,
                   out.get("result") or "", run_facts(out))
    except (json.JSONDecodeError, AttributeError, TypeError):
        cost = None
        live_agent(task, agent, run_id, "failed", prompt, (r.stdout + r.stderr)[-4000:])
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        return Result(False, error=f"No readable JSON (exit {r.returncode}): {(r.stdout + r.stderr)[-1500:]}",
                      transient=True)
    res = Result(
        ok=not data.get("is_error") and data.get("subtype", "success") == "success",
        text=data.get("result") or "",
        structured=data.get("structured_output"),
        session_id=data.get("session_id"),
        cost=cost,
        usage=data.get("usage") or {},
        duration_ms=data.get("duration_ms") or 0,
        denials=data.get("permission_denials") or [],
    )
    if not res.ok:
        reason = data.get("subtype") or data.get("terminal_reason") or "is_error"
        res.error = f"{reason}: {res.text[-1500:]}"
        # Out of turns or budget: no retry; API errors: retry once.
        res.transient = not str(reason).startswith(("error_max_turns", "error_max_budget"))
    return res


def run_cost(task: str, out: dict, resumed: bool) -> float | None:
    """USD of this run alone. A resumed session answers with its total since the start, so what it had before is taken off."""
    total, sid = out.get("total_cost_usd"), out.get("session_id")
    if total is None or not sid or not task:
        return total
    with LOCK:
        st = read_state()
        seen = st.setdefault("tasks", {}).setdefault(task, {}).setdefault("session_usd", {})
        before = seen.get(sid, 0) if resumed else 0
        seen[sid] = total
        _write_state(st)
    return total - before if total >= before else total


def run_facts(out: dict) -> dict:
    """What the progress page shows of a run: cost, tokens, time, and the steps from the session's own transcript."""
    u = out.get("usage") or {}
    facts = {"cost_usd": out.get("total_cost_usd"), "duration_ms": out.get("duration_ms"),
             "tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
                                                   "output_tokens")) or None}
    sid = str(out.get("session_id") or "")
    if live and re.fullmatch(r"[\w-]{8,80}", sid):
        home = pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or pathlib.Path.home() / ".claude")
        f = next(iter((home / "projects").glob(f"*/{sid}.jsonl")), None)
        if f:
            facts["steps"] = live.transcript_steps(f)[0]
    return facts


def live_agent(task, agent, run_id, status, prompt, output="", extra=None):
    try:
        if live and task:
            live.agent_run(ROOT, task, agent, run_id=run_id, status=status, task_text=prompt, output=output,
                           source="orchestrator", extra=extra)
            if status != "running":
                live_event(task, "agent_end", agent=agent, result=status)
            else:
                live_event(task, "agent_start", agent=agent)
    except Exception:  # noqa: BLE001
        pass


def wait_for_limit(task: str, until: float) -> None:
    """Sleep until the account's usage limit ends. By the clock, so a laptop that slept meanwhile does not wait longer."""
    at = dt.datetime.fromtimestamp(until).astimezone().isoformat(timespec="minutes")
    print(f"{task}: the usage limit of the Claude account is reached; goes on at {at}", flush=True)
    update_top(limit_until=at)
    live_event(task, "limit", until=at)
    try:
        while time.time() < until:
            time.sleep(min(30, max(0.1, until - time.time())))
    finally:
        update_top(limit_until=None)


def call_with_retry(*args, **kw) -> Result:
    """One call; an error that may pass is tried once more. At the usage limit it waits for the reset, as often as needed."""
    task, retried, res = os.environ.get("CPK_TASK", ""), False, call_claude(*args, **kw)
    for _ in range(LIMIT_WAITS):
        if res.ok:
            break
        until = usage_limit.reset_time(res.error, time.time())
        if until and WAIT_FOR_LIMIT:
            if res.cost:  # what it did before the limit was paid for
                log_run(task, kw["agent"], res, "usage_limit")
            wait_for_limit(task, until)
            if res.session_id and res.usage.get("output_tokens") and kw.get("mode") != "dontAsk":
                kw["resume"] = res.session_id  # a writing agent goes on in its session; a review starts anew
        elif res.transient and not until and not retried:
            retried = True
            time.sleep(TRANSIENT_RETRY_WAIT)
        else:
            break
        res = call_claude(*args, **kw)
    return res


def maybe_audit():
    """Every token.audit_every_runs runs (default 20), write the agent audit report and its OPEN.md rows.
    It only suggests; a failure here never stops the task."""
    try:
        every = int(load_roles().get("token", {}).get("audit_every_runs", 20))
        sys.path.insert(0, str(ROOT / "tools/cpk"))
        import agent_audit  # noqa: PLC0415
        if agent_audit.due(ROOT, every):
            agent_audit.run(ROOT, quiet=True)
            print("Agent audit written to evidence/audit/ (suggestions in OPEN.md)")
    except Exception as e:  # noqa: BLE001
        print(f"Agent audit skipped: {e}")


def log_run(task, agent, res: Result, outcome):
    with LOCK:
        _log_run(task, agent, res, outcome)


def _log_run(task, agent, res: Result, outcome):
    u = res.usage
    with open(ROOT / "state/effort.csv", "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([dt.date.today().isoformat(), task, agent, 1,
                                (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)
                                + (u.get("cache_creation_input_tokens") or 0) if u else "", u.get("output_tokens", ""),
                                res.cost if res.cost is not None else "",
                                round(res.duration_ms / 60000, 1), outcome])
    maybe_audit()
    ev = ROOT / "evidence" / task
    ev.mkdir(parents=True, exist_ok=True)
    with open(ev / "claude-runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": now(), "agent": agent, "ok": res.ok, "error": res.error,
                            "session_id": res.session_id, "denials": res.denials,
                            "summary": res.text[-2000:]}, ensure_ascii=False) + "\n")


def run_gates(task, cwd, quick=False, require=""):
    """A gate under "Required gates" of the brief that records NOT_RUN (missing tool) counts as a failure."""
    req = ",".join(g.strip() for g in require.split(",") if g.strip())
    cmd = [bash_bin(), "gates/run_gates.sh", "--task", task] + (["--quick"] if quick else []) + (["--require", req] if req else [])
    live_event(task, "gates_start", quick=quick)
    r = sh(cmd, cwd=cwd, check=False)
    live_event(task, "gates_end", passed=r.returncode == 0, lines=(r.stdout or "")[-1500:])
    return r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def review_input(task: str, wt) -> str:
    """Changed files, commits, gate summary and the diff passed as the reviewer's input (the reviewer has no Bash).
    evidence/ is not in the diff: its logs are long and would push the code out of it. Every file whose diff is cut is
    named, so that a part the reviewer did not get is never taken for no change."""
    log = sh(["git", "log", "--oneline", "main..HEAD"], cwd=wt, check=False).stdout
    files = changed_files(wt)
    code = [f for f in files if not f.startswith("evidence/")]
    parts, cut, room = [], [], REVIEW_DIFF_MAX
    for f in code:
        d = sh(["git", "diff", "--no-renames", "main...HEAD", "--", f":(literal){f}"], cwd=wt).stdout
        if len(d) > room:
            cut.append(f)
            d = d[:room]
        room -= len(d)
        parts.append(d)
    summ = wt / "evidence" / task / "summary.md"
    tail = summ.read_text(encoding="utf-8")[-4000:] if summ.exists() else "(none yet)"
    out = f"# Commits\n{log}\n# Changed files\n" + "\n".join(files) + f"\n\n# Gate summary\n{tail}\n"
    if cut:
        out += (f"\n# NOT COMPLETE: the diff is longer than {REVIEW_DIFF_MAX} characters\nRead these files in full before "
                "a verdict; if you cannot, answer FAIL and say why:\n" + "\n".join(cut) + "\n")
    return out + f"\n# Diff main...task/{task} (without evidence/)\n" + "".join(parts)


def parse_review(res: Result):
    data = res.structured
    if data is None:  # fallback: look for a JSON block in the answer
        m = re.search(r"\{.*\}", res.text, re.S)
        try:
            data = json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            data = None
    if not isinstance(data, dict) or data.get("verdict") not in ("PASS", "FAIL"):
        return None
    return data


def declared_reviewers(wt, roles: dict) -> tuple[list[str], list[str]]:
    """The extra reviewers of roles.yaml: those this change calls, and those whose review.when matches no changed file."""
    changed = branch_files(wt)
    called, skipped = [], []
    for a in reviewers.extra(roles):
        when = a["review"].get("when")
        hit = when is None or any(glob_re(g).match(f) for g in when for f in changed)
        (called if hit else skipped).append(a["name"])
    return called, skipped


def review_key(wt, prompt: str) -> str:
    """Marks what a review was about: the request and the change itself. A rebase keeps it when the change stays the same."""
    diff = sh(["git", "diff", "--no-renames", "--binary", "main...HEAD", "--", ".", ":(exclude)evidence"], cwd=wt).stdout
    diff = "\n".join("@@" if ln.startswith("@@ ") else ln for ln in diff.splitlines() if not ln.startswith("index "))
    return hashlib.sha256((prompt + "\0" + diff).encode()).hexdigest()


def run_review(task: str, wt, who: str, prompt: str, out: str, field: str, label: str, keep: bool = False, **extra) -> None:
    """One read-only review session. Its answer goes to evidence/<task>/<out>; anything but PASS stops the task.
    keep (--resume): a PASS of the same reviewer for the same change and the same request is not paid for twice."""
    key = review_key(wt, prompt)
    if keep:
        try:
            old = json.loads((ROOT / f"evidence/{task}/{out}").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        if old.get("verdict") == "PASS" and old.get("reviewer") == who and old.get("review_key") == key:
            old["reviewed_sha"] = code_sha(wt)
            (ROOT / f"evidence/{task}/{out}").write_text(json.dumps(old, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            update_state(task, **{field: "PASS"})
            live_event(task, "review_kept", agent=who)
            return
    check_budget(task)
    res = call_with_retry(prompt, wt, agent=who, allowed=REVIEW_TOOLS, disallowed=EDIT_TOOLS + ["Bash"], mode="dontAsk",
                          schema=SCHEMA.read_text(), stdin=review_input(task, wt))
    guard_protected(task, wt, who, record=False)
    review = parse_review(res) if res.ok else None
    log_run(task, who, res, review["verdict"].lower() if review else "review_error")
    record = dict(review or {"error": res.error, "raw": res.text[-3000:]})
    # A review is valid only for this commit; changed code makes it STALE.
    record.update(reviewed_sha=code_sha(wt), reviewer=who, review_key=key, **extra)
    path = f"evidence/{task}/{out}"
    (ROOT / path).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    update_state(task, **{field: review["verdict"] if review else "error"})
    if review is None:
        stop(task, f"{label}: {who} returned nothing readable: {res.error[:120]}", f"See {path}")
    if review["verdict"] != "PASS":
        stop(task, f"{label} FAIL ({who}): {review.get('reasons', '')[:120]}", f"See {path}", status="review_fail")


# ---------- main flow ----------

# ---------- running the agent steps of the delivery workflow ----------

@dataclasses.dataclass
class Step:
    """One agent step: the role, what the drawing calls its part, the files it may change (parallel branches)."""
    id: str
    role: str
    label: str = ""
    scope: tuple = ()


def part_prompt(common: dict, step: Step, template: str = "coder", **extra) -> str:
    text = fill(template, **common, **extra)
    if step.label:
        text += f"\n\nYour part of this task, as the delivery workflow draws it: {step.label}."
    if step.scope:
        text += (f"\nOther agents work on other files at the same time. Change only files that match: {', '.join(step.scope)}. "
                 "Leave every other file as it is.")
    return text


def run_agent(task, wt, step: Step, roles: dict, prompt: str, resume=None, rnd: int = 1):
    """One claude -p call for a writing step; returns (result, session id, note for a next round or '').
    Stops the task on a failure the next round cannot fix."""
    check_budget(task)
    _, tools = pick_agent(step.role, roles)
    probe = ROOT / f".cpk-runs/{task}/hook-probe-{step.id}"
    probe.parent.mkdir(parents=True, exist_ok=True)
    probe.unlink(missing_ok=True)
    before = work_state(wt)
    res = call_with_retry(prompt, wt, agent=step.role, allowed=tools, resume=resume,
                          settings=role_settings(wt, roles, step.role, task), probe=probe)
    session = res.session_id or resume
    if not res.ok:
        log_run(task, step.role, res, "claude_error")
        if res.transient:  # retried and still failing
            stop(task, f"Claude failed in round {rnd} ({step.role}): {res.error[:120]}",
                 f"See evidence/{task}/claude-runs.jsonl, run again later")
        if str(res.error).startswith("error_max_budget"):
            stop(task, f"Reached the cap of {MAX_BUDGET_USD} USD for one run in round {rnd} ({step.role})",
                 "Split the task or raise token.max_budget_usd in roles.yaml")
        return res, session, f"The last run stopped because {res.error[:300]}. Continue with what is left."
    if work_state(wt) != before and not probe.exists():
        stop(task, "The agent changed files but the hook did not run (old Claude Code, --bare, or settings not loaded)",
             "Run claude --version, check .claude/settings.json; never merge when the hook did not run")
    return res, session, ""


def max_parallel() -> int:
    try:
        return max(1, int(json.loads(STATE.read_text()).get("max_parallel", 3)))
    except (OSError, ValueError):
        return 3


def in_scope(path: str, scope, task: str, roles: dict) -> bool:
    free = list(roles.get("shared_write", [])) + [f"evidence/{task}/**", "state/**"]
    return any(glob_re(g).match(path) for g in list(scope) + free)


def run_parallel(task, wt, branches: list[list[Step]], roles: dict, common: dict, runner=None, runs=None) -> None:
    """A parallel split of the delivery workflow: each branch in its own worktree and branch, started from the task
    branch, its agents one after another, at most max_parallel branches at once. Each branch may change only the
    files of its koa:scope. The join merges the branches into the task branch one by one; a conflict stops the task
    and keeps the branches for a person."""
    def real(t, w, st, rl):
        res = run_agent(t, w, st, rl, part_prompt(common, st))[0]
        if runs is not None:
            runs.append((st.role, res))
        return res
    runner = runner or real
    sh(["git", "add", "-A"], cwd=wt, check=False)
    sh(["git", "-c", "user.name=orchestrator", "-c", "user.email=orchestrator@localhost", "commit", "-qm",
        f"{task}: before the parallel split", "--allow-empty"], cwd=wt, check=False)
    base = sh(["git", "rev-parse", "HEAD"], cwd=wt).stdout.strip()
    work = []
    for i, br in enumerate(branches, 1):
        name, path = f"task/{task}-part{i}", worktree_path(f"{task}-part{i}")
        if path.exists():
            sh(["git", "worktree", "remove", "--force", str(path)], check=False)
        sh(["git", "branch", "-D", name], check=False)
        sh(["git", "worktree", "add", str(path), "-b", name, base])
        setup_worktree(path, roles)
        work.append((i, br, name, path))
    live_event(task, "parallel", branches=len(work), at_once=min(len(work), max_parallel()))

    def one(item):
        i, br, name, path = item
        try:
            for st in br:
                live_event(task, "branch_agent", branch=i, agent=st.role, part=st.label)
                res = runner(task, path, st, roles)
                if res is not None and not getattr(res, "ok", True):
                    return f"branch {i} ({st.role}): {getattr(res, 'error', '')[:120]}"
            changed = sh(["git", "diff", "--name-only", base], cwd=path, check=False).stdout.split()
            changed += [ln[3:].strip() for ln in sh(["git", "status", "--porcelain", "--untracked-files=all"],
                                                  cwd=path, check=False).stdout.splitlines()]
            scope = [g for st in br for g in st.scope]
            out = sorted({f for f in changed if f and not in_scope(f, scope, task, roles)})
            if out:
                return f"branch {i} changed files outside its koa:scope ({', '.join(scope)}): {', '.join(out[:5])}"
            sh(["git", "add", "-A"], cwd=path, check=False)
            sh(["git", "-c", "user.name=orchestrator", "-c", "user.email=orchestrator@localhost", "commit", "-qm",
                f"{task}: {' / '.join(st.label or st.role for st in br)}", "--allow-empty"], cwd=path, check=False)
            return ""
        except SystemExit as e:  # a stop inside a branch: report it after the others end
            return f"branch {i}: {e}"

    with ThreadPoolExecutor(max_workers=min(len(work), max_parallel())) as ex:
        errors = [e for e in ex.map(one, work) if e]
    if errors:
        stop(task, "A parallel branch failed: " + "; ".join(errors)[:300],
             f"See the branches task/{task}-part* and evidence/{task}/; fix the drawing's koa:scope or the brief, run again")
    for i, br, name, path in work:
        r = sh(["git", "-c", "user.name=orchestrator", "-c", "user.email=orchestrator@localhost", "merge", "--no-ff",
                "-m", f"{task}: join {name}", name], cwd=wt, check=False)
        if r.returncode != 0:
            files = sh(["git", "diff", "--name-only", "--diff-filter=U"], cwd=wt, check=False).stdout.split()
            sh(["git", "merge", "--abort"], cwd=wt, check=False)
            stop(task, f"The parallel branches conflict when joined ({name}): {', '.join(files[:5]) or 'see git'}",
                 f"The branches task/{task}-part* are kept. Give the branches files that do not overlap (koa:scope) "
                 "or merge them by hand, then run again")
    for i, br, name, path in work:
        sh(["git", "worktree", "remove", "--force", str(path)], check=False)
        sh(["git", "branch", "-D", name], check=False)
    live_event(task, "joined", branches=len(work))


def flow_steps(flow: dict | None, owner_agent: str) -> dict:
    """What runs, from the workflow's stages, or the Kit's usual path (the brief's owner, then the reviewer)."""
    st = (flow or {}).get("stages")
    if not st:
        return {"build": [{"kind": "agent", "id": "owner", "role": owner_agent, "label": "", "scope": []}],
                "review": [{"id": "review", "role": "reviewer"}], "repair": {}, "drawn": False}
    return {**st, "drawn": True}


def failed_gates(log_tail: str) -> list[str]:
    return re.findall(r"^(GT-[A-Z0-9-]+) FAIL", log_tail, re.M)


def secrets_from_before(wt, log_tail: str) -> bool:
    """GT-SEC is the only gate that fails, gitleaks found secrets in the git history, and none of them is in a commit
    of this task. No agent can repair that: old commits stay, and only a person may say that a value is not a secret."""
    if failed_gates(log_tail) != ["GT-SEC"] or not shutil.which("gitleaks"):
        return False
    found = [sh(["gitleaks", "git", "--redact", "--no-banner", *opts, "."], cwd=wt, check=False).returncode
             for opts in ([], ["--log-opts=main..HEAD"])]
    return found == [1, 0]


def task_workflow(task: str) -> dict | None:
    """The delivery workflow this task follows: the version it started with (evidence/<task>/workflow.bpmn), else the
    current .claude/delivery/WORKFLOW.bpmn, copied there now. A new version reaches new tasks only. None when the
    project has none, switched it off, or the brief says "workflow: off"."""
    kept = ROOT / f"evidence/{task}/workflow.bpmn"
    current = ROOT / ".claude/delivery/WORKFLOW.bpmn"
    sys.path.insert(0, str(ROOT / "tools/delivery"))
    import delivery_flow  # noqa: PLC0415
    use, why = delivery_flow.for_task(task, ROOT)
    if not use:
        if current.exists():
            print(f"{task}: runs without the delivery workflow ({why})")
            update_state(task, workflow="off")  # it stays so when the project turns the workflow on meanwhile
        return None
    if not kept.exists():
        if not current.exists():
            stop(task, "The brief says 'workflow: on' and the project has no delivery workflow",
                 "The approver runs delivery_flow.py init, or takes the line out of the brief")
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(current, kept)
    problems, _ = delivery_flow.check(kept, ROOT)  # checked on every run: a gate or CI job may have gone since
    if problems:
        stop(task, f"The workflow version this task keeps ({delivery_flow.version(kept)}) no longer passes "
                   f"{len(problems)} rule(s), e.g. a gate or CI job it uses was renamed or removed: {problems[0]['text'][:160]}",
             "Restore the gate or CI job, or restart the task on a fixed workflow: the approver imports it "
             f"(delivery_flow.py import), then remove evidence/{task}/workflow.bpmn")
    return delivery_flow.plan(kept, ROOT)


def take_up(task: str, wt) -> None:
    """Before a resumed task goes on: end a rebase that was cut off, commit gate logs, move onto today's main."""
    sh(["git", "rebase", "--abort"], cwd=wt, check=False)
    sh(["git", "add", f"evidence/{task}"], cwd=wt, check=False)
    sh(["git", "commit", "-m", f"{task}: gate evidence", "--", f"evidence/{task}"], cwd=wt, check=False)
    if not uncommitted(wt) and sh(["git", "rebase", "main"], cwd=wt, check=False).returncode != 0:
        sh(["git", "rebase", "--abort"], cwd=wt, check=False)
        stop(task, "Rebase onto main has conflicts", "Resolve the conflicts and run again")


def main(task, resume=False):
    """resume: the steps that finished are not run again, and reviews that still fit the change are kept."""
    os.environ["CPK_TASK"] = task  # agents and hooks log this task's progress (tools/status/live.py)
    b = parse_brief(task)
    wrong = reviewers.problems(load_roles())
    if wrong:  # before any agent runs: a reviewer that cannot be called must not be skipped in silence
        stop(task, f"roles.yaml has wrong review settings: {'; '.join(wrong)}",
             "The approver fixes .claude/roles.yaml, then runs cpk_init.py apply")
    flow = task_workflow(task)
    if flow:  # the workflow's gates are required too; an approval step waits for the approver before the merge
        both = [g.strip() for g in b.gates.split(",") if g.strip()] + flow["gates"]
        b = dataclasses.replace(b, gates=", ".join(dict.fromkeys(both)))
        update_state(task, workflow=flow["version"])
        live_event(task, "workflow", version=flow["version"], gates=", ".join(flow["gates"]),
                   approvals=", ".join(flow["approvals"]))
    os.environ["CPK_REQUIRE"] = b.gates  # the Stop hook runs only the gates this task requires
    common = dict(task_id=b.task_id, title=b.title, brief_path=b.path.relative_to(ROOT).as_posix(),
                  goal=b.goal, allowed=b.allowed, forbidden=b.forbidden or "(not stated)", gates=b.gates,
                  acceptance=b.acceptance, deliverables=b.deliverables, max_rounds=MAX_ROUNDS)

    check_claude_version()
    wt = worktree_path(task)
    if not wt.exists():
        sh(["git", "worktree", "add", str(wt), "-b", f"task/{task}", "main"])
        resume = False  # nothing there to go on with
    before = read_state().get("tasks", {}).get(task, {}) if resume else {}
    done: dict[str, str] = dict(before.get("steps_done", {}))  # build step -> claude session
    update_state(task, status="doing", branch=f"task/{task}", worktree=str(wt), blocked_reason="", steps_done=done)

    update_top(limit_until=None)
    if live:
        live.end_cut_off(ROOT, task)

    roles = load_roles()
    apply_limits(roles)
    if resume:
        live_event(task, "resumed", steps=", ".join(done) or "none finished")
        take_up(task, wt)
    setup_worktree(wt, roles)
    owner, _ = pick_agent(b.owner, roles)
    plan = flow_steps(flow, owner)
    writers = [st for item in plan["build"] for st in
               ([item] if item["kind"] == "agent" else [a for br in item["branches"] for a in br])]
    update_state(task, agent=", ".join(dict.fromkeys(w["role"] for w in writers)))
    step = lambda d: Step(d["id"], d["role"], d.get("label", ""), tuple(d.get("scope") or ()))  # noqa: E731
    sessions: dict[str, str] = {k: v for k, v in done.items() if v}  # step id -> claude session, for a repair in it
    log_tail = ""

    def finished(*ids):
        done.update({i: sessions.get(i) or "" for i in ids})
        update_state(task, steps_done=done)

    if before.get("status") == "waiting_human":  # it was through already, perhaps with a Kit that kept no steps
        done.update({w["id"]: done.get(w["id"], "") for w in writers})
    built = bool(done) and all(w["id"] in done for w in writers)
    first = min(max(1, int(before.get("rounds") or 1)), MAX_ROUNDS) if built else 1
    for rnd in range(first, MAX_ROUNDS + 1):
        runs: list = []  # (role, result) of this round, logged with the gate outcome (the agent audit reads it)
        if rnd == first and built:
            pass  # resumed after the last agent: its work is in the worktree, the gates look at it now
        elif rnd == 1:  # the agent steps as drawn: one after another, or split into parallel branches and joined
            for item in plan["build"]:
                ids = [item["id"]] if item["kind"] == "agent" else [a["id"] for br in item["branches"] for a in br]
                if all(i in done for i in ids):
                    continue
                if item["kind"] == "agent":
                    st = step(item)
                    res, sessions[st.id], note = run_agent(task, wt, st, roles, part_prompt(common, st), rnd=rnd)
                    if res.ok:
                        runs.append((st.role, res))
                        finished(st.id)
                    log_tail = note or log_tail
                else:
                    run_parallel(task, wt, [[step(a) for a in br] for br in item["branches"]], roles, common, runs=runs)
                    finished(*ids)
        else:  # a failed gate goes back to the agent the drawing names (the first writer without a drawing)
            bad = failed_gates(log_tail)
            target = next((plan["repair"][g] for g in bad if g in plan["repair"]), None) or writers[0]
            st = step(target)
            st = Step(st.id, st.role, st.label, ())  # the repair works on the joined branch, not one part of it
            res, sessions[st.id], note = run_agent(task, wt, st, roles,
                                                   part_prompt(common, st, "repair", round=rnd, log_tail=log_tail),
                                                   resume=sessions.get(st.id), rnd=rnd)
            if note:
                log_tail = note
                continue
            runs.append((st.role, res))
        update_state(task, rounds=rnd, head_sha=code_sha(wt))
        guard_protected(task, wt, "The agents")  # before the gates: gates run scripts from the worktree
        passed, log_tail = run_gates(task, wt, require=b.gates)
        for role, res in runs:
            log_run(task, role, res, "gate_pass" if passed else "gate_fail")
        if passed:
            break
        if secrets_from_before(wt, log_tail):
            stop(task, "GT-SEC fails on secrets in the git history from before this task: no agent can repair that",
                 "See where: gitleaks git --redact -v . Revoke a real secret. For a value that is not a secret, the approver "
                 "adds its fingerprint to .gitleaksignore on main. Then run_task.py with --resume")
    else:
        stop(task, f"Gates failed {MAX_ROUNDS} rounds", f"See evidence/{task}/")

    check_scope(task, wt, [w["role"] for w in writers], roles)

    # Commit the gate evidence on the branch so the reviewer reads it and it reaches main with the code.
    sh(["git", "add", f"evidence/{task}"], cwd=wt, check=False)
    sh(["git", "commit", "-m", f"{task}: gate evidence", "--allow-empty"], cwd=wt, check=False)
    if uncommitted(wt):
        stop(task, "The worktree has uncommitted changes after the gates", "Check the worktree, commit or discard the changes")

    # Reviews: with a workflow, the read-only steps it draws and no others; without one, the reviewer and then the
    # reviewers declared in roles.yaml. A reviewer with review.when is called only for its files. With nobody left to
    # review, the reviewer still runs when the brief requires GT-REVIEW.
    drawn = {r["role"]: r.get("label", "") for r in plan.get("review", [])}
    called, skipped = declared_reviewers(wt, roles)
    left_out = []
    if plan["drawn"]:
        left_out = [n for n in called + skipped if n not in drawn]
        skipped = [n for n in skipped if n in drawn]
        todo = [n for n in drawn if n not in skipped]
    else:
        todo = list(dict.fromkeys([*drawn, *called]))
    if not todo and "GT-REVIEW" in [g.strip() for g in b.gates.split(",")]:
        todo = ["reviewer"]
    update_state(task, reviewers=todo, reviewers_not_called=skipped, reviewers_not_drawn=left_out)
    if left_out:
        print(f"{task}: not run, the delivery workflow does not draw them: {', '.join(left_out)}")
    if skipped:
        print(f"{task}: not called, no changed file matches review.when: {', '.join(skipped)}")
    if not todo:
        live_event(task, "review", note="the delivery workflow draws no review step")
    for k, who in enumerate(todo):
        prompt = fill("reviewer", evidence_dir=f"evidence/{task}/", **common) + reviewers.focus_text(roles, who)
        if drawn.get(who):
            prompt += f"\n\nYour part of this task, as the delivery workflow draws it: {drawn[who]}."
        run_review(task, wt, who, prompt, f"review{'' if k == 0 else '-' + who}.json", "review", "Review",
                   keep=resume)

    # Automatic security review: security pack on and the change touches sensitive files (security_review.triggers).
    sec_agent = roles.get("security_review", {}).get("agent", "security-reviewer")
    hits = sensitive_changes(wt, roles) if "security" in roles.get("packs", []) else []
    if hits and roles.get("security_review", {}).get("enabled", True) and sec_agent not in todo:
        prompt = fill("security-reviewer", evidence_dir=f"evidence/{task}/", sensitive_files=", ".join(hits[:20]), **common)
        run_review(task, wt, sec_agent, prompt, "security-review.json", "security_review", "Security review",
                   keep=resume, files=hits)

    # Sequential merge: rebase onto the latest main, run all gates, then fast-forward. When main has not moved, the
    # gates have just passed for this very commit: they are not run a second time.
    head = sh(["git", "rev-parse", "HEAD"], cwd=wt).stdout
    if sh(["git", "rebase", "main"], cwd=wt, check=False).returncode != 0:
        sh(["git", "rebase", "--abort"], cwd=wt, check=False)
        stop(task, "Rebase onto main has conflicts", "Resolve the conflicts and run again")
    update_state(task, head_sha=code_sha(wt))  # the rebase changes commits: the old review becomes STALE, gates run again
    guard_protected(task, wt, "Branch after rebase", record=False)
    moved = sh(["git", "rev-parse", "HEAD"], cwd=wt).stdout != head
    if (moved or required_gates_passed(task, wt, b.gates)) and not run_gates(task, wt, require=b.gates)[0]:
        stop(task, "Gates failed after rebasing onto main", f"See evidence/{task}/")
    missing = required_gates_passed(task, wt, b.gates)
    if missing:
        stop(task, f"Required gates have not PASSed for this commit: {', '.join(missing)}", f"See evidence/{task}/summary.md")
    if "GT-HUMAN" in [g.strip() for g in b.gates.split(",")] or (flow and flow["approvals"]):
        stop(task, f"The task requires GT-HUMAN: waiting for {approver()} to approve before the merge",
             f"{approver()} reviews branch task/{task}, then merges: git merge --ff-only --autostash task/{task}", status="waiting_human")
    sh(["git", "merge", "--ff-only", "--autostash", f"task/{task}"])
    update_state(task, status="merged", merged_at=now())
    close_items(task)
    print(f"{task}: merged into main")


if __name__ == "__main__":
    words = [x for x in sys.argv[1:] if x != "--resume"]
    if len(words) != 1:
        raise SystemExit("Usage: python tools/orchestrator/run_task.py T### [--resume]")
    with only_one("task") as free:
        if not free:
            print("Another task runs in this project; the orchestrator runs one at a time.", file=sys.stderr)
            sys.exit(BUSY)
        main(words[0], resume="--resume" in sys.argv[1:])
