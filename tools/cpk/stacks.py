"""Library of tech stacks and quality packs of KOA Kit, read from data folders.

No stack name is hard-coded. Each stack is a folder `stacks/<id>/` with `stack.yaml`, `rules.md` and, optionally,
`scaffold/` (offline starter code); each quality pack is `packs/<id>/` with `pack.yaml`, `rules.md` and template files
if needed. The base rules for every language are in `base/rules.md`.

Search order; the first library wins on the same id:
  1. <project>/.cpk/        the project's own stacks (cpk_init creates a skeleton for an unknown language, /cpk-stack fills it)
  2. $CPK_LIBRARY           folders separated by ':' (';' on Windows), e.g. a team library
  3. ~/.cpk/                your personal library, used by every project
  4. tools/cpk/library/     the library that ships with the Kit
Adding a stack = adding a folder, by hand or with the skill /cpk-stack.
"""
from __future__ import annotations

import json
import os
import pathlib

KIT_LIBRARY = pathlib.Path(__file__).resolve().parent / "library"
READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]
WRITE_TOOLS = ["Read", "Grep", "Glob", "Edit", "Write", "MultiEdit", "Bash"]


def read_data(path: pathlib.Path) -> dict:
    """Read a .yaml file: YAML when PyYAML is installed, else JSON after dropping # comment lines."""
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")) or "{}")


def library_dirs(project: pathlib.Path | None = None) -> list[pathlib.Path]:
    dirs = []
    if project:
        dirs.append(project / ".cpk")
    for p in filter(None, os.environ.get("CPK_LIBRARY", "").split(os.pathsep)):
        dirs.append(pathlib.Path(p).expanduser())
    dirs += [pathlib.Path("~/.cpk").expanduser(), KIT_LIBRARY]
    return [d for d in dirs if d.is_dir()]


def load_library(project: pathlib.Path | None = None) -> dict:
    """Returns {"stacks": {id: data}, "packs": {id: data}, "base": text, "languages": {extension: name}}.
    Each item also has "rules" (rules.md text), "dir" (its folder) and "origin" (which library)."""
    lib = {"stacks": {}, "packs": {}, "base": "", "languages": {}, "ci_pins": {}}
    for d in reversed(library_dirs(project)):  # lowest priority first, higher priority overrides
        for kind, fname in (("stacks", "stack.yaml"), ("packs", "pack.yaml")):
            for sub in sorted((d / kind).glob(f"*/{fname}")) if (d / kind).is_dir() else []:
                item = read_data(sub)
                rules = sub.parent / "rules.md"
                item.update(id=sub.parent.name, dir=str(sub.parent), origin=str(d),
                            rules=rules.read_text(encoding="utf-8") if rules.exists() else "")
                lib[kind][sub.parent.name] = item
        if (d / "base/rules.md").exists():
            lib["base"] = (d / "base/rules.md").read_text(encoding="utf-8")
        if (d / "ci-pins.json").exists():
            lib["ci_pins"] = json.loads((d / "ci-pins.json").read_text(encoding="utf-8"))
        if (d / "languages.json").exists():
            lib["languages"].update(json.loads((d / "languages.json").read_text(encoding="utf-8")))
    return lib


def skeleton_stack(sid: str, name: str, exts: list[str]) -> dict[str, str]:
    """Stack skeleton for a language the library lacks. Its check command fails on purpose until filled in (/cpk-stack)."""
    todo = f'echo "TODO: fill in the check command for {name} in .cpk/stacks/{sid}/stack.yaml (skill /cpk-stack)" >&2; false'
    data = {
        "name": name, "skeleton": True,
        "detect": {"globs": [f"*.{e}" for e in exts]},
        "globs": [f"**/*.{e}" for e in exts],
        "commands": {"check": todo}, "clean": {}, "needs": [], "allow": [],
        "role": {"name": f"dev-{sid}", "description": f"Writes and fixes {name} code."},
        "sources": [],
    }
    header = (f"# Stack skeleton for {name}, created by cpk_init because the library has none. Run the skill /cpk-stack so\n"
              "# Claude drafts commands and rules from official documentation; the approver reviews before it is written.\n"
              "# Kept as JSON (also valid YAML).\n")
    rules = (f"## TODO: rules for {name}\n- Run /cpk-stack to draft: module structure, naming, errors and logging, tests, limits, things to avoid, sources.\n"
             "- Until then, follow the base rules in `.claude/rules/kit/15-clean-code.md`.\n")
    return {"stack.yaml": header + json.dumps(data, indent=2, ensure_ascii=False) + "\n", "rules.md": rules}


STACKS: dict[str, dict] = load_library()["stacks"]  # kept for older code; cpk_init reloads per project
