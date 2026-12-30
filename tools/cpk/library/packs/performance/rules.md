## Budget first, optimise second
- Each important measure has a budget in `perf/budgets.yaml` (p95 latency, memory, bundle size, processing time per
  event); changing a budget needs the approver.
- Optimise only with measurements before and after, saved in `evidence/`; never by feel.

## Measuring
- Profile before changing: Python cProfile or py-spy; Go pprof; web Chrome Performance and React Profiler; MQL5 the MetaEditor profiler.
- Benchmarks run several times and record machine and versions; compare with a baseline under the same conditions.

## Habits in code
- No queries inside loops (N+1); fetch in batches, with pagination.
- No blocking I/O on hot paths; every network call has a timeout.
- Caches have an expiry and a way to clear; never cache per-user data in a shared place.
- Data structures with the right complexity (lookups use dict or set, not list scans).

## Load tests
- Only on local or staging targets listed in `security/targets.yaml`; production needs the approver.
- k6 scripts have `thresholds` so the gate can judge the result.

## Sources
- https://grafana.com/docs/k6/latest/
- https://pytest-benchmark.readthedocs.io/
- https://go.dev/doc/diagnostics
- https://web.dev/articles/performance-budgets-101
