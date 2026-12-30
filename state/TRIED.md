# Tried

<!-- One row per idea tried, failures included, so later agents don't repeat it.
     Give results as numbers and point to the evidence. -->

| Date | Task | Idea tried | Result | Evidence | Conclusion |
|---|---|---|---|---|---|
| 2026-12-24 | T001 | Regex for every date format | Date F1 0.84 | evidence/T001/run-1.log | Dropped: too many edge cases |
| 2026-12-26 | T001 | `dateparser` with the vi locale | Date F1 0.93 | evidence/T001/run-3.log | Kept |
| 2026-12-28 | T002 | Read the table by fixed coordinates | Total F1 0.78 | evidence/T002/run-1.log | Dropped: breaks on other layouts |
