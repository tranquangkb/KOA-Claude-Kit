# Orchestrator

Coordinates the multi-agent coding layer: one worktree per task, gates per branch, sequential merge into `main`
after the full test run. Works without GitHub's merge queue (which needs an organisation repo).

## Run
```
python tools/orchestrator/run_task.py T001            # one task
python tools/orchestrator/run_task.py T001 --resume   # after a crash
python tools/orchestrator/run_queue.py run            # all approved tasks, in the order of their dependencies
```

## Steps
1. Read `tasks/T###-*.md` and check GT-IN: status `approved` or `doing`, the 7 COMPACT_V3 fields (English or
   Vietnamese headings).
2. Create the worktree `../wt-T###` on branch `task/T###`.
3. Fill `templates/prompts/coder.md` (objective, scope, protected paths, gates) and call
   `claude -p --output-format json --agent <role>` with tools declared up front (`--allowedTools`) and, on macOS,
   Linux and WSL2, a per-role sandbox.
4. Run the gates. On failure send `templates/prompts/repair.md` with the log into the **same session**
   (`--resume <session_id>`), repeating the task file. At most 3 rounds, then write `OPEN.md` and stop.
5. Gates pass: commit the evidence on the branch.
6. Call the `reviewer` agent in a new read-only session (no Bash, no Edit, `--permission-mode dontAsk`) with the task
   file, criteria, gate evidence and the diff as input. The reviewer answers JSON per `review_schema.json`
   (`--json-schema`), saved in `evidence/T###/review.json`. Unreadable or FAIL: stop and write `OPEN.md`.
   With the security pack on and sensitive files changed, `security-reviewer` runs too.
   Reviewers declared in `.claude/roles.yaml` (`review`: focus, when) run after the general one when the change touches
   their files; see [Add a reviewer](../../docs/configuration.md#add-a-reviewer).
7. Review PASS: rebase onto `main`, run all gates again when `main` had moved, check every required gate PASSed for this commit, then
   `git merge --ff-only --autostash`. A task that requires GT-HUMAN waits for the approver.
With a delivery workflow (`.claude/delivery/WORKFLOW.bpmn`, copied to `evidence/T###/workflow.bpmn` when the task
starts), steps 3, 4 and 6 follow the drawing: the writing agents run one after another, or one parallel split runs
its branches in worktrees `../wt-T###-partN` (branch `task/T###-partN`, at most `max_parallel` at once, each limited
to its `koa:scope`) and merges them back (a conflict stops the task and keeps the branches); a failed gate is
repaired by the agent its fail path points at; the drawn read-only agents review; a drawn approval waits for the
approver. See [docs/delivery-workflow.md](../../docs/delivery-workflow.md).

8. Each Claude call records cost in `state/effort.csv` and details (errors, refused commands, summary)
   in `evidence/T###/claude-runs.jsonl`. State is in `state.json`.

## Errors in unattended runs
- The usage limit of the account: wait for the reset named in the message (30 minutes when it names none), then go on.
- No JSON from Claude or an API error: retried once after `RETRY_WAIT` seconds (default 30), then stop.
- Out of turns (`--max-turns`) or budget (`--max-budget-usd`): counts as a round, continues in the same session.
- Commands outside the allowed list are refused, not hung; see `denials` in `claude-runs.jsonl` to extend the list.
- The agent changed files but the hook never ran (old Claude Code, settings not loaded): stop, never merge.

## Try it without spending
Point `CLAUDE_BIN` to a fake script that prints JSON to test the flow (pass, review FAIL, bad JSON) before a real run.

`claude -p` uses the Claude account signed in on this machine. Using the Python Agent SDK instead needs an API key.
