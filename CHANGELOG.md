# Changelog

All notable changes to KOA Kit for Claude Code. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/). `KIT_VERSION` in `tools/cpk/cpk_init.py` is the
version a project records when it installs or upgrades the Kit.

## [Unreleased]

### Added
- `tools/orchestrator/run_queue.py`: runs the approved tasks one after another, each after the tasks it depends on, with a
  budget for the run. It goes on after a crash or a reboot, and after a person's merge; a waiting task is rebased when
  `main` moved and keeps its reviews when the change is the same.
- `run_task.py --resume` keeps finished agent steps and valid reviews. At the usage limit of the Claude account a task
  waits for the reset and goes on (`token.wait_for_limit`); before, it was blocked after one more try.
- Example `examples/03-four-reviewers`: reviewers for tests, architecture, security and data isolation as configuration
  only (roles, checklists, a script that merges them into a project) and their workflow in BPMN.
- Delivery workflow template `review-board`: coder, tester, gates, the general reviewer and every reviewer the project
  declares.
- The delivery workflow decides who reviews: a step taken out of the drawing does not run, one put in does, with the
  drawing's words in its prompt. `check`, `apply`, the Workflow page and the task name a declared reviewer that is not drawn.
- `cpk_init.py redraw` and `init --workflow from-project`: draw the workflow a project already has from its agents, scripts
  and docs. Each step needs a quote that the Kit finds in the file. The project's agent files stay and run as roles
  (`own_file`); what the Kit cannot run is listed. A person imports the drawing.
- `cpk_init.py init --ai` (asked at a terminal; `start` does the same on existing code): one read-only AI call finds the
  project's real check commands, reasons for protected paths, rules in other documents and the workflow its agents
  follow. Each needs a quote the Kit finds; commands are checked. The result and the changed lines are shown first. After
  a yes, the Kit's part also goes into `CLAUDE.md` and `.pre-commit-config.yaml` as a marked block, and its CI job into
  `koa-kit.yml`.
- `init` merges `.claude/settings.json`, `.gitignore` and `.gitattributes` of an existing project: hooks and deny rules
  are added, the list of allowed commands stays, the original is in `.cpk/backup/`. Before, the hooks were off until
  someone merged `settings.json.cpk-new` by hand.
- The delivery workflow is a choice: setup asks for it, `delivery_flow.py on` and `off` switch it for the project (the
  drawing is kept), and `workflow: on` or `off` in a brief decides for one task. Only a person switches it.
- `tools/delivery/describe.py`: describes a role that a drawing uses and `roles.yaml` lacks. Who cannot describe it
  writes a few notes and one AI call drafts it. Only a person runs it. Writing roles may have a `job`.
- Reviewers per project: a read-only role in `roles.yaml` with `review` (`focus`, and `when`: the files that call it)
  becomes an extra reviewer with its own model; the general reviewer may have a focus too. Wrong settings are refused
  by `apply` and stop the orchestrator before any agent runs; a reviewer that was not called is named
  (`tools/cpk/reviewers.py`). Without such a role, tasks are reviewed as before. The progress page shows the first
  review that is not PASS.
- One KOA standard shared with [KOA-M365-Agent](https://github.com/tranquangkb/KOA-M365-Agent): the knowledge standard,
  its templates and example pack (`tools/koa/standard/`), `tools/koa/check_knowledge.py` (checks KC-01 to KC-20),
  `tools/koa/koa_bpmn.py`, the output standard and four document templates (`templates/koa-output/`) are the same as
  in that repository. `koa-shared.json` records them with their hashes; `tools/koa/check_shared.py` (in the self-test)
  fails when one changed here only.
- `koa.py export-md` writes `kb/knowledge.json` as a Markdown knowledge pack in `kb/10_KOA_Standard_Knowledge/`
  (constraints become rules RUL, modules components CMP, terms glossary rows, risks and assumptions RAID rows,
  unsourced items, conflicts and questions gap rows); `write`, `approve` and `link` refresh it. `koa.py link` records
  trace links. GT-KB also fails when the pack is out of date or fails a check of the standard. This repository's
  sample knowledge now has its pack, with the two constraints linked to requirements.
- A workflow per project in BPMN 2.0: `kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn` (protected) is
  the source, `WORKFLOW.md` its generated step table. `tools/koa/workflow.py` shows the current step, records steps in
  `07_Assurance/WORKFLOW_LOG.md`, and refuses a step out of order or DONE on an approval step. The hook blocks Claude
  from running `workflow.py approve` or `reject` and from editing the log, so only a person records an approval.
  Follow-the-file, not a BPMN engine.
- Delivery workflow in BPMN, `.claude/delivery/WORKFLOW.bpmn` (protected), with `tools/delivery/delivery_flow.py`:
  `check` (the BPMN rules plus drawing rules K01-K09: lanes are roles, steps prefixed `agent:`, `gate:`, `ci:`,
  `approve:`, gates and CI as sub-processes whose `step:` tasks are gate commands with an output file, a pass and a
  fail path after each gate, CI and approval), `export`, `plan`, four templates (`templates/workflows/`: standard,
  docs-only, bugfix, hotfix) and `import` / `init`, which only a person runs (the hook blocks Claude) and which keep
  every version and an approvals log. `cpk_init init --workflow` sets one up from the project's roles and gates. The
  orchestrator copies the workflow into `evidence/<task>/workflow.bpmn` when a task starts (the task keeps that
  version), adds its gates to the required gates and waits for the approver when it has an approval step. The
  progress page has a Workflow page (the diagram, versions, templates, export, and a check of a file you pick), draws
  each task on its own workflow with the live state, opens a gate or CI into its steps and output files, and marks an
  output that was not produced. XML with a DOCTYPE or entities is refused.
- The orchestrator runs the delivery workflow as drawn: the writing agents in order, or one parallel split whose
  branches run in their own worktrees and branches (`koa:scope` per agent, no overlap, at most `max_parallel` at
  once) and are merged back before the gates (a conflict or a change outside the scope stops the task and keeps the
  branches); a failed gate is repaired by the agent its fail path names; the drawn read-only agents review. New
  drawing rules K10 (the order the orchestrator runs; anything else is refused) and K11 (scopes of parallel agents),
  K04 requires a `run_gates.sh` command and names the gate to define first, K05 requires CI steps to be jobs of
  `ci.yml`. A fifth template, `parallel` (coder and tester at the same time). The Workflow page shows what the
  orchestrator will run and an estimate of sessions, tokens and cost from `state/effort.csv`. A drawing guide with
  right and wrong examples: `docs/delivery-workflow.md` and `docs/vi/workflow-giao-viec.md`.
- `tools/delivery/propose.py`: a person proposes a drawn workflow in one pull request. The rule check lists the gates
  and CI steps it needs; a new read-only role, `workflow-reviewer`, reviews it once (the only step that uses tokens,
  `--no-review` skips it) and proposes the missing gates; a safety check keeps only commands of the form
  `need <tool> && <tool> <arguments>` and pinned CI packages; the branch `workflow/<version>` holds the workflow, the
  gates in `roles.yaml` (`custom_gates`) and `gates/` and `ci.yml` regenerated by the Kit's generator, and the review
  report. It never merges. The hook blocks Claude from running it. The Workflow page shows the last review.
- `roles.yaml` `custom_gates`: gates a project adds itself, generated into `gates/` and CI like the Kit's own.
- The generator now writes the gate timing line and the `tools/delivery` exclusions that `gates/` already had, so
  regenerating changes nothing.
- GT-KB also runs `delivery_flow.py verify`: the current delivery workflow and the version each open task keeps are
  checked against the gates and CI as they are now, so a change that renames or removes a gate or CI job a workflow
  uses fails, naming each step it breaks. The orchestrator's stop for a task whose kept version no longer passes says
  why and how to restart it.
- Core rules 9 and 10: documents follow the output standard; a project workflow is followed step by step.
- CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md, issue templates and a pull request template.
- Badges for CI, license and version at the top of the README.
- Docs: protect `main` so it takes changes only through pull requests that pass CI.
- Live progress page, `python3 tools/status/serve.py` (http://127.0.0.1:8765): a task board in four columns (not
  started, running, blocked, done), a BPMN-style workflow diagram of each task (lanes by role, gateways for
  gate, CI and review results, repair loops, steps still to come) and of each agent run, drawn as SVG from the logs;
  each task's step history, a summary of each sub-agent or orchestrator run (result,
  files changed, commands, tests, gates, errors, time, tokens) with its steps and the full answer folded, gate runs with each command's tool, version, exit code, time, counts and findings, and GitHub Actions runs
  with jobs, steps, times, annotations and artifacts, read with `gh api` (GET only). `run_gates.sh` logs each command's
  exit code and time. A Gates page lists every gate in run order, then the orchestrator's, with when it runs, the CI
  job that runs it, its commands per stack, the files it writes and its KOA gate, and the CI jobs of ci.yml with their
  gates, steps and artifacts, all read from gates/run_gates.sh, gates.yaml and ci.yml; each gate run and CI run shows
  every gate, with "not run" and the reason for the ones that did not run. A left menu that folds to
  icons (on a phone it opens over the page), a Back button, a search box, light and dark themes (the system decides
  until you pick one), refresh every 5 seconds. The hook `.claude/hooks/log_agent.py` and the
  orchestrator record agent runs in `.cpk/live/` (ignored by git). No model is called, so it costs no tokens. Secrets
  are hidden before anything is stored or shown; the server listens on 127.0.0.1 only and is read-only; `--lan`
  needs an access key. The static page still works.

### Security
- `.github/workflows/claude.yml` starts Claude only for the logins in the repository variable `CLAUDE_ALLOWED_USERS`,
  or the repo owner's account when it is not set; before, any `@claude` comment on a public repo could start a run
  that writes to the repo and uses the owner's Claude plan.

### Changed
- The gates do not run a second time before the merge when `main` has not moved: they have just passed for that commit.
- One orchestrator run at a time in a project; a second one is refused.
- `cpk_init.py check` fails when a file of the project stands where a program of the Kit needs its own file.
- `gates/koa-gate-map.yaml`: the module names K00-K14 are the package's (for example K08 is Review and Assurance, not
  planning), taken from KOA-M365-Agent's spec, which is checked against the package core; the package file name and
  the unverified hash are removed. KOA's version is 0.7.0, as in KOA-M365-Agent (`KOA_VERSION` in `koa.py`).
- `docs/koa.md`: the Markdown pack, the project workflow, the output standard and what is shared with KOA-M365-Agent.
- GT-GUARD lets a pull request change protected paths only when it carries the label `protected-change-approved`,
  which only people with write access can add; CI runs again when the label changes.
- The Stop hook, in a task of the orchestrator, runs only the gates the task requires (plus GT-GUARD). The orchestrator
  still runs them all afterwards.

- README and `docs/safety.md` say what has run in real Claude Code sessions and what has only been tested with a fake Claude.

### Fixed
- Two tasks that both added a line to `OPEN.md` or `state/TRIED.md` conflicted at the rebase, and the second one was
  blocked. Git keeps the lines of both now (`merge=union` in `.gitattributes`).
- The merge failed when an agent had written in `OPEN.md`, because the orchestrator's own rows there are not committed.
  The orchestrator, and the command it gives the approver, merge with `--autostash` now.
- The cost of a repair round counted the whole session again: a resumed Claude session reports its total so far, and only
  the new part is recorded now (`state/effort.csv`, budgets, the progress page).
- A task whose only failed gate is GT-SEC, on secrets that were in the git history before it, goes to a person at once;
  before, the agent spent its repair rounds on something it cannot repair. The gate itself is as strict as before.
- GT-SEC fails when the git history is not complete (shallow clone, damaged objects); before, gitleaks scanned only
  what it could read and passed (`need_history` in `gates/run_gates.sh`).
- The progress page shows the gate results, logs and diagram of a task that still runs in its worktree (it read the main
  checkout only). Reviewer answers show as a verdict and reasons, history lines are plain sentences, a task merged by hand
  shows as merged, and a task that waits for the approver is amber, not red. On a phone the page no longer grows wider than
  the screen, the search is an icon, and a long diagram scrolls in its frame with fixed lane names and a "Whole diagram" button.
  The board shows what the queue does, what each task waits for, and until when the usage limit lasts.
- Running a task on a project that had code before the Kit, found by running one whole task on a real project:
  - GT-CLEAN and GT-SEC fail only on what the branch adds (`project.known_findings`, `tools/cpk/known.py`); before, old
    findings failed every task.
  - Gate logs hold no colour codes: a project's own check of its files took the committed log for a binary file, and the
    task stopped at the last step.
  - In the sandbox an agent can run the project's tests: installed packages are readable, and package tools have a cache
    of the task. The Read rules name `node_modules` in each stack folder instead of a pattern, which the sandbox could
    not undo; `apply` replaces the old ones, and the rules for `*.min.js` and `*.map` are gone. A uv project's worktree gets its packages, and the writers may run pytest, ruff and mypy through uv.
  - A worktree `../wt-T###` of another project is no longer used by mistake.
  - `init` puts no README into a folder the project already had, and the Kit's shared pre-commit hooks run on every commit.
  - A typed `yes` is understood when the terminal sends codes along with it; an unclear answer is asked again.
  - GT-COVERAGE, which runs all tests again, runs when asked (`project.coverage_when`). pip-audit reads `uv.lock`.
- Files the coverage gate leaves (`.coverage`, `coverage.out`...) no longer stop a task or get committed by an agent in a
  project whose `.gitignore` does not name them.
- GT-SEC no longer fails in every new project: gitleaks read hashes in `.cpk/generated.json` as keys.
- GT-GUARD no longer passes when it cannot compare with the base branch (`BASE_REF` missing, or no common commit): it
  fails and says so. A protected file that is moved away counts as changed, in GT-GUARD and in the orchestrator.
- The reviewer gets the code changes: `evidence/` is left out of its diff (long gate logs pushed the code past the
  200,000 character limit), all changed files are listed, and files whose diff was cut are named.
- Gates that run in a task's worktree test the worktree's code: an environment that points at the main checkout's
  packages no longer wins (`tools/cpk/worktree_paths.py`), and the worktree's own `.venv` is used when it has one.
- Gate logs, which are committed as evidence, hide passwords, tokens and keys and are cut to about 1 MB per command
  (`tools/cpk/log_filter.py`).
- The Stop hook's logs in `evidence/adhoc/` no longer stop a task as "uncommitted changes", nor start the gates again.
  New projects ignore that folder in git.
- Installing into a project that has its own CI and linter: the delivery workflow is drawn with the jobs of the
  project's `ci.yml` (before, the Kit's own jobs, so GT-KB failed at once), or without a CI step when there is none.
  `apply` and `upgrade` no longer bring back a delivery workflow that was removed or refused (`--workflow none`).
  The Kit's Python scripts carry marks that make the project's ruff and mypy skip them, and starter code with its
  nested settings files is no longer copied into projects. An older install keeps its copy: delete
  `tools/cpk/library/stacks/*/scaffold/` by hand.

## [0.7.0] - 2026-12-30

First public release.

### Added
- `cpk_init.py start`: one AI-guided setup with two flows. Documents only: knowledge, stack proposal, offline starter
  code, Kit, plan. Existing code and documents: knowledge from both, stack detected from the code, Kit, plan with `--plan`.
- KOA built in (`tools/koa/`): knowledge items with stable ids and quoted sources, approval by a person, gate GT-KB.
- Kit layer and project layer: `upgrade` replaces the Kit layer and never overwrites project files.
- 9 tech stacks with rules, checks and starter code; 9 quality packs; 17 gates; generated CI and pre-commit.
- Model per role: profiles save, balanced and quality at setup (`--models`), confirmed by the approver;
  `cpk_init.py models` to view or change them.
- Agent audit: `cpk_init.py audit`, and the orchestrator every `token.audit_every_runs` runs (default 20). Cost, rounds,
  first-try pass rate and errors per role, failing gates, context size; suggestions go to OPEN.md and change nothing.
- Two worked examples in `examples/` with every file the Kit wrote and an offline replay script.
- English docs with Vietnamese versions; Apache 2.0 license.

### Fixed
- Starter test files are stored as `.tmpl`, so pytest, `node --test` and vitest in a project no longer collect the
  library's template copies.
- `.gitignore` ignores only the root `status/`, not `tools/status/`.
- semgrep and bandit skip the Kit's own folders; pip-audit reports nothing to audit when a project has no Python
  project file; a failing gate prints its last lines in the CI log.
- Dependabot waits 7 days before proposing a new action version.

[Unreleased]: https://github.com/tranquangkb/KOA-Claude-Kit/compare/V0.7.0...HEAD
[0.7.0]: https://github.com/tranquangkb/KOA-Claude-Kit/releases/tag/V0.7.0
