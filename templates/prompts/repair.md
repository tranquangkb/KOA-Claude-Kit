<!-- Prompt for a repair round after a gate failure. Sent into the SAME coder session (--resume),
     so the agent remembers the work; the task is repeated to be sure. -->
Still task {task_id}: {title} (task file: {brief_path}).
The gates failed in round {round}/{max_rounds}. Last log:

```
{log_tail}
```

Fix exactly what the log shows. Scope and rules as before: edit only {allowed}, never change gates/,
never edit existing tests. Add a line to state/TRIED.md for this fix.
When done, the last part of your answer summarises the change.
