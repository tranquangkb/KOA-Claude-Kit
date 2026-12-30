## Logs, metrics, traces
- JSON logs with time, level, module, request id or trace id; one event per line.
- Services have separate `/health` (alive) and `/ready` (ready) endpoints.
- RED metrics for services (rate, errors, duration) and USE for resources; consistent metric names.
- Traces across service boundaries with OpenTelemetry, context passed in headers.
- Alerts on symptoms users see (errors, slowness), not on every machine metric.

## Sources
- https://opentelemetry.io/docs/
- https://sre.google/sre-book/monitoring-distributed-systems/
