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


# ---------- a sub-agent's own steps, read from its transcript (when Claude Code gives one) ----------

STEP_KEYS = ("file_path", "path", "notebook_path", "command", "pattern", "url", "query", "description")


def _target(inp: dict) -> str:
    for k in STEP_KEYS:
        v = inp.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip().splitlines()[0][:160]
    return ""


def transcript_steps(path: pathlib.Path, limit: int = 400) -> tuple[list[dict], dict]:
    """Tool calls in a transcript (JSONL): [{"tool", "target", "ok"}], plus token totals. Never raises."""
    steps: list[dict] = []
    by_id: dict[str, dict] = {}
    usage = {"input_tokens": 0, "output_tokens": 0}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return steps, usage
    for line in lines:
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = rec.get("message") if isinstance(rec, dict) else None
        if not isinstance(msg, dict):
            continue
        u = msg.get("usage") or {}
        if isinstance(u, dict):
            for k in usage:
                usage[k] += int(u.get(k) or 0)
        content = msg.get("content")
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and len(steps) < limit:
                step = {"tool": str(block.get("name", "?"))[:40], "target": redact(_target(block.get("input") or {})),
                        "ok": True}
                steps.append(step)
                by_id[str(block.get("id"))] = step
            elif block.get("type") == "tool_result" and str(block.get("tool_use_id")) in by_id:
                step = by_id[str(block.get("tool_use_id"))]
                step["ok"] = not block.get("is_error")
                if block.get("is_error"):
                    txt = block.get("content")
                    txt = txt if isinstance(txt, str) else " ".join(
                        c.get("text", "") for c in txt or [] if isinstance(c, dict))
                    step["note"] = redact(txt.strip().splitlines()[0][:200]) if txt.strip() else ""
    return steps, usage


def find_transcript(hook: dict, agent_id: str) -> pathlib.Path | None:
    """The sub-agent's transcript: the path the hook names, else agent-<id>.jsonl beside the session transcript."""
    p = hook.get("agent_transcript_path")
    if isinstance(p, str) and p and pathlib.Path(p).is_file():
        return pathlib.Path(p)
    main = hook.get("transcript_path")
    if not (isinstance(main, str) and main and agent_id and re.fullmatch(r"[\w-]{1,80}", agent_id)):
        return None
    base = pathlib.Path(main).parent
    for f in list(base.glob(f"*/subagents/agent-{agent_id}.jsonl")) + list(base.glob(f"agent-{agent_id}.jsonl")):
        return f
    return None


def end_cut_off(root: pathlib.Path, task: str) -> None:
    """Runs of the orchestrator that a crash or a reboot cut off still say "running": the next start ends them."""
    if not TASK_ID.match(task):
        return
    for f in (live_dir(root, task) / "agents").glob("*.json"):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
            if rec.get("status") == "running" and rec.get("source") == "orchestrator":
                rec.update(status="failed", output="Cut off: the program ended before the agent had answered.")
                f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        except (OSError, ValueError, AttributeError):
            continue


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
