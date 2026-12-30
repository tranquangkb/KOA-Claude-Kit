---
id: T002
title: Booking API
status: draft        # draft | approved | doing | done | dropped. Drafted by Claude; the approver sets approved.
owner: backend-python
created: 2026-12-30
milestone: M1
contract: COMPACT_V3
---

## Objective
A patient books a free slot with name, phone number and reason; a slot cannot be booked twice.

## Lifecycle phases
M1: Book a slot

## Scope
- Allowed: `backend/src/`, `backend/tests/`
- Forbidden: protected paths in `.claude/protected-paths.txt`
- Version: branch from `main`

## Evidence
- Knowledge: REQ-002 (Book a slot)
- CON-001 patient data stays in the clinic
- Tried (state/TRIED.md): nothing yet

## Workflow
1. Write tests for booking and double booking
2. Add the booking endpoint and storage

## Deliverables
- branch task/T002

## Acceptance
### Required gates
- GT-BUILD
- GT-SEC
- GT-REVIEW
### Pass conditions
- Two bookings for one slot: the second is refused
- No patient data in logs

## When needed (authority, rollback, unknowns)
- Who decides: Sam Lee
- Rollback: drop the branch `task/T002`
- Unknowns: none
- Depends on: T001
