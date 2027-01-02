# Examples

[English](README.md) · [Tiếng Việt](README.vi.md)

Two projects run through `cpk_init.py start`, with the files the Kit wrote. Read them to see what you will get, or
replay them on your machine.

| Example | You have | Shows |
|---|---|---|
| [01 Clinic booking](01-docs-only-clinic-booking/README.md) | two documents, no code | knowledge with sources, an item dropped for having no source, a stack chosen from the knowledge, starter code for Python and React, a plan and four draft tasks, a task path the owner may not edit flagged |
| [02 Inventory API](02-existing-code-inventory-api/README.md) | Python code, tests and one document | knowledge from code and documents, a conflict between them, a `.env` file never read, a command that does not exist dropped, your files untouched, a plan with `--plan` |
| [03 Four reviewers](03-four-reviewers/README.md) | a project that has the Kit | reviewers for tests, architecture, security and data isolation added by configuration alone, and the BPMN workflow that draws them |

Examples 01 and 02 hold:
- `input/`: the project before the Kit.
- `claude-answers/`: Claude's answers, written by hand for the example in the exact shape Claude must return. The
  Kit's scripts checked them like any real answer; nothing else in the output was written by hand.
- `output/`: the main files the Kit wrote, the full console output (`start-console.txt`) and the list of every file
  created (`files-created.txt`). `CLAUDE.md` is saved as `CLAUDE.example.md` and `.claude/` as `dot-claude/`, so
  Claude Code does not load them as rules while you work on the Kit itself.

## Replay an example

No network, no cost: the replay uses the recorded answers in place of Claude.

```bash
bash examples/replay.sh 01-docs-only-clinic-booking /tmp/try
bash examples/replay.sh 02-existing-code-inventory-api /tmp/try2
```

To run the same with the real Claude, copy an `input/` folder somewhere, `git init` it, and run
`python3 tools/cpk/cpk_init.py start --target <folder> --preview`. Claude's answers will differ in wording.
