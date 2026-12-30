# Contributing to KOA Kit for Claude Code

Thanks for helping. Issues and pull requests are welcome in English or Vietnamese.

## How changes reach `main`

`main` takes changes only through pull requests. Every pull request must pass CI (the KOA Kit gates) before it is
merged, and the maintainer merges it. Do not push to `main` directly.

1. Fork the repo (or create a branch if you have write access) and make your change on a branch.
2. Run the self-test before and after the change: `python3 tools/cpk/selftest.py`. Add a case for each bug you fix.
3. Open a pull request into `main` with a Conventional Commit title, e.g. `fix(koa): keep quotes from .env out of the cache`.
   The PR template lists what to check.
4. Wait for CI to pass and for a review. Small, focused pull requests are merged faster.

## What to keep in mind

- **Two layers.** The Kit layer (`.claude/rules/kit/`, agents, gates, hooks, `tools/`, CI) is replaced on upgrade; the
  project layer (CLAUDE.md, `.claude/rules/project/`, `roles.yaml`, `kb/`, tasks) is never overwritten. Put shared
  behaviour in the Kit layer and keep project data out of it. See [docs/operations.md](docs/operations.md#two-layers).
- **New stacks:** draft them with `/cpk-stack`, from official sources, with starter code that passes the stack's checks.
  Store starter test files as `.tmpl` so test runners skip the library copy.
- **Docs in two languages:** user-facing text is English; keep the Vietnamese pages in `docs/vi/` and `README.vi.md`
  in step with the English ones.
- **No personal data:** no names, emails, keys or internal paths in the Kit layer, examples or tests. The sample
  project at the repo root (invoice-reader, approver "Alex") is made up.
- **Safety rules stay strict.** Changes that loosen hooks, the sandbox, role scopes or the confirmation steps need a
  reason in the PR description and a self-test case.

## Reporting security problems

Please do not open a public issue for a vulnerability. See [SECURITY.md](SECURITY.md).

## Code of conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
