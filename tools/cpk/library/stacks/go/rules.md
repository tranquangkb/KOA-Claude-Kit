## Module structure
- `cmd/<app>/main.go` stays thin: read config, wire dependencies, run. Code lives in `internal/` (the compiler blocks
  imports from outside the module).
- Packages by domain (`internal/order`, `internal/billing`), not by kind (`models`, `utils`).
- Interfaces are declared where they are used, small (1–3 methods); return concrete structs.
- Go forbids import cycles; if you need one, extract a smaller shared package.

## Naming
- `MixedCaps`; package names short, lower case, no underscores; do not repeat the package name (`order.Service`,
  not `order.OrderService`).
- Initialisms keep one case: `ID`, `URL`, `HTTP`; receivers 1–2 letters, consistent.

## Errors and logging
- Always check `err`; wrap with context `fmt.Errorf("read order %d: %w", id, err)`; compare with `errors.Is` and `errors.As`.
- Error strings lower case, no trailing period; no `panic` in libraries.
- Structured logging with `log/slog`.

## Concurrency
- `ctx context.Context` is the first parameter, never stored in a struct; every goroutine has a way to stop
  (ctx or a closed channel).
- Tests run with `-race`.

## Tests
- Table-driven, `_test.go` next to the code; helpers call `t.Helper()`; never sleep to wait, use channels or a fake clock.

## Limits (checked by GT-CLEAN)
- gocyclo ≤ 10 per function; staticcheck clean (including unused functions and variables).

## Avoid
- Mutable globals; `init()` doing I/O; discarding errors with `_ =` without a written reason.

## Sources
- https://go.dev/doc/effective_go
- https://go.dev/wiki/CodeReviewComments
- https://go.dev/doc/modules/layout
- https://staticcheck.dev/
- https://github.com/fzipp/gocyclo
