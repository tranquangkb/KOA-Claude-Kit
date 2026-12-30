---
name: run-gates
description: Run the project's gates for a task and keep the evidence. Use when a task is done, before opening a PR, or when someone asks whether a task passed its gates.
---

# Run the gates

1. Find the task id (`T###`) from the current branch or the request.
2. Run `bash gates/run_gates.sh --task T### --require <the brief's Required gates, comma-separated>`.
3. The script logs to `evidence/T###/`. Read `evidence/T###/summary.md`.
4. Report as a table: gate, PASS/FAIL/NOT_RUN, measurement, log path.
5. A FAIL: point to the log line that caused it; never change a threshold yourself.
6. Add a line to `state/effort.csv` if missing (task, date, result).
