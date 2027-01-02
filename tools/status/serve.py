#!/usr/bin/env python3
"""Live progress page for KOA Kit: a task board, each task's history, agent outputs and CI logs.

  python3 tools/status/serve.py                 # http://127.0.0.1:8765, this machine only
  python3 tools/status/serve.py --port 9000
  python3 tools/status/serve.py --lan           # also other devices on your network, with an access key it prints

It reads files the Kit already writes (tools/orchestrator/state.json, tasks/, evidence/, state/effort.csv, OPEN.md,
DECISIONS.md) and the live logs in .cpk/live/ (tools/status/live.py, written by the orchestrator and the hook
.claude/hooks/log_agent.py). GitHub Actions runs and logs are read with `gh api` (read-only GET) when gh is signed in.
Nothing here calls a model: the page costs no tokens. Every text passes through redact.py before it is sent.
The page refreshes itself every few seconds. Python standard library only. The static page (build_status.py) still
works without a server.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import http.server
import json
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_status  # noqa: E402
import catalog  # noqa: E402
import live  # noqa: E402
from redact import redact  # noqa: E402

ROOT = build_status.ROOT
WEB = HERE / "web"
COLUMNS = {"todo": ("Not started", ("draft", "approved")), "running": ("In progress", ("doing", "review", "waiting_human")),
           "blocked": ("Blocked", ("blocked", "review_fail")), "done": ("Done", ("merged", "dropped"))}
LOG_MAX = 200_000
CI_CACHE: dict[str, tuple[float, object]] = {}
CI_TTL = 30


# ---------- data ----------

def read_jsonl(p: pathlib.Path) -> list[dict]:
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def agent_files(task: str) -> list[dict]:
    d = live.live_dir(ROOT, task) / "agents"
    out = []
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"file": f.name, "task": task, "agent": rec.get("agent", "?"), "status": rec.get("status", "?"),
                    "started": rec.get("started", ""), "ended": rec.get("ended", ""), "source": rec.get("source", ""),
                    "what": (rec.get("task") or "").strip().splitlines()[0][:140] if rec.get("task") else ""})
    return out


def all_tasks_with_live() -> list[str]:
    d = ROOT / ".cpk" / "live"
    return sorted(p.name for p in d.iterdir() if p.is_dir() and live.TASK_ID.match(p.name)) if d.is_dir() else []


def gate_runs(task: str) -> list[dict]:
    """The runs in evidence/<task>/summary.md. run_task.py writes GT-SCOPE (checked after the coder, before the gates)
    between runs: such a line belongs to the run after it, or to the last run when no run follows yet."""
    text = build_status.read(build_status.evidence_file(task, "summary.md"))
    runs: list[dict] = []
    scope: list[dict] = []
    for line in text.splitlines():
        m = re.match(r"^## (\S+)(?: sha=(\S+))?", line)
        if m:
            stamp = m.group(1)
            log = f"{stamp}.log"
            runs.append({"stamp": stamp, "sha": m.group(2) or "", "results": scope,
                         "log": log if build_status.evidence_file(task, log).exists() else ""})
            scope = []
            continue
        m = re.match(r"^(GT-[A-Z0-9-]+)\s+(PASS|FAIL|NOT_RUN)(.*)$", line)
        if not m:
            continue
        item = {"gate": m.group(1), "result": m.group(2), "note": m.group(3).strip()}
        if item["gate"] == "GT-SCOPE":
            scope.append(item)
        elif runs:
            runs[-1]["results"].append(item)
    if scope and runs:
        runs[-1]["results"] += scope
    return runs


def queue_state() -> dict:
    """What run_queue.py and the wait for the usage limit wrote into state.json: the line under the numbers of the board."""
    try:
        state = json.loads(build_status.read(ROOT / "tools/orchestrator/state.json") or "{}")
        queue = state.get("queue") or {}
        return {"running": str(queue.get("running") or ""), "note": str(queue.get("note") or ""),
                "updated": str(queue.get("updated") or ""), "limit_until": str(state.get("limit_until") or ""),
                "why": {str(t["id"]): str(t["why"]) for t in queue.get("tasks", []) if t.get("why")}}
    except (ValueError, AttributeError, KeyError, TypeError):
        return {}


def board() -> dict:
    data = build_status.collect()
    queue = queue_state()
    running_agents = {t: [a for a in agent_files(t) if a["status"] == "running"] for t in all_tasks_with_live()}
    cols = {k: {"title": v[0], "tasks": []} for k, v in COLUMNS.items()}
    for r in data["rows"]:
        col = next((k for k, v in COLUMNS.items() if r["status"] in v[1]), "todo")
        label = build_status.STATUS.get(r["status"], (r["status"], "idle"))
        cols[col]["tasks"].append({
            "id": r["id"], "title": r["title"], "status": r["status"], "label": label[0], "tone": label[1],
            "gates": r["gates"], "review": r["review"], "rounds": r["rounds"], "max_rounds": r["max_rounds"],
            "reason": r["reason"], "usd": round(r["usd"], 2), "tokens": r["tokens"],
            "waits": queue.get("why", {}).get(r["id"], "") if col == "todo" else "",
            "running": [a["agent"] for a in running_agents.get(r["id"], [])]})
    return {"project": build_status.PROJECT, "columns": cols, "open": data["open"], "decisions": data["decisions"],
            "humans": data["humans"], "updated": data["updated"], "total_usd": round(data["total_usd"], 2),
            "total_tokens": data["total_tokens"], "adhoc_running": len(running_agents.get("adhoc", [])),
            "queue": {k: v for k, v in queue.items() if k != "why"}}


def local_time(text: str) -> dt.datetime | None:
    """A time from the logs as local time without a zone, or None."""
    try:
        when = dt.datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return when.astimezone().replace(tzinfo=None) if when.tzinfo else when


def event_text(e: dict) -> str | None:
    """One sentence for a step the orchestrator recorded; None for a step with nothing left to show."""
    kind = e.get("kind", "")
    who = e.get("agent") or "?"
    if kind == "agent_start":
        return f"{who} started"
    if kind == "agent_end":
        return f"{who} " + ("failed" if re.search(r"fail|error", str(e.get("result", ""))) else "finished")
    if kind == "gates_start":
        return "quick run" if e.get("quick") else "full run"
    if kind == "gates_end":
        bad = list(dict.fromkeys(re.findall(r"^(GT-[A-Z0-9-]+)\s+FAIL", str(e.get("lines", "")), re.M)))
        return "passed" if e.get("passed") else ("failed: " + ", ".join(bad) if bad else "failed")
    fields = {k: v for k, v in e.items() if k not in ("at", "kind") and v not in ("", None)}
    if kind != "state":
        return ", ".join(f"{k}: {v}" for k, v in fields.items())
    parts = []
    if "status" in fields:
        label = build_status.STATUS.get(fields["status"], (str(fields["status"]),))[0]
        parts.append(f"{label}: {fields['blocked_reason']}" if fields.get("blocked_reason") else label)
        fields = {k: v for k, v in fields.items() if k not in ("status", "blocked_reason")}
    parts += [f"{k}: {v}" for k, v in fields.items()]
    return ", ".join(parts) or None


def event_history(task: str) -> tuple[list[dict], list[list]]:
    """The recorded steps as lines, and the gate runs they show: [start, end, line of the end] of each pair."""
    history, pairs, start = [], [], None
    for e in read_jsonl(live.live_dir(ROOT, task) / "events.jsonl"):
        text = event_text(e)
        if text is None:
            continue
        line = {"at": e.get("at", ""), "kind": e.get("kind", ""), "text": text}
        history.append(line)
        if line["kind"] == "gates_start":
            start = local_time(line["at"])
        elif line["kind"] == "gates_end":
            end = local_time(line["at"])
            if start and end:
                pairs.append([start, end, line])
            start = None
    return history, pairs


def gate_run_line(run: dict, pairs: list[list]) -> dict | None:
    """The line of one gate run; when a gates_start/gates_end pair encloses it, the pair's line gets the log link."""
    stamp = run["stamp"]
    at = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}" \
        if re.fullmatch(r"\d{8}-\d{6}", stamp) else stamp
    when = local_time(at)
    pair = next((p for p in pairs if when and p[0] <= when <= p[1]), None)
    if pair:
        pairs.remove(pair)
        if run["log"]:
            pair[2]["log"] = run["log"]
        return None
    bad = [x["gate"] for x in run["results"] if x["result"] == "FAIL"]
    return {"at": at, "kind": "gates", "log": run["log"],
            "text": ("failed: " + ", ".join(bad)) if bad else f"{len(run['results'])} gates, none failed"}


def task_detail(task: str) -> dict:
    data = build_status.collect()
    row = next((r for r in data["rows"] if r["id"] == task), None)
    if row:
        label = build_status.STATUS.get(row["status"], (row["status"], "idle"))
        row = {**row, "label": label[0], "tone": label[1]}
    history, pairs = event_history(task)
    for run in gate_runs(task):
        line = gate_run_line(run, pairs)
        if line:
            history.append(line)
    if not (live.live_dir(ROOT, task) / "agents").is_dir():
        for r in read_jsonl(ROOT / "evidence" / task / "claude-runs.jsonl"):
            history.append({"at": r.get("at", ""), "kind": "agent_run",
                            "text": f"{r.get('agent', '?')}: {'ok' if r.get('ok') else 'failed'}"})
    rv = build_status.review(task)
    if rv.get("verdict"):
        history.append({"at": "", "kind": "review", "text": f"{rv.get('verdict')}: {rv.get('reasons', '')}"[:300]})
    history.sort(key=lambda h: h["at"] or "9999")
    for h in history:
        h["text"] = redact(h["text"])
    waiting = [o for o in data["open"] if task in " ".join(o)]
    return {"id": task, "row": row, "history": history, "agents": agent_files(task), "gate_runs": gate_runs(task),
            "waiting": waiting}


EDIT_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
ERROR_LINE = re.compile(r"\b(Traceback|Error|Exception|FAILED|FAIL)\b")
GATE_LINE = re.compile(r"\b(GT-[A-Z0-9]+)\s+(PASS|FAIL|NOT_RUN)\b")
FILE_LINE = re.compile(r"^\s*[-*]?\s*`?([\w./-]+\.[A-Za-z0-9]{1,8})`?\s*(?:\(|\+|$)")


def steps_from_output(out: str) -> list[dict]:
    """When no transcript was recorded: the commands ("$ ...") and changed files the agent's answer names."""
    steps: list[dict] = []
    lines = out.splitlines()
    in_files = False
    for i, line in enumerate(lines):
        t = line.strip()
        if t.startswith("$ "):
            after = "\n".join(lines[i + 1:i + 8])
            nxt = after.split("\n$ ")[0]
            steps.append({"tool": "Bash", "target": t[2:][:160],
                          "ok": not (ERROR_LINE.search(nxt) or re.search(r"\b[1-9]\d* failed", nxt))})
            in_files = False
        elif re.match(r"(?i)^(changed|edited|modified|new) files?\b", t):
            in_files = True
        elif in_files and (m := FILE_LINE.match(line)):
            steps.append({"tool": "Edit", "target": m.group(1), "ok": True})
        elif in_files and not t:
            in_files = False
    return steps


def reviewer_answer(out: str) -> dict | None:
    """The answer of a reviewer: the whole output is {"verdict": "PASS"|"FAIL", "reasons": "..."}; else None."""
    try:
        obj = json.loads(out)
    except ValueError:
        return None
    if isinstance(obj, dict) and obj.get("verdict") in ("PASS", "FAIL") and isinstance(obj.get("reasons", ""), str):
        return obj
    return None


def agent_summary(rec: dict) -> dict:
    """What a reader needs first, read from the record without a model: result, numbers, failures."""
    out = rec.get("output") or ""
    steps = rec.get("steps") or steps_from_output(out)
    verdict = reviewer_answer(out)
    result = next((re.sub(r"^[#*>\-\s]+", "", l).strip() for l in out.splitlines()
                   if l.strip() and not l.strip().startswith("$") and not l.strip().endswith(":")
                   and not FILE_LINE.match(l) and re.search(r"\w", l)), "")
    reasons = ""
    if verdict:
        reasons = verdict.get("reasons", "")
        first = next((l.strip() for l in reasons.splitlines() if l.strip()), "")
        result = f"{verdict['verdict']}: {first}"
    files = sorted({s["target"] for s in steps if s.get("tool") in EDIT_TOOLS and s.get("target")})
    commands = [s for s in steps if s.get("tool") == "Bash"]
    passed = sum(int(n) for n in re.findall(r"\b(\d+) passed\b", out))
    failed = sum(int(n) for n in re.findall(r"\b(\d+) failed\b", out))
    gates = dict(GATE_LINE.findall(out))
    bad_lines = [] if verdict else [l for l in out.splitlines() if ERROR_LINE.search(l) and not re.search(r"\b0 failed\b", l)]
    failed_steps = [s for s in steps if not s.get("ok", True)]
    secs = None
    if isinstance(rec.get("duration_ms"), (int, float)):
        secs = int(rec["duration_ms"] / 1000)
    else:
        try:
            secs = int((dt.datetime.fromisoformat(rec["ended"]) - dt.datetime.fromisoformat(rec["started"])).total_seconds())
        except (KeyError, TypeError, ValueError):
            secs = None
    return {"result": redact(result[:300]), "files": files[:50], "file_count": len(files),
            "command_count": len(commands), "tests_passed": passed, "tests_failed": failed, "gates": gates,
            "verdict": verdict["verdict"] if verdict else "", "reasons": redact(reasons),
            "failed_steps": len(failed_steps),
            "error_count": len(failed_steps) if verdict else max(len(failed_steps), len(bad_lines)),
            "errors": [redact(l.strip()[:200]) for l in bad_lines[:5]],
            "seconds": secs, "tokens": rec.get("tokens"), "cost_usd": rec.get("cost_usd"),
            "tool_calls": rec.get("tool_calls") or (len(rec["steps"]) if rec.get("steps") else None),
            "steps_from": "transcript" if rec.get("steps") else "answer", "steps": steps}


def agent_detail(task: str, name: str) -> dict:
    f = live.live_dir(ROOT, task) / "agents" / name
    rec = json.loads(f.read_text(encoding="utf-8"))
    rec = {k: redact(v) if isinstance(v, str) else v for k, v in rec.items()}
    return {"file": name, "task_id": task, **rec, "summary": agent_summary(rec)}


FINDING = re.compile(r"^\s*(?P<file>[\w./@-]+\.[A-Za-z0-9]{1,8}):(?P<line>\d+)(?::\d+)?:?\s+(?P<rest>.+)$")
SEVERITY = re.compile(r"\b(CRITICAL|HIGH|MEDIUM|LOW|ERROR|WARNING|WARN|INFO)\b", re.I)
COUNTS = [(re.compile(r"\b(\d+) passed\b"), "passed"), (re.compile(r"\b(\d+) failed\b"), "failed"),
          (re.compile(r"\b(\d+) (?:errors?|issues?|problems?)\b", re.I), "findings"),
          (re.compile(r"leaks found: (\d+)"), "findings")]


def tool_of(cmd: str) -> str:
    """The programs a gate command runs, after the for_stack and need guards (e.g. "ruff, selftest")."""
    return ", ".join(catalog.program_of(cmd)) or "shell"


def gate_detail(task: str, name: str) -> dict:
    """One gate run: per command its gate, tool, exit code, time, counts and findings; the whole log too."""
    f = build_status.evidence_file(task, name)
    text = f.read_text(encoding="utf-8", errors="replace")
    stamp = name.removesuffix(".log")
    results = next((r["results"] for r in gate_runs(task) if r["stamp"] == stamp), [])
    checks: list[dict] = []
    cur = None
    for line in text.splitlines():
        m = re.match(r"^== (GT-[A-Z0-9]+): (.*)$", line)
        if m:
            cur = {"gate": m.group(1), "command": redact(m.group(2))[:400], "tool": tool_of(m.group(2)),
                   "exit": None, "seconds": None, "version": "", "counts": {}, "findings": [], "lines": 0}
            checks.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^-- exit (\d+) in (\d+)s$", line)
        if m:
            cur["exit"], cur["seconds"] = int(m.group(1)), int(m.group(2))
            continue
        cur["lines"] += 1
        if not cur["version"] and ((v := re.search(r"(?i)\bversion\s*:?\s*v?(\d+\.\d+(?:\.\d+)?)", line))
                                   or (v := re.match(rf"^{re.escape(cur['tool'])}\s+v?(\d+\.\d+(?:\.\d+)?)\s*$", line.strip(), re.I))):
            cur["version"] = v.group(1)
        for rx, key in COUNTS:
            for n in rx.findall(line):
                cur["counts"][key] = cur["counts"].get(key, 0) + int(n)
        if len(cur["findings"]) < 100 and (fm := FINDING.match(line)):
            rest = fm.group("rest")
            rule = re.match(r"^\[?([A-Z]{1,5}\d{1,5}|[a-z][\w-]+/[\w-]+|[\w.-]+-[\w.-]+)\]?:?\s+", rest)
            sev = SEVERITY.search(rest)
            cur["findings"].append({"file": fm.group("file"), "line": int(fm.group("line")),
                                    "rule": rule.group(1) if rule else "",
                                    "severity": sev.group(1).upper() if sev else "",
                                    "message": redact(SEVERITY.sub("", rest[rule.end():] if rule else rest, count=1).strip())[:240]})
    for c in checks:
        if c["exit"] is None:
            c["note"] = "exit code and time not in this log (written by an older run_gates.sh)"
        c["result"] = "NOT_RUN" if c["exit"] == 99 else "FAIL" if c["exit"] not in (None, 0) else "PASS" if c["exit"] == 0 else ""
    # a check that failed was run again on the base commit ("compared with"): that result is the one that counts
    kept: list[dict] = []
    for c in checks:
        if c["command"].startswith("compared with ") and kept and kept[-1]["gate"] == c["gate"]:
            if c["exit"] == 0 and kept[-1]["result"] == "FAIL":
                kept[-1].update(result="PASS", note="Only findings that main has already; this task adds none.")
            continue
        kept.append(c)
    checks = kept
    return {"file": name, "task": task, "stamp": stamp, "results": results, "checks": checks,
            "text": redact(text[-LOG_MAX:]), "cut": len(text) > LOG_MAX}


def gate_log(task: str, name: str) -> dict:
    return gate_detail(task, name)


# ---------- GitHub Actions (read-only, through gh) ----------

def github_repo() -> str:
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True,
                             timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?$", url)
    return m.group(1) if m else ""


def gh_get(path: str, raw: bool = False):
    hit = CI_CACHE.get(path)
    if hit and time.time() - hit[0] < CI_TTL:
        return hit[1]
    if not shutil.which("gh"):
        raise RuntimeError("GitHub CLI (gh) is not installed: local gate logs are shown instead")
    r = subprocess.run(["gh", "api", "-X", "GET", path], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError("gh api failed (is gh signed in?): " + redact(r.stderr.strip()[:300]))
    val = r.stdout if raw else json.loads(r.stdout or "{}")
    CI_CACHE[path] = (time.time(), val)
    return val


def ci_runs(task: str) -> dict:
    repo = github_repo()
    if not repo:
        return {"repo": "", "runs": [], "note": "no GitHub remote named origin"}
    q = "per_page=15" + (f"&branch=task/{task}" if task != "all" else "")
    try:
        data = gh_get(f"repos/{repo}/actions/runs?{q}")
    except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as e:
        return {"repo": repo, "runs": [], "note": str(e)}
    runs = [{"id": r["id"], "name": r.get("name", ""), "branch": r.get("head_branch", ""), "event": r.get("event", ""),
             "status": r.get("status", ""), "conclusion": r.get("conclusion") or "", "at": r.get("created_at", ""),
             "sha": (r.get("head_sha") or "")[:8]} for r in data.get("workflow_runs", [])]
    return {"repo": repo, "runs": runs, "note": ""}


def secs_between(a: str, b: str):
    try:
        return int((dt.datetime.fromisoformat(b.replace("Z", "+00:00")) -
                    dt.datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds())
    except (AttributeError, TypeError, ValueError):
        return None


def ci_jobs(run_id: int) -> dict:
    """A run: workflow, trigger, branch and commit, attempt, time; each job with its steps, time and annotations;
    the artifacts. Read-only GitHub calls."""
    repo = github_repo()
    run = gh_get(f"repos/{repo}/actions/runs/{run_id}")
    data = gh_get(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=50")
    try:
        arts = gh_get(f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=50").get("artifacts", [])
    except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError):
        arts = []
    jobs = []
    wf = catalog.ci_workflow(ROOT)
    for j in data.get("jobs", []):
        notes = []
        if j.get("conclusion") and j.get("conclusion") != "success":
            try:
                notes = gh_get(f"repos/{repo}/check-runs/{j['id']}/annotations?per_page=50")
            except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError):
                notes = []
        jobs.append({"id": j["id"], "name": j.get("name", ""), "status": j.get("status", ""),
                     "conclusion": j.get("conclusion") or "", "runner": j.get("runner_name") or "",
                     "seconds": secs_between(j.get("started_at"), j.get("completed_at")),
                     "steps": [{"name": st.get("name", ""), "number": st.get("number"),
                                "conclusion": st.get("conclusion") or st.get("status", ""),
                                "seconds": secs_between(st.get("started_at"), st.get("completed_at"))}
                               for st in j.get("steps") or []],
                     "annotations": [{"level": a.get("annotation_level", ""), "file": a.get("path", ""),
                                      "line": a.get("start_line"), "title": redact(a.get("title") or ""),
                                      "message": redact((a.get("message") or "")[:400])} for a in notes
                                     if isinstance(a, dict)],
                     "declared": next((d["id"] for d in wf["jobs"] if j.get("name", "") == d["id"]
                                       or j.get("name", "").startswith(d["id"] + " (")), ""),
                     "gates": job_gates(repo, j)})
    return {"run": run_id, "workflow": run.get("name", ""), "event": run.get("event", ""),
            "branch": run.get("head_branch", ""), "sha": (run.get("head_sha") or "")[:8],
            "title": redact(run.get("display_title") or ""), "attempt": run.get("run_attempt", 1),
            "status": run.get("status", ""), "conclusion": run.get("conclusion") or "",
            "at": run.get("created_at", ""), "seconds": secs_between(run.get("run_started_at") or run.get("created_at"),
                                                                     run.get("updated_at")),
            "jobs": jobs, "workflow_file": wf,
            "artifacts": [{"name": a.get("name", ""), "bytes": a.get("size_in_bytes", 0), "expired": a.get("expired", False)}
                          for a in arts]}


def job_gates(repo: str, j: dict) -> list[dict]:
    """Gate results a CI job printed (run_gates.sh writes 'GT-X PASS|FAIL|NOT_RUN' lines); none while it runs."""
    if j.get("status") != "completed" or j.get("conclusion") == "skipped":
        return []
    try:
        text = gh_get(f"repos/{repo}/actions/jobs/{j['id']}/logs", raw=True)
    except (RuntimeError, subprocess.SubprocessError, OSError):
        return []
    out = []
    for g, res, note in re.findall(r"^\S*\s?(GT-[A-Z0-9-]+) (PASS|FAIL|NOT_RUN)(.*)$", str(text), re.M):
        out.append({"gate": g, "result": res, "note": redact(note.strip())[:200]})
    return out


def ci_log(job_id: int) -> dict:
    repo = github_repo()
    text = gh_get(f"repos/{repo}/actions/jobs/{job_id}/logs", raw=True)
    text = re.sub(r"^\S+Z ", "", text, flags=re.M)  # drop the timestamp GitHub puts on each line
    return {"job": job_id, "text": redact(text[-LOG_MAX:]), "cut": len(text) > LOG_MAX}


def recent_agents(limit: int = 100) -> list[dict]:
    """Running agents first, then the newest."""
    runs = sorted((a for t in all_tasks_with_live() for a in agent_files(t)), key=lambda a: a["started"], reverse=True)
    return sorted(runs, key=lambda a: a["status"] != "running")[:limit]


# ---------- delivery workflow (BPMN): read, check, draw; a person imports it with tools/delivery/delivery_flow.py ----------

def delivery():
    sys.path.insert(0, str(ROOT / "tools/delivery"))
    sys.path.insert(0, str(HERE.parent / "delivery"))
    import delivery_flow  # noqa: PLC0415
    return delivery_flow


def workflow_info(path: pathlib.Path) -> dict:
    df = delivery()
    problems, model = df.check(path, ROOT)
    plan = df.plan(path, ROOT) if model and not problems else None
    return {"version": df.version(path), "problems": problems, "model": model, "plan": plan,
            "undescribed": df.undescribed(model, df.roles(ROOT)) if model else [],
            "estimate": estimate(plan) if plan else None}


def estimate(plan: dict) -> dict:
    """What one run of the workflow costs, from state/effort.csv (tools/delivery/delivery_flow.py estimate)."""
    return delivery().estimate(plan, ROOT)


def approvals_table() -> list[list[str]]:
    return build_status.table_rows(build_status.read(ROOT / ".claude/delivery/APPROVALS.md"))


def _clean(v):
    if isinstance(v, str):
        return redact(v)
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return v


def workflow_review() -> dict | None:
    """The last AI review of a proposed workflow (tools/delivery/propose.py): the local record in .cpk/live/ when it is
    newer, else the newest report that came in with a merged proposal (.claude/delivery/reviews/)."""
    cands = [ROOT / ".cpk/live/workflow-review.json"] + sorted((ROOT / ".claude/delivery/reviews").glob("*.json"))
    cands = [f for f in cands if f.is_file()]
    if not cands:
        return None
    f = max(cands, key=lambda p: p.stat().st_mtime)
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    data.pop("report", None)
    return _clean({**data, "source": f.relative_to(ROOT).as_posix()})


def workflow_current() -> dict:
    f = ROOT / ".claude/delivery/WORKFLOW.bpmn"
    info = workflow_info(f) if f.is_file() else {"version": "", "problems": [], "model": None, "plan": None}
    return {"exists": f.is_file(), "on": delivery().is_on(ROOT), **info, "approvals": approvals_table(), "review": workflow_review(),
            "templates": [{"name": k, "what": v} for k, v in delivery().TEMPLATES.items()]}


def workflow_for_task(task: str) -> dict:
    kept = ROOT / "evidence" / task / "workflow.bpmn"
    cur = ROOT / ".claude/delivery/WORKFLOW.bpmn"
    f = kept if kept.is_file() else cur
    if not f.is_file() or not delivery().for_task(task, ROOT)[0]:
        return {"exists": False}
    return {"exists": True, "kept": f == kept, **workflow_info(f)}


def workflow_template(name: str) -> dict:
    df = delivery()
    text = df.template(name, ROOT)
    tmp = ROOT / ".cpk" / "live" / f"template-{name}.bpmn"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    live.live_dir(ROOT, "adhoc")  # writes .cpk/live/.gitignore
    tmp.write_text(text, encoding="utf-8")
    return {"name": name, **workflow_info(tmp)}


def check_upload(body: bytes) -> dict:
    """Check a BPMN file sent by the page: nothing is stored or changed."""
    tmp = ROOT / ".cpk" / "live" / f"check-{secrets.token_hex(6)}.bpmn"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    live.live_dir(ROOT, "adhoc")
    try:
        tmp.write_bytes(body)
        return workflow_info(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def output_file(task: str, stamp: str, token: str) -> dict:
    """An output file named by a data object of the task's workflow, with {task} and {stamp} filled in."""
    wf = workflow_for_task(task)
    model = wf.get("model") or {}
    names = {d["name"] for d in (model.get("data") or {}).values()}
    try:
        name = urllib.parse.unquote(token)
    except ValueError:
        name = ""
    if name not in names:
        raise FileNotFoundError(name)
    if name.startswith("artifact:"):
        return {"name": name, "artifact": name.split(":", 1)[1], "text": "", "missing": False,
                "note": "a CI artifact: open the CI run to see it"}
    rel = name.replace("{task}", task).replace("{stamp}", stamp)
    prefix = f"evidence/{task}/"
    path, bases = ROOT / rel, [ROOT.resolve()]
    wt = build_status.worktree_of(task)
    if rel.startswith(prefix):
        path = build_status.evidence_file(task, rel[len(prefix):])
        if wt:
            bases.append((wt / "evidence" / task).resolve())
    path = path.resolve()
    if not any(b in path.parents for b in bases) or not path.is_file():
        return {"name": name, "path": rel, "missing": True, "text": ""}
    raw = path.read_bytes()[:LOG_MAX]
    return {"name": name, "path": rel, "missing": False, "bytes": path.stat().st_size,
            "text": redact(raw.decode("utf-8", errors="replace")), "cut": path.stat().st_size > LOG_MAX}


# ---------- server ----------

ROUTES = [
    (re.compile(r"^/api/board$"), lambda m: board()),
    (re.compile(r"^/api/gates$"), lambda m: catalog.catalog(ROOT)),
    (re.compile(r"^/api/task/(T\d{3,}|adhoc)$"), lambda m: task_detail(m.group(1))),
    (re.compile(r"^/api/agents$"), lambda m: {"agents": recent_agents()}),
    (re.compile(r"^/api/agent/(T\d{3,}|adhoc)/([\w.-]{1,120}\.json)$"), lambda m: agent_detail(m.group(1), m.group(2))),
    (re.compile(r"^/api/gate/(T\d{3,}|adhoc)/(\d{8}-\d{6}\.log)$"), lambda m: gate_log(m.group(1), m.group(2))),
    (re.compile(r"^/api/ci/(T\d{3,}|adhoc|all)$"), lambda m: ci_runs(m.group(1))),
    (re.compile(r"^/api/ci/run/(\d{1,20})$"), lambda m: ci_jobs(int(m.group(1)))),
    (re.compile(r"^/api/ci/job/(\d{1,20})$"), lambda m: ci_log(int(m.group(1)))),
    (re.compile(r"^/api/workflow/current$"), lambda m: workflow_current()),
    (re.compile(r"^/api/workflow/task/(T\d{3,}|adhoc)$"), lambda m: workflow_for_task(m.group(1))),
    (re.compile(r"^/api/workflow/template/(standard|parallel|review-board|docs-only|bugfix|hotfix)$"), lambda m: workflow_template(m.group(1))),
    (re.compile(r"^/api/output/(T\d{3,}|adhoc)/(\d{8}-\d{6}|none)/([\w%.{}:/-]{1,300})$"),
     lambda m: output_file(m.group(1), m.group(2), m.group(3))),
]
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/flow.js": ("flow.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8")}
HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache",
           "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
                                      "frame-ancestors 'none'", "X-Frame-Options": "DENY"}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "koa-status"
    key = ""          # access key, required with --lan
    hosts: set = set()

    def log_message(self, fmt, *args):  # quiet
        pass

    def send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in {**HEADERS, **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def deny(self, code: int, msg: str) -> None:
        self.send(code, json.dumps({"error": msg}).encode(), "application/json")

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        if self.hosts and self.headers.get("Host", "") not in self.hosts:
            return self.deny(403, "unexpected Host header")  # DNS rebinding
        if self.key:
            given = urllib.parse.parse_qs(url.query).get("key", [""])[0] or self.headers.get("X-Key", "")
            if not secrets.compare_digest(given, self.key):
                return self.deny(401, "add ?key=<access key> (printed when the server started)")
        if url.path in STATIC:
            name, ctype = STATIC[url.path]
            return self.send(200, (WEB / name).read_bytes(), ctype)
        if url.path == "/workflow.bpmn" and (ROOT / ".claude/delivery/WORKFLOW.bpmn").is_file():
            return self.send(200, (ROOT / ".claude/delivery/WORKFLOW.bpmn").read_bytes(), "application/xml",
                             {"Content-Disposition": 'attachment; filename="WORKFLOW.bpmn"'})
        m = re.match(r"^/workflow/template/(standard|parallel|review-board|docs-only|bugfix|hotfix)\.bpmn$", url.path)
        if m:
            return self.send(200, delivery().template(m.group(1), ROOT).encode("utf-8"), "application/xml",
                             {"Content-Disposition": f'attachment; filename="{m.group(1)}.bpmn"'})
        for rx, fn in ROUTES:
            m = rx.match(url.path)
            if m:
                try:
                    body = json.dumps(fn(m), ensure_ascii=False).encode()
                except FileNotFoundError:
                    return self.deny(404, "not found")
                except Exception as e:  # noqa: BLE001
                    return self.deny(500, html.escape(redact(str(e))[:300]))
                tag = '"' + hashlib.sha1(body).hexdigest()[:20] + '"'  # noqa: S324  (a change marker, not security)
                if self.headers.get("If-None-Match") == tag:
                    return self.send(304, b"", "application/json; charset=utf-8", {"ETag": tag})
                return self.send(200, body, "application/json; charset=utf-8", {"ETag": tag})
        return self.deny(404, "not found")

    def do_POST(self):  # noqa: N802  (read-only: the one POST checks a file and stores nothing)
        url = urllib.parse.urlsplit(self.path)
        if url.path != "/api/workflow/check":
            return self.deny(405, "read-only")
        if self.hosts and self.headers.get("Host", "") not in self.hosts:
            return self.deny(403, "unexpected Host header")
        origin = self.headers.get("Origin", "")
        if origin and urllib.parse.urlsplit(origin).netloc not in (self.hosts or {self.headers.get("Host", "")}):
            return self.deny(403, "another site may not send files here")
        if self.key:
            given = urllib.parse.parse_qs(url.query).get("key", [""])[0] or self.headers.get("X-Key", "")
            if not secrets.compare_digest(given, self.key):
                return self.deny(401, "add ?key=<access key>")
        size = int(self.headers.get("Content-Length") or 0)
        if size <= 0 or size > 2_000_000:
            return self.deny(413, "send one BPMN file of at most 2 MB")
        try:
            body = json.dumps(check_upload(self.rfile.read(size)), ensure_ascii=False).encode()
        except Exception as e:  # noqa: BLE001
            return self.deny(400, html.escape(redact(str(e))[:300]))
        return self.send(200, body, "application/json; charset=utf-8")

    do_PUT = do_DELETE = do_PATCH = do_POST


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--lan", action="store_true", help="listen on all interfaces, with an access key")
    a = ap.parse_args()
    host = "0.0.0.0" if a.lan else "127.0.0.1"  # noqa: S104  (only with --lan, and then a key is required)
    if a.lan:
        Handler.key = secrets.token_urlsafe(16)
    else:
        Handler.hosts = {f"127.0.0.1:{a.port}", f"localhost:{a.port}"}
    srv = http.server.ThreadingHTTPServer((host, a.port), Handler)
    print(f"KOA Kit progress page: http://127.0.0.1:{a.port}/" + (f"?key={Handler.key}" if a.lan else ""))
    if a.lan:
        print(f"On another device on this network: http://<this machine's IP>:{a.port}/?key={Handler.key}")
        print("Anyone on the network with this address can read task logs. Stop with Ctrl+C when done.")
    print("Reads local files only and calls no model (no token cost). Ctrl+C to stop.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
