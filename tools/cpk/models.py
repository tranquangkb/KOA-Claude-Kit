#!/usr/bin/env python3
"""Model per agent role: profiles, the table shown at setup, and `cpk_init.py models` to change them.

A role's kind decides its model in each profile:
  writer   - writes code or documents for one stack (coder, backend-python, frontend-react...)
  tester   - adds tests and runs gates; work is routine and checked by the gates
  reviewer - reads one task's changes and decides; a miss here costs most, so it gets the strongest model (also the
             reviewers a project declares with "review"; "keep_model": true keeps a model chosen by hand)
  checker  - other read-only roles (security-reviewer, stack checkers...)

Profiles (relative cost only; prices change, see https://docs.anthropic.com/en/docs/about-claude/pricing):
  save     - cheapest that still works for routine tasks; reviewer stays on sonnet
  balanced - default: writer sonnet, tester haiku, reviewer opus
  quality  - hard or risky projects: writer opus, reviewer opus

Nothing changes without the person's yes: `models` shows what would change; `--yes` writes roles.yaml and regenerates
the agents. The agent audit (agent_audit.py) only suggests these commands.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import re
import sys

MODELS = ["haiku", "sonnet", "opus"]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
KINDS = ["writer", "tester", "reviewer", "checker"]
PROFILES = {
    "save": {
        "writer": ("sonnet", "low"), "tester": ("haiku", "low"),
        "reviewer": ("sonnet", "high"), "checker": ("haiku", "medium"),
    },
    "balanced": {
        "writer": ("sonnet", "medium"), "tester": ("haiku", "low"),
        "reviewer": ("opus", "high"), "checker": ("sonnet", "medium"),
    },
    "quality": {
        "writer": ("opus", "high"), "tester": ("sonnet", "medium"),
        "reviewer": ("opus", "high"), "checker": ("opus", "medium"),
    },
}
WHY = {
    "writer": "writes code for its stack; gates check the result",
    "tester": "routine test work, checked by the gates",
    "reviewer": "last check before merge; a miss costs most",
    "checker": "read-only review of one concern",
}
OPEN_ID = "MODELS"


def kind(agent: dict) -> str:
    if agent.get("kind") in KINDS:
        return agent["kind"]
    name = agent.get("name", "")
    if name == "tester":
        return "tester"
    if name in ("reviewer", "security-reviewer", "pentester"):
        return "reviewer"
    if "review" in agent:  # declared as a reviewer in roles.yaml (reviewers.py)
        return "reviewer"
    if agent.get("read_only"):
        return "checker"
    return "writer"


def apply_profile(agents: list[dict], profile: str) -> None:
    """Set model and effort of every role from the profile. Roles with keep_model: true are left as they are."""
    table = PROFILES[profile]
    for a in agents:
        if a.get("keep_model"):
            continue
        a["model"], a["effort"] = table[kind(a)]


def usage(root: pathlib.Path) -> dict[str, dict]:
    """Runs and cost per role from state/effort.csv (empty if the file is missing)."""
    f = root / "state/effort.csv"
    out: dict[str, dict] = {}
    if not f.exists():
        return out
    for r in csv.DictReader(f.open(encoding="utf-8")):
        u = out.setdefault(r.get("agent") or "?", {"runs": 0, "cost": 0.0})
        u["runs"] += int(float(r.get("runs") or 1))
        u["cost"] += float(r.get("cost_usd") or 0)
    return out


def table(agents: list[dict], use: dict | None = None) -> str:
    use = use or {}
    rows = ["  role                 kind      model   effort  max_turns  runs  cost_usd  why"]
    for a in agents:
        u = use.get(a["name"], {})
        rows.append(f"  {a['name']:<20} {kind(a):<9} {a.get('model', '?'):<7} {a.get('effort', '-'):<7} "
                    f"{str(a.get('max_turns', '-')):<10} {u.get('runs', 0):<5} {u.get('cost', 0):<9.2f} {WHY[kind(a)]}")
    return "\n".join(rows)


def open_row(profile: str) -> str:
    return (f"| {OPEN_ID} | {dt.date.today().isoformat()} | Models per role use the {profile} profile, picked by default. "
            f"Check them: `python tools/cpk/cpk_init.py models` | Keep {profile}, or `models --profile save` to spend less | open |")


def parse_set(items: list[str]) -> dict[str, tuple[str | None, str | None]]:
    out = {}
    for it in items:
        m = re.fullmatch(r"([\w.-]+)=([a-z]*)(?::([a-z]+))?", it.strip())
        if not m:
            sys.exit(f"--set takes role=model or role=model:effort, e.g. coder=haiku:low (got {it!r})")
        role, model, effort = m.group(1), m.group(2) or None, m.group(3)
        if model and model not in MODELS + ["inherit"]:
            sys.exit(f"{it}: model must be one of {', '.join(MODELS + ['inherit'])}")
        if effort and effort not in EFFORTS:
            sys.exit(f"{it}: effort must be one of {', '.join(EFFORTS)}")
        out[role] = (model, effort)
    return out


def do_models(o, ci) -> None:
    """Show the model per role; with --profile/--set show what would change; with --yes write it and regenerate."""
    target = pathlib.Path(o.target).resolve()
    path = target / ".claude/roles.yaml"
    if not path.exists():
        sys.exit("No .claude/roles.yaml yet: run start or init first")
    roles = ci.load_roles(path)
    agents = roles["agents"]
    before = {a["name"]: (a.get("model"), a.get("effort")) for a in agents}
    if o.profile:
        apply_profile(agents, o.profile)
    sets = parse_set(o.set or [])
    names = {a["name"] for a in agents}
    for role in sets:
        if role not in names:
            sys.exit(f"No role {role!r} in roles.yaml (roles: {', '.join(sorted(names))})")
    for a in agents:
        if a["name"] in sets:
            m, e = sets[a["name"]]
            a["model"] = m or a.get("model")
            a["effort"] = e or a.get("effort")
            a["keep_model"] = True  # a role set by hand keeps its model when a profile is applied later
    changes = [f"{n}: {before[n][0]}/{before[n][1]} -> {a.get('model')}/{a.get('effort')}"
               for a in agents for n in [a["name"]] if before[n] != (a.get("model"), a.get("effort"))]
    profile = o.profile or roles.get("models", {}).get("profile", "custom")
    print(f"Models per role (profile: {profile}; confirmed: {'yes' if roles.get('models', {}).get('confirmed') else 'no'})")
    print(table(agents, usage(target)))
    if not changes and not o.yes:
        print("\nNo change asked. Change with --profile save|balanced|quality or --set role=model[:effort], then add --yes.")
        return
    if changes:
        print("\nChanges:\n  " + "\n  ".join(changes))
    if not o.yes:
        print("\nNothing written. Run the same command with --yes to write roles.yaml and regenerate the agents.")
        return
    if not ci.roles_is_json(path):
        sys.exit("roles.yaml is plain YAML: edit model/effort of the agents by hand, then run apply")
    roles["models"] = {"profile": profile if not sets else f"{profile} + changes", "confirmed": True,
                       "by": o.by or roles.get("humans", {}).get("approver", ""), "at": dt.date.today().isoformat()}
    path.write_text(ci.roles_text(roles), encoding="utf-8")
    op = target / "OPEN.md"
    if op.exists():
        text = op.read_text(encoding="utf-8")
        new = re.sub(rf"^(\| {OPEN_ID} \|.*\| )open \|$", r"\1done |", text, flags=re.M)
        if new != text:
            op.write_text(new, encoding="utf-8")
    print("Written to roles.yaml; regenerating the agents.")
    import argparse  # noqa: PLC0415
    ci.do_apply(argparse.Namespace(target=str(target), add_pack=None, no_detect=True, dry_run=False))


if __name__ == "__main__":
    print(json.dumps(PROFILES, indent=1))
