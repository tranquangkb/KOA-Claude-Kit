---
name: write-task-brief
description: Write a new work contract in tasks/ from a request, citing the knowledge items it serves. Use when someone hands over new work or says "create a task".
---

# Write a task brief

1. Read `state/STATE.md`, `OPEN.md`, `state/TRIED.md`, `PLAN.md` and `kb/summary.md` to avoid duplicates.
2. Take the next task number in `tasks/` (T001, T002, ...).
3. Copy [template.md](template.md) to `tasks/T###-<short-name>.md` and fill it in.
4. Fill all 7 COMPACT_V3 fields. Cite knowledge ids (REQ-001, CON-002...) under Evidence. "Required gates" uses only
   names in `gates/gates.yaml`; "Pass conditions" give numbers and thresholds, never vague words.
5. Leave the status `draft`. Only the approver (`.claude/roles.yaml` humans.approver) sets `approved`.
