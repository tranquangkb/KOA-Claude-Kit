#!/usr/bin/env python3
"""Follow a project's own workflow, drawn in BPMN 2.0, one step at a time (KOA knowledge standard, section 8).

  python tools/koa/workflow.py status                           # the steps, the log and what can run now
  python tools/koa/workflow.py sync                             # write WORKFLOW.md from WORKFLOW.bpmn
  python tools/koa/workflow.py start Task_DraftDesign           # record that a step started
  python tools/koa/workflow.py done Task_DraftDesign --evidence "DOC-001 v1.0.0"
  python tools/koa/workflow.py block Task_BuildFeature --evidence "waiting for test data"
  python tools/koa/workflow.py approve Task_ApproveDesign --by "Jane"     # a person only
  python tools/koa/workflow.py reject  Task_ApproveDesign --by "Jane" --evidence "hold time not decided"

The workflow is kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn (the source, a protected path: the
approver changes it) and the step table WORKFLOW.md generated from it. Each step is recorded in
07_Assurance/WORKFLOW_LOG.md, which only this script writes. The script refuses a step that is not ready (its step
before it has not completed), DONE on an approval step, and an approval by anyone but the role of its lane. Claude
Code cannot run `approve` or `reject`: the hook .claude/hooks/block_protected.py blocks them, so only a person
records an approval. Gate GT-KB checks the log again (check KC-20).

This is follow-the-file, not a BPMN engine: nothing here runs tasks, timers or messages.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_knowledge as ck  # noqa: E402
import koa_bpmn  # noqa: E402

PACK = pathlib.Path("kb/10_KOA_Standard_Knowledge")
BPMN = PACK / "00_Project_Profile/WORKFLOW.bpmn"
MD = PACK / "00_Project_Profile/WORKFLOW.md"
LOG = PACK / "07_Assurance/WORKFLOW_LOG.md"
STANDARD = HERE / "standard/templates"


def today() -> str:
    return dt.date.today().isoformat()


def from_template(name: str, project: str) -> str:
    text = (STANDARD / name).read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.startswith("<!-- KOA knowledge template"))
    return (text.replace("<Project folder name>", project).replace("<Project>", project).replace("<role>", "approver")
            .replace("<YYYY-MM-DD>", today()) + "\n")


def project_name(target: pathlib.Path) -> str:
    sys.path.insert(0, str(HERE))
    import koa  # noqa: PLC0415
    return koa.project_info(target)[0]


def load(target: pathlib.Path) -> tuple[koa_bpmn.Workflow, list[list[str]]]:
    if not (target / BPMN).is_file():
        sys.exit(f"no workflow: draw it in BPMN 2.0 and save it as {BPMN} (see KOA_KNOWLEDGE_STANDARD.md, section 8)")
    wf = koa_bpmn.Workflow(target / BPMN)
    if wf.problems:
        sys.exit("the workflow breaks the BPMN rules:\n  " + "\n  ".join(wf.problems))
    rows = koa_bpmn.log_rows((target / LOG).read_text(encoding="utf-8")) if (target / LOG).is_file() else []
    return wf, rows


def sync(target: pathlib.Path) -> int:
    wf, _ = load(target)
    name = project_name(target)
    if not (target / MD).is_file():
        (target / MD).write_text(from_template("KOA_KN_WORKFLOW.md", name), encoding="utf-8")
    if not (target / LOG).is_file():
        (target / LOG).parent.mkdir(parents=True, exist_ok=True)
        (target / LOG).write_text(from_template("KOA_KN_WORKFLOW_LOG.md", name), encoding="utf-8")
    pack = ck.run(target / PACK, write=True, sources_root=str(target))
    bad = pack.errors["KC-16"] + pack.errors["KC-17"] + pack.errors["KC-20"]
    print(f"{MD}: {len(wf.steps())} steps written from {BPMN.name}; {len(bad)} problem(s)")
    for b in bad:
        print(f"  {b}")
    return 1 if bad else 0


def status(target: pathlib.Path) -> int:
    wf, rows = load(target)
    problems = koa_bpmn.check_log(wf, rows)
    last = koa_bpmn.completions(rows)
    for s in wf.steps():
        n = wf.nodes[s]
        state = last.get(s, (0, "not run"))[1]
        print(f"{wf.step_no(s):>3} {s:28} {state:9} {n['name']} ({n['owner']}{', approval' if n['approval'] else ''})")
    for p in problems:
        print(f"LOG PROBLEM {p}")
    ready = koa_bpmn.next_steps(wf, rows)
    for s in ready:
        n = wf.nodes[s]
        who = f"ask {n['owner']} to approve" if n["approval"] else f"owner {n['owner']}"
        print(f"NEXT {s}: {n['name']} ({who}; inputs: {', '.join(n['inputs']) or 'none'})")
    if not ready:
        print("NEXT none: every step has run, or the log has a problem")
    return 1 if problems else 0


def record(target: pathlib.Path, step: str, status_: str, by: str, evidence: str) -> int:
    wf, rows = load(target)
    if step not in wf.steps():
        sys.exit(f"{step} is not a step of the workflow; run: python tools/koa/workflow.py status")
    node = wf.nodes[step]
    if status_ in koa_bpmn.COMPLETE or status_ == "STARTED":
        if step not in koa_bpmn.next_steps(wf, rows):
            sys.exit(f"{step} is not ready: a step before it has not completed. Run status to see the current step.")
    if node["approval"] and status_ == "DONE":
        sys.exit(f"{step} is an approval step: the {node['owner']} approves or rejects it (a person, not Claude)")
    if not node["approval"] and status_ in ("APPROVED", "REJECTED"):
        sys.exit(f"{step} is not an approval step; use done")
    if status_ in ("APPROVED", "REJECTED") and node["owner"].lower() not in by.lower():
        by = f"{node['owner']} ({by})"
    row = [step, status_, by or node["owner"], today(), evidence or "-"]
    trial = koa_bpmn.check_log(wf, rows + [row])
    if len(trial) > len(koa_bpmn.check_log(wf, rows)):
        sys.exit("refused: " + trial[-1])
    if not (target / LOG).is_file():
        (target / LOG).parent.mkdir(parents=True, exist_ok=True)
        (target / LOG).write_text(from_template("KOA_KN_WORKFLOW_LOG.md", project_name(target)), encoding="utf-8")
    text = (target / LOG).read_text(encoding="utf-8").rstrip("\n")
    line = "| " + " | ".join(koa_bpmn.cell(c) or "-" for c in row) + " |"
    (target / LOG).write_text(text + "\n" + line + "\n", encoding="utf-8")
    print(f"recorded: {line}")
    nxt = koa_bpmn.next_steps(wf, rows + [row])
    print("next: " + (", ".join(f"{s} ({wf.nodes[s]['owner']})" for s in nxt) or "none"))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--target", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("sync")
    for cmd in ("start", "done", "block", "approve", "reject"):
        p = sub.add_parser(cmd)
        p.add_argument("step")
        p.add_argument("--evidence", default="")
        p.add_argument("--by", required=cmd in ("approve", "reject"), default="")
    a = ap.parse_args()
    target = pathlib.Path(a.target).resolve()
    if a.cmd == "status":
        return status(target)
    if a.cmd == "sync":
        return sync(target)
    status_ = {"start": "STARTED", "done": "DONE", "block": "BLOCKED", "approve": "APPROVED", "reject": "REJECTED"}[a.cmd]
    return record(target, a.step, status_, a.by, a.evidence)


if __name__ == "__main__":
    sys.exit(main())
