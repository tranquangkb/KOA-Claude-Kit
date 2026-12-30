---
id: T002
title: Read line items and the total when an invoice spans several pages
status: doing
owner: coder
created: 2026-12-27
milestone: M1
contract: COMPACT_V3
---

## Objective
The "total" field is right even when the line-item table continues on the next page.

## Lifecycle phases
M1, basic fields

## Scope
- Allowed: `src/invoice_reader/fields/total.py`, `src/invoice_reader/tables.py`, `tests/test_total.py`
- Forbidden: `data/golden/`, `tests/fixtures/`, plus the shared protected paths
- Version: branch from `main`, baseline v0.3.0 (D002)

## Evidence
- Knowledge: REQ-003 (total including VAT)
- Measurement set `data/golden/` (D001)
- Tried: reading the table by fixed coordinates, dropped at F1 0.78

## Workflow
1. Join the table across pages by its column headers.
2. Take the total row from the last page.

## Deliverables
- Branch `task/T002`

## Acceptance
### Required gates
- GT-BUILD
- GT-MEASURE
- GT-REVIEW
### Pass conditions
- Total F1 ≥ 0.93; no field drops more than 0.01

## When needed (authority, rollback, unknowns)
- Who decides: Alex, on the threshold (O002)
- Rollback: drop branch `task/T002`
- Unknowns: O002
