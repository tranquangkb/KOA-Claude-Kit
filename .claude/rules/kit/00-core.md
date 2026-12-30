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
