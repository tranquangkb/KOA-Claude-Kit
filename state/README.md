# state/

- `STATE.md`: one-page state, updated at the end of each session.
- `TRIED.md`: every idea tried and its result.
- `RESULTS/`: one file per measurement; never edit an old one.
- `effort.csv`: cost of each run. The orchestrator takes `total_cost_usd` and tokens from the JSON result of
  `claude -p --output-format json`; by hand, see `/usage`. The numbers in the sample file are made up.
- `attempts.txt`: the Stop hook counts repair rounds here; don't edit it.
