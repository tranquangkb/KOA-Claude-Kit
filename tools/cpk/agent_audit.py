#!/usr/bin/env python3
"""Agent audit: after some work, look at what each role cost and how often its work came back, and suggest changes.

Reads (never changes):
  state/effort.csv          - one row per Claude run: date, task, agent, runs, tokens, cost_usd, minutes, result
  evidence/<task>/summary.md - gate results per run (which gates fail most)
  .claude/roles.yaml         - roles, their model and effort, token limits
  CLAUDE.md, .claude/rules/  - what every session loads (tokens estimated as characters / 4)
Writes:
  evidence/audit/agent-audit-<date>.md and .json - the report
  OPEN.md                     - one row per suggestion (AUD-xxxxxx), unless --no-open
  evidence/audit/last.json    - how many runs were seen, for the orchestrator's "every N runs"

It only suggests. Each model suggestion comes with the `cpk_init.py models --set ... --yes` command the approver runs if
they agree. Run it by hand (`python tools/cpk/cpk_init.py audit`) or let the orchestrator run it every
token.audit_every_runs runs (default 20).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import models  # noqa: E402

FAIL = {"gate_fail", "fail", "claude_error", "review_error"}
ERROR = {"claude_error", "review_error"}
LADDER = [("haiku", "low"), ("haiku", "medium"), ("sonnet", "low"), ("sonnet", "medium"), ("sonnet", "high"),
          ("opus", "medium"), ("opus", "high")]
FLOOR = {"writer": ("sonnet", "low"), "tester": ("haiku", "low"), "reviewer": ("sonnet", "high"),
         "checker": ("haiku", "medium")}


def read_roles(root: pathlib.Path) -> dict:
    p = root / ".claude/roles.yaml"
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore  # noqa: PLC0415
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")))


def rows(root: pathlib.Path, since: str | None) -> list[dict]:
    f = root / "state/effort.csv"
    if not f.exists():
        return []
    out = [r for r in csv.DictReader(f.open(encoding="utf-8")) if r.get("agent")]
    return [r for r in out if not since or (r.get("date") or "") >= since]


def step(model: str, effort: str, up: bool) -> tuple[str, str] | None:
    cur = (model, effort if effort in ("low", "medium", "high") else "high")
    if cur not in LADDER:
        return None
    i = LADDER.index(cur) + (1 if up else -1)
    return LADDER[i] if 0 <= i < len(LADDER) else None


def role_stats(data: list[dict]) -> dict[str, dict]:
    by = defaultdict(list)
    for r in data:
        by[r["agent"]].append(r)
    total = sum(float(r.get("cost_usd") or 0) for r in data) or 1.0
    out = {}
    for name, rs in by.items():
        tasks = defaultdict(list)
        for r in rs:
            tasks[r.get("task", "?")].append(r)
        first_ok = sum(1 for t in tasks.values() if (t[0].get("result") or "") not in FAIL)
        cost = sum(float(r.get("cost_usd") or 0) for r in rs)
        out[name] = {
            "rows": len(rs), "runs": sum(int(float(r.get("runs") or 1)) for r in rs), "tasks": len(tasks),
            "cost_usd": round(cost, 2), "cost_share": round(cost / total, 2),
            "cost_per_task": round(cost / max(len(tasks), 1), 2),
            "tokens_in": sum(int(float(r.get("input_tokens") or 0)) for r in rs),
            "tokens_out": sum(int(float(r.get("output_tokens") or 0)) for r in rs),
            "rounds_per_task": round(sum(len(t) for t in tasks.values()) / max(len(tasks), 1), 2),
            "first_try_ok": round(first_ok / max(len(tasks), 1), 2),
            "fail_rate": round(sum(1 for r in rs if (r.get("result") or "") in FAIL) / len(rs), 2),
            "error_rate": round(sum(1 for r in rs if (r.get("result") or "") in ERROR) / len(rs), 2),
        }
    return out


def gate_fails(root: pathlib.Path, since: str | None) -> dict[str, int]:
    cnt: dict[str, int] = defaultdict(int)
    stamp = (since or "").replace("-", "")
    for f in (root / "evidence").glob("*/summary.md"):
        if f.parent.name in ("audit", "ci") or f.parent.name.startswith("ci-"):
            continue
        keep = not stamp
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"## (\d{8})-", line)
            if m:
                keep = not stamp or m.group(1) >= stamp
            g = re.match(r"(GT-[A-Z]+) FAIL", line)
            if g and keep:
                cnt[g.group(1)] += 1
    return dict(sorted(cnt.items(), key=lambda x: -x[1]))


def context(root: pathlib.Path) -> dict:
    """Always-loaded tokens (via context_budget.py), big always-loaded rules, and path rules that match no file."""
    out = {"always_loaded_tokens": None, "cap": None, "big_rules": [], "dead_rules": []}
    cb = root / "tools/cpk/context_budget.py"
    if cb.exists():
        r = subprocess.run([sys.executable, str(cb)], cwd=root, capture_output=True, text=True)
        m = re.search(r"about (\d+) tokens \(cap (\d+)\)", r.stdout)
        if m:
            out["always_loaded_tokens"], out["cap"] = int(m.group(1)), int(m.group(2))
    try:
        files = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True).stdout.splitlines()
    except OSError:
        files = []
    for p in sorted((root / ".claude/rules").glob("**/*.md")):
        text = p.read_text(encoding="utf-8", errors="replace")
        rel = p.relative_to(root).as_posix()
        fm = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
        globs = re.findall(r'^\s*-\s*"?([^"\n]+)"?\s*$', fm.group(1), re.M) if fm and "paths:" in fm.group(1) else []
        if not globs:
            if len(text) // 4 > 800:
                out["big_rules"].append({"file": rel, "tokens": len(text) // 4})
        elif files and not any(re.fullmatch(glob_re(g), f) for g in globs for f in files):
            out["dead_rules"].append({"file": rel, "paths": globs})
    return out


def glob_re(g: str) -> str:
    out, i = "", 0
    while i < len(g):
        if g.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif g.startswith("**", i):
            out, i = out + ".*", i + 2
        elif g[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif g[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(g[i]), i + 1
    return out


def suggest(roles: dict, stats: dict, gates: dict, ctx: dict, data: list[dict], min_runs: int) -> list[dict]:
    sug = []
    agents = {a["name"]: a for a in roles.get("agents", [])}
    budget = float(roles.get("token", {}).get("task_budget_usd", 10.0))

    def add(key, item, text, action):
        sug.append({"id": "AUD-" + hashlib.sha256(key.encode()).hexdigest()[:6], "item": item, "text": text,
                    "action": action})

    for name, s in sorted(stats.items(), key=lambda x: -x[1]["cost_usd"]):
        a = agents.get(name)
        if not a:
            continue
        k, model, effort = models.kind(a), a.get("model", "sonnet"), a.get("effort", "medium")
        if s["rows"] < min_runs:
            continue
        if k in ("writer", "tester") and s["first_try_ok"] >= 0.8 and s["rounds_per_task"] <= 1.3:
            nxt = step(model, effort, up=False)
            if nxt and LADDER.index(nxt) >= LADDER.index(FLOOR[k]):
                add(f"down:{name}:{nxt}", f"{name}: try {nxt[0]}/{nxt[1]}",
                    f"{name} ({model}/{effort}) passed the gates first time in {s['first_try_ok']:.0%} of {s['tasks']} tasks "
                    f"and cost {s['cost_usd']} USD ({s['cost_share']:.0%} of all). A cheaper setting may do the same work.",
                    f"python tools/cpk/cpk_init.py models --set {name}={nxt[0]}:{nxt[1]} --yes   (audit again after ~10 tasks)")
        if k in ("writer", "tester") and (s["first_try_ok"] < 0.5 or s["rounds_per_task"] >= 2.5):
            nxt = step(model, effort, up=True)
            add(f"up:{name}:{nxt}", f"{name}: work comes back often",
                f"{name} ({model}/{effort}) passed first time in only {s['first_try_ok']:.0%} of {s['tasks']} tasks, "
                f"{s['rounds_per_task']} rounds per task. Smaller tasks with clearer briefs often help more than a bigger model.",
                (f"python tools/cpk/cpk_init.py models --set {name}={nxt[0]}:{nxt[1]} --yes, or split the tasks"
                 if nxt else "split the tasks; sharpen the briefs and the rules for the failing gates"))
        if k == "reviewer" and s["cost_share"] >= 0.4:
            add(f"rev:{name}", f"{name}: {s['cost_share']:.0%} of the cost",
                f"{name} ({model}/{effort}) takes {s['cost_share']:.0%} of the cost. Small diffs may not need this model.",
                f"keep it if reviews catch real problems; else python tools/cpk/cpk_init.py models --set {name}=sonnet:high --yes")
        if s["error_rate"] >= 0.2:
            add(f"err:{name}", f"{name}: {s['error_rate']:.0%} of runs ended in an error",
                f"{name} runs ended in a Claude or review error {s['error_rate']:.0%} of the time "
                "(turn or cost cap reached, unreadable answer).",
                "see evidence/<task>/claude-runs.jsonl; raise token.max_turns or max_budget_usd in roles.yaml if the cap was hit")
    per_task = defaultdict(float)
    for r in data:
        per_task[r.get("task", "?")] += float(r.get("cost_usd") or 0)
    hot = [f"{t} ({c:.2f})" for t, c in sorted(per_task.items(), key=lambda x: -x[1]) if c >= 0.8 * budget]
    if hot:
        add("budget:" + ",".join(hot), "tasks near the cost cap",
            f"These tasks used 80% or more of token.task_budget_usd ({budget} USD): {', '.join(hot[:5])}.",
            "split such tasks into smaller briefs; check which role spent most in the table")
    if gates:
        top = list(gates.items())[:3]
        add("gates:" + ",".join(g for g, _ in top), "gates that fail most",
            "Most failed gates: " + ", ".join(f"{g} ({n})" for g, n in top) + ".",
            "read the logs in evidence/<task>/; add a short rule or example for the usual mistake in .claude/rules/project/")
    if ctx["always_loaded_tokens"] and ctx["cap"] and ctx["always_loaded_tokens"] > 0.8 * ctx["cap"]:
        add("ctx", "always-loaded context near the cap",
            f"Every session loads about {ctx['always_loaded_tokens']} tokens (cap {ctx['cap']}), paid on every run.",
            "add `paths:` to rules that apply to one kind of file; move long guidance into a skill")
    for b in ctx["big_rules"]:
        add("big:" + b["file"], f"{b['file']} is loaded every time",
            f"{b['file']} (about {b['tokens']} tokens) has no `paths:` so every session loads it.",
            "add `paths:` if it is for some files only, or shorten it")
    for d in ctx["dead_rules"]:
        add("dead:" + d["file"], f"{d['file']} never loads",
            f"No tracked file matches its paths ({', '.join(d['paths'])}).", "fix the paths or remove the rule")
    used = set(stats)
    idle = [n for n in agents if n not in used]
    if data and idle:
        add("idle:" + ",".join(sorted(idle)), "roles with no runs",
            f"No runs in this period for: {', '.join(sorted(idle))}.", "nothing to do if they are for later work")
    return sug


def add_open_rows(root: pathlib.Path, sug: list[dict]) -> int:
    op = root / "OPEN.md"
    if not op.exists():
        return 0
    text = op.read_text(encoding="utf-8")
    today = dt.date.today().isoformat()
    new = [f"| {s['id']} | {today} | Agent audit: {cell(s['text'])} | {cell(s['action'])} | open |"
           for s in sug if s["id"] not in text and not s["item"].startswith("roles with no runs")]
    if new:
        op.write_text(text.rstrip("\n") + "\n" + "\n".join(new) + "\n", encoding="utf-8")
    return len(new)


def cell(s: str) -> str:
    return s.replace("|", "/").replace("\n", " ")


def run(root: pathlib.Path, since: str | None = None, min_runs: int = 5, write_open: bool = True,
        quiet: bool = False) -> dict:
    roles = read_roles(root)
    data = rows(root, since)
    stats = role_stats(data)
    gates = gate_fails(root, since)
    ctx = context(root)
    sug = suggest(roles, stats, gates, ctx, data, min_runs)
    today = dt.date.today().isoformat()
    agents = roles.get("agents", [])
    use = {n: {"runs": s["runs"], "cost": s["cost_usd"]} for n, s in stats.items()}
    total = round(sum(s["cost_usd"] for s in stats.values()), 2)
    lines = [f"# Agent audit {today}", "",
             f"Runs read: {len(data)} rows of state/effort.csv" + (f" since {since}" if since else "")
             + f"; total {total} USD. Profile: {roles.get('models', {}).get('profile', 'custom')}."
             + f" A role needs {min_runs} runs before a model change is suggested.", "",
             "## Roles", "", "| Role | Model/effort | Tasks | Runs | Cost USD | Share | Per task | Rounds/task | First try OK | Errors |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for a in agents:
        s = stats.get(a["name"])
        if s:
            lines.append(f"| {a['name']} | {a.get('model')}/{a.get('effort', '-')} | {s['tasks']} | {s['runs']} | {s['cost_usd']} | "
                         f"{s['cost_share']:.0%} | {s['cost_per_task']} | {s['rounds_per_task']} | {s['first_try_ok']:.0%} | {s['error_rate']:.0%} |")
        else:
            lines.append(f"| {a['name']} | {a.get('model')}/{a.get('effort', '-')} | 0 | 0 | 0 | - | - | - | - | - |")
    lines += ["", "## Gates that failed", ""] + ([f"- {g}: {n}" for g, n in gates.items()] or ["- none"])
    lines += ["", "## Context", "",
              f"- Always loaded: about {ctx['always_loaded_tokens']} tokens (cap {ctx['cap']})" if ctx["always_loaded_tokens"]
              else "- Always loaded: not measured (tools/cpk/context_budget.py missing)"]
    lines += [f"- {b['file']}: about {b['tokens']} tokens, loaded every time" for b in ctx["big_rules"]]
    lines += [f"- {d['file']}: its paths match no file" for d in ctx["dead_rules"]]
    lines += ["", "## Suggestions", "", "Nothing changes until the approver runs the command or edits roles.yaml.", ""]
    lines += [f"- **{s['id']} {s['item']}:** {s['text']} Action: `{s['action']}`" if s["action"].startswith("python ")
              else f"- **{s['id']} {s['item']}:** {s['text']} Action: {s['action']}" for s in sug] or ["- none: not enough data or nothing to change"]
    out = root / "evidence/audit"
    out.mkdir(parents=True, exist_ok=True)
    md = out / f"agent-audit-{today}.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / f"agent-audit-{today}.json").write_text(json.dumps(
        {"date": today, "since": since, "rows": len(data), "total_usd": total, "roles": stats, "gate_fails": gates,
         "context": ctx, "suggestions": sug}, indent=1) + "\n", encoding="utf-8")
    all_rows = len(rows(root, None))
    (out / "last.json").write_text(json.dumps({"date": today, "rows_seen": all_rows}) + "\n", encoding="utf-8")
    added = add_open_rows(root, sug) if write_open else 0
    if not quiet:
        print(f"Agent audit: {len(data)} runs, {total} USD, {len(sug)} suggestion(s); report {md.relative_to(root)}"
              + (f"; {added} new row(s) in OPEN.md" if added else ""))
        print(models.table(agents, use))
        for s in sug:
            print(f"  {s['id']} {s['item']}: {s['action']}")
    return {"report": str(md), "suggestions": sug, "added": added}


def due(root: pathlib.Path, every: int) -> bool:
    """True when at least `every` new runs were logged since the last audit."""
    if every <= 0:
        return False
    n = len(rows(root, None))
    last = root / "evidence/audit/last.json"
    seen = json.loads(last.read_text(encoding="utf-8")).get("rows_seen", 0) if last.exists() else 0
    return n - seen >= every


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--target", default=".")
    ap.add_argument("--since")
    ap.add_argument("--min-runs", type=int, default=5)
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    run(pathlib.Path(a.target).resolve(), a.since, a.min_runs, not a.no_open)
