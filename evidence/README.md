# evidence/

One folder per task, `evidence/T###/`, written by `gates/run_gates.sh`:
- `<time>.log`: log of each gate run, secrets hidden, long output shortened
- `summary.md`: PASS/FAIL per gate per run
- `measure.json`: GT-MEASURE's measurement
- `review.json`: the reviewer agent's verdict

Don't edit by hand. Never delete the log of a failed run; it is evidence for `state/TRIED.md`.
