---
id: T003
title: Split VAT per line item
status: approved
owner: coder
created: 2026-12-29
milestone: M2
contract: COMPACT_V3
---

## Objective
Export a VAT column for each line item in the CSV.

## Lifecycle phases
M2, extended fields

## Scope
- Allowed: `src/invoice_reader/fields/vat.py`, `src/invoice_reader/export.py`, `tests/test_vat.py`
- Forbidden: `data/golden/`, `tests/fixtures/`, plus the shared protected paths
- Version: branch from `main` after T001 is merged

## Evidence
- Knowledge: REQ-004 (VAT)
- Per-line VAT answers must be added to `data/golden/` (Alex approves)
- Tried: nothing yet

## Workflow
1. Read VAT from the line-item table's column.
2. Add the column to the exported CSV.

## Deliverables
- Branch `task/T003`, a sample CSV with the VAT column

## Acceptance
### Required gates
- GT-BUILD
- GT-MEASURE
- GT-REVIEW
### Pass conditions
- Per-line VAT F1 ≥ 0.90

## When needed (authority, rollback, unknowns)
- Who decides: Alex, on adding answers to the measurement set
- Rollback: drop branch `task/T003`
- Unknowns: there is no per-line VAT measurement set yet
