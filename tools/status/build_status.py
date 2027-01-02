#!/usr/bin/env python3
"""Build a static status page (one HTML file) from the Kit's files.

Usage: python tools/status/build_status.py            -> status/index.html and status/status.txt
      python tools/status/build_status.py --out DIR

Reads: tools/orchestrator/state.json, tasks/*.md, evidence/<task>/summary.md and review.json,
state/effort.csv, OPEN.md, DECISIONS.md, state/STATE.md.
Shows only ids, states, measurements and reasons the orchestrator recorded; never copies code or agent answers.
Python standard library only.

View: open status/index.html in a browser. On a phone: the CI job's artifact "status", or run
`python -m http.server -d status 8000` and open http://<machine-ip>:8000 on the same network.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
def _project_name() -> str:
    try:
        txt = (ROOT / ".claude/roles.yaml").read_text(encoding="utf-8")
        return json.loads("\n".join(l for l in txt.splitlines() if not l.lstrip().startswith("#")))["project"]["name"]
    except (OSError, ValueError, KeyError):
        return ROOT.name


PROJECT = _project_name()

# Display order and label of each state.
STATUS = {
    "blocked": ("Blocked", "bad"), "review_fail": ("Review failed", "bad"),
    "waiting_human": ("Waiting for the approver", "warn"),
    "review": ("In review", "warn"), "doing": ("In progress", "warn"),
    "approved": ("Ready to run", "idle"), "draft": ("Draft", "idle"),
    "merged": ("Merged", "good"), "dropped": ("Dropped", "idle"),
}


HEAD_SHA = re.compile(r"[0-9a-fA-F]{7,64}")


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def table_rows(md: str) -> list[list[str]]:
    rows = [[c.strip().replace("`", "") for c in line.strip().strip("|").split("|")]
            for line in md.splitlines() if line.strip().startswith("|")]
    return [r for r in rows[2:] if any(r)] if len(rows) > 2 else []


def tasks() -> dict[str, dict]:
    out = {}
    for f in sorted((ROOT / "tasks").glob("T*.md")):
        text = read(f)
        front = dict(re.findall(r"^(\w+):\s*(.+?)\s*(?:#.*)?$", text.split("---")[1], re.M)) if text.startswith("---") else {}
        tid = front.get("id", f.stem.split("-")[0])
        out[tid] = {"title": front.get("title", ""), "status": front.get("status", ""), "file": f.name}
    return out


def worktree_of(tid: str) -> pathlib.Path | None:
    """The worktree of a running task from state.json, only when it is a sibling folder of ROOT named *wt-<task>
    with a .git file; else None. Never raises."""
    try:
        state = json.loads(read(ROOT / "tools/orchestrator/state.json") or "{}")
        path = pathlib.Path(state["tasks"][tid]["worktree"])
        path = (path if path.is_absolute() else ROOT / path).resolve()
        root = ROOT.resolve()
        if path != root and path.parent == root.parent and path.name.endswith(f"wt-{tid}") and (path / ".git").is_file():
            return path
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def evidence_file(tid: str, name: str) -> pathlib.Path:
    """One file of evidence/<task>/: in the task's worktree when it is there, else in the main checkout."""
    wt = worktree_of(tid)
    if wt and (wt / "evidence" / tid / name).is_file():
        return wt / "evidence" / tid / name
    return ROOT / "evidence" / tid / name


def merged_by_hand(task_state: dict) -> bool:
    """True when the task's head commit is already in main (a person merged it); False on any error."""
    sha = task_state.get("head_sha") if isinstance(task_state, dict) else None
    if not isinstance(sha, str) or not HEAD_SHA.fullmatch(sha):
        return False
    try:
        r = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "main"], cwd=ROOT, capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def gates(tid: str) -> tuple[dict[str, str], int, str]:
    """Gate results of the latest run, the number of runs and the code commit that run checked."""
    text = read(evidence_file(tid, "summary.md"))
    heads = re.findall(r"^## .*?(?:sha=(\S+))?$", text, flags=re.M)
    runs = re.split(r"^## .+$", text, flags=re.M)[1:]
    if not runs:
        return {}, 0, ""
    last = dict(re.findall(r"^(GT-[A-Z0-9]+)\s+(PASS|FAIL|NOT_RUN)", runs[-1], re.M))
    return last, len(runs), heads[-1] if heads else ""


def brief_gates(fname: str) -> list[str]:
    """Gates the task brief requires ("Required gates" under Acceptance)."""
    text = read(ROOT / "tasks" / fname) if fname else ""
    m = re.search(r"^### (?:Required gates|Gate phải qua)\n(.*?)(?=^#|\Z)", text, re.M | re.S)
    return re.findall(r"^-\s*(GT-[A-Z0-9]+)", m.group(1), re.M) if m else []


def review(tid: str) -> dict:
    """The task's review: the first one that is not PASS among review.json and the other reviewers of the same commit
    (review-<role>.json), else review.json. A file of the main checkout wins over the one in the worktree."""
    def load(f: pathlib.Path | None) -> dict:
        try:
            return json.loads(read(f) or "{}") if f else {}
        except json.JSONDecodeError:
            return {"verdict": "?"}
    wt = worktree_of(tid)
    found: dict[str, pathlib.Path] = {}
    for folder in ([wt / "evidence" / tid] if wt else []) + [ROOT / "evidence" / tid]:
        for f in folder.glob("review*.json"):
            if f.name == "review.json" or f.name.startswith("review-"):
                found[f.name] = f
    main = load(found.get("review.json"))
    for name in sorted(n for n in found if n != "review.json"):
        other = load(found[name])
        if other.get("verdict") != "PASS" and other.get("reviewed_sha") == main.get("reviewed_sha"):
            return {"verdict": "?", **other} if main.get("verdict") == "PASS" else main
    return main


def fmt_tok(n: int) -> str:
    return f"{n / 1_000_000:.1f}M" if n >= 1_000_000 else f"{n / 1000:.0f}k" if n >= 1000 else str(n)


def costs() -> dict[str, dict]:
    out: dict[str, dict] = {}
    f = ROOT / "state" / "effort.csv"
    if not f.exists():
        return out
    for row in csv.DictReader(f.open(encoding="utf-8")):
        c = out.setdefault(row["task"], {"usd": 0.0, "runs": 0, "minutes": 0.0, "tokens": 0, "by_agent": {}})
        c["usd"] += float(row.get("cost_usd") or 0)
        tok = int(float(row.get("input_tokens") or 0)) + int(float(row.get("output_tokens") or 0))
        c["tokens"] += tok
        a = c["by_agent"].setdefault(row.get("agent") or "?", {"usd": 0.0, "tokens": 0})
        a["usd"] += float(row.get("cost_usd") or 0)
        a["tokens"] += tok
        c["runs"] += int(row.get("runs") or 1)
        c["minutes"] += float(row.get("duration_min") or 0)
    return out


def collect() -> dict:
    state = json.loads(read(ROOT / "tools/orchestrator/state.json") or "{}")
    orch = state.get("tasks", {})
    brief = tasks()
    cost = costs()
    rows = []
    for tid in sorted(set(brief) | set(orch)):
        o, b = orch.get(tid, {}), brief.get(tid, {})
        g, gate_runs, gated_sha = gates(tid)
        rv = review(tid)
        head = o.get("head_sha", "")
        status = o.get("status") or b.get("status") or "draft"
        reason = o.get("blocked_reason", "")
        if status == "waiting_human" and merged_by_hand(o):
            status, reason = "merged", ""
        # A required gate without a result: NOT_RUN. A result bound to another commit than the current code: STALE.
        shown: dict[str, str] = {}
        wanted = [x for x in brief_gates(b.get("file", "")) if x not in ("GT-IN", "GT-HUMAN", "GT-REVIEW")]
        for name in wanted + [x for x in g if x not in wanted]:
            res = g.get(name, "NOT_RUN")
            if res in ("PASS", "FAIL") and head and gated_sha and gated_sha != head:
                res = "STALE"
            shown[name] = res
        verdict = rv.get("verdict", o.get("review", ""))
        if verdict and head and rv.get("reviewed_sha") and rv["reviewed_sha"] != head:
            verdict = "STALE"
        if not verdict and "GT-REVIEW" in brief_gates(b.get("file", "")):
            verdict = "NOT_RUN"
        rows.append({
            "id": tid, "title": b.get("title", ""),
            "status": status,
            "rounds": o.get("rounds", 0), "max_rounds": state.get("max_repair_rounds", 3),
            "gates": shown, "gate_runs": gate_runs,
            "review": verdict,
            "reason": reason,
            "usd": cost.get(tid, {}).get("usd", 0.0), "minutes": cost.get(tid, {}).get("minutes", 0.0),
            "tokens": cost.get(tid, {}).get("tokens", 0), "by_agent": cost.get(tid, {}).get("by_agent", {}),
        })
    order = list(STATUS)
    rows.sort(key=lambda r: (order.index(r["status"]) if r["status"] in order else 99, r["id"]))
    open_rows = [r for r in table_rows(read(ROOT / "OPEN.md")) if r and r[-1].strip().lower() not in ("done", "closed", "resolved", "dropped", "đã xong", "đóng")]
    decisions = table_rows(read(ROOT / "DECISIONS.md"))[-5:]
    m = re.search(r"(?:Updated|Cập nhật):\s*(.+)", read(ROOT / "state/STATE.md"))
    roles_txt = read(ROOT / ".claude/roles.yaml")
    try:
        humans = json.loads("\n".join(l for l in roles_txt.splitlines() if not l.lstrip().startswith("#"))).get("humans", {}) if roles_txt else {}
    except json.JSONDecodeError:
        humans = {}
    updated = state.get("updated", "")
    try:
        updated = dt.datetime.fromisoformat(updated).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        pass
    return {"humans": humans, "rows": rows, "open": open_rows, "decisions": decisions, "updated": updated,
            "state_md_updated": m.group(1).strip() if m else "",
            "built": dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
            "total_usd": sum(c["usd"] for c in cost.values()),
            "total_tokens": sum(c.get("tokens", 0) for c in cost.values())}


def text_table(data: dict) -> str:
    """Plain-text table for the terminal."""
    head = ("TASK", "STATUS", "ROUNDS", "GATES", "REVIEW", "COST_USD", "REASON")
    rows = [head] + [(r["id"], r["status"], f'{r["rounds"]}/{r["max_rounds"]}',
                      " ".join(f"{k[3:]}:{v}" for k, v in r["gates"].items()) or "-",
                      r["review"] or "-", f'{r["usd"]:.2f}', r["reason"] or "-") for r in data["rows"]]
    w = [max(len(x[i]) for x in rows) for i in range(6)]
    lines = ["  ".join([*(c.ljust(wi) for c, wi in zip(x[:6], w)), x[6]]) for x in rows]
    lines.append(f"waiting for the approver: {len(data['open'])}   total cost: {data['total_usd']:.2f} USD   built {data['built']}")
    return "\n".join(lines) + "\n"


def page(data: dict) -> str:
    e = html.escape
    rows = data["rows"]
    done = sum(r["status"] == "merged" for r in rows)
    active = [r for r in rows if r["status"] not in ("dropped",)]
    pct = round(100 * done / len(active)) if active else 0
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    def chip(status):
        label, tone = STATUS.get(status, (status, "idle"))
        return f'<span class="chip {tone}">{e(label)}</span>'

    tone = {"PASS": "good", "FAIL": "bad", "NOT_RUN": "idle", "STALE": "warn"}
    word = {"PASS": "", "FAIL": " failed", "NOT_RUN": " not run", "STALE": " stale"}

    def gate_cells(r):
        if not r["gates"]:
            return '<span class="muted">no gates yet</span>'
        return " ".join(f'<span class="g {tone.get(v, "idle")}">{e(k[3:])}{word.get(v, "")}</span>'
                        for k, v in r["gates"].items())

    def review_cell(v):
        return f'<span class="g {tone.get(v, "idle")}">{e({"NOT_RUN": "not run", "STALE": "stale"}.get(v, v))}</span>' if v else "-"

    cards = []
    for r in rows:
        rounds = f'{r["rounds"]}/{r["max_rounds"]}' if r["rounds"] else "-"
        cards.append(f"""
<article class="task">
  <header><b>{e(r["id"])}</b> {chip(r["status"])}</header>
  <p class="title">{e(r["title"])}</p>
  <dl>
    <dt>Gate</dt><dd>{gate_cells(r)}</dd>
    <dt>Repair rounds</dt><dd>{e(rounds)}</dd>
    <dt>Review</dt><dd>{review_cell(r["review"])}</dd>
    <dt>Cost</dt><dd>{r["usd"]:.2f} USD · {fmt_tok(r["tokens"])} tokens · {r["minutes"]:.0f} min</dd>
    <dt>By role</dt><dd>{e(", ".join(f"{a} {v['usd']:.2f} USD ({fmt_tok(v['tokens'])})" for a, v in sorted(r["by_agent"].items(), key=lambda x: -x[1]["usd"])) or "-")}</dd>
  </dl>
  {f'<p class="reason">{e(r["reason"])}</p>' if r["reason"] else ""}
</article>""")

    open_items = "".join(
        f'<li><b>{e(o[0])}</b> {e(o[2] if len(o) > 2 else "")}<br><span class="muted">Suggestion: {e(o[3] if len(o) > 3 else "-")}</span></li>'
        for o in data["open"]) or '<li class="muted">Nothing waiting.</li>'
    decisions = "".join(f'<li><b>{e(d[0])}</b> {e(d[2] if len(d) > 2 else "")} <span class="muted">({e(d[1] if len(d) > 1 else "")})</span></li>'
                        for d in reversed(data["decisions"]))
    summary = " · ".join(f"{STATUS.get(k, (k,))[0]}: {v}" for k, v in sorted(counts.items(), key=lambda kv: list(STATUS).index(kv[0]) if kv[0] in STATUS else 99))

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(PROJECT)} · status</title>
<style>
:root {{ --bg:#fff; --fg:#1d1d1f; --muted:#6e6e73; --card:#f5f5f7; --line:#d2d2d7;
        --good:#1a7f37; --bad:#c62828; --warn:#a15c00; --idle:#6e6e73; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#111; --fg:#f2f2f2; --muted:#a1a1a6; --card:#1c1c1e; --line:#333;
        --good:#4ac26b; --bad:#ff6b6b; --warn:#f0a23b; --idle:#a1a1a6; }} }}
* {{ box-sizing:border-box }}
body {{ margin:0; padding:16px; font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif; background:var(--bg); color:var(--fg); max-width:960px; margin-inline:auto }}
h1 {{ font-size:20px; margin:0 0 4px }} h2 {{ font-size:16px; margin:24px 0 8px }}
.muted {{ color:var(--muted) }}
.bar {{ height:10px; background:var(--line); border-radius:5px; overflow:hidden; margin:10px 0 4px }}
.bar span {{ display:block; height:100%; background:var(--good) }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(130px,1fr)); gap:8px; margin-top:12px }}
.kpi {{ background:var(--card); border-radius:10px; padding:10px }} .kpi b {{ display:block; font-size:22px }}
.tasks {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:10px }}
.task {{ background:var(--card); border-radius:12px; padding:12px }}
.task header {{ display:flex; justify-content:space-between; align-items:center }}
.title {{ margin:6px 0 }}
dl {{ display:grid; grid-template-columns:auto 1fr; gap:2px 10px; margin:0 }} dt {{ color:var(--muted) }} dd {{ margin:0 }}
.chip,.g {{ display:inline-block; border-radius:999px; padding:1px 8px; font-size:12px; border:1px solid currentColor }}
.good {{ color:var(--good) }} .bad {{ color:var(--bad) }} .warn {{ color:var(--warn) }} .idle {{ color:var(--idle) }}
.reason {{ margin:8px 0 0; color:var(--bad) }}
ul {{ padding-left:18px }} li {{ margin:6px 0 }}
footer {{ margin-top:24px; font-size:12px }}
</style></head><body>
<h1>{e(PROJECT)}</h1>
{f'<div class="muted">Approver: {e(data["humans"].get("approver", "-"))} · Merges into main: {e(data["humans"].get("merger", "-"))} · Reports to: {e(data["humans"].get("report_to", "-"))}</div>' if data["humans"] else ""}
<div class="muted">Orchestrator updated {e(data["updated"] or "-")} · STATE.md {e(data["state_md_updated"] or "-")}</div>
<div class="bar"><span style="width:{pct}%"></span></div>
<div class="muted">{done}/{len(active)} tasks merged ({pct}%) · {e(summary)}</div>
<div class="kpis">
  <div class="kpi"><b class="bad">{len(data["open"])}</b>waiting for the approver</div>
  <div class="kpi"><b>{sum(r["status"] in ("blocked", "review_fail") for r in rows)}</b>tasks blocked</div>
  <div class="kpi"><b>{data["total_usd"]:.2f}</b>USD spent</div>
  <div class="kpi"><b>{fmt_tok(data["total_tokens"])}</b>tokens used</div>
  <div class="kpi"><b class="warn">{sum(v in ("NOT_RUN", "STALE") for r in rows for v in [*r["gates"].values(), r["review"]])}</b>gates not run or stale</div>
</div>
<h2>Waiting for the approver</h2><ul>{open_items}</ul>
<h2>Task</h2><section class="tasks">{"".join(cards)}</section>
<h2>Recent decisions</h2><ul>{decisions or '<li class="muted">None yet.</li>'}</ul>
<p class="muted">Gates: green passed, red failed, grey not run, yellow stale (evidence bound to another commit than the current code). Not run or stale never counts as passed.</p>
<footer class="muted">Built {e(data["built"])} from files in the repo. A static page that sends no data anywhere. Live board with agent and CI output: <code>python3 tools/status/serve.py</code>.</footer>
</body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "status"))
    out = pathlib.Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    data = collect()
    (out / "index.html").write_text(page(data), encoding="utf-8")
    (out / "status.txt").write_text(text_table(data), encoding="utf-8")
    print(text_table(data), end="")
    print(f"Wrote {out / 'index.html'}")


if __name__ == "__main__":
    main()
