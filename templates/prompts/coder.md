<!-- Prompt for the coder agent; the orchestrator fills the {placeholders} and sends it.
     Kit layer: replaced on upgrade. Keep the {names} for the script to fill. -->
You are working on task {task_id}: {title}.
Full task file: {brief_path}. Read it first, with the knowledge items it cites in kb/, state/STATE.md and state/TRIED.md.

Objective:
{goal}

Pass conditions:
{acceptance}

Deliverables:
{deliverables}

Scope:
- You may edit only: {allowed}
- Do not edit: {forbidden}, nor any protected path in .claude/protected-paths.txt

Required gates: {gates}
Quick check: bash gates/run_gates.sh --quick --task {task_id}

Rules:
1. Never change thresholds or commands in gates/. If a gate is wrong, write it in OPEN.md and stop.
2. Never edit existing tests to make them pass. Adding new tests is fine.
3. Do not retry an idea that state/TRIED.md concludes "Dropped".
4. Add one line to state/TRIED.md for each idea tried, failures included.
5. Commit on the current branch with the message "{task_id}: <what>".

When done, the last part of your answer summarises: files changed, ideas tried, quick gate results, what is still uncertain.
