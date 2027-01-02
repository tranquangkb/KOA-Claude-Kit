# Daily operations

Folder layout and the two layers, who edits what, the work loop, tokens and cost.
Start here: [README](../README.md). [Tiếng Việt](vi/van-hanh.md)

## Two layers

| Layer | What | On upgrade |
|---|---|---|
| **Kit** (base) | `.claude/rules/kit/` (core rules, clean code, stack and pack rules), `.claude/agents/`, `.claude/hooks/`, `.claude/skills/`, `.claude/settings.json`, `gates/`, `templates/`, `tools/`, CI and pre-commit | replaced by the new Kit; an edited file is backed up to `.cpk/backup/<date>/` first |
| **Project** | `CLAUDE.md`, `.claude/rules/project/` (your rules, protected-path reasons, additions per stack), `.claude/roles.yaml`, `.claude/protected-paths.txt`, `kb/`, `PLAN.md`, `tasks/`, `DECISIONS.md`, `OPEN.md`, `state/`, `evidence/`, your code | never overwritten; a newer Kit proposal is written as `<name>.cpk-new` |

Put your own rules in `.claude/rules/project/` (for example `00-project.md`, or `stack-python.md` with a `paths:`
header so it loads only for Python files). Don't edit `.claude/rules/kit/`: change `roles.yaml` and run `apply`.

## Folder layout and who edits what

Inside `.claude/` is what Claude Code loads by itself; at the repo root is the project's own material that people read
too. "Layer" refers to the Kit's 7 layers: 1 rules, 2 sourced knowledge, 3 state, 4 work contracts, 5 agents, skills,
orchestration, 6 gates and evidence, 7 hand-over.

| File | Layer | Edited by |
|---|---|---|
| `CLAUDE.md`, `.claude/rules/project/` | 1. Rules | the approver |
| `.claude/rules/kit/` | 1. Rules (Kit) | nobody by hand: generated, replaced on upgrade |
| `.claude/settings.json`, `.claude/hooks/`, `.claude/protected-paths.txt` | 1, 6. Rules, gates | the approver |
| `.claude/roles.yaml` | tech stack, agent roles, people | the approver |
| `.claude/agents/*.md` | 5. Agents (generated from roles.yaml) | generated; the approver reviews |
| `.claude/skills/*/SKILL.md`, `.claude/workflows/` | 5. Skills, workflows | Claude proposes, the approver approves |
| `.mcp.json` | 5. MCP tools (must be at the root) | the approver |
| `kb/` | 2. Sourced knowledge | scripts (`build_kb.py`, `koa.py`); the approver approves items |
| `PLAN.md` | 4. Plan | Claude drafts, the approver edits |
| `DECISIONS.md`, `OPEN.md` | 3. State | Claude writes, the approver decides |
| `state/` | 3. State, tried ideas, measurements, cost | orchestrator or Claude |
| `tasks/` | 4. Work contracts | Claude writes, the approver approves |
| `gates/` | 6. Gates (generated from roles.yaml) | the approver (changing a gate needs approval) |
| `evidence/` | 6. Evidence | gates and orchestrator |
| `templates/`, `templates/prompts/` | 4, 5, 7. Brief, prompt, hand-over templates | Kit |
| `tools/orchestrator/`, `tools/cpk/`, `tools/koa/`, `tools/kb/`, `tools/status/` | orchestration, setup, knowledge, status | Kit; people run them |
| `.github/workflows/`, `.pre-commit-config.yaml` | 6. CI | generated; the approver |
| `agent-memory/` | 3. Agent memory | orchestrator only |
| `deliverables/` | 7. Output | Claude; the approver approves before anything is sent |
| `.cpk/` | record of generated files, Kit version, project stacks, `start` cache, backups | scripts |

Default protected paths: `.claude/` (rules, hooks, settings, agents, skills, roles.yaml), `tools/` (orchestrator and the
scripts gates call), `gates/`, `templates/prompts/`, `CLAUDE.md`, `.mcp.json`, `.pre-commit-config.yaml`,
`.gitattributes`, `.github/workflows/`, `.cpk/`, `kb/knowledge.json`, `kb/sources/`, plus `--protected`. Reason: an
agent that can edit these could loosen the rules that check it. The approver changes them by hand on `main`; a task
branch that touches them is stopped by the orchestrator before the gates and is never merged.

## Daily work

### 1. Knowledge and plan

After `start`, read `kb/summary.md` and `PLAN.md`. Approve knowledge items you agree with
(`python tools/koa/koa.py approve REQ-001 CON-002 --by "<name>"`), answer `OPEN.md`. When source documents change:
`python tools/kb/build_kb.py --src <folder>`, `python tools/koa/koa.py extract` then `write` (or `/cpk-kb`).
More: [koa.md](koa.md).

### 2. Write a task

Approve a draft from `start`, or type `/write-task-brief`, or copy `templates/task-brief.md` to `tasks/T004-name.md`.
The 7 required fields (COMPACT_V3): objective, lifecycle phases, scope (allowed, forbidden), evidence (cite knowledge
ids), workflow, deliverables, acceptance (required gates, pass conditions). `owner` is a role in `.claude/roles.yaml`.
A missing field fails GT-IN. The approver reads it and sets `status: approved`.

### 3. Run a task

```bash
python3 tools/orchestrator/run_task.py T004
```

The orchestrator creates worktree `../wt-T004` on branch `task/T004`, calls the `owner` role's agent with `claude -p`
(sandbox per role when on), runs the gates, sends the log back to the same session on failure (at most `max_rounds`,
default 3), calls the read-only reviewer, the security-reviewer when sensitive files changed, rebases onto `main`, runs
all gates again when `main` had moved, and fast-forwards. A stop at any step writes one row to `OPEN.md` with the evidence path.
When `../wt-T004` belongs to another project, the worktree is `../<this folder>-wt-T004`.

Try the flow without spending: `CLAUDE_BIN=/path/to/fake-claude python3 tools/orchestrator/run_task.py T004` (a script
that prints JSON like `claude -p --output-format json`). Details: `tools/orchestrator/README.md`.

**After a crash or a reboot:** `run_task.py T004 --resume` keeps the agent steps that finished and every review that
still fits the change. Without `--resume` the task starts again in the same worktree.

**At the usage limit of your Claude account** the task waits for the reset and goes on by itself; the progress page and
the terminal name the time. `"wait_for_limit": false` under `token` in roles.yaml stops the task instead.

### 4. Run several tasks

```bash
python3 tools/orchestrator/run_queue.py run
```

The queue takes the approved tasks one at a time, each after the tasks that its line `Depends on:` names are merged.
Every task goes through the same gates, reviews and approvals; the queue adds no right to merge.

- A task that waits for the approver stays waiting and the others go on. After your merge (`git merge --ff-only
  task/T004`) the tasks behind it can run: start the queue again, or start it with `--wait` and it goes on by itself.
  When `main` has moved meanwhile, the queue rebases the waiting task and runs its gates again, so that you can merge it.
- A blocked task is not tried again. The queue ends after two of them (`--max-blocked`), or when the run has cost 20 USD
  (`--budget`, `token.queue_budget_usd`); a task that is running is finished first.
- After a crash or a reboot run the same command: it goes on where it stopped.
- `run_queue.py status` lists what each task waits for; `run_queue.py stop` ends after the task that runs now;
  `--only T001,T004` limits the run to these tasks.

### Delivery workflow (BPMN)

`.claude/delivery/WORKFLOW.bpmn` (protected) draws who does what for a task: the agents, the gates and CI, and where a
person approves. `cpk_init init` gives a project without one a template (`--workflow standard|parallel|review-board|docs-only|bugfix|hotfix`;
default standard, docs-only for document projects), built from its own roles and gates.

- **Draw:** export the file from the Workflow page (or `delivery_flow.py export --out my.bpmn`), edit it in bpmn.io or
  Camunda Modeler. Each lane is a role; each step's name starts with `agent:<role>`, `gate:<GT-NAME>`, `ci:<name>` or
  `approve:<person>` and then a verb and a noun. A gate and CI are sub-processes: inside, each `step:<program>` is a
  command of that gate in `gates/gates.yaml` and has an output file (a data object named with its path, where
  `{task}` and `{stamp}` stand for the task and the gate run). A gateway with a pass path and a fail path follows each
  gate, CI and approval. `delivery_flow.py check FILE` lists every broken rule (K01 to K09, after the BPMN rules).
- **Check:** the Workflow page checks a file you pick and marks the shapes that break a rule; it stores nothing.
- **Import:** only the approver, at a terminal: `python3 tools/delivery/delivery_flow.py import my.bpmn --by "Name"`.
  It checks the file, asks to confirm, keeps the old version in `.claude/delivery/versions/` and adds a row to
  `.claude/delivery/APPROVALS.md`. The hook blocks Claude from running it or writing in `.claude/delivery/`.
- **Tasks:** the orchestrator copies the workflow to `evidence/<task>/workflow.bpmn` when a task starts, and that
  task keeps this version; new tasks take the new one. It runs the agent steps as drawn (writing agents one after
  another, or one parallel split with a branch, a worktree and a file scope each, joined before the gates), the
  drawn gates as required gates, a failed gate's repair by the agent its fail path names, the drawn reviews, and
  waits for the approver when there is an approval step. Drawing rules, examples and costs:
  [docs/delivery-workflow.md](delivery-workflow.md).
- **Progress page:** a task's diagram is drawn from its own workflow file, each shape coloured by what happened. A tap
  on a gate or CI opens its steps, coloured by each command's result, and each output file; a file the step should
  have written but did not is marked "not produced".

### 4. Work in a session with a person

Open `claude` in the repo. Rules, hooks and protected paths still apply. Use a role as a subagent ("use the
backend-python agent") or `claude --agent backend-python`. The Stop hook runs the quick gates and keeps the session
from stopping while they fail (in a task of the orchestrator: only the gates the task requires). By hand: `bash gates/run_gates.sh --quick --task T004`.

### 5. See the results

`python3 tools/status/build_status.py` builds `status/index.html` (one file, no server) and `status/status.txt`:
progress, items waiting for the approver, each task with gates, repair rounds, review, tokens and cost per task and
role, why a task is blocked, the latest 5 decisions. On a phone: download the `status` artifact of the CI job, or run
`python3 -m http.server -d status 8000` and open the machine's address on the same network.

**Live progress page.** `python3 tools/status/serve.py` serves the same data as a live board at
http://127.0.0.1:8765, read again every 5 seconds:
- **Board:** tasks in four columns (not started, running, blocked, done), with gate results, repair rounds, cost and
  the agents running now. The search box filters the board, lists and logs.
- **Workflow diagram (BPMN notation):** on a task, lanes for the orchestrator, agents, gates and CI, the reviewer
  and the approver; each agent run, gate run and CI run is a task shape, each result a gateway (passed or not, with
  the repair loop), and the steps still to come are dashed. On an agent, the same notation for its reads, edits and
  commands. Shapes are coloured done, running, failed or not started. Tap one for a popup with what went in and
  what came out (a sheet from the bottom on a phone); its expand button opens the full page. Close it with X, a tap
  outside, Escape or Back. The page refreshes every 5 seconds but waits while you touch, drag or scroll, and keeps
  where you were; Current step scrolls the diagram back to the step running now. Drawn as SVG in
  the page from the logs, scrolls sideways on a phone and opens at the step running now. The diagram comes first on
  a task, on an agent and on the Agents list (the task that is running now).
- **Task:** what runs now, the history of its steps (state changes, agent runs, gate runs, review), its agents, its
  gate runs on this machine and its GitHub Actions runs.
- **Gates:** every gate of the project in the order `gates/run_gates.sh` runs it, then the orchestrator's (GT-IN,
  GT-SCOPE, GT-REVIEW, GT-HUMAN): what it checks, when it runs (every run, full run only, or when a task requires
  it), which CI job runs it, its commands per stack and their tools, the files it writes and its KOA gate. Below, the
  CI jobs of `.github/workflows/ci.yml` in order, with what each waits for, its condition, time limit, gates, steps
  and artifact. All of it is read from those files, so it is what runs, not a description of it.
- **Gate run and CI run:** every gate of the project shows on each run, and one that did not run shows as "not run"
  with the reason (`--quick`, a missing tool, not in this CI job). A CI run shows every job that ci.yml declares,
  in its order, with the gates it ran read from its log; a job that did not run says why (no stack changed, still
  waiting for another job).
- **Agent:** a summary first: its result (the first line of its answer), files changed, commands run, tests and
  gates passed or failed, errors, time taken and tokens. Then what it did, step by step (read, edited, ran), with
  failed steps marked; the steps come from the sub-agent's transcript when Claude Code names one, else from the
  commands and files its answer lists. The full answer and request are folded at the bottom. All of it is read from
  the log, with no model call.
- **Gates:** per command its gate, tool and version, exit code, time, passed and failed counts and findings
  (file:line, rule, severity, message), read from `evidence/<task>/<stamp>.log`; `run_gates.sh` writes the exit code
  and time after each command. The full log loads a page at a time.
- **CI:** GitHub Actions runs with workflow, trigger, branch, commit, attempt and time; each job with its steps,
  times and annotations; the artifacts; job logs a page at a time. Read with `gh api` (GET only; needs `gh`
  signed in).
- **Refresh:** the server marks each answer (ETag), so a refresh that finds nothing new changes nothing on the page.
- **Layout:** the left menu shows icons and names, or icons only (the menu button switches; on a phone it opens over
  the page). The sun or moon button switches between the light and the dark theme; until you pick one the page
  follows the system. Both choices are kept in this browser.
- The left menu (board, approvals, agents, CI, decisions) folds to icons; Back returns to the previous page.

Where the output comes from: the orchestrator records each `claude -p` run, and the hook
`.claude/hooks/log_agent.py` records each sub-agent (Task tool) of a Claude Code session, in `.cpk/live/<task>/`. A
session on branch `task/T004` logs under T004, other sessions under `adhoc`.

**No token cost.** The page, the hook and the logs read and write files only; nothing calls a model.

**Safety.** Secrets are hidden (`tools/status/redact.py`: keys, tokens, passwords, private keys, URLs with a password)
before anything is stored or shown; this catches common formats, not every secret. Logs stay on this machine:
`.cpk/live/` is ignored by git, never committed and never in a CI artifact. The server listens on 127.0.0.1 only,
refuses other Host names and has no write actions. `--lan` opens it to your network with an access key it prints;
turn it on only on a network you trust, and stop it when done. `build_status.py` still builds the static page.

### 6. Decide

The approver answers the rows in `OPEN.md`; the decision goes to `DECISIONS.md` (Claude records only what was decided).

## Tokens and cost

The `token` block in roles.yaml (token pack):

| Key | Default | Meaning |
|---|---|---|
| `max_turns` | 40 | turn cap per agent call |
| `max_budget_usd` | 3.0 | cost cap per call |
| `task_budget_usd` | 10.0 | cap for the whole task; above it the orchestrator stops and writes OPEN.md |
| `max_rounds` | 3 | repair rounds when gates fail |
| `claude_md_lines`, `always_loaded_tokens` | 200, 3000 | cap on what is always loaded (GT-CONTEXT) |
| `trim_lines` | 80 | last lines kept when the output-trimming hook is on |

Also: reading `node_modules`, `.venv`, `dist`... is denied; Bash output is capped at 15,000 characters. `start` caps
each Claude call with `--budget` (default 3 USD) and prints its cost. Cost per call is in `state/effort.csv` and
`evidence/<task>/claude-runs.jsonl`. `audit_every_runs` (default 20) is how often the orchestrator writes the agent audit.

### Model per role

Each role gets a model and effort from a profile. A role's kind decides which: writer (writes code for a stack),
tester, reviewer (also security-reviewer and pentester) or checker (other read-only roles).

| Profile | Writer | Tester | Reviewer | Checker | When |
|---|---|---|---|---|---|
| `save` | sonnet / low | haiku / low | sonnet / high | haiku / medium | routine work, tight budget |
| `balanced` (default) | sonnet / medium | haiku / low | opus / high | sonnet / medium | most projects |
| `quality` | opus / high | sonnet / medium | opus / high | opus / medium | hard or risky code |

`start` and `init` ask for the profile (or take `--models save|balanced|quality`) and print the table. With `--yes` and
no `--models`, balanced is used and an item `MODELS` waits in OPEN.md until the approver confirms. To look or change:

```bash
python tools/cpk/cpk_init.py models                                  # table: role, model, effort, runs, cost so far
python tools/cpk/cpk_init.py models --profile save                   # shows what would change; nothing written
python tools/cpk/cpk_init.py models --set tester=sonnet:medium --yes # one role; it keeps this when a profile changes
```

`--yes` writes roles.yaml, regenerates the agent files and closes the `MODELS` item. Prices change, so the Kit
compares models only as cheaper or stronger; see Anthropic's pricing page for numbers.

### Agent audit

After some work, the audit reads `state/effort.csv`, the gate results in `evidence/` and what every session loads,
then writes `evidence/audit/agent-audit-<date>.md` (and `.json`) and one OPEN.md row (`AUD-...`) per suggestion:

- per role: tasks, runs, cost and its share, cost per task, rounds per task, how often the gates passed first time,
  errors (turn or cost cap reached);
- a role that passes first time in 80% of tasks: try one step cheaper (lower effort, then a smaller model);
- a role whose work comes back often (under 50% first time, or 2.5 rounds per task): one step stronger, or smaller tasks;
- a reviewer taking 40% or more of the cost; tasks near `task_budget_usd`; the gates that fail most;
- context: always-loaded tokens near the cap, rules without `paths:` over about 800 tokens, rules whose paths match no
  file; roles with no runs.

A model change is suggested only after 5 runs of that role (`--min-runs`). The audit never changes roles.yaml: each
suggestion carries the `models --set ... --yes` command for the approver. Run it with
`python tools/cpk/cpk_init.py audit` (`--since 2027-01-01`, `--no-open`); the orchestrator runs it by itself every
`audit_every_runs` runs. Work done by hand in a session is not in `effort.csv` unless you add a row (see `/usage`).
