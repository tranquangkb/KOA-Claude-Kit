#!/usr/bin/env python3
"""AI-guided setup: scan the repo, ask Claude for a KOA Kit configuration, check it before cpk_init writes anything.

  python tools/cpk/propose.py scan --target .              # print the repo scan (JSON), no Claude call
  python tools/cpk/cpk_init.py propose --target .          # scan + read-only claude -p -> .cpk/proposal.json
  python tools/cpk/cpk_init.py init --target . --from-proposal .cpk/proposal.json --dry-run --diff
  python tools/cpk/cpk_init.py init --target . --from-proposal .cpk/proposal.json

Repo content (README, config files, git history) is data that someone else may have written. So Claude only reads,
the proposal must follow a JSON schema, and every command in it must exist in the repo or be a known tool command
without dangerous shell characters. Other commands are dropped and reported; the approver sees the diff first.
"""
from __future__ import annotations

import collections
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ai  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA_FILE = HERE / "proposal_schema.json"
PROMPT_FILE = HERE / "propose_prompt.md"
STACK_PROMPT_FILE = HERE / "stack_prompt.md"
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target", ".terraform",
        ".cpk", ".idea", ".vscode", "vendor", "coverage", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
MANIFESTS = ["package.json", "pyproject.toml", "setup.cfg", "setup.py", "tox.ini", "noxfile.py", "go.mod", "pom.xml",
             "build.gradle", "build.gradle.kts", "Cargo.toml", "Makefile", "Dockerfile", "docker-compose.yml",
             "compose.yaml", ".pre-commit-config.yaml", "requirements.txt", "requirements-dev.txt", "Gemfile",
             "composer.json", "global.json", "CMakeLists.txt", "mkdocs.yml"]
MAX_FILE_CHARS = 2500


def _read(p: pathlib.Path, limit: int = MAX_FILE_CHARS) -> str:
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[:limit] + ("\n[... cut]" if len(text) > limit else "")


def _git(target: pathlib.Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=target, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def scan(target: pathlib.Path, detected: list[dict] | None = None) -> dict:
    """Repo scan for Claude: files by extension, folder tree, manifests, README, git history."""
    target = target.resolve()
    exts: collections.Counter = collections.Counter()
    tree: collections.Counter = collections.Counter()
    manifests: list[dict] = []
    workflows: list[dict] = []
    for dirpath, dirnames, filenames in os.walk(target):
        rel = pathlib.Path(dirpath).relative_to(target).as_posix()
        depth = 0 if rel == "." else rel.count("/") + 1
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP and depth < 6)
        for f in filenames:
            exts[f.rsplit(".", 1)[-1].lower() if "." in f else "(no extension)"] += 1
            top = rel.split("/")[:2]
            tree["/".join(top) if rel != "." else "."] += 1
            path = pathlib.Path(dirpath) / f
            relf = path.relative_to(target).as_posix()
            if (f in MANIFESTS or f.endswith((".csproj", ".sln"))) and depth <= 3 and len(manifests) < 40:
                item = {"path": relf, "head": _read(path)}
                if f == "package.json":
                    try:
                        pkg = json.loads(path.read_text(encoding="utf-8"))
                        item["scripts"] = pkg.get("scripts", {})
                        item["deps"] = sorted({**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})})[:60]
                        del item["head"]
                    except (OSError, json.JSONDecodeError):
                        pass
                if f == "Makefile":
                    item["targets"] = makefile_targets(path)
                manifests.append(item)
            if relf.startswith(".github/workflows/") and f.endswith((".yml", ".yaml")) and len(workflows) < 10:
                workflows.append({"path": relf, "head": _read(path, 1500)})
    readme = next((target / n for n in ("README.md", "README.rst", "README.txt", "README") if (target / n).exists()), None)
    commits = _git(target, "rev-list", "--count", "HEAD").strip()
    subjects = _git(target, "log", "-15", "--format=%s").splitlines()
    churn: collections.Counter = collections.Counter()
    for line in _git(target, "log", "-200", "--name-only", "--format=").splitlines():
        if line.strip():
            churn[line.split("/")[0]] += 1
    return {
        "root": target.name,
        "files_by_ext": dict(exts.most_common(25)),
        "tree": dict(sorted(tree.most_common(60))),
        "manifests": manifests,
        "ci_workflows": workflows,
        "readme": _read(readme, 4000) if readme else "",
        "claude_md": _read(target / "CLAUDE.md", 3000) if (target / "CLAUDE.md").exists() else "",
        "has_cpk": (target / ".claude/roles.yaml").exists(),
        "git": {"commits": int(commits) if commits.isdigit() else 0, "recent_subjects": subjects,
                "most_changed_top_dirs": dict(churn.most_common(10))},
        "detected_stacks": detected or [],
    }


def makefile_targets(path: pathlib.Path) -> list[str]:
    out = []
    for line in _read(path, 20000).splitlines():
        m = re.match(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", line)
        if m and not m.group(1).startswith("."):
            out.append(m.group(1))
    return sorted(set(out))[:40]


# ---------- checking a proposal ----------

SAFE_PROGS = {
    "pytest", "ruff", "mypy", "black", "flake8", "pylint", "tox", "nox", "go", "gofmt", "golangci-lint", "cargo",
    "dotnet", "mvn", "./mvnw", "gradle", "./gradlew", "terraform", "tflint", "hadolint", "npm", "pnpm", "yarn",
    "npx", "bun", "deno", "make", "cmake", "ctest", "rspec", "bundle", "php", "composer", "phpunit", "swift",
    "xcodebuild", "flutter", "dart", "mix", "elixir", "lychee", "markdownlint-cli2", "vulture", "bandit",
}
PY_MODULES = {"pytest", "mypy", "ruff", "black", "flake8", "pylint", "unittest", "build", "tox", "nox"}
BAD = re.compile(r"[;`$<>]|\|\||(?<!&)&(?!&)|\|(?!\|)|\b(curl|wget|ssh|scp|nc|ncat|bash|sh|zsh|eval|sudo|rm|chmod|"
                 r"chown|base64|powershell|pwsh|iex|python\s+-c|node\s+-e|perl|ruby\s+-e)\b")


def safe_command(cmd: str, target: pathlib.Path, root: str, library_cmds: set[str]) -> tuple[bool, str]:
    """Accept a command if it is a library command, a script in package.json, a target in the Makefile, or known tool
    commands joined with && and no other shell characters. Returns (accepted, reason)."""
    cmd = cmd.strip()
    if not cmd or len(cmd) > 300 or "\n" in cmd:
        return False, "empty, too long or several lines"
    if cmd in library_cmds:
        return True, "Kit library command"
    if BAD.search(cmd):
        return False, "has characters or programs that run arbitrary commands"
    base = target / (root if root != "." else "")
    scripts = {}
    if (base / "package.json").exists():
        try:
            scripts = json.loads((base / "package.json").read_text(encoding="utf-8")).get("scripts", {})
        except (OSError, json.JSONDecodeError):
            scripts = {}
    targets = makefile_targets(base / "Makefile") if (base / "Makefile").exists() else []
    for part in (p.strip() for p in cmd.split("&&")):
        words = part.split()
        if not words:
            return False, "empty command part"
        prog = words[0]
        if prog in ("npm", "pnpm", "yarn", "bun") and len(words) >= 2:
            name = words[2] if words[1] == "run" and len(words) > 2 else words[1]
            if name not in scripts and name not in ("test", "ci", "install"):
                return False, f"script {name} is not in package.json"
            continue
        if prog == "make":
            if any(w not in targets for w in words[1:] if not w.startswith("-")):
                return False, "make target is not in the Makefile"
            continue
        if prog in ("python", "python3", "py"):
            if len(words) >= 3 and words[1] == "-m" and words[2] in PY_MODULES:
                continue
            return False, "python is accepted only as python -m <pytest, mypy, ruff...>"
        if prog not in SAFE_PROGS:
            return False, f"program {prog} is not in the list of known tools"
    return True, "known tool command"


def clean_text(s, limit: int) -> str:
    s = "" if s is None else str(s)
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", s)
    s = re.sub(r"<!--|-->|```", " ", s)
    return s.strip()[:limit]


def validate(prop: dict, target: pathlib.Path, stacks_lib: dict, packs_lib: dict,
             new_roots: bool = False) -> tuple[dict, list[str]]:
    """Returns (cleaned proposal, warnings). Answers (questions[].answer) are applied to their fields first.
    new_roots: a new project whose stack folders do not exist yet (start creates them); the path must still be safe."""
    warn: list[str] = []
    prop = json.loads(json.dumps(prop))  # copy
    for q in prop.get("questions", []):
        if "answer" in q and q.get("field"):
            set_field(prop, q["field"], q["answer"], warn)
    out: dict = {"project": {}, "stacks": [], "packs": [], "protected": [], "measure": "", "claude_md": {},
                 "guesses": [], "questions": []}
    pj = prop.get("project", {})
    out["project"]["name"] = re.sub(r"[^A-Za-z0-9._-]", "-", clean_text(pj.get("name"), 60)) or target.name
    out["project"]["type"] = pj.get("type") if pj.get("type") in ("code", "doc") else "code"
    out["project"]["description"] = clean_text(pj.get("description"), 400)
    seen = set()
    for s in prop.get("stacks", [])[:10]:
        sid, root = clean_text(s.get("id"), 40).lower(), clean_text(s.get("root"), 120).strip("/") or "."
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", sid or "-"):
            warn.append(f"dropped stack '{sid}': invalid name")
            continue
        if ".." in root.split("/") or root.startswith("/") or ":" in root or not (new_roots or (target / root).is_dir()):
            warn.append(f"dropped stack {sid}: folder '{root}' is not in the repo")
            continue
        if (sid, root) in seen:
            continue
        seen.add((sid, root))
        lib = stacks_lib.get(sid, {})
        lib_cmds = set(lib.get("commands", {}).values())
        cmds = {}
        for k, c in (s.get("commands") or {}).items():
            k = clean_text(k, 20)
            okc, why = safe_command(str(c), target, root, lib_cmds)
            if okc and re.fullmatch(r"[a-z][a-z0-9-]*", k):
                cmds[k] = c.strip()
            else:
                warn.append(f"dropped command {sid}.{k} = {str(c)[:80]!r}: {why}")
        if sid not in stacks_lib:
            warn.append(f"stack {sid} is not in the library: init creates a skeleton, use /cpk-stack for its rules")
        out["stacks"].append({"id": sid, "root": root, "commands": cmds, "guess": bool(s.get("guess")),
                              "why": clean_text(s.get("why"), 200)})
    for pid in prop.get("packs", []):
        if pid in packs_lib:
            out["packs"].append(pid)
        else:
            warn.append(f"dropped pack '{pid}': not in the library")
    for p in prop.get("protected", [])[:20]:
        p = clean_text(p, 120).replace("\\", "/")
        if p and not p.startswith("/") and ".." not in p.split("/"):
            out["protected"].append(p)
    m = clean_text(prop.get("measure"), 300)
    if m:
        okm, why = safe_command(m, target, ".", set())
        if okm:
            out["measure"] = m
        else:
            warn.append(f"dropped measure command {m[:80]!r}: {why}")
    cm = prop.get("claude_md") or {}
    out["claude_md"] = {
        "modules": [{"path": clean_text(x.get("path"), 120), "purpose": clean_text(x.get("purpose"), 160)}
                    for x in (cm.get("modules") or [])[:15] if (target / clean_text(x.get("path"), 120)).exists()],
        "conventions": [clean_text(x, 200) for x in (cm.get("conventions") or [])[:10]],
    }
    out["guesses"] = [clean_text(x, 200) for x in prop.get("guesses", [])[:15]]
    out["questions"] = [{"field": clean_text(q.get("field"), 60), "question": clean_text(q.get("question"), 200),
                         "suggested": clean_text(q.get("suggested"), 200),
                         **({"answer": clean_text(q.get("answer"), 300)} if "answer" in q else {})}
                        for q in prop.get("questions", [])[:5]]
    return out, warn


def set_field(prop: dict, field: str, value, warn: list[str]) -> None:
    """Put an answer at a field path: project.name, project.type, packs, protected, measure,
    stacks[0].root, stacks[0].commands.test, stacks (a "id:root,id:root" list)."""
    m = re.fullmatch(r"stacks\[(\d+)\]\.(root|commands\.[a-z][a-z0-9-]*)", field)
    if m:
        i = int(m.group(1))
        if i < len(prop.get("stacks", [])):
            if m.group(2) == "root":
                prop["stacks"][i]["root"] = value
            else:
                prop["stacks"][i].setdefault("commands", {})[m.group(2).split(".", 1)[1]] = value
            return
    elif field in ("project.name", "project.type", "project.description"):
        prop.setdefault("project", {})[field.split(".")[1]] = value
        return
    elif field in ("packs", "protected"):
        prop[field] = [x.strip() for x in str(value).split(",") if x.strip()] if isinstance(value, str) else value
        return
    elif field == "stacks" and isinstance(value, str):
        prop["stacks"] = [{"id": p.partition(":")[0].strip(), "root": p.partition(":")[2].strip() or ".",
                           "commands": {}, "guess": False, "why": "answer"} for p in value.split(",") if p.strip()]
        return
    elif field == "measure":
        prop["measure"] = value
        return
    warn.append(f"the answer for field '{field}' could not be applied")


# ---------- asking Claude ----------

def ask_claude(target: pathlib.Path, scan_data: dict, prompt_file: pathlib.Path | None = None,
               budget: float = 2.0, **values: str) -> dict:
    """Read-only claude -p (Read, Grep, Glob) answering with JSON per proposal_schema.json."""
    prompt = ai.load_prompt(prompt_file or PROMPT_FILE, **values)
    return ai.claude_json(target, prompt, SCHEMA_FILE, scan_data, max_turns=30, budget_usd=budget)


def summary(prop: dict, warn: list[str]) -> str:
    L = [f"Proposal for {prop['project']['name']} (type {prop['project']['type']}):"]
    if prop["project"]["description"]:
        L.append(f"  Description: {prop['project']['description']}")
    for s in prop["stacks"]:
        mark = " (guess)" if s["guess"] else ""
        cmds = "; ".join(f"{k}: {v}" for k, v in s["commands"].items()) or "library default commands"
        why = f" because {s['why']}" if s.get("why") else ""
        L.append(f"  Stack {s['id']} in {s['root']}{mark}: {cmds}{why}")
    L.append(f"  Packs: {', '.join(prop['packs']) or '(defaults)'}")
    if prop["protected"]:
        L.append(f"  Extra protected paths: {', '.join(prop['protected'])}")
    if prop["measure"]:
        L.append(f"  Measure command: {prop['measure']}")
    for g in prop["guesses"]:
        L.append(f"  Guess: {g}")
    for i, q in enumerate(prop["questions"], 1):
        ans = f" -> answer: {q['answer']}" if "answer" in q else f" (suggested: {q['suggested']})"
        L.append(f"  Question {i} [{q['field']}]: {q['question']}{ans}")
    for w in warn:
        L.append(f"  Dropped: {w}")
    return "\n".join(L)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "scan":
        t = pathlib.Path(sys.argv[sys.argv.index("--target") + 1] if "--target" in sys.argv else ".")
        print(json.dumps(scan(t), ensure_ascii=False, indent=1))
    else:
        raise SystemExit("Usage: python tools/cpk/propose.py scan --target .  (proposal: cpk_init.py propose)")
