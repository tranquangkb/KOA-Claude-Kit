# Example 01: a project that has only documents

[English](README.md) · [Tiếng Việt](README.vi.md) · [All examples](../README.md)

A small clinic wants online booking. There is no code yet, only a requirements document and the notes of a kick-off
meeting ([input/docs/](input/docs/)). The approver is Sam Lee.

## 1. Preview

```bash
python3 tools/cpk/cpk_init.py start --target clinic-booking --preview
```

`start` finds no code, so it takes the documents-only flow. It converts the two documents into `kb/sources/`, asks
Claude for knowledge and a tech stack, and writes nothing else. What it printed: [start-console.txt](output/start-console.txt).
Points to notice there:

- **11 items extracted, 10 with a source.** "Online payment" cites a sentence that is not in the requirements, so it
  is marked unsourced. It goes to `OPEN.md` as a question and never into the plan.
- **2 open questions** from the meeting notes (choose a doctor or only a time; which SMS provider).
- **Stack proposed from the knowledge:** Python in `backend/` because patient data must stay in the clinic's own
  database (CON-001), TypeScript + React in `frontend/` because the page must work on a phone (CON-002). Each reason
  cites the knowledge id it rests on.
- **Packs:** token and security by default, plus privacy and accessibility for patient data and a phone page.

To change the stack before applying: `--stack "python:api,typescript-react:web"`.

## 2. Apply

```bash
python3 tools/cpk/cpk_init.py start --target clinic-booking --yes --approver "Sam Lee"
```

It reuses the preview's answers (no second Claude call for them), then:

| Step | Result | Look at |
|---|---|---|
| Knowledge | `kb/knowledge.json` and readable views, every item with its quote and source | [summary](output/kb/summary.md), [requirements](output/kb/requirements.md), [constraints](output/kb/constraints.md), [glossary](output/kb/glossary.md), [decisions](output/kb/decisions-in-sources.md) |
| Starter code | 4 files in `backend/`, 8 in `frontend/`, the project name filled in; each passes its stack's checks | [backend/pyproject.toml](output/backend/pyproject.toml), [core.py](output/backend/src/clinic_booking/core.py), [App.tsx](output/frontend/src/App.tsx) |
| The Kit | rules, roles, agents, gates, hooks, CI: 197 files in all | [CLAUDE.md](output/CLAUDE.example.md), [roles.yaml](output/dot-claude/roles.yaml), [your rules](output/dot-claude/rules/project/00-project.md), [every file](output/files-created.txt) |
| Plan | 2 milestones, which requirement each task covers, what no task covers yet (REQ-006) | [PLAN.md](output/PLAN.md) |
| Draft tasks | T001–T004 in the COMPACT_V3 format, each citing its knowledge ids, status `draft` | [T001](output/tasks/T001-slot-model-and-free-slot-api.md), [T002](output/tasks/T002-booking-api.md), [T003](output/tasks/T003-booking-page.md), [T004](output/tasks/T004-front-desk-day-view.md) |
| Questions | knowledge questions, the unsourced item and the plan's question in one list | [OPEN.md](output/OPEN.md) |

The plan check caught one problem: T004 (owner `frontend-react`) also lists `backend/src/`, which that role may not
edit. The brief stays as Claude wrote it, and the warning is under "Corrected by the script" in `PLAN.md`; the
approver fixes the brief (or splits the task) before approving it.

## 3. What Sam does next

1. Read [kb/summary.md](output/kb/summary.md), answer the four rows in [OPEN.md](output/OPEN.md), approve the
   knowledge that is right: `python tools/koa/koa.py approve REQ-001 REQ-002 REQ-004 CON-001 CON-002 --by "Sam Lee"`.
2. Fix T004's scope, then set `status: approved` in T001.
3. Install the starter's packages (`pip install -e ".[dev]"` in `backend/`, `npm install` in `frontend/`) and run
   `bash gates/run_gates.sh --quick`.
4. `python tools/orchestrator/run_task.py T001`.
