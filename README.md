# KOA Kit for Claude Code

[![CI](https://github.com/tranquangkb/KOA-Claude-Kit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/tranquangkb/KOA-Claude-Kit/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-0.7.0-informational.svg)](CHANGELOG.md)

**Run any project with Claude Code the same safe way: sourced knowledge, a plan, agents per tech stack, and gates with evidence.**

[English](README.md) · [Tiếng Việt](README.vi.md) · Version 0.7.0 · [Apache 2.0](LICENSE) · [Docs](#documentation)

Point the Kit at a folder of documents, or at an existing code base. One command reads it with Claude, turns it into
knowledge with sources, proposes or detects the tech stack, writes starter code when there is none, installs rules,
agents and gates, and drafts a plan. People stay in charge of every decision that matters.

> [!NOTE]
> KOA Kit for Claude Code is a community project, not made or endorsed by Anthropic. "Claude" in the name only says
> which tool it works with.
>
> **Early version.** The orchestrator has taken one small task on a real Python project through real Claude Code
> sessions (writing agent, gates, reviewer, stop for the approver), on Linux in WSL2. `start`, knowledge extraction and
> parallel agents have only been tested with a fake Claude. See
> [what has not been tried](docs/safety.md#limits-and-what-has-not-been-tried).

## Why KOA Kit

- **No fact without a source.** Requirements, constraints and terms are extracted from your documents and code, each
  with a quote that a script found in its source (KOA built in). Anything without one goes to `OPEN.md`, not into the plan.
- **One KOA standard, here and in Copilot.** The knowledge is also written as a Markdown pack, and reports and documents
  follow one output standard (modes, templates, a 14-check quality gate), shared file for file with
  [KOA-M365-Agent](https://github.com/tranquangkb/KOA-M365-Agent) for Microsoft 365 Copilot.
- **A workflow per project, from a BPMN file.** Draw the project's workflow in BPMN 2.0; Claude does only the current
  step, records it, and stops at approval steps, which only a person records. It follows the file; it is not a BPMN
  engine.
- **Agents with limits.** One agent role per tech stack, each allowed to edit only its folders; hooks, a sandbox and a
  read-only reviewer back that up.
- **Done means evidence.** Gates (build, clean code, coverage, security, knowledge...) write logs per task; a gate that
  did not run is `NOT_RUN`, never a pass.
- **People decide.** Knowledge, task briefs, merges and anything sent out wait for the approver named in `roles.yaml`.
- **Your files stay yours.** The Kit layer is replaced on upgrade; your project layer (CLAUDE.md, your rules, knowledge,
  plan, tasks, code) is never overwritten.

## Install

**You need:** git, Python 3.9+, and [Claude Code](https://code.claude.com/docs) 2.1.295 or newer, signed in. Linux
and WSL2 also need `bubblewrap` and `socat` for the sandbox. Optional: `markitdown` to read PDF and Office files.

```bash
git clone https://github.com/tranquangkb/KOA-Claude-Kit ~/cpk   # or unzip the Kit anywhere
python3 ~/cpk/tools/cpk/cpk_init.py start --target ../my-project --preview   # look first: writes only kb/sources/ and .cpk/start/
python3 ~/cpk/tools/cpk/cpk_init.py start --target ../my-project --yes       # apply the preview's answers
```

<details>
<summary>Windows, macOS, gate tools and every option</summary>

Windows: work in WSL2 (`wsl --install`), where the sandbox works. Plain Windows runs without a sandbox. macOS needs
no extra packages. Gate tools per stack (ruff, eslint, gitleaks, trivy...) are optional: a missing one makes its gate
`NOT_RUN`. All of this, plus every `start` and `init` option, is in [docs/install.md](docs/install.md).
</details>

Commands and folders keep the Kit's short name `cpk` (`cpk_init.py`, `/cpk-init`, `.cpk/`, `CPK_HOME`), so projects
installed before the rename keep upgrading as they are.

**Check it worked:**

```bash
cd ../my-project
python3 tools/cpk/cpk_init.py check --target .     # lists anything missing; exit code 0 means the Kit is complete
python3 tools/koa/koa.py check                     # GT-KB PASS: the knowledge matches its sources
```

## How it works

`start` looks at the folder and picks the flow:

| Your project | Flow |
|---|---|
| **Documents only** | documents → knowledge → stack proposed from the knowledge → you confirm stack and model per role → starter code → Kit → plan and draft tasks |
| **Existing code and documents** | documents and code → knowledge → stack detected from the code → you confirm stack and model per role → Kit (nothing overwritten) → plan with `--plan` |

Then every piece of work follows the same loop:

**Approve knowledge → approve a task → agent works in its own worktree → gates → read-only review → merge → status page**

1. Read `kb/summary.md`, answer `OPEN.md`, approve the knowledge you agree with: `python tools/koa/koa.py approve REQ-001 --by "<name>"`.
2. Read `PLAN.md` and the draft briefs in `tasks/`; set `status: approved` on the ones to start.
3. Run a task: `python tools/orchestrator/run_task.py T001`, or work on it in Claude Code. All approved tasks in the order of
   their dependencies: `python tools/orchestrator/run_queue.py run`.
4. See progress, gates and cost live: `python3 tools/status/serve.py`, then open http://127.0.0.1:8765 (see below).
5. Every 20 runs the agent audit suggests cheaper or stronger models per role and rules to trim (`cpk_init.py audit`);
   nothing changes until you run the `cpk_init.py models` command it gives. See [model per role and audit](docs/operations.md#model-per-role).

In Claude Code, `/cpk-init` walks through `start` in the chat.

**See it end to end:** [examples/](examples/README.md) has a documents-only project and an existing code base run
through `start`, with every file the Kit wrote and a script that replays them offline.

## Progress page

`python3 tools/status/serve.py` opens a live page at http://127.0.0.1:8765 that reads what the Kit already writes
and refreshes every 5 seconds:

![The board: tasks in four columns with their gate results](docs/images/progress-board.png)

![A task's workflow: lanes by role, gates with a pass and a fail path, CI, the approver](docs/images/progress-workflow.png)

*Both pictures show the demo's invented data.*

- **Board:** tasks in four columns (not started, running, blocked, done) with gate results, repair rounds and cost;
  a search box, a left menu that folds to icons, a Back button, light and dark themes.
- **Task:** a BPMN-style diagram of its steps (tap a shape for its input and output), its history, its agents, its
  gate runs and its GitHub Actions runs.
- **Agent, gate run, CI run:** what a sub-agent did step by step; each gate command with its tool, exit code, time
  and findings; each CI job of `ci.yml` with its steps, gates and artifact. Gates that did not run show as "not run"
  with the reason.
- **Workflow:** the project's delivery workflow (`.claude/delivery/WORKFLOW.bpmn`) with its versions and approvals,
  the six templates, an export for bpmn.io or Camunda, a check of a file you pick, what the orchestrator will run
  (agents one after another or in parallel branches) and what one run costs. Importing a new version is the
  approver's command at a terminal, or `tools/delivery/propose.py`, which has an agent review the drawing and puts the workflow, its new gates and CI in one pull request; each task keeps the version it started with. How to draw it:
  [docs/delivery-workflow.md](docs/delivery-workflow.md).
- **Gates:** every gate in the order it runs, when it runs, which CI job runs it, its commands per stack and the files
  it writes, read from `gates/` and `.github/workflows/ci.yml`.

It calls no model, so it costs no tokens. It listens on this machine only (`--lan` lets a phone on your network in,
with an access key), is read-only, hides secrets before anything is shown, and its live logs in `.cpk/live/` are
ignored by git. CI data comes from `gh api` (read-only) when `gh` is signed in. The static page
(`tools/status/build_status.py`, then `status/index.html`) still works without it. Details:
[docs/operations.md](docs/operations.md#5-see-the-results).

## What's inside

| Part | Count | Where |
|---|---|---|
| Tech stacks, each with rules, checks and starter code | 9: Python, TypeScript + React, Node, Go, Java, Terraform, Docker, MQL5, docs | `tools/cpk/library/stacks/` |
| Quality packs | 9: token, security, performance, pentest, license, accessibility, observability, reliability, privacy | `tools/cpk/library/packs/` |
| Gates | 17 shared names (GT-CHECK replaces GT-BUILD for document projects); results PASS, FAIL, NOT_RUN, STALE | `gates/`, [docs/configuration.md](docs/configuration.md#gates) |
| Skills | `/cpk-init`, `/cpk-kb`, `/cpk-stack`, `/write-task-brief`, `/run-gates` | `.claude/skills/` |
| Tools | setup, knowledge (KOA), model per role and agent audit, orchestrator, status page, CI generator | `tools/` |
| KOA standard shared with KOA-M365-Agent | knowledge standard and checker, BPMN workflows, output standard and templates | `tools/koa/`, `templates/koa-output/`, `koa-shared.json` |
| Self-test | 225 cases | `python3 tools/cpk/selftest.py` |

A missing language becomes a skeleton you complete with `/cpk-stack`.

## Updating

```bash
python3 <new Kit>/tools/cpk/cpk_init.py upgrade --target <project> --dry-run   # see what changes
python3 <new Kit>/tools/cpk/cpk_init.py upgrade --target <project>
```

Kit files you edited are backed up to `.cpk/backup/<date>/` before they are replaced. Older installs move to the new
layout automatically. Details: [docs/install.md](docs/install.md#upgrade-the-kit).

## Documentation

| Need | File |
|---|---|
| Two projects run through `start`, with their output | [examples/](examples/README.md) |
| Install per OS, gate tools, every option, existing installs, upgrading | [docs/install.md](docs/install.md) |
| The two layers, who edits what, daily work, status page, tokens and cost | [docs/operations.md](docs/operations.md) |
| Stacks, packs, `roles.yaml`, adding a stack, gates, CI, SharePoint | [docs/configuration.md](docs/configuration.md) |
| Delivery workflow (BPMN): templates, drawing rules with examples, parallel agents, new gates and CI jobs | [docs/delivery-workflow.md](docs/delivery-workflow.md) |
| Knowledge (KOA): ids, statuses, quotes, approval, the Markdown pack, project workflow (BPMN), output standard, GT-KB | [docs/koa.md](docs/koa.md) |
| Guard rails, what waits for the approver, troubleshooting, limits | [docs/safety.md](docs/safety.md) |
| Orchestrator details, testing with a fake Claude | [tools/orchestrator/README.md](tools/orchestrator/README.md) |

## This sample

The project files (CLAUDE.md, project rules, `kb/`, tasks T001–T003, `evidence/`, `state/`, `status/`) are filled in
for a made-up project, **invoice-reader**, a Python tool that reads PDF invoices into CSV, approved by a made-up
"Alex". No real data or keys. Installing into a real project copies only the shared parts and generates new project files.

## Contributing

`main` takes changes only through pull requests that pass CI. Read [CONTRIBUTING.md](CONTRIBUTING.md) first; report
security problems privately as [SECURITY.md](SECURITY.md) says. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

[Apache License 2.0](LICENSE). You may use, change and share the Kit, also commercially, if you keep the license and
the [NOTICE](NOTICE) file and say which files you changed. The license also grants a patent license from contributors.
