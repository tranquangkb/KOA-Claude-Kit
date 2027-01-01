# Changelog

All notable changes to KOA Kit for Claude Code. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/). `KIT_VERSION` in `tools/cpk/cpk_init.py` is the
version a project records when it installs or upgrades the Kit.

## [Unreleased]

### Added
- CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md, issue templates and a pull request template.
- Badges for CI, license and version at the top of the README.
- Docs: protect `main` so it takes changes only through pull requests that pass CI.
- Live progress page, `python3 tools/status/serve.py` (http://127.0.0.1:8765): a task board in four columns (not
  started, running, blocked, done), a BPMN-style workflow diagram of each task (lanes by role, gateways for
  gate, CI and review results, repair loops, steps still to come) and of each agent run, drawn as SVG from the logs;
  each task's step history, a summary of each sub-agent or orchestrator run (result,
  files changed, commands, tests, gates, errors, time, tokens) with its steps and the full answer folded, gate runs with each command's tool, version, exit code, time, counts and findings, and GitHub Actions runs
  with jobs, steps, times, annotations and artifacts, read with `gh api` (GET only). `run_gates.sh` logs each command's
  exit code and time. A Gates page lists every gate in run order, then the orchestrator's, with when it runs, the CI
  job that runs it, its commands per stack, the files it writes and its KOA gate, and the CI jobs of ci.yml with their
  gates, steps and artifacts, all read from gates/run_gates.sh, gates.yaml and ci.yml; each gate run and CI run shows
  every gate, with "not run" and the reason for the ones that did not run. A left menu that folds to
  icons (on a phone it opens over the page), a Back button, a search box, light and dark themes (the system decides
  until you pick one), refresh every 5 seconds. The hook `.claude/hooks/log_agent.py` and the
  orchestrator record agent runs in `.cpk/live/` (ignored by git). No model is called, so it costs no tokens. Secrets
  are hidden before anything is stored or shown; the server listens on 127.0.0.1 only and is read-only; `--lan`
  needs an access key. The static page still works.

### Security
- `.github/workflows/claude.yml` starts Claude only for the logins in the repository variable `CLAUDE_ALLOWED_USERS`,
  or the repo owner's account when it is not set; before, any `@claude` comment on a public repo could start a run
  that writes to the repo and uses the owner's Claude plan.

### Changed
- GT-GUARD lets a pull request change protected paths only when it carries the label `protected-change-approved`,
  which only people with write access can add; CI runs again when the label changes.

## [0.7.0] - 2026-12-30

First public release.

### Added
- `cpk_init.py start`: one AI-guided setup with two flows. Documents only: knowledge, stack proposal, offline starter
  code, Kit, plan. Existing code and documents: knowledge from both, stack detected from the code, Kit, plan with `--plan`.
- KOA built in (`tools/koa/`): knowledge items with stable ids and quoted sources, approval by a person, gate GT-KB.
- Kit layer and project layer: `upgrade` replaces the Kit layer and never overwrites project files.
- 9 tech stacks with rules, checks and starter code; 9 quality packs; 17 gates; generated CI and pre-commit.
- Model per role: profiles save, balanced and quality at setup (`--models`), confirmed by the approver;
  `cpk_init.py models` to view or change them.
- Agent audit: `cpk_init.py audit`, and the orchestrator every `token.audit_every_runs` runs (default 20). Cost, rounds,
  first-try pass rate and errors per role, failing gates, context size; suggestions go to OPEN.md and change nothing.
- Two worked examples in `examples/` with every file the Kit wrote and an offline replay script.
- English docs with Vietnamese versions; Apache 2.0 license.

### Fixed
- Starter test files are stored as `.tmpl`, so pytest, `node --test` and vitest in a project no longer collect the
  library's template copies.
- `.gitignore` ignores only the root `status/`, not `tools/status/`.
- semgrep and bandit skip the Kit's own folders; pip-audit reports nothing to audit when a project has no Python
  project file; a failing gate prints its last lines in the CI log.
- Dependabot waits 7 days before proposing a new action version.

[Unreleased]: https://github.com/tranquangkb/KOA-Claude-Kit/compare/V0.7.0...HEAD
[0.7.0]: https://github.com/tranquangkb/KOA-Claude-Kit/releases/tag/V0.7.0
