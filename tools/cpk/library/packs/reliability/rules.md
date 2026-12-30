## Reliability
- Every network call has a timeout; retry only transient errors, with a cap, exponential backoff and jitter.
- Operations that can repeat (redelivered messages, retries) are idempotent, using idempotency keys.
- Graceful shutdown: on a stop signal, take no new work, finish work in progress, close connections.
- Bounded resources: bounded queues and connection pools; reject early when overloaded.
- Service level objectives (SLOs) and error budgets are recorded in `DECISIONS.md` when the project runs a real service.

## Sources
- https://sre.google/sre-book/service-level-objectives/
- https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
