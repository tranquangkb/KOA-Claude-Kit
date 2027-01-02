# Example 02: a project that already has code and documents

[English](README.md) · [Tiếng Việt](README.vi.md) · [All examples](../README.md)

A small warehouse already has a Python package for stock levels, with tests, a README and a page of business rules
([input/](input/)). The repo also holds a `.env` file with a database password, as many repos do. The approver is
Sam Lee.

## 1. Preview

```bash
python3 tools/cpk/cpk_init.py start --target inventory-api --preview
```

`start` finds Python code, so it takes the existing-project flow. What it printed: [start-console.txt](output/start-console.txt).
Points to notice there:

- **Knowledge from documents and code.** The rule "stock can never go below zero" cites both the business rules and
  the line `raise OutOfStock(item.sku)` in `src/inventory/stock.py`; the module `stock.py` itself becomes MOD-001.
- **A conflict between the sources.** The rules say the system creates a reorder request; the code only returns a
  flag. The Kit does not pick a side: the conflict goes to `OPEN.md` for the approver.
- **The `.env` file is never a source.** Claude is not allowed to read it, and the one item that pointed at it
  ("Database password") lost that source and became unsourced. The password appears in no file the Kit wrote.
- **Commands only from the repo.** `pytest -q` is kept; `make deploy` is dropped because the repo has no Makefile. A second reading
  finds the same command in `README.md`; the Kit's format and lint checks stay, as the project runs none.

## 2. Apply, with a plan

```bash
python3 tools/cpk/cpk_init.py start --target inventory-api --yes --plan --approver "Sam Lee"
```

| Step | Result | Look at |
|---|---|---|
| Your code | untouched: `git diff` is empty after the run | |
| Knowledge | requirements, constraints and a code map, each item with its quote | [summary](output/kb/summary.md), [requirements](output/kb/requirements.md), [constraints](output/kb/constraints.md), [code map](output/kb/code-map.md) |
| The Kit | rules, roles, agents, gates, hooks, CI: 257 files | [CLAUDE.md](output/CLAUDE.example.md), [roles.yaml](output/dot-claude/roles.yaml), [every file](output/files-created.txt) |
| Your `.gitignore` | your line stays; the Kit's lines are added above it in a marked block | [gitignore.txt](output/gitignore.txt) |
| Plan | 1 milestone: make the code match the documented rules | [PLAN.md](output/PLAN.md) |
| Draft tasks | T001 creates the reorder requests the rules ask for; T002 limits manual adjustments to managers | [T001](output/tasks/T001-create-reorder-requests.md), [T002](output/tasks/T002-manager-only-manual-adjustment.md) |
| Questions | the conflict, who counts as a manager, the unsourced item | [OPEN.md](output/OPEN.md) |

Without `--plan`, an existing project gets the knowledge and the Kit but no plan; run `start --plan` any time later.

## 3. What Sam does next

1. Decide the conflict in [OPEN.md](output/OPEN.md) (should the system create reorder requests?) and record it in
   `DECISIONS.md`; answer who counts as a manager.
2. Approve the knowledge that is right: `python tools/koa/koa.py approve CON-001 REQ-001 REQ-002 MOD-001 --by "Sam Lee"`.
3. Install the package so its tests import it (`pip install -e ".[dev]"`), then `bash gates/run_gates.sh --quick`.
4. Approve T001 and run it: `python tools/orchestrator/run_task.py T001`.
