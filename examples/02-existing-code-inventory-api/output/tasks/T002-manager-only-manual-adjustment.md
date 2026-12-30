---
id: T002
title: Manager-only manual adjustment
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: backend-python
created: 2026-12-30
milestone: M1
contract: COMPACT_V3
---

## Objective
A manual stock adjustment needs a manager and a reason.

## Lifecycle phases
M1: Rules match the documents

## Scope
- Allowed: `src/inventory/`, `tests/`
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: REQ-002 (Manual adjustments by managers only)
- Tried (state/TRIED.md): nothing yet

## Workflow
1. Write tests for manager, non-manager and missing reason
2. Add adjust()

## Deliverables
- branch task/T002

## Acceptance
### Required gates
- GT-BUILD
- GT-SEC
- GT-REVIEW
### Pass conditions
- A non-manager is refused
- An adjustment without a reason is refused

## When needed (authority, rollback, unknowns)
- Who decides: Sam Lee
- Rollback: drop the branch `task/T002`
- Unknowns: Where the manager role is recorded (OPEN.md)
- Depends on: nothing
