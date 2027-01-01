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
import live  # noqa: E402
from redact import redact  # noqa: E402

ROOT = build_status.ROOT
WEB = HERE / "web"
COLUMNS = {"todo": ("Not started", ("draft", "approved")), "running": ("Running", ("doing", "review")),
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
    text = build_status.read(ROOT / "evidence" / task / "summary.md")
    runs = []
    for m in re.finditer(r"^## (\S+)(?: sha=(\S+))?\n(.*?)(?=^## |\Z)", text, re.M | re.S):
        stamp, sha, body = m.group(1), m.group(2) or "", m.group(3)
        results = re.findall(r"^(GT-[A-Z0-9]+)\s+(PASS|FAIL|NOT_RUN)(.*)$", body, re.M)
        log = f"{stamp}.log"
        runs.append({"stamp": stamp, "sha": sha, "results": [{"gate": g, "result": r, "note": n.strip()}
                                                             for g, r, n in results],
                     "log": log if (ROOT / "evidence" / task / log).exists() else ""})
    return runs


def board() -> dict:
    data = build_status.collect()
    running_agents = {t: [a for a in agent_files(t) if a["status"] == "running"] for t in all_tasks_with_live()}
    cols = {k: {"title": v[0], "tasks": []} for k, v in COLUMNS.items()}
    for r in data["rows"]:
        col = next((k for k, v in COLUMNS.items() if r["status"] in v[1]), "todo")
        label = build_status.STATUS.get(r["status"], (r["status"], "idle"))
        cols[col]["tasks"].append({
            "id": r["id"], "title": r["title"], "status": r["status"], "label": label[0], "tone": label[1],
            "gates": r["gates"], "review": r["review"], "rounds": r["rounds"], "max_rounds": r["max_rounds"],
            "reason": r["reason"], "usd": round(r["usd"], 2), "tokens": r["tokens"],
            "running": [a["agent"] for a in running_agents.get(r["id"], [])]})
    return {"project": build_status.PROJECT, "columns": cols, "open": data["open"], "decisions": data["decisions"],
            "humans": data["humans"], "updated": data["updated"], "total_usd": round(data["total_usd"], 2),
            "total_tokens": data["total_tokens"], "adhoc_running": len(running_agents.get("adhoc", []))}


def task_detail(task: str) -> dict:
    data = build_status.collect()
    row = next((r for r in data["rows"] if r["id"] == task), None)
    history = []
    for e in read_jsonl(live.live_dir(ROOT, task) / "events.jsonl"):
        history.append({"at": e.get("at", ""), "kind": e.get("kind", ""),
                        "text": ", ".join(f"{k}: {v}" for k, v in e.items() if k not in ("at", "kind") and v != "")})
    for run in gate_runs(task):
        stamp = run["stamp"]
        at = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}" \
            if re.fullmatch(r"\d{8}-\d{6}", stamp) else stamp
        bad = [x["gate"] for x in run["results"] if x["result"] == "FAIL"]
        history.append({"at": at, "kind": "gates", "log": run["log"],
                        "text": ("failed: " + ", ".join(bad)) if bad else f"{len(run['results'])} gates, none failed"})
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


def agent_detail(task: str, name: str) -> dict:
    f = live.live_dir(ROOT, task) / "agents" / name
    rec = json.loads(f.read_text(encoding="utf-8"))
    return {"file": name, "task_id": task, **{k: redact(v) if isinstance(v, str) else v for k, v in rec.items()}}


def gate_log(task: str, name: str) -> dict:
    f = ROOT / "evidence" / task / name
    text = f.read_text(encoding="utf-8", errors="replace")
    return {"file": name, "task": task, "text": redact(text[-LOG_MAX:]), "cut": len(text) > LOG_MAX}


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


def ci_jobs(run_id: int) -> dict:
    repo = github_repo()
    data = gh_get(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=50")
    return {"run": run_id, "jobs": [{"id": j["id"], "name": j.get("name", ""), "status": j.get("status", ""),
                                     "conclusion": j.get("conclusion") or "",
                                     "steps": [{"name": s.get("name", ""), "conclusion": s.get("conclusion") or
                                                s.get("status", "")} for s in j.get("steps") or []]}
                                    for j in data.get("jobs", [])]}


def ci_log(job_id: int) -> dict:
    repo = github_repo()
    text = gh_get(f"repos/{repo}/actions/jobs/{job_id}/logs", raw=True)
    text = re.sub(r"^\S+Z ", "", text, flags=re.M)  # drop the timestamp GitHub puts on each line
    return {"job": job_id, "text": redact(text[-LOG_MAX:]), "cut": len(text) > LOG_MAX}


def recent_agents(limit: int = 100) -> list[dict]:
    """Running agents first, then the newest."""
    runs = sorted((a for t in all_tasks_with_live() for a in agent_files(t)), key=lambda a: a["started"], reverse=True)
    return sorted(runs, key=lambda a: a["status"] != "running")[:limit]


# ---------- server ----------

ROUTES = [
    (re.compile(r"^/api/board$"), lambda m: board()),
    (re.compile(r"^/api/task/(T\d{3,}|adhoc)$"), lambda m: task_detail(m.group(1))),
    (re.compile(r"^/api/agents$"), lambda m: {"agents": recent_agents()}),
    (re.compile(r"^/api/agent/(T\d{3,}|adhoc)/([\w.-]{1,120}\.json)$"), lambda m: agent_detail(m.group(1), m.group(2))),
    (re.compile(r"^/api/gate/(T\d{3,}|adhoc)/(\d{8}-\d{6}\.log)$"), lambda m: gate_log(m.group(1), m.group(2))),
    (re.compile(r"^/api/ci/(T\d{3,}|adhoc|all)$"), lambda m: ci_runs(m.group(1))),
    (re.compile(r"^/api/ci/run/(\d{1,20})$"), lambda m: ci_jobs(int(m.group(1)))),
    (re.compile(r"^/api/ci/job/(\d{1,20})$"), lambda m: ci_log(int(m.group(1)))),
]
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8")}
HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
           "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
                                      "frame-ancestors 'none'", "X-Frame-Options": "DENY"}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "koa-status"
    key = ""          # access key, required with --lan
    hosts: set = set()

    def log_message(self, fmt, *args):  # quiet
        pass

    def send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in HEADERS.items():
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
        for rx, fn in ROUTES:
            m = rx.match(url.path)
            if m:
                try:
                    body = json.dumps(fn(m), ensure_ascii=False).encode()
                except FileNotFoundError:
                    return self.deny(404, "not found")
                except Exception as e:  # noqa: BLE001
                    return self.deny(500, html.escape(redact(str(e))[:300]))
                return self.send(200, body, "application/json; charset=utf-8")
        return self.deny(404, "not found")

    def do_POST(self):  # noqa: N802  (read-only server)
        self.deny(405, "read-only")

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
