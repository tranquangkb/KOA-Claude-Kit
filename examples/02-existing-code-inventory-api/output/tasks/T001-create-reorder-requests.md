---
id: T001
title: Create reorder requests
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: backend-python
created: 2026-12-30
milestone: M1
contract: COMPACT_V3
---

## Objective
When take() reports low stock, a reorder request is stored once per item until it is filled.

## Lifecycle phases
M1: Rules match the documents

## Scope
- Allowed: `src/inventory/`, `tests/`
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: REQ-001 (Reorder request on low stock)
- conflict on reorder request in OPEN.md
- Tried (state/TRIED.md): nothing yet

## Workflow
1. Write a failing test for the reorder request
2. Add the request store and call it from take()

## Deliverables
- branch task/T001

## Acceptance
### Required gates
- GT-BUILD
- GT-COVERAGE
- GT-REVIEW
### Pass conditions
- Two low-stock orders create one request, not two

## When needed (authority, rollback, unknowns)
- Who decides: Sam Lee
- Rollback: drop the branch `task/T001`
- Unknowns: none
- Depends on: nothing
