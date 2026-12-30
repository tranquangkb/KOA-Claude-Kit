# Plan

<!-- Project layer: drafted by Claude on 2026-12-30 from kb/ (cpk_init.py start); yours to edit.
     Tasks are drafts until the approver (Sam Lee) sets status: approved in each brief. -->

## Milestones

| Milestone | Goal | Requirements | Exit criteria | Tasks |
|---|---|---|---|---|
| M1 Rules match the documents | Every business rule in the documents is done in code and tested. | REQ-001, REQ-002 | Each rule has a test; GT-KB shows no uncovered must-requirement. | T001, T002 |

## Tasks drafted

| Task | Title | Owner | Milestone | Depends on |
|---|---|---|---|---|
| T001 | Create reorder requests | backend-python | M1 | - |
| T002 | Manager-only manual adjustment | backend-python | M1 | - |

## Requirement coverage

| Requirement | Priority | Milestone | Tasks |
|---|---|---|---|
| REQ-001 Reorder request on low stock | must | M1 | T001 |
| REQ-002 Manual adjustments by managers only | must | M1 | T002 |

## Risks

- No user model exists yet, so T002 may need a user task first.

## Questions for the approver

- none
