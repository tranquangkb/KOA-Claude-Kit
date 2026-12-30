## Module structure
- `src/<package>/` layout, tests in `tests/` with the same structure.
- Layers: `domain/` (pure logic, no I/O) ← `services/` ← `adapters/` (DB, HTTP, files) ← `entrypoints/` (CLI, API).
  Enforce the direction with an import-linter `layers` contract (example below); GT-CLEAN runs `lint-imports`.
- `__init__.py` declares only the public API; no `from x import *` (F403).

## Naming (PEP 8)
- Modules, functions, variables `snake_case`; classes `CapWords`; constants `UPPER_CASE`; internals start with `_`.
- Functions returning bool start with `is_`, `has_`, `can_`.

## Types and data
- Public functions have type hints; structured data uses `dataclass(frozen=True)`, or Pydantic at the edges.
- Money and exact measures use `Decimal` or integers of the smallest unit, never `float`.

## Errors and logging
- Catch specific exceptions; no bare `except:` (E722), no `except Exception: pass` (BLE001, S110).
- Project exceptions inherit one base class; re-raise with `raise NewError(...) from e`.
- `logger = logging.getLogger(__name__)`; no `print` for logging (T201).

## Tests
- pytest; fixtures in `conftest.py`; `@pytest.mark.parametrize` instead of loops.
- No real network calls; mock at the adapter boundary.

## Limits (checked by GT-CLEAN)
- Complexity ≤ 10 (C901), parameters ≤ 5 (PLR0913), branches ≤ 12 (PLR0912), statements ≤ 50 (PLR0915), returns ≤ 6 (PLR0911).
- Dead code: vulture at confidence ≥ 80 must be clean.

## Avoid
- Mutable default arguments (B006), mutable globals, `eval`, `exec`, `subprocess(..., shell=True)` with outside input.

## Example configuration (`pyproject.toml`)
```toml
[tool.ruff.lint]
select = ["E", "F", "W", "I", "N", "B", "UP", "SIM", "C90", "PL", "RUF", "T20", "BLE", "S"]
[tool.ruff.lint.mccabe]
max-complexity = 10
[tool.importlinter]
root_package = "pkg"
[[tool.importlinter.contracts]]
name = "Layers"
type = "layers"
layers = ["pkg.entrypoints", "pkg.adapters", "pkg.services", "pkg.domain"]
```

## Sources
- https://peps.python.org/pep-0008/
- https://docs.astral.sh/ruff/rules/
- https://import-linter.readthedocs.io/
- https://github.com/jendrikseipp/vulture
- https://docs.pytest.org/
