#!/usr/bin/env python3
"""Adds the four reviewers of this example to a project that has the Kit.

  python3 examples/03-four-reviewers/add.py --target ../my-project         # shows what would change
  python3 examples/03-four-reviewers/add.py --target ../my-project --yes   # writes it; then run cpk_init.py apply

Merges roles-part.json into .claude/roles.yaml and copies review/*.md to .claude/review/. What the project already has
stays: a role of the same name only gets the keys it lacks (the general reviewer's model excepted, see README), and an
existing checklist is not replaced. Python standard library only.
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def merge(roles: dict, part: dict) -> list[str]:
    done = []
    have = {a["name"]: a for a in roles["agents"]}
    for new in part["agents"]:
        old = have.get(new["name"])
        if old is None:
            roles["agents"].append(new)
            done.append(f"role {new['name']} ({new['model']})")
        elif "review" not in old:
            old.update(new)
            done.append(f"role {new['name']}: focus, model {new['model']}")
    sec = roles.setdefault("security_review", {})
    if sec.get("enabled", True):
        sec.update(part["security_review"])
        done.append("security_review off: app-security-reviewer reviews every task instead")
    return done


def main() -> int:
    ap = argparse.ArgumentParser(description="Add the four reviewers to a project that has the Kit")
    ap.add_argument("--target", default=".")
    ap.add_argument("--yes", action="store_true", help="write the changes")
    o = ap.parse_args()
    target = pathlib.Path(o.target).resolve()
    path = target / ".claude/roles.yaml"
    if not path.is_file():
        sys.exit(f"{target} has no .claude/roles.yaml: install the Kit first")
    lines = path.read_text(encoding="utf-8").splitlines()
    head = [ln for ln in lines if ln.lstrip().startswith("#")]
    try:
        roles = json.loads("\n".join(ln for ln in lines if not ln.lstrip().startswith("#")))
    except json.JSONDecodeError:
        sys.exit("roles.yaml is plain YAML: add the entries of roles-part.json by hand, and copy review/ to .claude/review/")
    done = merge(roles, json.loads((HERE / "roles-part.json").read_text(encoding="utf-8")))
    files = [f for f in sorted((HERE / "review").glob("*.md")) if not (target / ".claude/review" / f.name).exists()]
    done += [f".claude/review/{f.name}" for f in files]
    if not done:
        print("Nothing to add: the project has the four reviewers.")
        return 0
    print(("Added:" if o.yes else "Would add:") + "".join(f"\n  - {d}" for d in done))
    if not o.yes:
        print("Nothing written. Add --yes to write.")
        return 0
    path.write_text("\n".join(head) + "\n" + json.dumps(roles, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (target / ".claude/review").mkdir(exist_ok=True)
    for f in files:
        (target / ".claude/review" / f.name).write_bytes(f.read_bytes())
    print(f"Next: adapt .claude/review/*.md to the project, then run\n  python3 tools/cpk/cpk_init.py apply --target {o.target}\n"
          "With a delivery workflow, draw them too, or they will not run: delivery_flow.py show-template review-board"
          " (README, The workflow)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
