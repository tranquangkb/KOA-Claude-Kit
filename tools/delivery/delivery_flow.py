#!/usr/bin/env python3
"""The delivery workflow of a KOA Kit project: who does what, which gates and CI run, where a person approves.

  python3 tools/delivery/delivery_flow.py check [FILE.bpmn]          # the BPMN rules and the Kit drawing rules
  python3 tools/delivery/delivery_flow.py templates                  # the templates (standard, parallel, review-board...)
  python3 tools/delivery/delivery_flow.py show-template NAME         # print a template, built from this project's gates
  python3 tools/delivery/delivery_flow.py export [--out FILE]        # the current workflow, for bpmn.io or Camunda Modeler
  python3 tools/delivery/delivery_flow.py plan [FILE.bpmn]           # as JSON: the agents, gates, CI and approvals in order
  python3 tools/delivery/delivery_flow.py version                    # the version (sha256) in use
  python3 tools/delivery/delivery_flow.py init --template standard --by NAME     # a person: first workflow
  python3 tools/delivery/delivery_flow.py import FILE.bpmn --by NAME             # a person: replace the workflow
  python3 tools/delivery/delivery_flow.py off --by NAME   (or: on)               # a person: stop or resume using it

The workflow lives in .claude/delivery/WORKFLOW.bpmn (a protected path). `import` and `init` check the file, keep
every earlier version in .claude/delivery/versions/ and add a row to .claude/delivery/APPROVALS.md. Only a person runs
them: the hook .claude/hooks/block_protected.py stops Claude from running them or writing in .claude/. A task keeps the
version it started with (the orchestrator copies it to evidence/<task>/workflow.bpmn); new tasks use the new version.

Drawing rules (after the BPMN rules B01-B08 of tools/koa/koa_bpmn.py):
  K01 every lane is a role: an agent of .claude/roles.yaml, a person of its "humans", or orchestrator or ci
  K02 every step's name starts with agent:, gate:, ci: or approve: (and step: inside a gate or CI sub-process),
      then a verb and a noun, e.g. "agent:coder Write the change"
  K03 agent:<name> names an agent of .claude/roles.yaml and sits in that agent's lane
  K04 gate:<GT-NAME> names a gate of gates/gates.yaml and is a sub-process (it opens to show its steps)
  K05 ci:<name> is a sub-process
  K06 approve:<role> is an approval step (koa:approval="true") in a person's lane
  K07 a gateway follows each gate:, ci: and approve: step, with a pass path and a fail path
      (flow names such as passed / failed, yes / no, approved / rejected)
  K08 each step: inside a gate names a command of that gate in gates/gates.yaml (step:<program>, e.g. step:ruff)
  K09 each step: has an output file: a BPMN data object joined to the step, named with a path under the repo
      ({task} and {stamp} stand for the task and the gate run)

This is follow-the-file, not a BPMN engine. Python standard library only; XML with a DOCTYPE or entities is refused.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "koa"))
import koa_bpmn  # noqa: E402  (shared with KOA-M365-Agent; not changed here)

NS = koa_bpmn.BPMN
DI_NS = koa_bpmn.BPMNDI
DC_NS = "http://www.omg.org/spec/DD/20100524/DC"
DDI_NS = "http://www.omg.org/spec/DD/20100524/DI"
KOA_NS = koa_bpmn.KOA
DIR = pathlib.Path(".claude/delivery")
CURRENT = DIR / "WORKFLOW.bpmn"
VERSIONS = DIR / "versions"
APPROVALS = DIR / "APPROVALS.md"
OFF = DIR / "OFF"  # there: the drawing is kept and new tasks do not use it
PREFIXES = ("agent", "gate", "ci", "approve")
BUILT_IN_LANES = ("orchestrator", "ci")
PASS_WORDS = re.compile(r"\b(pass|passed|yes|ok|approved|approve|success)\b", re.I)
FAIL_WORDS = re.compile(r"\b(fail|failed|no|rejected|reject|repair|error)\b", re.I)
NAME = re.compile(r"^(agent|gate|ci|approve|step):([\w.-]+)\s+(.+)$")
TEMPLATES = {
    "standard": "the Kit's usual path: coder, build, clean and security gates, review, CI, approval",
    "parallel": "coder and tester at the same time, each in its own branch and files, joined before the gates",
    "review-board": "coder, then tester, the gates, then the general reviewer and every reviewer roles.yaml declares, CI, approval",
    "docs-only": "documents only: writer, knowledge and commit gates, review, approval",
    "bugfix": "a failing test first, then the fix, build gate, review, CI",
    "hotfix": "a quick fix with two approvals: before the merge and after CI",
}
GATE_LABEL = {"GT-BUILD": "Build and test", "GT-CLEAN": "Check code health", "GT-SEC": "Scan for security problems",
              "GT-KB": "Check the knowledge", "GT-COMMIT": "Check commit titles", "GT-MEASURE": "Measure the results",
              "GT-CONTEXT": "Check the context size", "GT-GUARD": "Check protected paths"}

# ---------- reading the project ----------


def roles(root: pathlib.Path) -> dict:
    """Agents and people of .claude/roles.yaml (JSON with # comments)."""
    f = root / ".claude/roles.yaml"
    if not f.is_file():
        return {"agents": [], "people": ["approver"]}
    text = "\n".join(line for line in f.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
    data = json.loads(text)
    humans = data.get("humans") or {}
    people = list(dict.fromkeys([k for k in humans if k != "merger"]
                                + [v for k, v in humans.items() if k != "merger" and isinstance(v, str)]))
    agents = data.get("agents", [])
    return {"agents": [a.get("name", "") for a in agents], "people": people or ["approver"],
            "read_only": [a.get("name", "") for a in agents if a.get("read_only")],
            # reviewers the project added; on_files: those called only when a changed file matches
            "declared": [a.get("name", "") for a in agents if a.get("name") != "reviewer" and isinstance(a.get("review"), dict)],
            "on_files": {a.get("name", ""): a["review"]["when"] for a in agents if a.get("name") != "reviewer"
                         and isinstance(a.get("review"), dict) and "when" in a["review"]},
            "security": (data.get("security_review") or {}).get("agent", "security-reviewer")
            if "security" in data.get("packs", []) and (data.get("security_review") or {}).get("enabled", True) else "",
            "write": {a.get("name", ""): list(a.get("write") or []) for a in agents}}


DESCRIBE = "python3 tools/delivery/describe.py <file>.bpmn"  # a person, at a terminal
ORCH_GATES = ("GT-IN", "GT-SCOPE", "GT-REVIEW", "GT-HUMAN")  # the orchestrator's own gates (tools/orchestrator/run_task.py)


def run_gate_names(root: pathlib.Path) -> list[str]:
    """The gates gates/run_gates.sh has a command for: an `if selected GT-X` line, and in its KNOWN list when it has
    one (a required gate missing from KNOWN is recorded NOT_RUN and fails)."""
    f = root / "gates/run_gates.sh"
    if not f.is_file():
        return []
    text = f.read_text(encoding="utf-8")
    names = re.findall(r"^if selected (GT-[A-Z0-9-]+)", text, re.M)
    known = re.search(r'^KNOWN=",?([^"]*)"', text, re.M)
    return [n for n in names if not known or n in known.group(1).split(",")]


def ci_jobs(root: pathlib.Path) -> list[str] | None:
    """Job ids of .github/workflows/ci.yml; None when the project has no CI workflow."""
    f = root / ".github/workflows/ci.yml"
    if not f.is_file():
        return None
    text = "\n" + f.read_text(encoding="utf-8")
    m = re.search(r"\njobs:[ \t]*(?:#[^\n]*)?\n((?:[ \t]+[^\n]*\n|[ \t]*(?:#[^\n]*)?\n)*)", text + "\n")
    body = m.group(1) if m else ""
    first = re.search(r"^([ \t]+)[\w-]+:", body, re.M)  # a project's own file may indent by more than two spaces
    return re.findall(rf"^{first.group(1)}([\w-]+):[ \t]*(?:#.*)?$", body, re.M) if first else []


def gates(root: pathlib.Path) -> dict[str, list[str]]:
    """Gate name -> its commands, from gates/gates.yaml (the `run:` list of each gate)."""
    f = root / "gates/gates.yaml"
    out: dict[str, list[str]] = {}
    cur = None
    in_run = False
    for line in f.read_text(encoding="utf-8").splitlines() if f.is_file() else []:
        m = re.match(r"^(GT-[A-Z0-9]+):\s*$", line)
        if m:
            cur, in_run = m.group(1), False
            out[cur] = []
            continue
        if cur is None:
            continue
        if re.match(r"^\s+run:\s*$", line):
            in_run = True
        elif in_run and (m := re.match(r'^\s+-\s+"(.*)"\s*$', line)):
            out[cur].append(m.group(1).replace('\\"', '"'))
        elif re.match(r"^\s+run:\s*\"?(.+?)\"?\s*$", line):
            out[cur].append(re.match(r"^\s+run:\s*\"?(.+?)\"?\s*$", line).group(1))
            in_run = False
        elif re.match(r"^\s+\w+:", line):
            in_run = False
    return out


def programs(cmd: str) -> list[str]:
    """The programs a gate command runs, in order: after [stack], need, for_stack and interpreters."""
    cmd = re.sub(r"^\[[\w-]+\]\s*", "", cmd)
    out = []
    for part in re.split(r"&&|\|\||;|\bthen\b|\belse\b", cmd):
        part = part.strip().lstrip("!").strip()
        if not part or re.match(r"^(for_stack|need|need_py|need_history|if|fi|elif)\b", part):
            continue
        words = [w.strip('"') for w in part.split()]
        if re.search(r"(python3?|\$\{PYTHON[^}]*\}|py|npx|uvx?|poetry|pnpm|npm|yarn|bash|sh)$", words[0]):
            rest = [w for w in words[1:] if not w.startswith("-") and w not in ("run", "exec")]
            words = rest or words
        name = re.sub(r"\.py$", "", pathlib.Path(words[0]).name.split("@")[0])
        if name and name not in out and re.match(r"^[\w.-]+$", name) and name not in ("echo", "test", "[", "grep", "git"):
            out.append(name)
    return out


def program(cmd: str) -> str:
    return (programs(cmd) or ["?"])[0]


def version(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


# ---------- the model: top-level flow plus the steps inside each sub-process ----------


def q(tag: str) -> str:
    return f"{{{NS}}}{tag}"


def model(path: pathlib.Path) -> dict:
    """Nodes, flows, lanes, data objects and diagram bounds of a BPMN file, for the checks and the progress page."""
    raw = path.read_bytes()
    if re.search(rb"<!(DOCTYPE|ENTITY)", raw, re.I):  # also refused by koa_bpmn.Workflow (B01); never parse them
        raise ValueError("BPMN files with a DOCTYPE or entities are refused")
    root = ET.fromstring(raw)
    bounds = {s.get("bpmnElement"): {k: float(s.find(f"{{{DC_NS}}}Bounds").get(k) or 0) for k in ("x", "y", "width", "height")}
              for s in root.iter(f"{{{DI_NS}}}BPMNShape") if s.find(f"{{{DC_NS}}}Bounds") is not None}
    plane_of = {}
    for plane in root.iter(f"{{{DI_NS}}}BPMNPlane"):
        for s in plane.iter(f"{{{DI_NS}}}BPMNShape"):
            plane_of[s.get("bpmnElement")] = plane.get("bpmnElement")
        for e in plane.iter(f"{{{DI_NS}}}BPMNEdge"):
            plane_of[e.get("bpmnElement")] = plane.get("bpmnElement")
    points = {e.get("bpmnElement"): [(float(p.get("x")), float(p.get("y"))) for p in e.iter(f"{{{DDI_NS}}}waypoint")]
              for e in root.iter(f"{{{DI_NS}}}BPMNEdge")}
    data = {}
    for t in ("dataObjectReference", "dataStoreReference"):
        for e in root.iter(q(t)):
            data[e.get("id")] = {"id": e.get("id"), "name": e.get("name", ""), "bounds": bounds.get(e.get("id"))}
    out = {"lanes": [], "nodes": {}, "flows": {}, "data": data, "assoc": [], "plane": plane_of}

    def read_container(el, parent: str) -> None:
        for child in el:
            tag = koa_bpmn.local(child.tag)
            cid = child.get("id", "")
            if tag in koa_bpmn.ACTIVITIES or tag in koa_bpmn.GATEWAYS or tag in koa_bpmn.EVENTS:
                outs = [(a.findtext(q("targetRef")) or "").strip() for a in child.findall(q("dataOutputAssociation"))]
                for a in child.findall(q("dataOutputAssociation")):
                    out["assoc"].append({"id": a.get("id", ""), "from": cid, "to": (a.findtext(q("targetRef")) or "").strip()})
                out["nodes"][cid] = {"id": cid, "tag": tag, "name": child.get("name", ""), "parent": parent,
                                     "approval": str(child.get(f"{{{KOA_NS}}}approval", "")).lower() == "true",
                                     "scope": [x.strip() for x in str(child.get(f"{{{KOA_NS}}}scope", "")).split(",") if x.strip()],
                                     "outputs": [o for o in outs if o], "bounds": bounds.get(cid), "lane": ""}
                if tag == "subProcess":
                    read_container(child, cid)
            elif tag == "sequenceFlow":
                out["flows"][cid] = {"id": cid, "source": child.get("sourceRef", ""), "target": child.get("targetRef", ""),
                                     "name": child.get("name", ""), "parent": parent, "points": points.get(cid, [])}

    for proc in root.iter(q("process")):
        read_container(proc, "")
        for lane in proc.iter(q("lane")):
            refs = [(r.text or "").strip() for r in lane.findall(q("flowNodeRef"))]
            out["lanes"].append({"id": lane.get("id", ""), "name": lane.get("name", ""), "bounds": bounds.get(lane.get("id"))})
            for r in refs:
                if r in out["nodes"]:
                    out["nodes"][r]["lane"] = lane.get("name", "")
    for a in out["assoc"]:
        a["points"] = points.get(a["id"], [])
    for n in out["nodes"].values():
        m = NAME.match(n["name"])
        n["prefix"], n["ref"], n["label"] = (m.group(1), m.group(2), m.group(3)) if m else ("", "", n["name"])
    return out


# ---------- checks ----------


def check(path: pathlib.Path, root: pathlib.Path = pathlib.Path(".")) -> tuple[list[dict], dict | None]:
    """Problems as {code, element, text}; the model when the file can be read."""
    wf = koa_bpmn.Workflow(path)
    probs = [{"code": p[:3], "element": (re.findall(r"\b([A-Za-z_][\w-]*_[\w-]+|Flow_\w+|Activity_\w+)\b", p) or [""])[0],
              "text": p} for p in wf.problems]
    if any(p["code"] == "B01" for p in probs):
        return probs, None
    m = model(path)
    rl, gl, rg, jobs = roles(root), gates(root), run_gate_names(root), ci_jobs(root)
    lanes_ok = set(rl["agents"]) | set(rl["people"]) | set(BUILT_IN_LANES)
    flows = m["flows"]

    def add(code: str, el: str, text: str) -> None:
        probs.append({"code": code, "element": el, "text": f"{code} {el}: {text}"})

    unknown = {x["role"] for x in undescribed(m, rl)}
    for lane in m["lanes"]:
        if lane["name"] not in lanes_ok | unknown:  # K03 names an agent nobody described yet
            add("K01", lane["id"], f"lane '{lane['name']}' is not a role (agents: {', '.join(rl['agents']) or '-'}; "
                f"people: {', '.join(rl['people'])}; or orchestrator, ci)")
    for nid, n in m["nodes"].items():
        if n["tag"] not in koa_bpmn.ACTIVITIES:
            continue
        inside = m["nodes"].get(n["parent"], {})
        if n["parent"]:
            if n["prefix"] != "step":
                add("K02", nid, f"'{n['name']}' inside {inside.get('name', n['parent'])} must start with step:")
                continue
            if inside.get("prefix") == "gate" and gl.get(inside.get("ref", "")) is not None:
                cmds = gl[inside["ref"]]
                known = {pr for c in cmds for pr in programs(c)}
                if cmds and n["ref"] not in known and not any(n["ref"] in c for c in cmds):
                    add("K08", nid, f"step:{n['ref']} is not a command of {inside['ref']} in gates/gates.yaml "
                        f"(its commands run: {', '.join(sorted(known))})")
            if inside.get("prefix") == "ci" and jobs is not None and n["ref"] not in jobs:
                add("K05", nid, f"step:{n['ref']} is not a job of .github/workflows/ci.yml (jobs: {', '.join(jobs)}). "
                    "The workflow never edits ci.yml: a new job comes from cpk_init (roles.yaml and the stack library), "
                    "a protected change the approver merges first")
            paths = [m["data"].get(o, {}).get("name", "") for o in n["outputs"]]
            if not paths:
                add("K09", nid, "a step needs an output file: join a data object named with its path")
            for p in paths:
                if not p or p.startswith(("/", "\\")) or ".." in p.split("/") or re.match(r"^[A-Za-z]:", p):
                    add("K09", nid, f"output '{p}' must be a path inside the repo, e.g. evidence/{{task}}/lint.json")
            continue
        if n["prefix"] not in PREFIXES:
            add("K02", nid, f"'{n['name']}' must start with agent:, gate:, ci: or approve: and then a verb and a noun")
            continue
        if n["prefix"] == "agent":
            if n["ref"] in unknown:
                add("K03", nid, f"agent '{n['ref']}' is not in .claude/roles.yaml (agents: {', '.join(rl['agents'])}). "
                    f"A misspelt name: fix the drawing. A new role: describe it, or have AI draft it from a few notes: "
                    f"{DESCRIBE}")
            if n["lane"] and n["lane"] != n["ref"]:
                add("K03", nid, f"agent:{n['ref']} sits in the lane '{n['lane']}'; move it to the lane '{n['ref']}'")
        if n["prefix"] == "gate":
            if n["ref"] in ORCH_GATES:
                add("K04", nid, f"{n['ref']} is the orchestrator's own gate, not a gate:: draw "
                    + {"GT-REVIEW": "an agent:reviewer step", "GT-HUMAN": "an approve:<person> step",
                       "GT-IN": "nothing (the task brief is checked before the first step)",
                       "GT-SCOPE": "nothing (it runs after the agents)"}[n["ref"]])
            elif n["ref"] not in gl:
                add("K04", nid, f"gate {n['ref']} is not in gates/gates.yaml ({', '.join(g for g in gl if g not in ORCH_GATES) or 'no gates'}). "
                    "A new gate is defined first in gates/gates.yaml and gates/run_gates.sh with its command "
                    "(protected paths: the approver changes them in a pull request with the protected-change-approved "
                    "label), then the workflow can use it")
            elif n["ref"] not in rg:
                add("K04", nid, f"gate {n['ref']} has no command in gates/run_gates.sh, so nothing would run; add the "
                    "command there first (a protected change, like gates.yaml)")
            if n["tag"] != "subProcess":
                add("K04", nid, "a gate must be a sub-process, so the page can open its steps")
        if n["prefix"] == "ci" and n["tag"] != "subProcess":
            add("K05", nid, "CI must be a sub-process, so the page can open its steps")
        if n["prefix"] == "ci" and jobs is None:
            add("K05", nid, "the project has no .github/workflows/ci.yml, so there is no CI to show")
        if n["prefix"] == "approve":
            if not n["approval"]:
                add("K06", nid, 'an approval step needs koa:approval="true" (xmlns:koa="urn:koa:workflow:1")')
            if n["lane"] not in rl["people"]:
                add("K06", nid, f"an approval step sits in a person's lane ({', '.join(rl['people'])}), not '{n['lane']}'")
        if n["prefix"] in ("gate", "ci", "approve"):
            after = [flows[f]["target"] for f in flows if flows[f]["source"] == nid]
            gw = [t for t in after if m["nodes"].get(t, {}).get("tag") == "exclusiveGateway"]
            names = [flows[f]["name"] for g in gw for f in flows if flows[f]["source"] == g]
            if not gw or not any(PASS_WORDS.search(x) for x in names) or not any(FAIL_WORDS.search(x) for x in names):
                add("K07", nid, "needs a gateway right after it with a pass path and a fail path "
                    "(name the flows e.g. passed / failed)")
    _, more = stages(m, rl)
    probs += more
    return probs, m


# ---------- what the orchestrator runs (K10, K11) ----------


def _lit(glob: str) -> str:
    """The part of a glob before its first wildcard: two scopes overlap when one of these starts the other."""
    return re.split(r"[*?\[]", glob, maxsplit=1)[0]


def scopes_overlap(a: list[str], b: list[str]) -> list[tuple[str, str]]:
    return [(x, y) for x in a for y in b if _lit(x).startswith(_lit(y)) or _lit(y).startswith(_lit(x))]


def undescribed(m: dict, rl: dict) -> list[dict]:
    """Agents of the drawing that roles.yaml does not have. reads: True after the first gate (a review), False before
    it (the agent writes), None when the drawing uses the name on both sides."""
    st, _ = stages(m, rl)
    after = {r["id"] for r in st["review"]}
    out: dict[str, dict] = {}
    for nid, n in m["nodes"].items():
        if n["prefix"] == "agent" and n["ref"] and n["ref"] not in rl["agents"] and not n["parent"]:
            x = out.setdefault(n["ref"], {"role": n["ref"], "steps": [], "reads": nid in after})
            x["steps"].append(n["label"])
            if x["reads"] != (nid in after):
                x["reads"] = None
    return list(out.values())


def stages(m: dict, rl: dict) -> tuple[dict, list[dict]]:
    """Walk the pass path from the start event and return what the orchestrator runs, in order:
    build (writing agents, one after another, or one parallel split and join), gates, review (read-only agents),
    ci and approvals; plus the agent a failed gate sends the work back to. Anything else is a K10 problem, so a
    drawing never promises a step that does not run."""
    nodes, flows = m["nodes"], m["flows"]
    probs: list[dict] = []

    def add(code: str, el: str, text: str) -> None:
        probs.append({"code": code, "element": el, "text": f"{code} {el}: {text}"})

    def outs(nid: str) -> list[dict]:
        return [f for f in flows.values() if f["source"] == nid and not f["parent"]]

    def agent(n: dict) -> dict:
        return {"id": n["id"], "role": n["ref"], "label": n["label"], "scope": n.get("scope", [])}

    res: dict = {"build": [], "gates": [], "review": [], "ci": [], "approvals": [], "repair": {}}
    writers: dict[str, dict] = {}
    start = [n for n in nodes.values() if n["tag"] == "startEvent" and not n["parent"]]
    if not start:
        return res, probs
    phase, prev, cur, seen = "build", None, start[0]["id"], set()
    while cur and cur not in seen:
        seen.add(cur)
        n = nodes.get(cur)
        if n is None:
            break
        tag, nxt = n["tag"], None
        fl = outs(cur)
        if tag == "endEvent":
            break
        if tag == "parallelGateway":
            if phase != "build":
                add("K10", cur, "a parallel split is only for the writing agents, before the first gate")
            branches, joins = [], set()
            for f in fl:
                br, t, guard = [], f["target"], 0
                while t in nodes and nodes[t]["tag"] != "parallelGateway" and guard < 50:
                    b = nodes[t]
                    guard += 1
                    seen.add(t)
                    if b["prefix"] == "agent" and b["ref"] not in rl.get("read_only", []):
                        br.append(agent(b))
                        writers[t] = br[-1]
                    else:
                        add("K10", t, f"'{b['name']}' is inside a parallel branch: a branch holds only agent: steps of "
                            "roles that write (gates, CI, reviews and approvals come after the join)")
                    nx = outs(t)
                    if len(nx) != 1:
                        add("K10", t, "a step in a parallel branch has exactly one way out")
                        break
                    t = nx[0]["target"]
                joins.add(t)
                if not br:
                    add("K10", cur, "each branch of a parallel split needs at least one agent step")
                branches.append(br)
            if len(fl) < 2:
                add("K10", cur, "a parallel split needs two branches or more")
            if len(joins) != 1 or not all(nodes.get(j, {}).get("tag") == "parallelGateway" for j in joins):
                add("K10", cur, "all branches of a parallel split end at one parallel join")
            join = next(iter(joins)) if joins else None
            seen.add(join)
            names = [a for br in branches for a in br]
            for i, a in enumerate(names):
                if not a["scope"]:
                    add("K11", a["id"], f"agent:{a['role']} runs in a parallel branch and needs koa:scope, the files it "
                        'may change (e.g. koa:scope="src/export/**"), so branches never edit the same file')
                allowed = rl.get("write", {}).get(a["role"], [])
                for g in a["scope"]:
                    if allowed and not any(_lit(g).startswith(_lit(w)) for w in allowed):
                        add("K11", a["id"], f"scope {g} is outside what {a['role']} may write in roles.yaml ({', '.join(allowed)})")
            for i, br in enumerate(branches):
                for other in branches[i + 1:]:
                    for a in br:
                        for o in other:
                            hit = scopes_overlap(a["scope"], o["scope"])
                            if hit:
                                add("K11", a["id"], f"koa:scope {hit[0][0]} of '{a['label']}' overlaps {hit[0][1]} of "
                                    f"'{o['label']}' in another branch: parallel branches change different files")
            res["build"].append({"kind": "parallel", "id": cur, "branches": branches})
            jo = outs(join) if join else []
            nxt = jo[0]["target"] if len(jo) == 1 else None
            if join and len(jo) != 1:
                add("K10", join, "a parallel join has exactly one way out")
        elif tag == "exclusiveGateway":
            before = nodes.get(prev or "", {})
            if before.get("prefix") not in ("gate", "ci", "approve"):
                add("K10", cur, "a decision only follows a gate, CI or an approval: the orchestrator decides nothing else")
            ok_f = [f for f in fl if PASS_WORDS.search(f["name"] or "") and not FAIL_WORDS.search(f["name"] or "")]
            bad_f = [f for f in fl if f not in ok_f]
            if before.get("prefix") == "gate":
                for f in bad_f:
                    t = f["target"]
                    if nodes.get(t, {}).get("tag") == "parallelGateway":
                        add("K10", f["id"], "a failed gate goes back to one agent, not to a parallel split: the "
                            "repair happens after the join, in the task's own branch")
                    elif t not in writers:
                        add("K10", f["id"], f"a failed gate goes back to an agent that writes, drawn before the gates "
                            f"(not '{nodes.get(t, {}).get('name', t)}')")
                    else:
                        res["repair"][before["ref"]] = writers[t]
            nxt = ok_f[0]["target"] if ok_f else None
        elif tag in koa_bpmn.ACTIVITIES and n["prefix"] == "agent":
            new = n["ref"] not in rl["agents"] and phase != "build"  # not described yet: after a gate it can only review
            if n["ref"] in rl.get("read_only", []) or new:
                if phase == "build" and not res["gates"] and res["build"]:
                    pass  # a review with no gate drawn still comes after the writers
                res["review"].append(agent(n))
                phase = "after"
            else:
                if phase != "build":
                    add("K10", cur, f"agent:{n['ref']} writes files; the orchestrator runs the writing agents before "
                        "the first gate, not after gates, reviews or approvals")
                res["build"].append({"kind": "agent", **agent(n)})
                writers[cur] = agent(n)
        elif tag in koa_bpmn.ACTIVITIES and n["prefix"] == "gate":
            if phase == "after":
                add("K10", cur, "gates come right after the writing agents, before reviews, CI and approvals")
            phase = "gates"
            res["gates"].append(n["ref"])
        elif tag in koa_bpmn.ACTIVITIES and n["prefix"] == "ci":
            if not res["gates"]:
                add("K10", cur, "CI runs on the pushed branch, after the gates on this machine")
            phase = "after"
            res["ci"].append(n["ref"])
        elif tag in koa_bpmn.ACTIVITIES and n["prefix"] == "approve":
            if not res["gates"]:
                add("K10", cur, "an approval comes after the gates: the orchestrator asks for it before the merge")
            phase = "after"
            res["approvals"].append(n["ref"])
        elif tag in koa_bpmn.ACTIVITIES or tag == "startEvent":
            pass  # K02 already names a step without a prefix
        else:
            add("K10", cur, f"{tag} is not something the orchestrator runs (it runs agents, gates, CI, approvals, "
                "a decision after each of those, and one parallel split and join)")
        if nxt is None and tag not in ("parallelGateway", "exclusiveGateway"):
            if len(fl) != 1:
                add("K10", cur, "a step has exactly one way out; decisions are gateways after a gate, CI or approval")
            nxt = fl[0]["target"] if fl else None
        prev, cur = cur, nxt
    if sum(1 for b in res["build"] if b["kind"] == "parallel") > 1:
        add("K10", "", "one parallel split per workflow")
    if not any(b["kind"] == "agent" or b.get("branches") for b in res["build"]):
        add("K10", "", "the workflow needs at least one agent that writes (e.g. agent:coder) before the gates")
    return res, probs


# ---------- the plan the orchestrator follows ----------


def plan(path: pathlib.Path, root: pathlib.Path = pathlib.Path(".")) -> dict:
    wf = koa_bpmn.Workflow(path)
    m = model(path)
    order = [n for n in wf.order if n in m["nodes"]]
    steps = [{"id": n, "prefix": m["nodes"][n]["prefix"], "ref": m["nodes"][n]["ref"], "name": m["nodes"][n]["label"],
              "lane": m["nodes"][n]["lane"],
              "steps": [{"id": c["id"], "ref": c["ref"], "name": c["label"],
                         "outputs": [m["data"][o]["name"] for o in c["outputs"] if o in m["data"]]}
                        for c in m["nodes"].values() if c["parent"] == n and c["prefix"] == "step"]}
             for n in order if m["nodes"][n]["prefix"]]
    rl = roles(root)
    st, _ = stages(m, rl)
    drawn = {r["role"] for r in st["review"]}
    for r in st["review"]:
        if r["role"] in rl.get("on_files", {}):
            r["when"] = rl["on_files"][r["role"]]
    # The drawing decides who reviews: a declared reviewer that is not drawn does not run. The one exception is the
    # automatic security review of sensitive files, which has its own switch (security_review in roles.yaml).
    st["not_drawn"] = [r for r in rl.get("declared", []) if r not in drawn]
    st["security"] = rl.get("security", "") if rl.get("security", "") not in drawn else ""
    return {"version": version(path), "stages": st, "agents": [s["ref"] for s in steps if s["prefix"] == "agent"],
            "gates": [s["ref"] for s in steps if s["prefix"] == "gate"],
            "ci": [s["ref"] for s in steps if s["prefix"] == "ci"],
            "approvals": [s["ref"] for s in steps if s["prefix"] == "approve"], "steps": steps}


# ---------- templates, built with a diagram so modelling tools open them ----------


def template(name: str, root: pathlib.Path = pathlib.Path(".")) -> str:
    gl, rl = gates(root), roles(root)
    agents = set(rl["agents"])
    person = rl["people"][0] if rl["people"] else "approver"
    coder = "coder" if "coder" in agents else (rl["agents"][0] if rl["agents"] else "coder")
    reviewer = "reviewer" if "reviewer" in agents else coder
    tester = "tester" if "tester" in agents else coder
    usable = [g for g in gl if gl[g]]
    pick = lambda *names: [g for g in names if g in usable] or usable[:1]  # noqa: E731
    if name == "standard":
        seq = [("agent", coder, "Write the change")] + [("gate", g, GATE_LABEL.get(g, "Run the gate")) for g in pick("GT-BUILD", "GT-CLEAN", "GT-SEC")] \
            + [("agent", reviewer, "Review the change"), ("ci", "CI", "Run the pipeline"), ("approve", person, "Approve the merge")]
    elif name == "parallel":
        cw = [g for g in rl["write"].get(coder, []) if not any(scopes_overlap([g], [t]) for t in rl["write"].get(tester, []))]
        tw = [g for g in rl["write"].get(tester, []) if not any(scopes_overlap([g], [c]) for c in cw)]
        both = [("agent", coder, "Write the change", ", ".join(cw[:2]) or "src/**"),
                ("agent", tester, "Write the tests", ", ".join(tw[:1]) or "tests/**")]
        seq = [("parallel", both, "")] + [("gate", g, GATE_LABEL.get(g, "Run the gate")) for g in pick("GT-BUILD", "GT-CLEAN", "GT-SEC")] \
            + [("agent", reviewer, "Review the change"), ("ci", "CI", "Run the pipeline"), ("approve", person, "Approve the merge")]
    elif name == "review-board":
        tests = [("agent", tester, "Add the missing tests")] if tester != coder else []
        seq = [("agent", coder, "Write the change")] + tests \
            + [("gate", g, GATE_LABEL.get(g, "Run the gate")) for g in pick("GT-BUILD", "GT-CLEAN", "GT-SEC")] \
            + [("agent", r, "Review the change") for r in [reviewer, *rl.get("declared", [])]] \
            + [("ci", "CI", "Run the pipeline"), ("approve", person, "Approve the merge")]
    elif name == "docs-only":
        seq = [("agent", coder, "Write the documents")] + [("gate", g, GATE_LABEL.get(g, "Run the gate")) for g in pick("GT-KB", "GT-COMMIT")] \
            + [("agent", reviewer, "Review the documents"), ("approve", person, "Approve the documents")]
    elif name == "bugfix":
        seq = [("agent", tester, "Write a failing test"), ("agent", coder, "Fix the bug")] \
            + [("gate", g, GATE_LABEL.get(g, "Run the gate")) for g in pick("GT-BUILD")] + [("agent", reviewer, "Review the fix"), ("ci", "CI", "Run the pipeline")]
    elif name == "hotfix":
        seq = [("agent", coder, "Write the hotfix")] + [("gate", g, GATE_LABEL.get(g, "Run the gate")) for g in pick("GT-BUILD", "GT-SEC")] \
            + [("approve", person, "Approve the merge"), ("ci", "CI", "Run the pipeline"), ("approve", person, "Confirm the release")]
    else:
        raise SystemExit(f"no template {name!r}; templates: {', '.join(TEMPLATES)}")
    jobs = ci_jobs(root)
    if not jobs:
        seq = [s for s in seq if s[0] != "ci"]  # no CI workflow, so no CI step to draw
    return build(name, seq, gl, person, coder, jobs)


KIT_CI = [("changes", "Find changed stacks", "artifact:changes"), ("stack", "Run stack gates", "artifact:evidence-{stack}"),
          ("common", "Run shared gates", "artifact:evidence-common"), ("summary", "Collect the results", "artifact:summary")]


def build(name: str, seq: list[tuple[str, str, str]], gl: dict, person: str, coder: str, jobs: list[str] | None = None,
          repair: str = "") -> str:
    """BPMN XML with lanes, gateways after gates, CI and approvals (fail goes back to the first agent), and a diagram.
    jobs: the jobs of the project's ci.yml; a project with its own CI gets its own jobs drawn, not the Kit's.
    repair: the agent a failure goes back to once it has worked (default: the first agent)."""
    lane_of = {"agent": None, "gate": "orchestrator", "ci": "ci", "approve": person}
    lanes: list[str] = []
    for p, ref, _ in seq:
        for ln in ([b[1] for b in ref] if p == "parallel" else [ref if p == "agent" else lane_of[p]]):
            if ln not in lanes:
                lanes.append(ln)
    lanes = ["orchestrator"] + [x for x in lanes if x != "orchestrator"]
    LW, LH, COL, X0 = 30, 120, 170, 80
    nodes, flows, data, subs = [], [], [], []
    col = 0

    def node(kind, nid, nm, lane, **kw):
        nonlocal col
        nodes.append({"kind": kind, "id": nid, "name": nm, "lane": lane, "col": col, **kw})
        col += 1
        return nid

    def flow(a, b, nm=""):
        flows.append({"id": f"Flow_{len(flows) + 1}", "source": a, "target": b, "name": nm})

    prev = node("startEvent", "StartEvent_1", "Task approved", "orchestrator")
    first_agent = None
    repairs = False
    pending = ""
    for i, (p, ref, label) in enumerate(seq, 1):
        if p == "parallel":  # split, one branch per agent (its own lane and files), join
            fork = node("parallelGateway", f"Gateway_split_{i}", "Split the work", "orchestrator")
            flow(prev, fork, pending)
            pending, c0, ids, used = "", col, [], {}
            for k, (_, role, lab, scope) in enumerate(ref, 1):
                c = c0 + used.get(role, 0)
                used[role] = used.get(role, 0) + 1
                nid = f"Activity_agent_{i}_{k}"
                nodes.append({"kind": "task", "id": nid, "name": f"agent:{role} {lab}", "lane": role, "col": c, "scope": scope})
                flow(fork, nid)
                ids.append(nid)
                if first_agent is None:
                    first_agent = nid
            col = c0 + max(used.values())
            prev = node("parallelGateway", f"Gateway_join_{i}", "Join the work", "orchestrator")
            for nid in ids:
                flow(nid, prev)
            continue
        lane = ref if p == "agent" else lane_of[p]
        tag = "subProcess" if p in ("gate", "ci") else ("userTask" if p == "approve" else "task")
        nid = node(tag, f"Activity_{p}_{i}", f"{p}:{ref} {label}", lane, approval=(p == "approve"))
        flow(prev, nid, pending)
        pending = ""
        if p == "agent" and (first_agent is None or (repair and not repairs)):
            first_agent = nid  # with repair: the last agent so far, until the repairing one is there
            repairs = ref == repair
        if tag == "subProcess":
            subs.append((nid, p, ref))
        if p in ("gate", "ci", "approve"):
            gw = node("exclusiveGateway", f"Gateway_{i}", {"gate": "Gate passed?", "ci": "CI passed?",
                                                          "approve": "Approved?"}[p], lane)
            flow(nid, gw)
            back = first_agent or nid
            flow(gw, back, {"gate": "failed, repair", "ci": "failed, repair", "approve": "rejected"}[p])
            prev, pending = gw, {"gate": "passed", "ci": "passed", "approve": "approved"}[p]
        else:
            prev = nid
    end = node("endEvent", "EndEvent_1", "Change merged", "orchestrator")
    flow(prev, end, pending)

    # steps inside each sub-process, each with its output file
    children: dict[str, list[dict]] = {}
    for sid, p, ref in subs:
        if p == "gate":
            progs = []
            for c in gl.get(ref, []):
                for pr in programs(c):
                    if pr not in progs:
                        progs.append(pr)
            items = [(pr, f"Run {pr}", "evidence/{task}/{stamp}.log") for pr in progs[:6]] or [("check", "Run the check", "evidence/{task}/{stamp}.log")]
        else:
            own = jobs is not None and not {j for j, _, _ in KIT_CI} <= set(jobs)
            items = [(j, f"Run {j}", f"artifact:{j}") for j in jobs or []] if own else KIT_CI
        children[sid] = [{"id": f"{sid}_step_{k}", "name": f"step:{pr} {lab}", "out": out, "data": f"{sid}_out_{k}"}
                         for k, (pr, lab, out) in enumerate(items, 1)]

    x = lambda c: X0 + LW + 40 + c * COL  # noqa: E731
    ly = {ln: 20 + k * LH for k, ln in enumerate(lanes)}
    size = {"startEvent": (36, 36), "endEvent": (36, 36), "exclusiveGateway": (50, 50), "parallelGateway": (50, 50), "task": (120, 80),
            "userTask": (120, 80), "subProcess": (120, 80)}
    for n in nodes:
        w, h = size[n["kind"]]
        n["b"] = (x(n["col"]) + (120 - w) / 2, ly[n["lane"]] + (LH - h) / 2, w, h)
    width = x(col) + 40

    ET.register_namespace("bpmn", NS)
    ET.register_namespace("bpmndi", DI_NS)
    ET.register_namespace("dc", DC_NS)
    ET.register_namespace("di", DDI_NS)
    ET.register_namespace("koa", KOA_NS)
    defs = ET.Element(q("definitions"), {"id": f"Definitions_{name}", "targetNamespace": "urn:koa-kit:delivery",
                                         "exporter": "KOA Kit delivery_flow.py", "exporterVersion": "1"})
    collab = ET.SubElement(defs, q("collaboration"), {"id": "Collaboration_1"})
    ET.SubElement(collab, q("participant"), {"id": "Participant_1", "name": f"Delivery ({name})", "processRef": "Process_1"})
    proc = ET.SubElement(defs, q("process"), {"id": "Process_1", "isExecutable": "false"})
    ls = ET.SubElement(proc, q("laneSet"), {"id": "LaneSet_1"})
    for k, ln in enumerate(lanes):
        lane = ET.SubElement(ls, q("lane"), {"id": f"Lane_{k + 1}", "name": ln})
        for n in nodes:
            if n["lane"] == ln:
                ET.SubElement(lane, q("flowNodeRef")).text = n["id"]
    for n in nodes:
        attrs = {"id": n["id"], "name": n["name"]}
        if n.get("approval"):
            attrs[f"{{{KOA_NS}}}approval"] = "true"
        if n.get("scope"):
            attrs[f"{{{KOA_NS}}}scope"] = n["scope"]
        el = ET.SubElement(proc, q(n["kind"]), attrs)
        for f in flows:
            if f["target"] == n["id"]:
                ET.SubElement(el, q("incoming")).text = f["id"]
            if f["source"] == n["id"]:
                ET.SubElement(el, q("outgoing")).text = f["id"]
        if n["kind"] == "subProcess":
            kids = children[n["id"]]
            ET.SubElement(el, q("startEvent"), {"id": f"{n['id']}_start", "name": "Start"})
            prev_id = f"{n['id']}_start"
            for c in kids:
                t = ET.SubElement(el, q("task"), {"id": c["id"], "name": c["name"]})
                ET.SubElement(el, q("dataObjectReference"), {"id": c["data"], "name": c["out"], "dataObjectRef": c["data"] + "_obj"})
                ET.SubElement(el, q("dataObject"), {"id": c["data"] + "_obj"})
                a = ET.SubElement(t, q("dataOutputAssociation"), {"id": c["data"] + "_assoc"})
                ET.SubElement(a, q("targetRef")).text = c["data"]
                data.append((n["id"], c))
                ET.SubElement(el, q("sequenceFlow"), {"id": f"{c['id']}_in", "sourceRef": prev_id, "targetRef": c["id"]})
                prev_id = c["id"]
            ET.SubElement(el, q("endEvent"), {"id": f"{n['id']}_end", "name": "Done"})
            ET.SubElement(el, q("sequenceFlow"), {"id": f"{n['id']}_out", "sourceRef": prev_id, "targetRef": f"{n['id']}_end"})
    for f in flows:
        ET.SubElement(proc, q("sequenceFlow"), {k: v for k, v in f.items() if v and k in ("id", "name")}
                      | {"sourceRef": f["source"], "targetRef": f["target"]})

    def shape(plane, el_id, b, **extra):
        s = ET.SubElement(plane, f"{{{DI_NS}}}BPMNShape", {"id": f"{el_id}_di", "bpmnElement": el_id, **extra})
        ET.SubElement(s, f"{{{DC_NS}}}Bounds", {"x": f"{b[0]:.0f}", "y": f"{b[1]:.0f}", "width": f"{b[2]:.0f}", "height": f"{b[3]:.0f}"})

    def edge(plane, el_id, pts):
        e = ET.SubElement(plane, f"{{{DI_NS}}}BPMNEdge", {"id": f"{el_id}_di", "bpmnElement": el_id})
        for px, py in pts:
            ET.SubElement(e, f"{{{DDI_NS}}}waypoint", {"x": f"{px:.0f}", "y": f"{py:.0f}"})

    dia = ET.SubElement(defs, f"{{{DI_NS}}}BPMNDiagram", {"id": "Diagram_1", "name": "Delivery"})
    plane = ET.SubElement(dia, f"{{{DI_NS}}}BPMNPlane", {"id": "Plane_1", "bpmnElement": "Collaboration_1"})
    shape(plane, "Participant_1", (X0, 20, width - X0, LH * len(lanes)), isHorizontal="true")
    for k, ln in enumerate(lanes):
        shape(plane, f"Lane_{k + 1}", (X0 + LW, 20 + k * LH, width - X0 - LW, LH), isHorizontal="true")
    byid = {n["id"]: n for n in nodes}
    for n in nodes:
        shape(plane, n["id"], n["b"], **({"isExpanded": "false"} if n["kind"] == "subProcess" else {}))
    for f in flows:
        a, b = byid[f["source"]]["b"], byid[f["target"]]["b"]
        ax, ay = a[0] + a[2], a[1] + a[3] / 2
        bx, by = b[0], b[1] + b[3] / 2
        if bx <= ax:  # a loop back: under the shapes, then up beside the target's column into its left side
            low = max(a[1] + a[3], b[1] + b[3]) + 14
            pts = [(a[0] + a[2] / 2, a[1] + a[3]), (a[0] + a[2] / 2, low), (b[0] - 16, low), (b[0] - 16, b[1] + b[3] / 2 + 12),
                   (b[0], b[1] + b[3] / 2 + 12)]
        elif abs(ay - by) < 1:
            pts = [(ax, ay), (bx, by)]
        else:
            mid = ax + (bx - ax) / 2
            pts = [(ax, ay), (mid, ay), (mid, by), (bx, by)]
        edge(plane, f["id"], pts)
    # one drill-down plane per sub-process, as bpmn.io writes them
    for sid, kids in children.items():
        d = ET.SubElement(defs, f"{{{DI_NS}}}BPMNDiagram", {"id": f"{sid}_diagram"})
        p = ET.SubElement(d, f"{{{DI_NS}}}BPMNPlane", {"id": f"{sid}_plane", "bpmnElement": sid})
        shape(p, f"{sid}_start", (100, 102, 36, 36))
        px = 180
        prev_x = 136
        prev_id = f"{sid}_start"
        for c in kids:
            shape(p, c["id"], (px, 80, 120, 80))
            shape(p, c["data"], (px + 42, 200, 36, 50))
            edge(p, f"{c['id']}_in", [(prev_x, 120), (px, 120)])
            edge(p, c["data"] + "_assoc", [(px + 60, 160), (px + 60, 200)])
            prev_x, prev_id = px + 120, c["id"]
            px += 170
        shape(p, f"{sid}_end", (px, 102, 36, 36))
        edge(p, f"{sid}_out", [(prev_x, 120), (px, 120)])
    ET.indent(defs)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(defs, encoding="unicode") + "\n"


# ---------- import, init, export ----------


def approvals_row(by: str, ver: str, source: str, note: str) -> None:
    if not APPROVALS.is_file():
        APPROVALS.write_text("# Delivery workflow approvals\n\nWritten by tools/delivery/delivery_flow.py; a person runs "
                             "`import` or `init`. Each row is a version of .claude/delivery/WORKFLOW.bpmn.\n\n"
                             "| Date | Version | By | From | Note |\n|---|---|---|---|---|\n", encoding="utf-8")
    cell = lambda s: str(s).replace("|", "/").replace("\n", " ")[:200]  # noqa: E731
    with open(APPROVALS, "a", encoding="utf-8") as f:
        f.write(f"| {dt.datetime.now().astimezone().isoformat(timespec='seconds')} | {ver} | {cell(by)} | {cell(source)} | {cell(note)} |\n")


def is_on(root: pathlib.Path = pathlib.Path(".")) -> bool:
    return (root / CURRENT).is_file() and not (root / OFF).exists()


def for_task(task: str, root: pathlib.Path = pathlib.Path(".")) -> tuple[bool, str]:
    """Does this task use the drawing, and who says so. Its brief ("workflow: on" or "off") comes first; then a task
    that has started stays as it started; then the project's switch."""
    for f in (root / "tasks").glob(f"{task}-*.md"):
        text = f.read_text(encoding="utf-8")
        m = re.search(r"^workflow:[ \t]*(on|off)\b", text.split("---")[1], re.M) if text.startswith("---") else None
        if m:
            return m.group(1) == "on", "its brief"
    if (root / f"evidence/{task}/workflow.bpmn").is_file():
        return True, "the version it started with"
    try:
        state = json.loads((root / "tools/orchestrator/state.json").read_text(encoding="utf-8")).get("tasks", {})
    except (OSError, ValueError):
        state = {}
    if state.get(task, {}).get("workflow") == "off":
        return False, "it started without one"
    return is_on(root), "the project"


def switch(on: bool, by: str) -> int:
    if not CURRENT.is_file():
        print("this project has no delivery workflow: run `init --template standard` (a person) to start using one")
        return 1
    if on == is_on():
        print(f"the delivery workflow is already {'on' if on else 'off'}")
        return 0
    probs = check(CURRENT)[0] if on else []
    if probs:
        print(f"{CURRENT}: {len(probs)} problem(s), so it stays off; import a fixed drawing first")
        for p in probs:
            print(f"  FAIL {p['text']}")
        return 1
    if not on:
        print("Without it, new tasks run the usual path: the brief's owner writes, the reviewer and the reviewers of "
              "roles.yaml review.")
        try:
            p = plan(CURRENT)
            need = [*p["gates"], *(["the drawn approval"] if p["approvals"] else [])]
        except Exception:  # noqa: BLE001  (a broken drawing can still be switched off)
            need = []
        if need:
            print(f"The drawing no longer requires {', '.join(need)}: only what a brief lists under Required gates counts.")
    if not sys.stdin.isatty():
        print("on and off ask a person to confirm at a terminal; nothing was changed")
        return 1
    if not said_yes(f"Turn the delivery workflow {'on' if on else 'off'} for new tasks?"):
        print("nothing was changed")
        return 1
    if on:
        OFF.unlink()
    else:
        OFF.write_text("The delivery workflow is off. `delivery_flow.py on` (a person) turns it on.\n", encoding="utf-8")
    approvals_row(by, version(CURRENT), "on" if on else "off", "used for new tasks" if on else "not used for new tasks")
    print(f"The delivery workflow is {'on' if on else 'off; the drawing is kept'}. Tasks already running stay as they started.")
    return 0


def said_yes(question: str) -> bool:
    """Only a typed yes counts. A terminal or an input method can send codes and backspaces along with the letters: they
    are taken out, and an answer that is neither yes nor no is asked again, showing what was read."""
    for _ in range(3):
        raw = input(f"{question} Type yes: ")
        text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1bO?.", "", raw)
        while re.search(r"[^\x08\x7f][\x08\x7f]", text):
            text = re.sub(r"[^\x08\x7f][\x08\x7f]", "", text, count=1)
        text = "".join(c for c in text if c.isprintable()).strip().lower()
        if text in ("yes", "no", "n", ""):
            return text == "yes"
        print(f"That was read as {raw[:40]!a}. Type yes, or press Enter to stop.")
    return False


def install(src: pathlib.Path, by: str, source: str, note: str) -> int:
    probs, _ = check(src)
    if probs:
        print(f"{src}: {len(probs)} problem(s); nothing was changed")
        for p in probs:
            print(f"  FAIL {p['text']}")
        return 1
    if not sys.stdin.isatty():
        print("import and init ask a person to confirm at a terminal; nothing was changed")
        return 1
    ver = version(src)
    if not said_yes(f"Make {src} (version {ver}) the delivery workflow for new tasks?"):
        print("nothing was changed")
        return 1
    DIR.mkdir(parents=True, exist_ok=True)
    VERSIONS.mkdir(exist_ok=True)
    if CURRENT.is_file():
        shutil.copyfile(CURRENT, VERSIONS / f"{version(CURRENT)}.bpmn")
    shutil.copyfile(src, CURRENT)
    shutil.copyfile(src, VERSIONS / f"{ver}.bpmn")
    approvals_row(by, ver, source, note)
    print(f"{CURRENT} is now version {ver}; tasks already running keep the version they started with")
    if OFF.exists():
        print("The delivery workflow is off, so new tasks do not use it yet; `on` turns it on")
    return 0


def estimate(plan: dict, root: pathlib.Path = pathlib.Path(".")) -> dict:
    """What one run of the workflow costs, from the agent runs already in state/effort.csv: the average tokens and
    USD of each role, summed over the agent sessions the workflow starts (repair rounds not counted)."""
    rows = []
    f = root / "state/effort.csv"
    if f.is_file():
        import csv  # noqa: PLC0415
        with open(f, encoding="utf-8") as fh:
            for r in csv.reader(fh):
                try:
                    rows.append((r[2], float(r[4] or 0) + float(r[5] or 0), float(r[6] or 0), max(1, int(float(r[3] or 1)))))
                except (IndexError, ValueError):
                    continue  # the header, or a row with no numbers
    st = plan.get("stages") or {}
    writers = [a["role"] for b in st.get("build", []) for a in ([b] if b["kind"] == "agent" else [x for br in b["branches"] for x in br])]
    roles = writers + [r["role"] for r in st.get("review", [])]
    at_once = max([len(b["branches"]) for b in st.get("build", []) if b["kind"] == "parallel"] or [1])
    avg = {}
    for role in set(roles):
        mine = [(t, u, n) for rl, t, u, n in rows if rl == role]  # a row can sum several runs (its runs column)
        runs = sum(n for _, _, n in mine)
        if runs:
            avg[role] = (sum(t for t, _, _ in mine) / runs, sum(u for _, u, _ in mine) / runs, runs)
    known = [r for r in roles if r in avg]
    return {"sessions": len(roles), "writers": len(writers), "at_once": at_once,
            "tokens": round(sum(avg[r][0] for r in known)), "usd": round(sum(avg[r][1] for r in known), 2),
            "runs": sum(avg[r][2] for r in set(known)), "no_history": sorted(set(roles) - set(avg))}


OPEN_DONE = ("done", "merged")


def verify(root: pathlib.Path = pathlib.Path(".")) -> list[dict]:
    """Check the current workflow and the version each open task keeps (evidence/<task>/workflow.bpmn) against the
    gates and CI as they are now. Run in GT-KB, so a change to gates/gates.yaml, gates/run_gates.sh or
    .github/workflows/ci.yml that renames or removes a gate or CI job a workflow uses fails the pull request."""
    try:
        tasks = json.loads((root / "tools/orchestrator/state.json").read_text(encoding="utf-8")).get("tasks", {})
    except (OSError, ValueError):
        tasks = {}
    files = []
    cur = root / ".claude/delivery/WORKFLOW.bpmn"
    if is_on(root):  # switched off: `on` checks it again
        files.append((cur, "the current workflow"))
    for f in sorted((root / "evidence").glob("*/workflow.bpmn")):
        status = str(tasks.get(f.parent.name, {}).get("status", ""))
        if status not in OPEN_DONE:
            files.append((f, f"the version task {f.parent.name} keeps ({status or 'no state'})"))
    out = []
    for f, what in files:
        probs, m = check(f, root)
        names = {k: v.get("name", "") for k, v in ((m or {}).get("nodes") or {}).items()}
        for p in probs:
            out.append({**p, "file": f.relative_to(root).as_posix() if f.is_relative_to(root) else str(f), "what": what,
                        "step": names.get(p["element"], "")})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("file", nargs="?", default=str(CURRENT))
    c.add_argument("--json", action="store_true")
    sub.add_parser("templates")
    st = sub.add_parser("show-template")
    st.add_argument("name", choices=list(TEMPLATES))
    e = sub.add_parser("export")
    e.add_argument("--out")
    p = sub.add_parser("plan")
    p.add_argument("file", nargs="?", default=str(CURRENT))
    sub.add_parser("version")
    i = sub.add_parser("import")
    i.add_argument("file")
    i.add_argument("--by", required=True)
    i.add_argument("--note", default="")
    n = sub.add_parser("init")
    n.add_argument("--template", default="standard", choices=list(TEMPLATES))
    n.add_argument("--by", required=True)
    for name in ("on", "off"):
        sub.add_parser(name).add_argument("--by", required=True)
    sub.add_parser("verify")
    bt = sub.add_parser("build-templates")
    bt.add_argument("--out", default="templates/workflows")
    a = ap.parse_args(argv)

    if a.cmd in ("on", "off"):
        return switch(a.cmd == "on", a.by)
    if a.cmd == "check":
        f = pathlib.Path(a.file)
        if not f.is_file():
            print(f"no workflow at {f}: run `init --template standard` (a person) or `show-template standard`")
            return 1
        probs, m = check(f)
        if a.json:
            print(json.dumps({"problems": probs, "version": version(f)}, ensure_ascii=False))
        else:
            for pr in probs:
                print(f"FAIL {pr['text']}")
            if not probs:
                steps = sum(1 for x in m["nodes"].values() if x["tag"] in koa_bpmn.ACTIVITIES and not x["parent"])
                print(f"PASS {f}: version {version(f)}, {steps} steps")
                for r in plan(f)["stages"]["not_drawn"]:
                    print(f"WARN {r} is a reviewer in roles.yaml and is not in this drawing: it will not run")
        return 1 if probs else 0
    if a.cmd == "verify":
        probs = verify(pathlib.Path("."))
        for pr in probs:
            step = f" step '{pr['step']}'" if pr["step"] else ""
            print(f"FAIL {pr['file']} ({pr['what']}){step}: {pr['text']}")
        if probs:
            print(f"{len({p['file'] for p in probs})} delivery workflow(s) no longer match the gates or CI. Restore the gate "
                  "or CI job, or have the approver import a fixed workflow (delivery_flow.py import); an open task keeps "
                  "its version, so finish it first or restart it on the new version.")
            return 1
        print("PASS the delivery workflow and the versions open tasks keep match the gates and CI (or there is none)")
        return 0
    if a.cmd == "templates":
        for k, v in TEMPLATES.items():
            print(f"{k:10} {v}")
        return 0
    if a.cmd == "show-template":
        print(template(a.name), end="")
        return 0
    if a.cmd == "build-templates":
        out = pathlib.Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        for k in TEMPLATES:
            (out / f"{k}.bpmn").write_text(template(k), encoding="utf-8")
            print(f"{out / (k + '.bpmn')}")
        return 0
    if a.cmd in ("export", "plan", "version"):
        f = pathlib.Path(getattr(a, "file", None) or CURRENT)
        if not f.is_file():
            print(f"no workflow at {f}")
            return 1
        if a.cmd == "version":
            print(version(f))
        elif a.cmd == "plan":
            print(json.dumps(plan(f), indent=1, ensure_ascii=False))
        elif a.out:
            shutil.copyfile(f, a.out)
            print(f"{a.out}: version {version(f)}")
        else:
            print(f.read_text(encoding="utf-8"), end="")
        return 0
    if a.cmd == "init":
        if CURRENT.is_file():
            print(f"{CURRENT} exists; use import to replace it")
            return 1
        with tempfile.TemporaryDirectory() as d:
            t = pathlib.Path(d) / f"{a.template}.bpmn"
            t.write_text(template(a.template), encoding="utf-8")
            return install(t, a.by, f"template {a.template}", "first workflow")
    return install(pathlib.Path(a.file), a.by, pathlib.Path(a.file).name, a.note)


if __name__ == "__main__":
    sys.exit(main())
