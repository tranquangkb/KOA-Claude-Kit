"""Generate CI (GitHub Actions) and pre-commit from .claude/roles.yaml and the stack library.

CI and the machine run the same command: each job calls `bash gates/run_gates.sh --stacks <stack> --only <gate>`.
- job `changes`: tools/cpk/ci_changes.py finds stacks with changed files (changes to gates/, roles.yaml, CI run all).
- job `stack` (matrix): installs the stack's tools (stack.yaml "ci") and runs that stack's gates.
- job `common`: shared gates (duplication, GT-CONTEXT, GT-COMMIT, GT-KB, secrets, SAST, CVEs, SBOM, licenses, GT-GUARD).
- job `summary`: gathers every job's summary.md into a table on the run's summary page and the artifact cpk-evidence.
Actions are pinned by commit SHA (library/ci-pins.json); .github/dependabot.yml helps keep them current.
"""
from __future__ import annotations

import json
import re


PIP_PIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==[0-9][A-Za-z0-9.]*$")
NPM_PIN = re.compile(r"^(@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*@[0-9][A-Za-z0-9.+-]*$")


def _action(pins: dict, name: str) -> str:
    p = pins.get("actions", {}).get(name)
    return f"{name}@{p['sha']} # {p['tag']}" if p else f"{name}@main # TODO: pin a version"


def _yaml_val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    return json.dumps(str(v), ensure_ascii=False)


def _step_uses(pins: dict, step: dict, root: str, cond: str, ind: str) -> list[str]:
    out = [f"{ind}- uses: {_action(pins, step['uses'])}"]
    if cond:
        out.append(f"{ind}  if: {cond}")
    if step.get("with"):
        out.append(f"{ind}  with:")
        for k, v in step["with"].items():
            if isinstance(v, str):
                v = v.replace("{root}/", "" if root == "." else root + "/")
            out.append(f"{ind}    {k}: {_yaml_val(v)}")
    return out


def _run(cmd: str, ind: str, name: str = "", cond: str = "", wd: str = "", env: dict | None = None) -> list[str]:
    out = [f"{ind}- name: {json.dumps(name, ensure_ascii=False)}"] if name else []
    first = "- " if not name else "  "
    if cond:
        out.append(f"{ind}{first}if: {cond}")
        first = "  "
    if wd and wd != ".":
        out.append(f"{ind}{first}working-directory: {wd}")
        first = "  "
    if env:
        out.append(f"{ind}{first}env:")
        out += [f"{ind}    {k}: {_yaml_val(v)}" for k, v in env.items()]
        first = "  "
    out.append(f"{ind}{first}run: |")
    out += [f"{ind}    {line}" for line in cmd.splitlines()]
    return out


def gen_ci(roles: dict, specs: list[dict], lib: dict) -> dict[str, str]:
    pins = lib.get("ci_pins", {})
    tools = pins.get("tools", {})
    stacks_lib = lib["stacks"]
    ci_stacks = [s for s in roles["stack"] if s["id"] in stacks_lib and not stacks_lib[s["id"]].get("ci", {}).get("skip")
                 and not stacks_lib[s["id"]].get("skeleton")]
    skipped = [(s["name"], stacks_lib.get(s["id"], {}).get("ci", {}).get("skip", "the stack is only a skeleton, no commands yet"))
               for s in roles["stack"] if s not in ci_stacks]
    if roles["project"].get("own_ci"):  # the project's ci.yml checks its stacks; the Kit adds one job next to it
        ci_stacks = skipped = []
    ci_specs = [s for s in specs if s["ci"]]
    stack_gates = ",".join(s["name"] for s in ci_specs if any(t != "common" for t, _ in s["items"]))
    common_gates = ",".join([s["name"] for s in ci_specs if any(t == "common" for t, _ in s["items"])] + ["GT-GUARD"])
    alltext = " ".join(c for s in ci_specs for _, c in s["items"] if True)
    cov = int(roles["project"].get("coverage_min", 80))
    co = _action(pins, "actions/checkout")
    up = _action(pins, "actions/upload-artifact")

    L = [
        f"# CI of {roles['project']['name']}. Kit layer: generated from .claude/roles.yaml by cpk_init (tools/cpk/ci_gen.py);",
        "# edit roles.yaml or the stack library, then run `python tools/cpk/cpk_init.py apply --target .`.",
        f"# Changing this file needs the approver ({roles.get('humans', {}).get('approver', 'the approver')}). Same commands as on the machine: each job calls gates/run_gates.sh. Actions pinned by commit SHA.",
    ]
    for name, why in skipped:
        L.append(f"# Not run in CI: {name}: {why}.")
    L += [
        "name: KOA Kit gates",
        "on:",
        "  pull_request:",
        "    types: [opened, synchronize, reopened, edited, labeled, unlabeled]",
        "  push:",
        "    branches: [main]",
        "  workflow_dispatch:",
        "permissions:",
        "  contents: read",
        "concurrency:",
        "  group: ci-${{ github.workflow }}-${{ github.ref }}",
        "  cancel-in-progress: true",
        "env:",
        "  PYTHON: python3",
        f'  COV_MIN: "{cov}"',
        "  BASE_REF: origin/${{ github.base_ref || 'main' }}",
        "  PR_TITLE: ${{ github.event.pull_request.title }}",
        "  # A person with write access adds this label to a PR that changes protected paths on purpose (GT-GUARD).",
        "  GUARD_APPROVED: ${{ contains(github.event.pull_request.labels.*.name, 'protected-change-approved') }}",
        f'  GITLEAKS_VERSION: "{tools.get("gitleaks", "8.30.1")}"',
        f'  HADOLINT_VERSION: "{tools.get("hadolint", "v2.18.0")}"',
        f'  LYCHEE_VERSION: "{tools.get("lychee", "lychee-v0.25.0")}"',
        "jobs:",
        "  changes:",
        "    runs-on: ubuntu-latest",
        "    timeout-minutes: 5",
        "    outputs:",
        "      stacks: ${{ steps.c.outputs.stacks }}",
        "    steps:",
        f"      - uses: {co}",
        "        with:",
        "          fetch-depth: 0",
        "      - id: c",
        "        run: python3 tools/cpk/ci_changes.py --base \"${{ github.event.pull_request.base.sha || github.event.before }}\" >> \"$GITHUB_OUTPUT\"",
    ]
    if ci_stacks and stack_gates:
        L += [
            "  stack:",
            "    needs: changes",
            "    if: needs.changes.outputs.stacks != '[]'",
            "    runs-on: ubuntu-latest",
            "    timeout-minutes: 30",
            "    strategy:",
            "      fail-fast: false",
            "      matrix:",
            "        stack: ${{ fromJSON(needs.changes.outputs.stacks) }}",
            "    steps:",
            f"      - uses: {co}",
            "        with:",
            "          fetch-depth: 0",
        ]
        for s in ci_stacks:
            ci = stacks_lib[s["id"]].get("ci", {})
            cond = f"matrix.stack == '{s['id']}'"
            for step in ci.get("setup", []):
                L += _step_uses(pins, step, s["root"], cond, "      ")
            if ci.get("install"):
                L += _run(ci["install"], "      ", f"Install tools for {s['name']}", cond, s["root"])
        L += _run(f"bash gates/run_gates.sh --task ci-${{{{ matrix.stack }}}} --stacks ${{{{ matrix.stack }}}} --only {stack_gates}",
                  "      ", "Stack gates")
        L += [f"      - uses: {up}", "        if: always()", "        with:",
              "          name: evidence-${{ matrix.stack }}", "          path: evidence/ci-${{ matrix.stack }}/",
              "          if-no-files-found: ignore"]
    # job chung
    L += ["  common:", "    runs-on: ubuntu-latest", "    timeout-minutes: 20", "    steps:",
          f"      - uses: {co}", "        with:", "          fetch-depth: 0"]
    L += _step_uses(pins, {"uses": "actions/setup-python", "with": {"python-version": "3.12"}}, ".", "", "      ")
    installs = []
    if "npx" in alltext:
        L += _step_uses(pins, {"uses": "actions/setup-node", "with": {"node-version": "22"}}, ".", "", "      ")
    if "gitleaks" in alltext:
        installs.append('curl -sSfL "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz" | sudo tar -xz -C /usr/local/bin gitleaks')
    if "semgrep" in alltext:
        installs.append("pip install semgrep")
    if "trivy" in alltext:
        L += _step_uses(pins, {"uses": "aquasecurity/setup-trivy", "with": {"version": tools.get("trivy", "latest"), "cache": True}},
                        ".", "", "      ")
    custom = [g for g in roles.get("custom_gates", []) if g.get("ci", g.get("when") != "task")]
    for g in custom:  # tools a custom gate needs in CI: pinned pip or npm packages only (checked here and in propose.py)
        inst = g.get("ci_install", {})
        bad = [p for p in inst.get("pip", []) if not PIP_PIN.match(p)] + [p for p in inst.get("npm", []) if not NPM_PIN.match(p)]
        if bad:
            raise ValueError(f"{g.get('name')}: ci_install packages must be pinned (pip name==1.2.3, npm name@1.2.3): {bad}")
        if inst.get("pip"):
            installs.append("pip install " + " ".join(inst["pip"]))
        if inst.get("npm"):
            installs.append("npm install -g " + " ".join(inst["npm"]))
    if any(g.get("ci_install", {}).get("npm") for g in custom) and "npx" not in alltext:
        L += _step_uses(pins, {"uses": "actions/setup-node", "with": {"node-version": "22"}}, ".", "", "      ")
    if installs:
        L += _run("\n".join(installs), "      ", "Install shared tools")
    L += _run(f"bash gates/run_gates.sh --task ci-common --stacks common --only {common_gates}", "      ", "Shared gates")
    L += [f"      - uses: {up}", "        if: always()", "        with:", "          name: evidence-common",
          "          path: evidence/ci-common/", "          if-no-files-found: ignore"]
    # summary
    L += ["  summary:", "    needs: [changes, common" + (", stack" if ci_stacks and stack_gates else "") + "]",
          "    if: always()", "    runs-on: ubuntu-latest", "    timeout-minutes: 5", "    steps:",
          f"      - uses: {co}",
          f"      - uses: {_action(pins, 'actions/download-artifact')}",
          "        with:", "          pattern: evidence-*", "          path: evidence-ci"]
    L += _run('python3 tools/cpk/ci_summary.py evidence-ci --out evidence/ci >> "$GITHUB_STEP_SUMMARY"', "      ", "Gather gate results")
    L += [f"      - uses: {up}", "        if: always()", "        with:", "          name: cpk-evidence", "          path: evidence/ci/"]
    text = "\n".join(L) + "\n"
    if roles["project"].get("own_ci"):
        text = re.sub(r"(?ms)^  changes:\n.*?(?=^  common:)", "", text)
        files = {".github/workflows/koa-kit.yml": re.sub(r"(?ms)^  summary:\n.*", "", text)}
    else:
        files = {".github/workflows/ci.yml": text}
    files[".pre-commit-config.yaml"] = gen_precommit(roles, lib)
    return files


def gen_precommit(roles: dict, lib: dict) -> str:
    """Quick checks on staged files: each stack's format and lint, secrets, commit message. Same tools as the gates."""
    L = ["# Quick checks before each commit. Kit layer: generated from .claude/roles.yaml by cpk_init. Install: pip install pre-commit &&",
         "# pre-commit install --hook-type pre-commit --hook-type commit-msg. The full check is still bash gates/run_gates.sh.",
         "repos:", "  - repo: local", "    hooks:"]
    for s in roles["stack"]:
        st = lib["stacks"].get(s["id"], {})
        root = "" if s["root"] == "." else re.escape(s["root"]) + "/"
        for h in st.get("precommit", []):
            if h.get("names"):
                files = f"^{root}(.*/)?({'|'.join(map(re.escape, h['names']))})$"
            else:
                files = f"^{root}.*\\.({'|'.join(h['ext'])})$"
            L += [f"      - id: {s['id']}-{h['id']}", f"        name: {s['name']} {h['id']}",
                  f"        entry: {json.dumps(h['entry'], ensure_ascii=False)}", "        language: system",
                  f"        files: {json.dumps(files)}", "        exclude: '^(\\.claude|tools/(cpk|orchestrator|status|kb))/'"]
    L += ["      - id: gitleaks", "        name: secrets (gitleaks)",
          "        entry: " + json.dumps("bash -c 'command -v gitleaks >/dev/null || { echo \"skipped: gitleaks is not installed\"; exit 0; }; gitleaks git --pre-commit --staged --redact --no-banner'", ensure_ascii=False),
          "        language: system", "        pass_filenames: false", "        always_run: true",
          "      - id: context-budget", "        name: always-loaded context (GT-CONTEXT)",
          "        entry: bash tools/cpk/py.sh tools/cpk/context_budget.py", "        language: system", "        pass_filenames: false", "        always_run: true",
          "      - id: commit-msg", "        name: commit message (Conventional Commits)",
          "        entry: bash tools/cpk/py.sh tools/cpk/check_commit_msg.py --editmsg", "        language: system",
          "        pass_filenames: false", "        always_run: true",
          "        stages: [commit-msg]"]
    return "\n".join(L) + "\n"
