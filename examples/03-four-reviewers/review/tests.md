# Tests

- Every test the brief asks for exists, with the same inputs and expected values, or the change says why not.
- Each rule of the brief has a test that fails when the rule is broken. An expectation that accepts several answers
  (404 or 422) proves neither.
- No existing test was removed, skipped or loosened to make the change pass.
- Tests give the same result every time: fixed clock, seeded randomness, no network, no dependence on test order or on
  paths of one machine.
- Look in the code, not only in the tests, for inputs that no test covers and that break a rule of the brief.
- Work that grows faster than its input.
- Text about the change (docs, decision records, API description) says what the code does.
