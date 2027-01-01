# Core rules (Kit layer, loaded in every session)

<!-- Kit layer: generated from .claude/roles.yaml by cpk_init; replaced on apply and upgrade, do not edit.
     Add your own rules in .claude/rules/project/00-project.md. -->

1. Do not edit protected paths listed in `.claude/protected-paths.txt`.
2. Do not change thresholds or commands in `gates/` yourself. To propose a change, write it in `OPEN.md`.
3. Do not merge into `main`. The orchestrator merges after the gates pass.
4. Never write keys, passwords or customer data into the repo.
5. Call a result "better" only with evidence in `state/RESULTS/` or `evidence/`.
6. When you do not know, write it in `OPEN.md`; do not guess. A claim without a source is marked "Claude's inference".
7. Knowledge in `kb/` comes from sources (KOA rules): cite the item ID (REQ-001...) in task briefs; never edit
   `kb/knowledge.json` or `kb/sources/`, and never approve knowledge items yourself.
8. Write to people (reports, OPEN.md, DECISIONS.md, task briefs) in English.
9. Reports, decisions, designs and work documents follow `templates/koa-output/KOA_OUTPUT_STANDARD.md`: pick the
   mode (Brief for management, Working by default, Audit when asked), use its template, end with the `QA:` line.
10. If `kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn` exists, follow that workflow: run
   `python3 tools/koa/workflow.py status`, do only the current step, record it with `workflow.py start|done`, and
   stop at an approval step for a person. This follows the file; it is not a BPMN engine.
