---
id: T004
title: Front desk day view
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: frontend-react
created: 2026-12-30
milestone: M1
contract: COMPACT_V3
---

## Objective
One screen shows all appointments for a chosen day.

## Lifecycle phases
M1: Book a slot

## Scope
- Allowed: `frontend/src/`, `backend/src/`
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: REQ-004 (Front desk day view)
- Tried (state/TRIED.md): nothing yet

## Workflow
1. Add the day endpoint
2. Build the day view

## Deliverables
- branch task/T004

## Acceptance
### Required gates
- GT-BUILD
- GT-REVIEW
### Pass conditions
- A day with 30 appointments fits one screen on the desk tablet

## When needed (authority, rollback, unknowns)
- Who decides: Sam Lee
- Rollback: drop the branch `task/T004`
- Unknowns: none
- Depends on: T002
