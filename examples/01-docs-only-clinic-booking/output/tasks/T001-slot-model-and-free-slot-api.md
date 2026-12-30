---
id: T001
title: Slot model and free-slot API
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: backend-python
created: 2026-12-30
milestone: M1
contract: COMPACT_V3
---

## Objective
An API returns free 20-minute slots per doctor for the next 14 days.

## Lifecycle phases
M1: Book a slot

## Scope
- Allowed: `backend/src/`, `backend/tests/`
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: REQ-001 (See free slots)
- TERM-001 slot length
- Tried (state/TRIED.md): nothing yet

## Workflow
1. Write tests for slot generation, including the 14-day limit
2. Add the slot model and the free-slot endpoint

## Deliverables
- branch task/T001
- API description in backend/README.md

## Acceptance
### Required gates
- GT-BUILD
- GT-CLEAN
- GT-COVERAGE
- GT-SEC
- GT-REVIEW
### Pass conditions
- Tests cover day boundaries and fully booked days
- Coverage of the slot module at least 80%

## When needed (authority, rollback, unknowns)
- Who decides: Sam Lee
- Rollback: drop the branch `task/T001`
- Unknowns: Whether patients choose a doctor (open question)
- Depends on: nothing
