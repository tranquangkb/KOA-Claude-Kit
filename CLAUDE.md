# invoice-reader

<!-- Project layer: yours to edit, the Kit never overwrites it. Created by cpk_init (sample project).
     Keep it under 200 lines: detailed rules go in .claude/rules/project/, repeatable procedures in .claude/skills/.
     The Kit's own rules are in .claude/rules/kit/ and are replaced when the Kit is upgraded. -->

Reads PDF invoices and exports CSV (invoice number, date, seller, total, VAT).

## Common commands
- Install: `pip install -e .[dev]`
- Build and test: `ruff format --check . && ruff check . && pytest -q` (gate GT-BUILD); code health: GT-CLEAN
- Measure accuracy: `python -m invoice_reader.eval --set data/golden`
- All gates: `bash gates/run_gates.sh`
- Status page: `python tools/status/build_status.py`, then open `status/index.html`

## Tech stack and roles
- Python at the repo root; Kit rules in `.claude/rules/kit/stack-python.md`, project additions in
  `.claude/rules/project/stack-python.md` (loaded only when touching .py files).
- Roles: coder edits `src/` and `tests/`, tester runs and adds tests, reviewer and security-reviewer only read.
  The source of truth is `.claude/roles.yaml`; edit it, then run `python tools/cpk/cpk_init.py apply --target .`.
- People: Alex approves and receives reports; the orchestrator merges into main.

## Layout
- `src/invoice_reader/` main code
- `tests/` tests; `data/golden/` sample invoices with answers (protected, read-only)
- Knowledge: `kb/` (start at `kb/summary.md`); plan: `PLAN.md`; state and decisions: `state/STATE.md`, `DECISIONS.md`, `OPEN.md`

## How we work
- Every piece of work starts from a file in `tasks/`. No task, no code change.
- Work in a separate worktree, never directly on `main`.
- When done, pass the gates in `gates/gates.yaml`; logs go to `evidence/<task>/`.
- A failing gate: at most 3 repair rounds from the exact log, then stop and write it in `OPEN.md`.
- Before trying a new idea, read `state/TRIED.md` so you don't repeat one.
- Write to people (reports, OPEN.md, DECISIONS.md, task briefs, kb summaries) in English. Code, identifiers and
  commit messages stay in English.

## Rules
@.claude/rules/kit/00-core.md
@.claude/rules/project/00-project.md
<!-- The other files in .claude/rules/ load by themselves; the @ lines above are for emphasis. -->
