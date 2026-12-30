# Project rules

<!-- Project layer: your own rules, loaded in every session. The Kit never overwrites this file.
     A rule that must hold 100% needs a hook too (.claude/hooks/block_protected.py); text here is guidance. -->

1. Never edit `data/golden/` or `tests/fixtures/`. They are the answers we measure against.
2. No network calls while testing or measuring. All data is in the repo.
3. A result is "better" only with a measurement in `state/RESULTS/` against the baseline.
