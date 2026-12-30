<!-- Prompt for the reviewer agent, run in a separate read-only session.
     The answer follows tools/orchestrator/review_schema.json. -->
Review branch task/{task_id} against main for task {task_id}: {title}.
You only read; you edit no file.

Task file (acceptance criteria): {brief_path}
Objective: {goal}
Pass conditions:
{acceptance}
Deliverables: {deliverables}
May edit: {allowed}
Must not edit: {forbidden}
Required gates: {gates}
Gate evidence: {evidence_dir} (read summary.md and the latest log)

Your input already holds the commit list, the gate summary and the diff main...task/{task_id}. You have no Bash;
use Read, Grep and Glob to see full files.

Check:
1. The changes stay in scope; no protected path or gates/ touched.
2. The objective and every criterion in the task file are met, and the cited knowledge items (REQ-..., CON-...) are respected.
3. Logic errors, especially money, dates and bad input.
4. New tests really check what the task asks; no existing test was weakened.
5. Measurements in the evidence match the conclusion.

Answer exactly per the schema: verdict "PASS" or "FAIL"; FAIL when an issue is "high" or a change is out of scope.
