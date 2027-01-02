# inventory-api

<!-- Project layer: yours to edit, the Kit never overwrites it. Created by cpk_init on 2027-01-02.
     Keep it under 200 lines: detailed rules go in .claude/rules/project/, repeatable procedures in .claude/skills/.
     The Kit's own rules are in .claude/rules/kit/ and are replaced when the Kit is upgraded. -->

Stock levels and reorder rules for a small warehouse.

## Common commands
- Build and test: `ruff format --check --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples . && ruff check --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples . && pytest -q` (gate GT-BUILD); code health: GT-CLEAN
- Measure: none set (roles.yaml project.measure)
- All gates: `bash gates/run_gates.sh`
- Status page: `python tools/status/build_status.py`, then open `status/index.html`

## Tech stack and roles
| Stack | Folder | Agent role | Check commands |
|---|---|---|---|
| Python | `.` | backend-python | `ruff format --check --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples . && ruff check --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples . && pytest -q` |

Quality packs: Token saving, Security.

People: approves **Sam Lee**, merges into main **orchestrator**, receives reports **Sam Lee**.

The source of truth is `.claude/roles.yaml`; edit it, then run `python tools/cpk/cpk_init.py apply --target .`.

## Knowledge and plan
- Sourced knowledge is in `kb/` (start at `kb/summary.md`); every item points to a source. See `docs/koa.md` in the Kit.
- The plan is in `PLAN.md`; tasks are in `tasks/`.

## Structure and conventions
<!-- Proposed by Claude from the documents and code on 2027-01-02; reviewed by the approver at install. -->
- `src/inventory`: stock model and rules
- Errors are exceptions named after the business rule (OutOfStock).

## How we work
- Every piece of work starts from a file in `tasks/` (skill /write-task-brief). No task, no work.
- Work in a worktree or branch, never directly on `main`.
- Work is done when the gates in `gates/gates.yaml` pass, with evidence in `evidence/<task>/`.
- When a gate fails: fix it from the actual log, at most 3 times, then stop and write it in `OPEN.md`.
- Before trying a new idea, read `state/TRIED.md`. At the end of a session, update `state/STATE.md`.
- Decisions of the approver (Sam Lee) are in `DECISIONS.md`; questions waiting for them are in `OPEN.md`.
- Write to people (reports, OPEN.md, DECISIONS.md, task briefs, kb summaries) in English. Code, identifiers and commit messages stay in English.
