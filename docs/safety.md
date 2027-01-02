# Safety, troubleshooting and limits

Guard rails, what always waits for the approver, troubleshooting, what has not been tried.
Start here: [README](../README.md). [Tiếng Việt](vi/an-toan.md)

## Guard rails

| Layer | Blocks | When |
|---|---|---|
| Orchestrator (runs from `main`) | a task branch that touches protected paths stops before the gates and is never merged; an agent that changed files while the hook never ran stops | every unattended run |
| Hook `block_protected.py` | edits to protected paths, banned commands | every session |
| Hook `enforce_roles.py` | a role writing outside `write` (Edit, Write and readable Bash commands, also after `cd`, `>|`, `git diff --output`), unparsable commands that mention protected paths, a pentester calling targets not on the list | every session; a failing hook blocks. A reminder layer, not the last line |
| `permissions` | only exact commands in `allow`; `git push`, `curl`, reading `.env` denied | every session |
| Sandbox per role | Bash writes outside the role's folders or into protected paths; network outside `allowed_domains` | orchestrator on macOS, Linux, WSL2 |
| GT-SCOPE, GT-GUARD | changed files outside the scope, protected paths touched | after each agent run, and in CI |
| Reviewer, security-reviewer | logic errors, out-of-scope changes, vulnerabilities; only Read, Grep, Glob (no Bash); the orchestrator puts the diff and gate summary in their input | orchestrator |
| Setup (`start`, `propose`, `koa.py`) | Claude only reads and answers in a JSON schema; commands, paths, quotes, owners, gates and ids are checked before anything is written | every setup |

Allowed commands are exact tool commands (`ruff *`, `pytest *`, `go test *`, `npm run lint`), never patterns that run
any code such as `python -m *`, `npm run *`, `uv *`. Agents run checks through `bash gates/run_gates.sh`.

The security-reviewer runs when the security pack is on and changed files match `security_review.triggers` (default:
auth, login, session, token, crypt, secret, password, `*.tf`, Dockerfile, compose, CI workflows, dependency files,
`*.sql`, IAM, k8s, helm). Result: `evidence/<task>/security-review.json`.

## What always waits for the approver

The approver is `humans.approver` in `.claude/roles.yaml`.

1. Changing rules, protected paths, `roles.yaml`, hooks, settings, CI workflows.
2. Approving knowledge items (`koa.py approve`) and resolving conflicts and questions in `OPEN.md`.
3. Approving task briefs (`status: approved`), including the drafts from `start`.
4. Setting results (champion, baseline) and changing gates.
5. Sending anything out (`deliverables/`, email, customer documents).
6. Pentest: only targets in `security/targets.yaml`; production needs `approved_by`, `approved_on`, `expires` each time.
7. Adopting a new stack from `stacks-draft/` (`adopt-stack`).
8. Running an official generator (`start --generator`), installing converters or gate tools.

Agents never `git push`; only the orchestrator merges into `main`, after all gates and the review.

Documents and code can hold company or customer information. Check your organisation's rules before converting them
into `kb/` or sending them to Claude; to keep `kb/sources/` out of git, add it to `.gitignore` and record that in `DECISIONS.md`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `check` reports missing files, exit 1 | run `init` or `upgrade` again (project files are never overwritten) |
| `start` says Claude Code is missing | install Claude Code and sign in; or point `CLAUDE_BIN` to it |
| `start` reports documents it cannot convert | install the converter it prints (`markitdown[...]`), or convert to PDF/Markdown first |
| Knowledge items end up unsourced | the quote was not found in the source (often a scanned PDF): try `build_kb.py --engine docling`, then `koa.py extract` and `write` |
| GT-KB fails: approved item's source changed | if the quote is still there, `koa.py approve <ID> --by <name>` again; otherwise `extract` and `write`, then approve the new candidate |
| Gate `NOT_RUN` | install the tool ([gate tools](install.md#gate-tools-per-stack-and-pack)); a required gate fails the task until then |
| GT-SEC says the git history is not complete | fetch it all: `git fetch --unshallow` (in GitHub Actions `fetch-depth: 0`); for a damaged clone, clone again |
| Gate `STALE` | the code changed after the gate or review ran: run the gates again, or rerun the orchestrator for the task |
| The hook blocks an edit | the file is protected or outside the role's scope: change `write` in roles.yaml and `apply`, or split the task |
| An unattended run stops at once about the sandbox | Linux, WSL2: `sudo apt install bubblewrap socat`; Ubuntu 24.04 may need an AppArmor profile (Claude Code's sandbox page); plain Windows: run in WSL2, or set `sandbox.enabled` to `false` (losing that layer) |
| A command is refused in an unattended run | see `denials` in `evidence/<task>/claude-runs.jsonl`; add that exact command to the role's `allow`, then `apply` |
| A command needs the network inside the sandbox | add the domain to `sandbox.allowed_domains` |
| A task stops for budget | a row in `OPEN.md`; raise `task_budget_usd` or split the task |
| Review or security review FAIL | read `evidence/<task>/review.json` or `security-review.json`, fix the brief or code, run again |
| Rebase onto `main` conflicts | the orchestrator aborts and stops; merge by hand in `../wt-<task>`, then run again |
| `.cpk-new` files left | compare with the original, keep what you want, delete the `.cpk-new` |
| After upgrade: `project/00-core-old.md` | move the lines you still want into `project/00-project.md`, delete the old file |
| GT-BUILD fails for a skeleton stack | on purpose: use `/cpk-stack` to get real commands |
| Hooks call `python3` on plain Windows | init on Windows writes `python`; if installed from another machine, fix it in `.claude/settings.json` |
| Task stops: "the hook did not run" | old Claude Code or `--bare`: `claude update`, check that `.claude/settings.json` has the hooks block |
| Task stops: "touched protected paths" | the agent edited `tools/`, `gates/`, `.claude/`...: never merged; if a change is needed, the approver makes it on `main` and reruns the task |
| `check` reports Git Bash missing (Windows) | install Git for Windows, or set `CPK_BASH` to Git's `bash.exe` |
| Checking the Kit after changing it | `python3 tools/cpk/selftest.py` (with one case per High finding of the independent review, both `start` flows with a fake Claude, KOA, layers and upgrade) |

## Limits and what has not been tried

- Hooks read only the text of a command: writes through `python -c`, a `conftest.py` run by `pytest`, npm scripts or
  child programs are invisible to them, so the orchestrator checks the whole branch's diff before the gates and before
  merging. The sandbox blocks them in unattended runs on macOS, Linux, WSL2; in sessions with a person only with
  `--sandbox`; plain Windows has none.
- In the sandbox, tools can read installed packages and build output (`node_modules`, `.venv`, `dist`...), which Read may
  not; packages stay read-only. The caches of uv, pip, npm, Go, ruff and mypy are the task's own (`.cpk-runs/<task>/cache`).
- The sandbox covers Bash only; Edit and Write are covered by permissions and hooks; MCP and hooks are not sandboxed.
  It is not a complete security boundary: long unattended runs belong in a container or VM.
- GT-HUMAN has no code that blocks: approval is a person's step.
- Reviewers and Claude's knowledge extraction are models and can miss things; a found quote shows the text exists,
  not that Claude's reading of it is right. The approver's review is what makes an item approved.
- Tried with real Claude Code sessions: one small task on a real Python project, run by the orchestrator in WSL2 with the
  sandbox on (writing agent, gates, reviewer, rebase, stop for the approver; the gates were adapted to that project),
  and one call of a reviewer declared in `roles.yaml`. Also one small task in a sample Python project on an edited
  delivery workflow (tester, writing agent, gates, and a reviewer that AI described from two lines of notes), up to the
  merge. That is not proof for larger tasks.
- Tested with a fake Claude only: `start`, `koa.py extract`, the security-reviewer, the workflow-reviewer's review,
  repair rounds and parallel agents.
- Not tried yet: MetaEditor, tflint, terraform. On plain Windows the self-test stops with an error; use WSL2. CI on GitHub with gitleaks, semgrep, trivy,
  bandit and pip-audit runs on this repository (Python stack only).
  Starter code was built and tested for Python, Node, TypeScript + React, Go and Java; Terraform, Docker, MQL5 and docs
  starters were not run.
- No GitHub merge queue (it needs an organisation repo); the orchestrator merges one task at a time.
