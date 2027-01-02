# Delivery workflow: how to draw it

Tiếng Việt: [docs/vi/workflow-giao-viec.md](vi/workflow-giao-viec.md)

Each project can say how a task is delivered in one BPMN 2.0 file, `.claude/delivery/WORKFLOW.bpmn`: which agents
write, in what order or at the same time, which gates and CI check the work, who reviews it and where a person
approves. The orchestrator (`tools/orchestrator/run_task.py`) runs the agent steps as drawn. The file is checked
before it can be used, and anything the orchestrator cannot run is refused, so a drawing never promises a step that
does not happen.

![A task on the parallel template: coder and tester at the same time, then gates, review, CI and the approver](images/workflow-parallel.png)

## In short

1. **Start from a template.** `cpk_init init` sets one up (`--workflow standard|parallel|review-board|docs-only|bugfix|hotfix`).
   The Workflow page of the progress page shows the current file and every template.
2. **Export and draw.** Export the file from the Workflow page, or `python3 tools/delivery/delivery_flow.py export
   --out my.bpmn`, and edit it in [bpmn.io](https://demo.bpmn.io) or Camunda Modeler.
3. **Check it.** "Check a file…" on the Workflow page, or `python3 tools/delivery/delivery_flow.py check my.bpmn`.
   Every broken rule is listed with the shape it is about; the page marks the shape in red. Checking stores nothing.
   The page also shows what the orchestrator will run and what one run costs going by past runs.
4. **Import it (the approver only).** At a terminal: `python3 tools/delivery/delivery_flow.py import my.bpmn --by
   "Name"`, then type `yes`. A file with a problem is refused and nothing changes. The old version is kept in
   `.claude/delivery/versions/` and a row goes to `.claude/delivery/APPROVALS.md`. Claude cannot run this: the hook
   blocks it and any write in `.claude/delivery/`.
   Or, when the drawing needs new gates: `python3 tools/delivery/propose.py my.bpmn --by "Name"` has an agent review
   it and prepares the workflow, the gates and CI as one pull request ([below](#an-agent-review-and-one-pull-request)).
5. **Tasks.** A task copies the workflow to `evidence/<task>/workflow.bpmn` when it starts and keeps that version to
   the end. A new version reaches new tasks only.

## The templates

| Template | What it draws |
|---|---|
| `standard` | coder, then the build, code health and security gates, reviewer, CI, the approver |
| `parallel` | coder and tester at the same time, each in its own branch and files, joined before the same gates, review, CI and approval |
| `review-board` | coder, then tester, the same gates, then the general reviewer and every reviewer that `roles.yaml` declares, CI, approval ([example with four reviewers](../examples/03-four-reviewers/README.md)) |
| `docs-only` | the writer, the knowledge and commit-title gates, review, approval |
| `bugfix` | tester writes a failing test, then coder fixes the bug, build gate, review, CI |
| `hotfix` | coder, build and security gates, approval, CI, a second approval to confirm the release (no reviewer) |

Each template is built from the project's own roles (`.claude/roles.yaml`) and gates (`gates/gates.yaml`).

## What the orchestrator runs

The orchestrator follows the path from the start event along the "passed" and "approved" flows, in this order:

1. **Writing agents**: `agent:` steps of roles that write (coder, tester, a stack role), one after another in their
   task worktree, or **one parallel split**: a parallel gateway (`+`) opens two branches or more, each holding
   writing agents only, and a parallel gateway joins them.
2. **Gates**: `gate:` steps, run by `gates/run_gates.sh`; every gate of the drawing is required. A failed gate goes
   back along its fail path to the agent it points at, which repairs the joined work (at most `max_rounds` rounds).
3. **Reviews**: `agent:` steps of read-only roles (reviewer, security-reviewer). With none drawn, the reviewer still
   runs when the task brief requires GT-REVIEW. **The drawing decides who reviews**: take a
   reviewer out and it no longer runs, add one and it does, in the drawn order and with the drawn words in its prompt.
   A reviewer that `roles.yaml` declares and the drawing leaves out is named by `check`, `apply`, the Workflow page and
   the task (`reviewers_not_drawn`). A drawn reviewer with `review.when` is called only for its files
   ([Add a reviewer](configuration.md#add-a-reviewer)). One review is not drawn: the security review of sensitive files,
   which `security_review` in `roles.yaml` switches on and off.
4. **CI and approvals**: `ci:` shows the GitHub Actions run of the pushed branch (the orchestrator does not wait for
   it); `approve:` makes the task wait for the approver before the merge.

The task brief's own required gates still apply. Without a workflow file, the brief's owner writes and the reviewer
reviews, as before.

## Use it or not

The workflow is optional. Without it, the brief's owner writes, and the reviewer and the reviewers of `roles.yaml` review.

| For | Use it | Do not use it |
|---|---|---|
| a new project | setup asks for a template, or `--workflow standard` | answer `none`, or `--workflow none` |
| a project that has one | `python3 tools/delivery/delivery_flow.py on --by "Name"` | `python3 tools/delivery/delivery_flow.py off --by "Name"` |
| one task | `workflow: on` at the top of its brief | `workflow: off` at the top of its brief |

- `off` keeps the drawing and its versions. Both commands ask for `yes` at a terminal and add a row to `APPROVALS.md`;
  Claude cannot run them. The Workflow page shows whether it is in use.
- **With `off`, the gates and the approval that only the drawing requires are no longer required**: what the brief lists
  under Required gates counts, so add GT-HUMAN there when the merge must wait for you. `off` names them before it asks.
- A task that has started stays as it started. The brief's line comes before the project's switch.
- `on` checks the drawing again and refuses one with a problem.

## Draw the workflow a project already has

For a project that has its own agents, scripts or rules for how work gets merged. It works before the Kit is installed:

```
python3 tools/cpk/cpk_init.py redraw --target ../my-project                          # only look
python3 tools/cpk/cpk_init.py init --target ../my-project --workflow from-project    # install the Kit with it
```

One read-only AI call (about 1 USD on a repository of 700 files) finds the order of the steps. Each step must name a file
and a quote from it; the Kit looks the quote up, and a step without it is not drawn. In `.cpk/redraw/`:

| File | What |
|---|---|
| `report.md` | every step with its proof, whether the Kit can run it, the agents outside the flow, questions only you can answer |
| `as-is.bpmn` | the whole process as it is, to look at; it cannot be imported |
| `workflow.bpmn` | the part the Kit can run, after `init`; edit it, then import it |

- **Nothing is used before a person imports `workflow.bpmn`.** Until then new tasks run without a workflow.
- Your agent files stay as they are and the Kit calls them. In `roles.yaml` they have `"own_file": true`, which only says
  which files they may change; the Kit's tools and commands apply. Check the `write` patterns.
- The Kit runs writers, gates, read-only reviewers, CI, one approval. Planning before the code, and an agent that needs
  another agent's output, are listed in the report and not drawn in `workflow.bpmn`. Your own check commands are listed
  too; the Kit's gates run in their place.
- A condition the Kit cannot decide (for example "when the contract names this role") means the reviewer runs on every
  task and costs more; give it [`review.when`](configuration.md#add-a-reviewer) with file patterns. The Kit's security
  review of sensitive files also runs; with a security reviewer of your own in the drawing, set `"enabled": false` in `security_review` so it is not done twice.
- The quote proves that the text is there, not that the AI read it right. Read the report before you import.

## A role that does not exist yet

Draw an agent that `roles.yaml` does not have and `check` and the Workflow page say so (K03); the file cannot be
imported yet. Describe the role at a terminal:

```
python3 tools/delivery/describe.py my.bpmn
```

It shows where the drawing uses the role and asks what the agent does. **If you cannot describe it, type `?` and write a
few lines of notes**: one AI call (read-only) looks at the repository and drafts the description, with the questions only
you can answer. Keep it, add notes for a new draft, or leave it; nothing is written before you type `yes`. Example notes:
"look at how prices are computed, always int cents, round down, never below zero".

- Before the first gate the role writes files, and you or the draft say which; after the gates it only reads. A protected
  path or the whole repository is refused. Tools, commands and the model come from the Kit, not from the draft.
- The role goes into `.claude/roles.yaml` and `apply` makes its agent file. Commit that (a protected change), then import
  the drawing. Claude cannot run this command; the hook blocks it.
- A misspelt name looks the same as a new role. Then fix the drawing instead.

## Parallel branches

![The parallel template](images/workflow-parallel-template.png)

- Each branch runs in its own worktree `../wt-T###-partN` on its own branch, started from the task branch. Its
  agents run one after another; at most `max_parallel` branches (tools/orchestrator/state.json, 3 by default) run
  at once.
- Each agent in a branch needs **`koa:scope`**: the files it may change, as globs, for example
  `koa:scope="src/export/**, docs/export.md"`. Scopes of different branches must not overlap, and each must sit
  inside what the role may write in `roles.yaml`. bpmn.io has no field for it: add the attribute in the XML (the
  templates already have it) or in Camunda Modeler's XML view.
- A branch that changes a file outside its scope stops the task. The shared files every role may write
  (`shared_write` in roles.yaml, such as `OPEN.md`) are allowed, and two branches that both change one of them
  conflict.
- **The join** merges the branches into the task branch one by one. A conflict stops the task and keeps the
  branches `task/T###-partN` for a person to merge. Then the gates run on the joined work.
- **Cost**: each branch is its own Claude session, so two branches cost about twice one, and four about four times.
  The Workflow page shows the number of sessions and an estimate from `state/effort.csv`.

## Drawing rules

The first eight rules (B01–B08) are BPMN rules shared with KOA-M365-Agent; K01–K11 are the Kit's.

| Rule | What it asks | Wrong | Right |
|---|---|---|---|
| B01 | BPMN 2.0 XML, no DOCTYPE or entities, under the size limit | a file with `<!DOCTYPE` | a file saved by bpmn.io |
| B03 | a start event and an end event | no end event | "Task approved" … "Change merged" |
| B04, B05 | each step in a lane, named with a verb and a noun | a step named "Coder" | "agent:coder Write the change" |
| B06 | each split names its paths | a gateway with two unnamed flows | "passed" and "failed, repair" |
| B07, B08 | every step is reached, every step has a shape | a step with no incoming flow | |
| K01 | each lane is a role of roles.yaml, a person, `orchestrator` or `ci` | a lane "developers" | a lane "coder" |
| K02 | names start with `agent:`, `gate:`, `ci:`, `approve:`, and `step:` inside a sub-process | "Write the change" | "agent:coder Write the change" |
| K03 | the agent is described in `roles.yaml` ([a new one](#a-role-that-does-not-exist-yet)) and sits in its own lane | `agent:coder` in the tester lane | |
| K04 | the gate is in `gates/gates.yaml` and has a command in `gates/run_gates.sh`; it is a sub-process | `gate:GT-SECURITY` | `gate:GT-SEC` |
| K05 | CI is a sub-process; its steps are jobs of `.github/workflows/ci.yml` | `step:deploy` | `step:stack` |
| K06 | an approval is a person's step with `koa:approval="true"` | an approval in the coder lane | |
| K07 | a gateway with a pass path and a fail path follows each gate, CI and approval | a gate straight into the reviewer | |
| K08 | each `step:` of a gate is a program its commands run | `step:eslint` on a Python gate | `step:ruff` |
| K09 | each step has an output file inside the repo | no data object | `evidence/{task}/{stamp}.log` |
| K10 | the order the orchestrator runs (above) | a coder after a gate, an inclusive gateway, a gate inside a parallel branch, two parallel splits | |
| K11 | each agent in a parallel branch has a `koa:scope` that does not overlap another branch's | `src/**` in one branch and `src/export/**` in another | `src/export/**` and `tests/export/**` |

What a check prints for a wrong file:

```
FAIL K02 Activity_agent_1: 'Write the change' must start with agent:, gate:, ci: or approve: and then a verb and a noun
FAIL K07 Activity_gate_2: needs a gateway right after it with a pass path and a fail path (name the flows e.g. passed / failed)
FAIL K04 Activity_gate_4: gate GT-SECURITY is not in gates/gates.yaml (GT-BUILD, GT-CLEAN, …). A new gate is defined first in gates/gates.yaml and gates/run_gates.sh …
FAIL K10 Activity_agent_9: agent:coder writes files; the orchestrator runs the writing agents before the first gate, not after gates, reviews or approvals
FAIL K11 Activity_agent_2_1: koa:scope src/** of 'Write the change' overlaps src/export/** of 'Write the export' in another branch: parallel branches change different files
```

## A new gate or CI job

A drawing can only use gates and CI jobs that already exist:

- **A new gate** is defined first in `gates/gates.yaml` (what it checks, its command per stack, whether CI runs it)
  and `gates/run_gates.sh` (the command itself). Both are protected paths: the approver changes them in a pull
  request with the `protected-change-approved` label. Then the drawing can use `gate:GT-NEW`, and K08 checks its
  `step:` names against the new commands.
- **A new CI job** comes from `cpk_init` (roles.yaml and the stack library write `.github/workflows/ci.yml`), also a
  protected change. The workflow never edits ci.yml.

The Gates page of the progress page lists every gate and CI job the project has, with its commands.

## An agent review and one pull request

`propose.py` is the way in when a drawing needs gates that do not exist yet, or when you want a second look at it.
A person runs it at a terminal; the hook blocks Claude from running it.

```
python3 tools/delivery/propose.py my.bpmn --by "Name"      # asks before the review and before the push
python3 tools/delivery/propose.py my.bpmn --by "Name" --no-review   # no tokens
```

1. **Rule check** (no tokens). Gates and CI steps that the drawing uses and the project does not have yet are listed
   as needed. Any other problem stops here and nothing changes.
2. **Review** (the only step that uses tokens, once per run). The `workflow-reviewer` role reads the plan, finds gaps
   and risks (no review or approval, parallel branches that may touch the same files, a missing repair path, a high
   cost) and proposes each missing gate: its commands, when it runs, whether CI runs it and the pinned packages CI
   installs. The role reads only: no Bash, no edits. It shows what one review costs before it runs, from earlier
   reviews in `state/effort.csv`.
3. **Safety check** (no tokens). A proposed gate command must read `need <tool> && <tool> <arguments>`: no
   downloads, pipes, redirections, command substitution, paths outside the repository or variables other than `$OUT`
   and `$PYTHON`. CI installs only pinned packages (`pip name==1.2.3`, `npm name@1.2.3`). The drawing's `step:` names
   must be programs the commands run. Anything else, and every CI step that is not a job of the Kit's CI, goes into
   the report as work to do by hand.
4. **One branch** `workflow/<version>` holds the whole change: the gate in `.claude/roles.yaml` (`custom_gates`),
   `gates/gates.yaml`, `gates/run_gates.sh` and `.github/workflows/ci.yml` regenerated by the Kit's generator (actions
   pinned by commit, read-only permissions, no secrets), the workflow and its version, a row in `APPROVALS.md`, and
   the report in `.claude/delivery/reviews/<version>.md`. The branch must pass `delivery_flow.py verify`.
5. **The pull request** carries the report as its description. The script never merges. The approver reads it, adds
   the `protected-change-approved` label and merges; from then on new tasks use the workflow, gates and CI together,
   and running tasks keep their version.

The Workflow page shows the last review: findings, new gates, what is left to do by hand and what it cost. Projects
set up before this version get the role with `python3 tools/cpk/cpk_init.py apply --target .`.

## When gates or CI change

- **Who:** `gates/` and `.github/workflows/` are protected paths. The hook blocks Claude from changing them, and CI
  (GT-GUARD) fails a pull request that changes them until the approver adds the `protected-change-approved` label.
- **A gate or CI job is renamed or removed:** GT-KB runs `delivery_flow.py verify` on every run and in CI. It checks
  the current workflow and the version each open task keeps (`evidence/<task>/workflow.bpmn`, tasks not `done` or
  `merged` in `tools/orchestrator/state.json`) against the gates and CI as they are now, and fails with each step that
  breaks:

  ```
  FAIL .claude/delivery/WORKFLOW.bpmn (the current workflow) step 'gate:GT-SEC Scan for security problems': K04 …
  FAIL evidence/T014/workflow.bpmn (the version task T014 keeps (doing)) step 'step:changes Find changed stacks': K05 …
  ```

  Fix it by restoring the gate or job, or by importing a workflow without it. An open task keeps its version; if it
  runs again before that, the orchestrator stops it with the same problem in `OPEN.md`, and a required gate that
  `run_gates.sh` no longer has fails as NOT_RUN.
- **A new gate that the drawing does not show:** it still runs. `run_gates.sh` runs every gate it has, on each task
  run and in the CI jobs whose `--only` list names it. For a task, only the brief's gates and the drawn gates block it;
  the others are recorded as FAIL without stopping it. In CI every gate the job runs blocks the pull request. Draw the
  gate to make it required for every task.
- **A new CI job:** it runs on GitHub whether or not it is drawn; draw it as a `step:` of the CI sub-process to show
  it on the task's diagram.

## When something goes wrong

- A file with a problem: `check` lists the problems, `import` refuses it, nothing changes.
- A running task keeps its version. If that version no longer passes the rules (for example a gate it uses was
  removed), the orchestrator stops the task with the first problem and writes it to `OPEN.md`; GT-KB already fails
  the pull request that removed the gate.
- A parallel branch that fails, leaves its scope or conflicts at the join stops the task; its branch is kept.
