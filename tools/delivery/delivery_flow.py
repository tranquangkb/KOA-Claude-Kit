#!/usr/bin/env python3
"""The delivery workflow of a KOA Kit project: who does what, which gates and CI run, where a person approves.

  python3 tools/delivery/delivery_flow.py check [FILE.bpmn]          # the BPMN rules and the Kit drawing rules
  python3 tools/delivery/delivery_flow.py templates                  # the templates: standard, docs-only, bugfix, hotfix
  python3 tools/delivery/delivery_flow.py show-template NAME         # print a template, built from this project's gates
  python3 tools/delivery/delivery_flow.py export [--out FILE]        # the current workflow, for bpmn.io or Camunda Modeler
  python3 tools/delivery/delivery_flow.py plan [FILE.bpmn]           # as JSON: the agents, gates, CI and approvals in order
  python3 tools/delivery/delivery_flow.py version                    # the version (sha256) in use
  python3 tools/delivery/delivery_flow.py init --template standard --by NAME     # a person: first workflow
  python3 tools/delivery/delivery_flow.py import FILE.bpmn --by NAME             # a person: replace the workflow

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
import getpass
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
PREFIXES = ("agent", "gate", "ci", "approve")
BUILT_IN_LANES = ("orchestrator", "ci")
PASS_WORDS = re.compile(r"\b(pass|passed|yes|ok|approved|approve|success)\b", re.I)
FAIL_WORDS = re.compile(r"\b(fail|failed|no|rejected|reject|repair|error)\b", re.I)
NAME = re.compile(r"^(agent|gate|ci|approve|step):([\w.-]+)\s+(.+)$")
TEMPLATES = {
    "standard": "the Kit's usual path: coder, build, clean and security gates, review, CI, approval",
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
    return {"agents": [a.get("name", "") for a in data.get("agents", [])], "people": people or ["approver"]}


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
        if not part or re.match(r"^(for_stack|need|need_py|if|fi|elif)\b", part):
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
    rl, gl = roles(root), gates(root)
    lanes_ok = set(rl["agents"]) | set(rl["people"]) | set(BUILT_IN_LANES)
    flows = m["flows"]

    def add(code: str, el: str, text: str) -> None:
        probs.append({"code": code, "element": el, "text": f"{code} {el}: {text}"})

    for lane in m["lanes"]:
        if lane["name"] not in lanes_ok:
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
            if n["ref"] not in rl["agents"]:
                add("K03", nid, f"agent '{n['ref']}' is not in .claude/roles.yaml (agents: {', '.join(rl['agents'])})")
            elif n["lane"] and n["lane"] != n["ref"]:
                add("K03", nid, f"agent:{n['ref']} sits in the lane '{n['lane']}'; move it to the lane '{n['ref']}'")
        if n["prefix"] == "gate":
            if n["ref"] not in gl:
                add("K04", nid, f"gate {n['ref']} is not in gates/gates.yaml ({', '.join(gl) or 'no gates'})")
            if n["tag"] != "subProcess":
                add("K04", nid, "a gate must be a sub-process, so the page can open its steps")
        if n["prefix"] == "ci" and n["tag"] != "subProcess":
            add("K05", nid, "CI must be a sub-process, so the page can open its steps")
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
    return probs, m


# ---------- the plan the orchestrator follows ----------


def plan(path: pathlib.Path) -> dict:
    wf = koa_bpmn.Workflow(path)
    m = model(path)
    order = [n for n in wf.order if n in m["nodes"]]
    steps = [{"id": n, "prefix": m["nodes"][n]["prefix"], "ref": m["nodes"][n]["ref"], "name": m["nodes"][n]["label"],
              "lane": m["nodes"][n]["lane"],
              "steps": [{"id": c["id"], "ref": c["ref"], "name": c["label"],
                         "outputs": [m["data"][o]["name"] for o in c["outputs"] if o in m["data"]]}
                        for c in m["nodes"].values() if c["parent"] == n and c["prefix"] == "step"]}
             for n in order if m["nodes"][n]["prefix"]]
    return {"version": version(path), "agents": [s["ref"] for s in steps if s["prefix"] == "agent"],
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
    return build(name, seq, gl, person, coder)


def build(name: str, seq: list[tuple[str, str, str]], gl: dict, person: str, coder: str) -> str:
    """BPMN XML with lanes, gateways after gates, CI and approvals (fail goes back to the first agent), and a diagram."""
    lane_of = {"agent": None, "gate": "orchestrator", "ci": "ci", "approve": person}
    lanes: list[str] = []
    for p, ref, _ in seq:
        ln = ref if p == "agent" else lane_of[p]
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
    pending = ""
    for i, (p, ref, label) in enumerate(seq, 1):
        lane = ref if p == "agent" else lane_of[p]
        tag = "subProcess" if p in ("gate", "ci") else ("userTask" if p == "approve" else "task")
        nid = node(tag, f"Activity_{p}_{i}", f"{p}:{ref} {label}", lane, approval=(p == "approve"))
        flow(prev, nid, pending)
        pending = ""
        if p == "agent" and first_agent is None:
            first_agent = nid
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
            items = [("changes", "Find changed stacks", "artifact:changes"), ("stack", "Run stack gates", "artifact:evidence-{stack}"),
                     ("common", "Run shared gates", "artifact:evidence-common"), ("summary", "Collect the results", "artifact:summary")]
        children[sid] = [{"id": f"{sid}_step_{k}", "name": f"step:{pr} {lab}", "out": out, "data": f"{sid}_out_{k}"}
                         for k, (pr, lab, out) in enumerate(items, 1)]

    x = lambda c: X0 + LW + 40 + c * COL  # noqa: E731
    ly = {ln: 20 + k * LH for k, ln in enumerate(lanes)}
    size = {"startEvent": (36, 36), "endEvent": (36, 36), "exclusiveGateway": (50, 50), "task": (120, 80),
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
        if bx <= ax:  # a loop back: go under the shapes
            low = max(a[1] + a[3], b[1] + b[3]) + 14
            pts = [(a[0] + a[2] / 2, a[1] + a[3]), (a[0] + a[2] / 2, low), (b[0] + b[2] / 2, low), (b[0] + b[2] / 2, b[1] + b[3])]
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
    answer = input(f"Make {src} (version {ver}) the delivery workflow for new tasks? Type yes: ").strip().lower()
    if answer != "yes":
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
    return 0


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
    bt = sub.add_parser("build-templates")
    bt.add_argument("--out", default="templates/workflows")
    a = ap.parse_args(argv)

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
        return 1 if probs else 0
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
