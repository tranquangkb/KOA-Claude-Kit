# templates/

Templates for people and for Copilot to fill in (Copilot does not read `.claude/`).
Templates Claude fills itself live next to the skill, e.g. `.claude/skills/write-task-brief/template.md`.

| File | Use when |
|---|---|
| `task-brief.md` | Handing work to a person or another tool without the skill |
| `copilot-spec.md` | Handing part of the work to Microsoft 365 Copilot or GitHub Copilot |
| `handoff.md` | Handing over between sessions, agents, or to another person |
| `prompts/` | Prompts the orchestrator fills for the coder, repair rounds and reviewers (Kit layer) |
