---
id: T003
title: Booking page
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: frontend-react
created: 2026-12-30
milestone: M1
contract: COMPACT_V3
---

## Objective
A phone-friendly page lists free slots and books one.

## Lifecycle phases
M1: Book a slot

## Scope
- Allowed: `frontend/src/`
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: REQ-001 (See free slots), REQ-002 (Book a slot)
- CON-002 works on a phone
- Tried (state/TRIED.md): nothing yet

## Workflow
1. Write component tests
2. Build the slot list and booking form

## Deliverables
- branch task/T003

## Acceptance
### Required gates
- GT-BUILD
- GT-A11Y
- GT-REVIEW
### Pass conditions
- Usable at 360 px width
- No accessibility errors at WCAG 2.2 AA

## When needed (authority, rollback, unknowns)
- Who decides: Sam Lee
- Rollback: drop the branch `task/T003`
- Unknowns: none
- Depends on: T002
