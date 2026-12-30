# Decisions

<!-- Only what the approver HAS decided. Claude's proposals go in OPEN.md.
     One row each: id, date, decision, short reason, who decided. Never delete a row;
     a changed decision gets a new row saying "replaces D###". -->

| Id | Date | Decision | Reason | Decided by |
|---|---|---|---|---|
| D001 | 2026-12-20 | Measure accuracy on `data/golden/` (120 invoices) | The set has answers checked by a person | Alex |
| D002 | 2026-12-22 | The baseline is v0.3.0, F1 of the "total" field = 0.91 | Latest stable version | Alex |
| D003 | 2026-12-27 | At most 3 repair rounds when a gate fails | Keeps agents from looping | Alex |
