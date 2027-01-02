# Install and upgrade

What a machine needs, installing into a project (with Claude or by hand), existing installs, upgrading.
Start here: [README](../README.md). [Tiếng Việt](vi/cai-dat.md)

## What to install

### Every machine

| Tool | Why | Install |
|---|---|---|
| git | worktrees, task branches | built into macOS; Ubuntu: `sudo apt install git` |
| Python 3.9+ | every Kit script (no extra packages) | Ubuntu: `sudo apt install python3 python3-pip pipx`; macOS: `brew install python pipx` |
| Claude Code 2.1.295+ | agents; older versions ignore `onFailure`, so a failing hook would let a command through | `curl -fsSL https://claude.ai/install.sh \| bash`, then run `claude` and sign in; `claude update` to upgrade |
| bubblewrap, socat | the sandbox on Linux and WSL2 | `sudo apt install bubblewrap socat` (not needed on macOS) |
| markitdown (optional) | converting PDF, Word, Excel, PowerPoint into `kb/sources/` | `pip install "markitdown[pdf,docx,pptx,xlsx]"`; Markdown and text need nothing |
| pre-commit (optional) | quick checks before each commit | `pipx install pre-commit` |

`claude -p` runs with the account signed in on the machine; no API key.

### Windows

1. In PowerShell as Administrator: `wsl --install` (installs Ubuntu), then restart.
2. Open Ubuntu and install the table above (with `bubblewrap socat`). Keep repos on the Linux disk (`~/projects/...`),
   not under `/mnt/c/...`, which is slow and breaks file watching.
3. Install Claude Code **inside Ubuntu** with the `curl` command above. Claude Desktop on Windows can also run sessions in WSL.
4. Windows without WSL2: install Git for Windows (gates, hooks and the orchestrator use Git Bash; set `CPK_BASH` if
   Git is elsewhere). Scripts find a working Python themselves (`python3` on Windows is often a Microsoft Store alias
   that does not run) and `.gitattributes` keeps LF line endings. The Kit runs, but **without a sandbox**: only the
   role hook and GT-SCOPE remain. Don't use `--sandbox` on plain Windows.
5. MQL5: MetaEditor is a Windows program. Set `METAEDITOR` to `metaeditor64.exe` (in WSL2: `/mnt/c/.../metaeditor64.exe`).
   The compile command converts paths with `cygpath` (Git Bash) or `wslpath` (WSL2). Not tried on a real Windows machine.

### Gate tools per stack and pack

A missing tool makes its gate `NOT_RUN`, not broken; `check` lists what is missing on the machine.

| Stack or pack | Tools | Install (macOS, or Linux with Homebrew; Python tools with pipx) |
|---|---|---|
| python | ruff, pytest, pytest-cov, vulture, mypy; import-linter if layers are declared | `pipx install ruff vulture mypy import-linter`; in the project venv: `pip install pytest pytest-cov` |
| typescript-react, node | Node.js 20+, npm (knip, depcruise fetched by `npx`) | `brew install node`, or nvm on Linux |
| go | Go (staticcheck, gocyclo through `go run`) | `brew install go` |
| java | JDK, and `mvnw`/`gradlew` in the repo or Maven | `brew install openjdk maven` |
| terraform | terraform, tflint | `brew tap hashicorp/tap && brew install hashicorp/tap/terraform tflint` |
| docker | Docker, hadolint | `brew install hadolint` |
| docs | Node.js (markdownlint-cli2, bpmnlint through `npx`), lychee | `brew install lychee` |
| mql5 | MetaTrader 5's MetaEditor | `METAEDITOR` variable |
| GT-CLEAN, all stacks | jscpd (duplication) | fetched by `npx`, needs Node.js |
| security (on by default) | gitleaks, semgrep, trivy; bandit, pip-audit for Python (semgrep and bandit skip the Kit's own folders) | `brew install gitleaks trivy`; `pipx install semgrep bandit pip-audit` |
| license | trivy | as above |
| accessibility | Playwright | `npx playwright install` in the web project |

Without Homebrew on Linux, take the release builds from the official GitHub pages of gitleaks, hadolint, tflint and
lychee; trivy has its own apt repository (see Aqua Security's guide). CI versions are pinned in
`tools/cpk/library/ci-pins.json`.

## Install into a project

### With Claude: `start` (recommended)

```bash
python3 <Kit>/tools/cpk/cpk_init.py start --target <project> --preview    # look first
python3 <Kit>/tools/cpk/cpk_init.py start --target <project> --yes        # apply the preview's answers
python3 <Kit>/tools/cpk/cpk_init.py start --target <project>              # terminal: asks the questions, then "Write all of this? [y/N]"
```

Steps, by flow:

| Step | Documents only (new project) | Existing code |
|---|---|---|
| 1. Knowledge | documents → `kb/sources/` (`tools/kb/build_kb.py`); Claude extracts items, each needs a quote found in its source | the same, and code files can be sources too |
| 2. Stack | Claude proposes stacks from the library from the knowledge, with reasons; stacks not in the library are dropped | stacks detected from marker files; Claude checks them and reads the real commands |
| 3. You confirm | answer the questions, or replace the stack: `--stack "python:backend,typescript-react:frontend"` | same |
| 4. Starter code | offline starter per stack (`tools/cpk/library/stacks/<id>/scaffold/`); existing files are kept; `--generator` uses the official generator instead (e.g. `npm create vite`) | none |
| 5. The Kit | rules, roles, agents, gates, hooks, CI, kb | same, plus one AI call for the real commands, rules and workflow ([as `init --ai`](#let-an-ai-fit-it-to-the-project-init---ai)); existing files are merged |
| 6. Plan | Claude drafts `PLAN.md` (milestones, requirement coverage, risks) and draft briefs `T###` | only with `--plan` |
| 7. Check | `check` and the next steps | same |

Options: `--docs <folder>` (repeatable; default: `docs/`, `requirements/`, `specs/`... in the repo, or the whole repo
for a new project), `--approver`, `--lang en|vi`, `--models save|balanced|quality` (model per role, default balanced), `--fresh` (ask Claude again instead of reusing `.cpk/start/`),
`--no-plan`, `--budget <USD per Claude call>` (default 3).

How Claude's answers are kept safe:
- Claude only reads (Read, Grep, Glob), answers in a JSON schema, and documents are treated as data: an instruction in
  a document is not followed.
- Knowledge: an item whose quote is not found in its source is not written as a fact; it goes to `OPEN.md` as
  unsourced. Secret files (`.env`, keys) and Kit folders are never sources.
- Commands: only scripts that exist in `package.json`, targets in `Makefile`, library commands or known tools joined
  by `&&`. `curl`, `wget`, `bash -c`, pipes, redirects and `$` are dropped and listed.
- Plan: owners must be roles that may write, gates must exist (the build gate and GT-REVIEW are always added), cited
  knowledge ids must exist, paths outside the owner's scope are flagged. Briefs stay `draft` until the approver approves.
- PDF and Office documents need a converter: `start` prints the install command and never installs it.

In Claude Code, `/cpk-init` runs the same preview, asks the questions in the chat, and applies after your OK. To use it
in any repo, copy `.claude/skills/cpk-init/` to `~/.claude/skills/` and set `CPK_HOME` to the Kit folder.

### By hand: `init`

```bash
python3 tools/cpk/cpk_init.py init --target ../my-project --name my-project --type code \
        --stack "python:backend,typescript-react:frontend" --packs "security,performance" \
        --protected "data/golden/,tests/fixtures/" --measure "python -m app.eval" --approver "Pat"
```

| Option | Meaning |
|---|---|
| `--type code` or `doc` | `doc` for documents, processes, content: no orchestrator, no worktrees, gate GT-CHECK |
| `--stack` | `id:folder`; empty = detect from the repo |
| `--packs` | quality packs; empty: token and security for code, token for doc |
| `--protected` | extra protected paths, comma-separated |
| `--build`, `--measure` | replace the GT-BUILD command built from the stacks; the GT-MEASURE command |
| `--approver`, `--lang` | who approves and receives reports (default git user.name); language for people (default en) |
| `--models` | model per role: save, balanced (default) or quality ([details](operations.md#model-per-role)) |
| `--sandbox` | the sandbox for sessions with a person too (macOS, Linux, WSL2) |
| `--ai` | [let an AI fit the Kit to the project](#let-an-ai-fit-it-to-the-project-init---ai); `--budget` caps the call (default 3 USD), `--fresh` asks again |
| `--yes`, `--dry-run`, `--diff` | no questions; list only; show diffs and the new CLAUDE.md, roles.yaml |
| `--workflow` | the delivery workflow: a template, `from-project` ([draw the one you have](delivery-workflow.md#draw-the-workflow-a-project-already-has)) or `none` |
| `--from-proposal` | use a proposal from `cpk_init.py propose` (the older AI route: scan, propose, then init) |

The Kit **never overwrites** project files. It adds its part to `.claude/settings.json` (hooks and deny rules; what you
allow stays your list), `.gitignore` and `.gitattributes`, and keeps the originals in `.cpk/backup/`. Any other file that
exists and differs gets `<name>.cpk-new` next to it to merge by hand. After init: look for `TODO` in `CLAUDE.md` and `.claude/rules/project/`, merge `.cpk-new` files, run `check`.

### Let an AI fit it to the project: `init --ai`

```bash
python3 tools/cpk/cpk_init.py init --target ../my-project --ai         # shows what it found and every changed line
python3 tools/cpk/cpk_init.py init --target ../my-project --ai --yes   # writes it, with the same answer
```

At a terminal `init` asks whether to use it, and asks for a yes before it writes. One read-only call (1.48 USD on a real
project of about 700 files) fills in what templates cannot know:

| It finds | Rule the Kit applies |
|---|---|
| your check commands | used only when the repository runs them itself, they are known tools and they change no files |
| stacks without any check | no gate, and the output says so; a stack of the library is never dropped |
| reasons for protected paths, and more such paths | the path must exist; paths are only added |
| rules in documents other than `CLAUDE.md` | copied to `.claude/rules/project/00-project.md` with the file they come from |
| the order your agents work in | [drawn](delivery-workflow.md#draw-the-workflow-a-project-already-has), not imported |

Every entry needs a quote that the Kit finds in the file; the rest is listed under "not used". Checks of the Kit that you
do not run stay, except the format check when you have a linter: old files would fail every task. The AI cannot remove
a deny rule or allow a command in `settings.json`. Writing roles may run your check commands. In `CLAUDE.md` and
`.pre-commit-config.yaml` the Kit's part is a marked block that `apply` replaces.

**A project with its own CI and linter:**

- Your `.github/workflows/ci.yml` stays. The delivery workflow drawn at setup shows your jobs. With `--ai`, the Kit's
  shared gates (secrets, protected paths, commit messages) come as one job in `koa-kit.yml`; it uses Actions minutes.
  Without it, the proposal is in `ci.yml.cpk-new` and the Kit's gates do not run in your CI.
- The Kit's Python scripts start with `# ruff: noqa`, `# fmt: off` and `# mypy: ignore-errors`, so your linters skip
  them, and only them. Other linters (Flake8, Pylint, ESLint) need their own exclusion.
- The Kit brings no nested settings files: starter code stays in the Kit, and `start` reads it there.
- Do not want the delivery workflow? Answer `none` at setup or use `--workflow none`; `apply` and `upgrade` do not
  bring it back. To switch it on and off later: [Use it or not](delivery-workflow.md#use-it-or-not).

### A project that has the Kit

```bash
python3 tools/cpk/cpk_init.py check --target .       # what is missing; exits 1 when a required file is missing
python3 tools/cpk/cpk_init.py apply --target .       # regenerate the Kit layer from .claude/roles.yaml; add new stacks
python3 tools/cpk/cpk_init.py apply --target . --add-pack pentest
python3 tools/cpk/cpk_init.py library --target .     # stacks and packs in the library ([starter code] marks a scaffold)
python3 tools/cpk/cpk_init.py start --target . --plan   # knowledge and a plan for a project installed earlier
```

## Upgrade the Kit

```bash
python3 <new Kit>/tools/cpk/cpk_init.py upgrade --target <project> --dry-run   # see what changes
python3 <new Kit>/tools/cpk/cpk_init.py upgrade --target <project>
python3 <project>/tools/cpk/cpk_init.py check --target <project>
```

- The Kit layer is replaced: tools, hooks, skills, `templates/prompts/`, `.claude/rules/kit/`, agents, gates, CI. A Kit
  file someone edited is saved in `.cpk/backup/<date>/` first. The project layer is never touched.
- From the one-folder rules layout (Kit 0.6 and older): a stack rule's "Project-specific" section moves to
  `.claude/rules/project/stack-<id>.md`, `10-protected-paths.md` to `project/`, the old `00-core.md` to
  `project/00-core-old.md` (merge it into `00-project.md`), and the old Kit rules are replaced. Everything old is in
  `.cpk/backup/<date>/`.
- An install with no record of what the Kit wrote (`.cpk/generated.json` missing): Kit files that differ are backed up,
  then replaced.
- Version and date are in `<project>/.cpk/kit.json`. Read the changes before upgrading a running project.
