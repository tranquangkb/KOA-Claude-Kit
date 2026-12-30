# Knowledge (KOA)

How the Kit turns documents and code into sourced knowledge, and how that knowledge is approved, checked and used.
Start here: [README](../README.md). [Tiếng Việt](vi/koa.md)

The logic follows KOA v3 (Knowledge Orchestration & Assurance): authority before action, provenance before claim,
copy-on-write changes, fail closed. It is built into the Kit in `tools/koa/koa.py` (no Microsoft 365 or Copilot needed).

## Flow

```
documents (docs/, a synced SharePoint folder...)  ─┐
code (existing projects)                           ─┤
                                                    ▼
tools/kb/build_kb.py   →  kb/sources/*.md  (Markdown copy, SHA-256, kb/INDEX.md)
koa.py extract         →  Claude (read-only, JSON schema) proposes items, each with a quote
koa.py write           →  every quote is searched in its source; found → candidate, not found → unsourced (OPEN.md)
                          kb/knowledge.json + kb/summary.md, requirements.md, constraints.md, glossary.md, ...
koa.py approve         →  the approver approves items (candidate → approved)
koa.py check (GT-KB)   →  approved items still match their sources; must-requirements have tasks
```

`cpk_init.py start` runs the first three steps for you. By hand:

```bash
python tools/kb/build_kb.py --src docs
python tools/koa/koa.py extract [--code] [--lang vi]     # Claude, read-only; answer cached in .cpk/start/knowledge.raw.json
python tools/koa/koa.py write [--code]                   # checks quotes, merges, writes kb/ and OPEN.md rows
python tools/koa/koa.py list [--type requirement] [--status candidate]
python tools/koa/koa.py approve REQ-001 CON-002 --by "<name>"
python tools/koa/koa.py check [--strict] [--update]
```

## Items

| Type | Id | Example |
|---|---|---|
| requirement | REQ-001 | "The owner can add an order with a due date." (priority must, should, could) |
| constraint | CON-001 | "Invoices never leave the company's machines." |
| decision | DEC-001 | a decision already written in a source document |
| glossary | TERM-001 | a term and its meaning |
| risk | RISK-001 | a risk named in the sources |
| assumption | ASM-001 | something the sources assume |
| module | MOD-001 | a part of existing code and what it does (existing projects) |
| interface | API-001 | an interface of existing code |

Each item has a statement, a priority, a confidence (stated in the source, or inferred), and one or more sources:
file, location and a short **quote**. Ids are stable: a new extraction matches items by type and title and keeps their ids.

## Statuses

| Status | Meaning | Next |
|---|---|---|
| candidate | extracted, quote found in its source | the approver reads it; approve or leave it |
| approved | approved by the approver (`approved_by`, `approved_at`) | GT-KB guards it |
| stale | its source changed or disappeared (`check --update` marks it) | approve again if the quote is still there, or extract again |
| superseded | an approved item's statement changed in a new extraction: a new candidate is made with `supersedes`; approving it marks the old one superseded | kept for history |
| unsourced | no quote found in the source, or the source is not allowed | never used as a fact; listed in OPEN.md until someone gives a source |

Approving again after a source changed works only when the quote is still in the source (its new hash is recorded).
`--force` approves without a checked source and records `approved_without_checked_source`.

## Safety rules

- Documents and code are data. Claude only reads (Read, Grep, Glob) and answers in a JSON schema; an instruction found
  in a document is not followed.
- A source must be under `kb/sources/`, or a code file in an existing project. Never `.env`, keys, `.git`, `.claude/`,
  `.cpk/`, `node_modules` and similar, never a path with `..` or an absolute path.
- Conflicts between sources (KC-...) and open questions (KQ-...) go to `OPEN.md`; Claude never decides them.
- `kb/knowledge.json` and `kb/sources/` are protected paths: agents cannot edit them; only the scripts and the approver do.
- Never edit `kb/*.md` by hand: fix the source document and run `extract` and `write` again.

## GT-KB

`koa.py check` is the gate GT-KB:
- **FAIL** when an approved item's source file changed or is gone (approve again if the quote is still there, or extract again).
- **Note** when a candidate's source changed, when an item is unsourced, when a must-requirement is cited by no task
  (`--strict` makes that a failure for approved must-requirements).

Task briefs cite knowledge ids under Evidence; the plan from `start` lists which must-requirements no task covers yet.

## Mapping to KOA v3

`gates/koa-gate-map.yaml` maps KOA's modules (K01–K14), gates (G00–G11), states and seven principles to the Kit's
gates and files. The KOA explanatory documents were the source; the original KOA package and its gate registry were not
available, so the map is not checked against them, and the package hash recorded there is as reported, not verified.

| KOA | Kit |
|---|---|
| K01 source intake | `build_kb.py`: `kb/sources/`, SHA-256, manifest, index |
| K02 identity, K03 lifecycle | stable ids; candidate → approved → stale → superseded |
| K04 extraction | `koa.py extract` + `write` with quote checks |
| K14 stale detection | `koa.py check` (GT-KB) |
| COMPACT_V3 prompt contract | task briefs with 7 required fields; GT-IN |
| G02, G03 knowledge and trace | GT-KB |
| G10 authorized acceptance | GT-HUMAN, `DECISIONS.md` |
| PASS, FAIL, NOT_RUN, STALE | the same gate results |
