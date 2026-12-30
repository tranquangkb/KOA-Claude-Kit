---
name: cpk-stack
description: Draft a new stack for KOA Kit library (check commands, clean-code rules, role, optional starter code) from official documentation, for the approver to review before it is written. Use when a repo has a language or framework the library lacks, when check reports "only a skeleton", or when someone wants to add or change a stack.
---

# Add or change a stack

The stack library is data, not code: each stack is a folder `stacks/<id>/` with `stack.yaml`, `rules.md` and,
optionally, `scaffold/` (offline starter code with {{name}}, {{package}}... placeholders).
Search order: `<project>/.cpk/` > `$CPK_LIBRARY` > `~/.cpk/` > `tools/cpk/library/` (Kit). See what exists:
`python tools/cpk/cpk_init.py library`.

## Steps

1. **Pin down the stack.** Language, framework, version, root folder in the repo, marker files (e.g. `Cargo.toml`).
   Read the skeleton in `.cpk/stacks/<id>/` if cpk_init created one.
2. **Find official sources.** The language's style guide, formatter, linter and test runner docs; tools for
   complexity, dead code, duplication and module dependencies. Only pages of the project or its publisher; record links.
3. **Write `stack.yaml`** following `tools/cpk/library/stacks/python/stack.yaml`:
   `name`, `detect` (files or globs), `globs`, `commands` (format, lint, typecheck, test, build → GT-BUILD),
   `clean` (complexity, dead code, dependencies → GT-CLEAN; a tool that may be missing: `need <tool> && ...`),
   `needs`, `allow` (Bash commands the role may run, as narrow as possible), `role` (name, description),
   `protect` for files never to edit, `sources`, `starter` (`next` commands after the starter code). Remove `"skeleton": true`.
4. **Write `rules.md`** with the sections the other stacks use: Module structure (folders, layers, dependency
   direction), Naming, Errors and logging, Tests, Limits (measurable numbers and which gate checks them), Avoid,
   Example configuration if any, Sources. One checkable rule per line; do not repeat the base rules.
5. **Optional `scaffold/`:** the smallest project that passes the stack's `commands` (one module, one test).
6. **Draft, then show the approver.** Write the files to `stacks-draft/<id>/` at the repo root (`.cpk/` is protected).
   Show the content and ask where it goes: this project only, or `~/.cpk/` for every project (or a team library in
   `$CPK_LIBRARY`). On their OK they run (or approve) `python tools/cpk/cpk_init.py adopt-stack stacks-draft/<id> [--user]`.
7. **Apply.** `python tools/cpk/cpk_init.py apply --target .`, then `check`; run `bash gates/run_gates.sh --quick`
   and report gates that are NOT_RUN because a tool is missing.

## Never
- Copy rules from blogs or repos of unclear origin without marking them as an inference.
- Put commands that download and run scripts from the network into `commands` or `clean`.
- Change a stack in the Kit's `tools/cpk/library/` for one project; override it in `.cpk/`.
