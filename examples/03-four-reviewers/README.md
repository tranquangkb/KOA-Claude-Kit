# Example 03: four reviewers

[Tiếng Việt](README.vi.md)

The general reviewer reads a change once, for everything. This example gives a project four reviewers, each with one
concern and a checklist: **tests**, **architecture**, **security** and **data isolation**. It is configuration only;
nothing in the Kit's code knows these roles. The checklists are general rules taken from a real project.

| File | What it is |
|---|---|
| `roles-part.json` | the four roles for `.claude/roles.yaml` (model, effort, what each looks at) |
| `review/common.md` | how every reviewer works: try to break each rule, severity, what goes to a person |
| `review/tests.md`, `architecture.md`, `security.md`, `isolation.md` | the checklists; the project adapts them |
| `add.py` | merges the roles and copies the checklists; what the project has stays |
| `workflow.bpmn` | the delivery workflow with these reviewers, drawn for a Python project |

## Use it

```bash
python3 <Kit>/examples/03-four-reviewers/add.py --target .          # shows the change
python3 <Kit>/examples/03-four-reviewers/add.py --target . --yes    # writes it
python3 tools/cpk/cpk_init.py apply --target .                      # makes the agent files
```

Then adapt `.claude/review/*.md`, first of all `isolation.md`: what is one owner of data in your project?

- The general `reviewer` becomes the tests reviewer, on Sonnet; the other three use Opus.
- `app-security-reviewer` reviews every task, so `security_review` (only for sensitive files) is turned off. Leave it
  on and drop `app-security-reviewer` if that is enough for you.
- The security reviewer reads `.claude/rules/kit/pack-security.md`; without the `security` pack, take that out of its focus.
- `.claude/` is protected: a person commits the change.

## The workflow

![coder, tester, three gates, four reviewers, CI, the approver](workflow.png)

**This step is needed when the project has a delivery workflow**: the drawing decides who runs, so a reviewer that is not
drawn does not review. `workflow.bpmn` is for reading. Gates and CI jobs differ per project, so let the Kit draw yours
from its own roles:

```bash
python3 tools/delivery/delivery_flow.py show-template review-board > my.bpmn   # edit it in bpmn.io if you like
python3 tools/delivery/delivery_flow.py check my.bpmn
python3 tools/delivery/delivery_flow.py import my.bpmn --by "Name"             # a person, at a terminal
```

The reviewers run one after another and the first FAIL stops the task, so a bad change does not pay for all four.

## What it found and cost

One measurement, with real Claude sessions: a small change (one Python file, its tests, one decision record) with five
planted defects: a value in a log, a write moved out of its transaction, a wrong constant, a loosened test, and a
document that says the opposite of the code. Each of the four reviewers found all five. They cost 1.86 USD together
(0.25, 0.54, 0.57 and 0.50) and took under a minute each.

So on a small change one reviewer may do, and four mostly repeat each other. Keep the ones whose concern your project
really has, or give a reviewer `when` so that only its files call it ([Add a reviewer](../../docs/configuration.md#add-a-reviewer)).
