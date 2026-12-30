# Setup questions (when the documents and the code do not answer them)

Ask one at a time. Each question carries Claude's suggestion from the repo: "I see ..., so I suggest ... Right?"

1. **Name and goal:** what the project does, for whom, what it delivers (2-3 lines for CLAUDE.md).
2. **Type:** code (tests, worktrees, merges) or doc (documents, processes, slides; gates are checklists)?
3. **Tech stack:** start detects stacks from marker files (pyproject, package.json, go.mod, pom.xml, *.tf, Dockerfile,
   *.mq5, documents) or proposes one from the knowledge. Read the list to the user: right and complete, which folder each?
   The library is data (`python tools/cpk/cpk_init.py library`); for an unknown language init creates a skeleton in
   `.cpk/stacks/` and the skill /cpk-stack drafts rules from official sources.
3b. **Roles per stack:** each stack has a default agent role (backend-python, frontend-react, infra, ea-mql5,
   docs-writer and docs-checker...). Keep or rename, which folders each may edit, which model (sonnet for routine work,
   opus for review or hard work). There is always a read-only reviewer; code projects also get a tester.
3c. **Quality packs:** token and security (default for code), performance, pentest, license, accessibility,
   observability, reliability, privacy. Pentest needs `security/targets.yaml`; production always needs the approver each time.
3d. **People:** who approves (GT-HUMAN, knowledge, task briefs), who merges into main (orchestrator or a person), who gets reports.
3e. **Protected paths:** folders agents must not edit: golden data, raw data, approved versions, source documents.
   The Kit always adds `gates/`, `.claude/`, `tools/`, `.github/workflows/`, `kb/knowledge.json`, `kb/sources/`.
4. **Check commands:** code: build and test. Doc: checks (BPMN lint, spelling, broken links) or a checklist.
5. **Measuring (code):** measure command and main metric; the current baseline and who sets it.
6. **Project bans:** things never to do (e.g. for a trading EA: never change the lot size, no pending orders).
   A ban that must hold 100% goes into the hook `block_protected.py` too.
7. **Approval and delivery:** who receives the output; which steps need the approver beyond the defaults.
8. **Unattended runs:** use the orchestrator (`tools/orchestrator/run_task.py`)? How many agents in parallel,
   budget per run and per task.

Then summarise in one table: question, answer, file it goes to. Wait for the user's "ok" before applying.
