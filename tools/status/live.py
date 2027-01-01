#!/usr/bin/env python3
"""Live logs of a task for the progress page: step events and agent outputs, kept on this machine only.

Layout (ignored by git, never uploaded by CI):
  .cpk/live/<task>/events.jsonl             one JSON line per step: status changes, agent runs, gate runs
  .cpk/live/<task>/agents/<stamp>-<agent>.json   one file per agent run: who, what it was asked, its output

Writers: the orchestrator (tools/orchestrator/run_task.py) and the hook .claude/hooks/log_agent.py (sub-agents in a
Claude Code session). Neither calls a model, so logging costs no tokens. Every text passes through redact.py first.
Python standard library only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from redact import redact  # noqa: E402

TASK_ID = re.compile(r"^(T\d{3,}|adhoc)$")
FILE_NAME = re.compile(r"^[\w.-]{1,120}\.(json|log)$")
MAX_TEXT = 200_000


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def repo_root(start: pathlib.Path | None = None) -> pathlib.Path:
    """The main checkout, also from a worktree (the orchestrator runs agents in ../wt-T001)."""
    start = start or pathlib.Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    try:
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=start,
                                capture_output=True, text=True, timeout=5).stdout.strip()
        if common:
            return pathlib.Path(common).parent
    except (OSError, subprocess.SubprocessError):
        pass
    return start


def task_id(start: pathlib.Path | None = None) -> str:
    """CPK_TASK (set by the orchestrator), else the branch task/T001, else adhoc."""
    t = os.environ.get("CPK_TASK", "")
    if TASK_ID.match(t):
        return t
    try:
        br = subprocess.run(["git", "branch", "--show-current"], cwd=start or os.getcwd(), capture_output=True,
                            text=True, timeout=5).stdout.strip()
        m = re.fullmatch(r"task/(T\d{3,})", br)
        if m:
            return m.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return "adhoc"


def live_dir(root: pathlib.Path, task: str) -> pathlib.Path:
    if not TASK_ID.match(task):
        raise ValueError(f"bad task id {task!r}")
    base = root / ".cpk" / "live"
    if base.is_dir() and not (base / ".gitignore").exists():
        (base / ".gitignore").write_text("# live logs stay on this machine\n*\n", encoding="utf-8")
    return base / task


def event(root: pathlib.Path, task: str, kind: str, **fields) -> None:
    d = live_dir(root, task)
    d.mkdir(parents=True, exist_ok=True)
    live_dir(root, task)  # writes .cpk/live/.gitignore once the folder exists
    rec = {"at": now(), "kind": kind, **{k: redact(v) if isinstance(v, str) else v for k, v in fields.items()}}
    with open(d / "events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def agent_run(root: pathlib.Path, task: str, agent: str, *, run_id: str, status: str, task_text: str = "",
              output: str = "", source: str = "", extra: dict | None = None) -> str:
    """Create or update one agent run file; returns its file name."""
    d = live_dir(root, task) / "agents"
    d.mkdir(parents=True, exist_ok=True)
    live_dir(root, task)
    safe_agent = re.sub(r"[^\w-]", "-", agent or "agent")[:40]
    safe_id = re.sub(r"[^\w-]", "-", run_id)[:60]
    f = d / f"{safe_id}-{safe_agent}.json"
    rec = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"started": now(), "agent": agent,
                                                                        "source": source}
    rec["status"] = status
    if task_text:
        rec["task"] = redact(task_text)[:4000]
    if output:
        rec["output"] = redact(output)[-MAX_TEXT:]
    if status != "running":
        rec["ended"] = now()
    rec.update(extra or {})
    f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return f.name
