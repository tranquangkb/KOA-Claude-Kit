# Clean, maintainable code (every language)

<!-- Base rules. Each stack's rules make these concrete and may be stricter. Gate GT-CLEAN checks what can be measured. -->

## Modules and dependencies
- One module, one responsibility; the name says what it does. No vague `utils`, `helpers`, `common`.
- Dependencies point one way: interface (API, CLI, UI) → domain → infrastructure (DB, network, files) through
  interfaces. Domain code does not import infrastructure.
- No import cycles. Other modules use only the public part (index, `__init__`, package API), never the internals.
- Configuration is read in one place (environment or a config file) and passed in; never read config all over the code.

## Functions and size
- A function does one thing: complexity ≤ 10, ≤ 50 lines, ≤ 4 parameters (more: group them in an object), nesting ≤ 3.
- Files ≤ 400 lines; beyond that, split by responsibility.
- The same code of 10+ lines appearing twice becomes one shared function.
- Delete dead code, commented-out code and unused parameters; git keeps the history.

## Naming
- Names say intent and unit: `timeout_ms`, `max_retries`, `is_expired`; no home-made abbreviations, no `data2`, `tmp`.
- No magic numbers: named constants or configuration.

## Errors and logging
- Never swallow errors: handle each one, re-raise it with context, or log it and stop on purpose.
- Validate data at the edges (user input, APIs, files); inside, trust validated data.
- Structured logs at the right level (debug, info, warning, error); never log keys, passwords or personal data.

## Tests
- Every behaviour change has a test; a bug fix first gets a test that reproduces the bug.
- Tests read like a specification: the name says the behaviour; arrange, act, assert; no dependence on run order,
  the system clock or the real network.
- Never edit or delete existing tests to pass a gate; if one must change, write why in `OPEN.md`.

## Changes
- Small diffs with one purpose; structural changes separate from behaviour changes.
- A new library dependency: write the reason in `OPEN.md` for the approver.
- Comments explain why, not what the code already says.

## Sources
- https://google.github.io/eng-practices/review/reviewer/looking-for.html
- https://martinfowler.com/bliki/CodeSmell.html
