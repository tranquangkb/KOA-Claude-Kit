#!/usr/bin/env python3
"""Run the approved tasks one after another, each after the tasks it depends on.

  python3 tools/orchestrator/run_queue.py run                 # also after a crash or a reboot: goes on where it stopped
  python3 tools/orchestrator/run_queue.py run --only T001,T004 --budget 10 --wait
  python3 tools/orchestrator/run_queue.py status              # the order, and what each task waits for
  python3 tools/orchestrator/run_queue.py stop                # ends after the task that runs now

- A task runs when its brief is approved and every task under "Depends on" is merged. One task at a time.
- Each task goes through run_task.py with its gates, reviews and approvals: the queue adds no right to merge. A task
  that waits for the approver stays so; the others go on. After the person's merge the tasks behind it can run.
- Main has moved since a task began to wait: the queue rebases it and runs its gates again, and keeps its reviews when
  the change itself is the same, so that the person can still merge it.
- A blocked task is not tried again by the queue: a person looks, then runs run_task.py for it.
- The queue ends when nothing can run, when --max-blocked tasks got blocked in this run, or at --budget.
Python standard library only; no model is called here.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run_task as rt  # noqa: E402

ROOT = rt.ROOT
FOLDER = ROOT / ".cpk-runs/queue"
STOP = FOLDER / "stop"
ENDED = ("merged", "done", "dropped")
HELD = ("blocked", "review_fail")
POLL = 30  # seconds between two looks with --wait


def read_state() -> dict:
    return rt.read_state().get("tasks", {})


def load() -> dict[str, dict]:
    """Every task brief: its status (the orchestrator's own state first) and the tasks it depends on."""
    state = read_state()
    out = {}
    for f in sorted((ROOT / "tasks").glob("T*.md")):
        front, body = rt.front_matter(f.read_text(encoding="utf-8"))
        tid = front.get("id", f.stem.split("-")[0])
        st = state.get(tid, {})
        status = st.get("status") or front.get("status", "draft")
        if front.get("status") in ("done", "dropped"):  # a person closed it in the brief
            status = front["status"]
        elif status == "waiting_human" and rt.merged_by_hand(st):
            status = "merged"
            rt.update_state(tid, status="merged", blocked_reason="", merged_at=rt.now())
            rt.close_items(tid)
        out[tid] = {"id": tid, "title": front.get("title", ""), "brief": front.get("status", "draft"), "status": status,
                    "needs": rt.depends_on(front, body), "state": st}
    return out


def cycle(tasks: dict[str, dict]) -> list[str]:
    """One circle of tasks that depend on each other, or []."""
    done: set[str] = set()

    def walk(tid: str, path: list[str]) -> list[str]:
        if tid in path:
            return path[path.index(tid):] + [tid]
        if tid in done or tid not in tasks:
            return []
        for d in tasks[tid]["needs"]:
            if found := walk(d, [*path, tid]):
                return found
        done.add(tid)
        return []
    return next((c for t in tasks if (c := walk(t, []))), [])


def outdated(t: dict) -> bool:
    """A task that waits for the approver and can no longer be merged as it is, because main has moved."""
    branch = t["state"].get("branch", "")
    if t["status"] != "waiting_human" or not branch:
        return False
    there = rt.sh(["git", "rev-parse", "--verify", "-q", branch], check=False).returncode == 0
    return there and rt.sh(["git", "merge-base", "--is-ancestor", "main", branch], check=False).returncode == 1


def why_not(t: dict, tasks: dict[str, dict]) -> str:
    """Why this task cannot run now, or ''."""
    if t["status"] in ENDED:
        return t["status"]
    if t["status"] in HELD:
        return f"{t['status']}: {t['state'].get('blocked_reason', '')}"
    if t["status"] == "waiting_human" and not outdated(t):
        return "waits for the approver to merge it"
    if t["brief"] not in ("approved", "doing"):
        return f"the brief is '{t['brief']}', not approved"
    missing = [d for d in t["needs"] if d not in tasks]
    if missing:
        return f"depends on {', '.join(missing)}, which has no brief in tasks/"
    waits = [d for d in t["needs"] if tasks[d]["status"] not in ("merged", "done")]
    return "after " + ", ".join(f"{d} ({tasks[d]['status']})" for d in waits) if waits else ""


def order(tasks: dict[str, dict], only: set[str]) -> list[dict]:
    """The tasks that can run now: one that was cut off first, then new ones, then those that only need a rebase."""
    rank = {"doing": 0, "review": 0, "waiting_human": 2}
    ready = [t for t in tasks.values() if (not only or t["id"] in only) and not why_not(t, tasks)]
    return sorted(ready, key=lambda t: (rank.get(t["status"], 1), t["id"]))


def publish(tasks: dict[str, dict], running: str, note: str) -> None:
    """What the progress page shows of the queue."""
    rows = [{"id": t["id"], "why": why_not(t, tasks)} for t in tasks.values()
            if t["status"] not in ENDED]
    rt.update_top(queue={"running": running, "note": note, "tasks": rows, "updated": rt.now()})


def table(tasks: dict[str, dict]) -> str:
    out = []
    for t in tasks.values():
        if t["status"] not in ENDED:
            out.append(f"{t['id']}  {t['status']:<14}{t['title'][:50]:<52}{why_not(t, tasks) or 'can run now'}")
    ended = sum(t["status"] in ENDED for t in tasks.values())
    return "\n".join(out + [f"{ended} of {len(tasks)} tasks are finished"])


def total_spent() -> float:
    return sum(rt.spent(t) for t in {*load(), *read_state()})


def run(only: set[str], budget: float, max_blocked: int, wait: bool) -> int:
    tasks = load()
    unknown = only - set(tasks)
    if unknown:
        raise SystemExit(f"No brief in tasks/ for {', '.join(sorted(unknown))}")
    if loop := cycle(tasks):
        raise SystemExit(f"These tasks depend on each other in a circle: {' -> '.join(loop)}. Correct 'Depends on' in the briefs.")
    STOP.unlink(missing_ok=True)
    begun, blocked = total_spent(), []
    cut_off: set[str] = set()  # tasks whose process ended in the middle, in this run
    note = ""
    while not note:
        tasks = load()
        used = total_spent() - begun
        ready = order(tasks, only)
        if STOP.exists():
            note = "stopped by run_queue.py stop"
        elif len(blocked) >= max_blocked:
            note = f"{len(blocked)} tasks got blocked in this run ({', '.join(blocked)}): a person looks first"
        elif used >= budget:
            note = f"spent {used:.2f} USD in this run, the cap is {budget:.2f} (--budget)"
        elif not ready:
            waiting = [t["id"] for t in tasks.values() if t["status"] == "waiting_human" and (not only or t["id"] in only)]
            if wait and waiting:
                publish(tasks, "", f"waits for the approver: {', '.join(waiting)}")
                time.sleep(POLL)
                continue
            note = "nothing more can run now"
        if note:
            break
        t = ready[0]
        again = t["status"] in ("doing", "review", "waiting_human")
        publish(tasks, t["id"], "")
        print(f"== {t['id']} {t['title']}" + (" (goes on where it stopped)" if again else ""), flush=True)
        code = subprocess.run([sys.executable, str(ROOT / "tools/orchestrator/run_task.py"), t["id"]]
                              + (["--resume"] if again else []), cwd=ROOT).returncode
        after = load()[t["id"]]
        if code == rt.BUSY:
            note = "another run of the orchestrator is at work in this project"
        elif after["status"] in HELD:
            blocked.append(t["id"])
        elif after["status"] in ("doing", "review") and t["id"] not in cut_off:
            cut_off.add(t["id"])  # the process was cut off in the middle: go on with it once
        elif after["status"] not in (*ENDED, "waiting_human"):
            # cut off twice, or it ended before it began (e.g. an incomplete brief): do not try it for ever
            rt.update_state(t["id"], status="blocked", blocked_reason=f"run_task.py ended with code {code} before the task "
                                                                      "was through: run it by hand to see why")
            blocked.append(t["id"])
    tasks = load()
    publish(tasks, "", note)
    print(f"\nThe queue ends: {note}. Spent {total_spent() - begun:.2f} USD.\n{table(tasks)}")
    return 1 if blocked else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the approved tasks in order; also goes on after a crash")
    r.add_argument("--only", default="", help="only these tasks, e.g. T001,T004")
    r.add_argument("--budget", type=float, help="USD for this run; no new task starts above it (default: "
                                                "token.queue_budget_usd in roles.yaml, else 20)")
    r.add_argument("--max-blocked", type=int, default=2, help="end after this many blocked tasks (default 2)")
    r.add_argument("--wait", action="store_true", help="stay and go on when the approver has merged a waiting task")
    sub.add_parser("status", help="the tasks and what each one waits for")
    sub.add_parser("stop", help="end after the task that runs now")
    a = ap.parse_args()
    FOLDER.mkdir(parents=True, exist_ok=True)
    if a.cmd == "status":
        tasks = load()
        print(table(tasks))
        if loop := cycle(tasks):
            print(f"A circle: {' -> '.join(loop)}")
        return 0
    if a.cmd == "stop":
        STOP.touch()
        print("The queue ends after the task that runs now.")
        return 0
    budget = a.budget if a.budget is not None else float(rt.load_roles().get("token", {}).get("queue_budget_usd", 20))
    with rt.only_one("queue") as free:
        if not free:
            raise SystemExit("The queue already runs in this project")
        return run({x.strip() for x in a.only.split(",") if x.strip()}, budget, max(1, a.max_blocked), a.wait)


if __name__ == "__main__":
    sys.exit(main())
