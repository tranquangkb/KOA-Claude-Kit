---
id: T001
title: Read several date formats on invoices
status: doing
owner: coder
created: 2026-12-24
milestone: M1
contract: COMPACT_V3
---

## Objective
The "date" field reads 29/12/2026, 2026-12-29, 29 Th12 2026 and Dec 29, 2026 correctly.

## Lifecycle phases
M1, basic fields

## Scope
- Allowed: `src/invoice_reader/fields/date.py`, `tests/test_date.py`
- Forbidden: `data/golden/`, `tests/fixtures/`, plus the shared protected paths
- Version: branch from `main`, baseline v0.3.0 (D002)

## Evidence
- Knowledge: REQ-002 (invoice date: the issue date, not the payment date)
- Measurement set `data/golden/` (D001)
- Tried: regex for every format, dropped at F1 0.84

## Workflow
1. Write tests for the 4 date formats.
2. Use `dateparser` with DMY date order.
3. Run the quick gates, then the full gates.

## Deliverables
- Branch `task/T001`, measurement in `state/RESULTS/`

## Acceptance
### Required gates
- GT-BUILD
- GT-MEASURE
- GT-REVIEW
### Pass conditions
- Date F1 ≥ 0.90; no field drops more than 0.01 against baseline v0.3.0

## When needed (authority, rollback, unknowns)
- Who decides: Alex sets a new baseline if the result is better
- Rollback: drop branch `task/T001`
- Unknowns: none
