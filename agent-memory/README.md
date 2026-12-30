# agent-memory/

Only the orchestrator writes here. Agents read it to learn from earlier runs.
Kept at the repo root (not in `.claude/`) so writes don't ask for permission each time.

One file per role, one lesson per line with date and task:
- `coder.md`, `tester.md`, `reviewer.md`
