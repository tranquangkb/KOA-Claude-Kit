# Configuration: stacks, packs, roles, gates, CI, documents

Reference for changing `.claude/roles.yaml`, adding a stack, reading gate results.
Start here: [README](../README.md). [Tiếng Việt](vi/cau-hinh.md)

## Tech stacks, quality packs and roles

The library is data: each stack is `tools/cpk/library/stacks/<id>/` (`stack.yaml`, `rules.md`, optional `scaffold/`),
each pack `tools/cpk/library/packs/<id>/`. Search order: `<project>/.cpk/` > `$CPK_LIBRARY` > `~/.cpk/` > the Kit's library.

- **Stacks (9), all with starter code:** python, typescript-react, node, go, java, terraform, docker, mql5, docs.
- **Packs (9):** token, security (default for code), performance, pentest, license, accessibility, observability,
  reliability, privacy.
- **Code rules:** `.claude/rules/kit/15-clean-code.md` for every language, `kit/stack-<id>.md` per stack (loaded only
  when working on that stack's files), `kit/pack-<id>.md` per pack. Your additions go in
  `.claude/rules/project/stack-<id>.md` (same `paths:` header).
- **Starter code:** the smallest project that passes the stack's checks (one module, one test), with the project name
  filled in. `stack.yaml` → `starter.next` lists the commands to run after it (e.g. `npm install`); `starter.generator`
  is the official generator used only with `--generator`.

### roles.yaml

`.claude/roles.yaml` is the single source (JSON syntax so no YAML library is needed; with PyYAML, plain YAML works):

| Key | Content |
|---|---|
| `project` | name, type, measure command, `lang` (language for people) |
| `stack` | stacks, root folder, file globs, commands for GT-BUILD, GT-CLEAN, coverage |
| `packs` | packs turned on |
| `agents` | roles: `write` (may edit), `tools`, `allow` (exact Bash commands), `model`, `effort`, `max_turns`, `job` (instructions of a writing role), `own_file` (the project wrote the agent file; the Kit does not generate it), `review` ([Add a reviewer](#add-a-reviewer)) |
| `token` | token and cost caps ([Tokens and cost](operations.md#tokens-and-cost)) |
| `sandbox` | `enabled`, `allowed_domains` |
| `project.known_findings` | `base`: a GT-CLEAN or GT-SEC check that fails is run again on the commit the branch started from, and only new findings fail the gate (`tools/cpk/known.py`). `init` sets it when the project has code already. Compared: ruff, vulture, jscpd, semgrep, bandit. Secrets and vulnerable packages always fail. Left out: every finding fails |
| `project.coverage_when` | `task`: GT-COVERAGE runs when a brief requires it, with `--only GT-COVERAGE`, and in the CI the Kit generates. `init` sets it when the project has code already, because it runs all tests again. Left out: every full run |
| `security_review` | `enabled`, `agent`, `triggers` (sensitive file patterns) |
| `shared_write`, `enforce`, `humans` | files every role may edit; hook mode; approver, merger, report recipient |
| `models` | model profile and whether the approver confirmed it ([Model per role](operations.md#model-per-role)) |
| `custom_gates` | gates the project adds itself: `name`, `what`, `run` (`stack`, `command`), `when` (every, full, task), `ci`, `ci_install` (pinned `pip` or `npm` packages); written by [propose.py](delivery-workflow.md#an-agent-review-and-one-pull-request), generated into `gates/` and CI |

Run `apply` after a change (for models, `cpk_init.py models` does both). Examples: switch the tester's model to sonnet, allow one more command for a role, add a
folder a role may edit, turn off the sandbox.

### Add a reviewer

Every task gets the general `reviewer`, and sensitive files call `security-reviewer`. To look at one concern in depth
(architecture, tests, data isolation...), add a role to `agents` in `.claude/roles.yaml`, then run `apply`:

```json
{"name": "arch-reviewer", "read_only": true, "model": "sonnet", "keep_model": true,
 "review": {"focus": "Module boundaries: src/core never imports src/web. ADRs match the code.",
            "when": ["src/**", "docs/adr/**"]}}
```

- `focus` (required): what it checks first. It is added to the agent file and to the review prompt.
- **With a delivery workflow, also draw it**: the drawing decides who reviews, and a reviewer that is only in
  `roles.yaml` does not run (`apply` warns). `delivery_flow.py show-template review-board` draws them all.
- `when`: file patterns; the orchestrator calls it only when a changed file matches one. Leave it out to review every
  task. A reviewer that was not called is named in the output and in `state.json` (`reviewers_not_called`).
- `model`: each reviewer has its own. `keep_model` keeps it when a [model profile](operations.md#model-per-role) is applied;
  without it the role follows the profile's reviewer model.
- `reviewer` itself may have a `focus` too, but no `when`. `security-reviewer` keeps its own `security_review.triggers`.
- Reviewers run one after another in read-only sessions; the first FAIL stops the task, so the ones after it do not
  run. Answers: `evidence/<task>/review.json` (the first) and `review-<role>.json`. Each one costs about as much as
  the general review, so use `when`.
- [examples/03-four-reviewers](../examples/03-four-reviewers/README.md) adds four such reviewers with checklists, ready to adapt.
- A wrong setting (a misspelt key, `when` that is not a list, a role that is not `read_only`) makes `apply` refuse and
  the orchestrator stop before any agent runs.

### Add a stack

- A language with no library entry (Rust, C#, Kotlin...): init and apply create a skeleton in `.cpk/stacks/<id>/`;
  GT-BUILD fails on purpose until it has real commands.
- Type `/cpk-stack`: Claude drafts `stack.yaml`, `rules.md` and optionally `scaffold/` from official sources into
  `stacks-draft/<id>/`.
- Once the approver has read it: `python3 tools/cpk/cpk_init.py adopt-stack stacks-draft/rust --target .`, or add
  `--user` to write it to `~/.cpk/stacks/` for every project (or put a team library in `$CPK_LIBRARY`). Then `apply`.

## Gates

| Gate | Checks | Comes from |
|---|---|---|
| GT-IN | the brief has every field and is approved | orchestrator |
| GT-BUILD | format, lint, typecheck, test, build per stack | stack |
| GT-CLEAN | complexity, dead code, duplication, dependency direction | stack |
| GT-COVERAGE | test coverage (default 80%, variable `COV_MIN`) | stack |
| GT-COMMIT | commit messages (Conventional Commits or `T###:`) | shared |
| GT-KB | approved knowledge still matches its sources; unsourced and uncovered must-requirements are noted; the delivery workflow and the versions open tasks keep still match the gates and CI ([delivery-workflow.md](delivery-workflow.md#when-gates-or-ci-change)) | shared ([koa.md](koa.md)) |
| GT-MEASURE | the project's measure command | project |
| GT-CONTEXT | what is always loaded (CLAUDE.md, rules) stays under the token cap | token pack |
| GT-SEC, GT-PERF, GT-PENTEST, GT-LICENSE, GT-A11Y | per pack | packs |
| GT-GUARD | no protected path changed against `main` | shared |
| GT-SCOPE | changed files stay in the role's scope | orchestrator |
| GT-REVIEW | reviewer PASS (and security-reviewer and the declared reviewers that ran) | orchestrator |
| GT-HUMAN | the approver: a task that requires it stops before merging; the approver merges | person |

```bash
bash gates/run_gates.sh                     # all
bash gates/run_gates.sh --quick             # skip slow gates
bash gates/run_gates.sh --task T004 --require GT-BUILD,GT-SEC
bash gates/run_gates.sh --only GT-CLEAN --stacks python
bash gates/run_gates.sh --all               # also gates that run only when a task requires them (GT-PENTEST)
```

Four results: **PASS**, **FAIL**, **NOT_RUN** (tool missing or skipped), **STALE** (evidence or review is for another
commit than the current one). Only gates under the task's "Required gates" (plus GT-GUARD) fail a task; for those,
NOT_RUN and STALE count as failures too, and a gate `run_gates.sh` has no command for (e.g. GT-MEASURE before the
project has a measure command) records NOT_RUN and fails. Before merging, the orchestrator re-reads `summary.md` and
requires each required gate to PASS for the exact commit being merged. Logs and `summary.md` are in `evidence/<task>/`.
Secrets in the logs are hidden by a pattern list (`tools/status/redact.py`), which is not a guarantee: keep real
passwords out of tests. GT-GUARD needs the base branch: set `BASE_REF` when it is not `main`.

## CI and pre-commit

- `.github/workflows/ci.yml` is generated from roles.yaml: a job that finds changed stacks, one job per stack, one
  shared job (security, licenses...), and a summary job that prints the gate table. Actions are pinned by commit SHA
  (`tools/cpk/library/ci-pins.json`); Dependabot updates them. Stacks that cannot run in CI (MQL5) are listed with the reason.
- `.github/workflows/claude.yml`: calls Claude when `@claude` is mentioned in an issue or PR, only by the logins in
  the repository variable `CLAUDE_ALLOWED_USERS` (comma-separated, no spaces), or by the repo owner's account when the
  variable is not set. For an organization repo, set the variable. Needs the Claude GitHub App (`/install-github-app` in Claude Code) and the
  secret `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`); without the secret, delete the file.
- Protect `main` so it takes changes only through pull requests that pass CI: in the repo's Settings > Branches (or
  Rules > Rulesets), require a pull request before merging, require the status check `summary`, and block force
  pushes. The orchestrator merges a task into your local `main`; with this rule, push the task branch and open a pull
  request instead of pushing `main`.
- GT-GUARD fails a pull request that changes a protected path. When the change is meant (a new rule, a gate, the
  Kit's own tools), a person with write access adds the label `protected-change-approved` to the PR and CI runs again.
  Remove and add the label again after new commits, so each change is looked at.
- `ci.yml` uses `pull_request`, never `pull_request_target`, with a read-only token and no secrets, so pull requests
  from forks get CI without access to anything of yours.
- Pre-commit: `pipx install pre-commit && pre-commit install --hook-type pre-commit --hook-type commit-msg`. Quick
  format, lint, secret and commit-message checks; the full check is still `run_gates.sh`.

## Documents, OneDrive and SharePoint

```bash
pip install "markitdown[pdf,docx,pptx,xlsx]"
python3 tools/kb/build_kb.py --src "<documents folder>" --source-url-base "<SharePoint link of that folder>"
```

Converts PDF, Word, Excel, PowerPoint, HTML, CSV and Markdown into Markdown in `kb/sources/`; each file records its
source, link, date and SHA-256, with the index `kb/INDEX.md`. Later runs convert only new or changed files. Scanned
PDFs or hard tables: `--engine docling`. `start` runs this for you; `/cpk-kb` runs the whole knowledge flow and first
asks whether company rules allow copying the documents.

Documents on SharePoint: the simplest way is to sync the library with OneDrive and use that folder (`--docs` with
`start`). Claude's Microsoft 365 connector and Microsoft's Work IQ MCP need the tenant admin; compared in
`templates/mcp/README.md`.
