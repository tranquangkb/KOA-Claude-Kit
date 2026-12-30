# Protected paths

<!-- Project layer. The list the hooks enforce is .claude/protected-paths.txt; this table explains why. -->

| Path | Reason |
|---|---|
| `data/golden/**` | Answers used to measure accuracy |
| `tests/fixtures/**` | Fixed test data |
| `gates/**` | Gate thresholds are the approver's decision |
| `.claude/**`, `tools/**`, `templates/prompts/**`, `CLAUDE.md` | Rules, roles, hooks and the scripts that check the work |
| `.github/workflows/**` | CI |
| `kb/knowledge.json`, `kb/sources/**` | Knowledge is approved by the approver only |
| `DECISIONS.md` | New rows only once the approver has decided |
