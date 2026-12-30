# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.7.x | yes |
| older | no: upgrade with `cpk_init.py upgrade` |

## Reporting a vulnerability

Please report it privately through GitHub: open the repo's **Security** tab and choose **Report a vulnerability**.
Do not open a public issue or pull request for it.

Include what you found, the steps to reproduce it, the Kit version and your operating system. You should get a first
answer within 7 days. When a fix is ready, it is released with a note in [CHANGELOG.md](CHANGELOG.md) that credits
you, unless you ask not to be named.

## What counts

The Kit runs Claude Code agents on people's machines, so these matter most:

- a way for a role to write outside its `write` scope, or past `.claude/protected-paths.txt`, without being blocked;
- secrets (`.env`, keys) being read, cached in `.cpk/` or `kb/`, or sent to Claude;
- commands from `roles.yaml`, a proposal or a document running without the person's confirmation;
- the sandbox or the GitHub workflows giving more access than documented (for example a `@claude` run started by
  someone not in `CLAUDE_ALLOWED_USERS`, or secrets reaching a pull request from a fork);
- a gate reporting PASS when its check did not run.

The Kit is not a full security boundary: long unattended runs belong in a container or VM
(see [docs/safety.md](docs/safety.md)). Problems in Claude Code itself go to Anthropic.
