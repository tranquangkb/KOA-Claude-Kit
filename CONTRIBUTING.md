# Contributing to KOA Kit for Claude Code

Thanks for helping. Issues and pull requests are welcome in English or Vietnamese.

## How changes reach `main`

Contributors fork the repo and open a pull request; there are no other collaborators. `main` takes changes only
through pull requests that pass CI (the KOA Kit gates). The maintainer reviews and merges them; nobody pushes to `main`.

1. Fork the repo and make your change on a branch of your fork.
2. Run the self-test before and after the change: `python3 tools/cpk/selftest.py`. Add a case for each bug you fix.
3. Open a pull request into `main` with a Conventional Commit title, e.g. `fix(koa): keep quotes from .env out of the cache`.
   The PR template lists what to check.
4. Wait for CI to pass and for a review. On a first pull request, CI waits until the maintainer approves the run.
   Small, focused pull requests are merged faster.
5. A pull request that changes protected paths (rules, gates, hooks, `tools/`, workflows) fails GT-GUARD until the
   maintainer looks at it and adds the label `protected-change-approved`.

Only the maintainer can start `@claude` on issues and pull requests; mentions by others do nothing.

## What to keep in mind

- **Two layers.** The Kit layer (`.claude/rules/kit/`, agents, gates, hooks, `tools/`, CI) is replaced on upgrade; the
  project layer (CLAUDE.md, `.claude/rules/project/`, `roles.yaml`, `kb/`, tasks) is never overwritten. Put shared
  behaviour in the Kit layer and keep project data out of it. See [docs/operations.md](docs/operations.md#two-layers).
- **KOA files shared with KOA-M365-Agent** (listed in `koa-shared.json`: the knowledge standard and checker, the BPMN
  reader, the output standard and templates): make the same change in that repository in a pull request, run
  `python3 tools/koa/check_shared.py --update` in both, and link the two pull requests.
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
