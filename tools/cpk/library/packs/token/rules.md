## Keep the context small
- Wide searches (many folders, many names) go to an Explore subagent; take only its conclusion; never read whole folders
  into the main session.
- Read only the part you need (by line range or grep first), not whole large files, logs or data.
- When running tests and builds, look only at the failures (`-q`, `--tb=short`, grep); the setting `bashOutputMaxChars`
  cuts very long output.
- Plan long multi-step work first; when switching to another task, `/clear` instead of dragging the old context along.
- One-off instructions go in a skill, not in CLAUDE.md; CLAUDE.md and always-loaded rules have a cap that GT-CONTEXT checks.

## Compacting
- When compacting, keep: the current task, its acceptance conditions, files changed, the last gate failure, open items.
  Drop long logs and file contents already read.

## Sources
- https://code.claude.com/docs/en/costs
- https://code.claude.com/docs/en/sub-agents
