# Knowledge (KOA)

How the Kit turns documents and code into sourced knowledge, and how that knowledge is approved, checked and used.
Start here: [README](../README.md). [Tiếng Việt](vi/koa.md)

The logic follows KOA 0.7.0 (Knowledge Orchestration & Assurance): authority before action, provenance before claim,
copy-on-write changes, fail closed. It is built into the Kit in `tools/koa/` (no Microsoft 365 or Copilot needed).
The Kit and the Copilot agent [KOA-M365-Agent](https://github.com/tranquangkb/KOA-M365-Agent) share one knowledge
standard, one output standard and the same checks, file for file (see [Shared with KOA-M365-Agent](#shared-with-koa-m365-agent)).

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
koa.py export-md       →  kb/10_KOA_Standard_Knowledge/: the same knowledge as a Markdown pack (shared standard)
koa.py check (GT-KB)   →  approved items still match their sources; must-requirements have tasks; the pack passes
```

`cpk_init.py start` runs the first three steps for you. By hand:

```bash
python tools/kb/build_kb.py --src docs
python tools/koa/koa.py extract [--code] [--lang vi]     # Claude, read-only; answer cached in .cpk/start/knowledge.raw.json
python tools/koa/koa.py write [--code]                   # checks quotes, merges, writes kb/ and OPEN.md rows
python tools/koa/koa.py list [--type requirement] [--status candidate]
python tools/koa/koa.py approve REQ-001 CON-002 --by "<name>"
python tools/koa/koa.py link CON-002 --up REQ-001        # where an item comes from (trace_up in the pack)
python tools/koa/koa.py export-md                        # write or refresh the Markdown pack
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

## Markdown knowledge pack

`koa.py export-md` writes `kb/knowledge.json` as a pack in the KOA knowledge standard
(`tools/koa/standard/KOA_KNOWLEDGE_STANDARD.md`): one Markdown file per item with front matter, fixed headings,
quotes from the sources, trace links, registers and an index. It is the same standard the Copilot agent uses, so a
pack made here opens and checks the same way there. `kb/knowledge.json` stays the working store; after `write`,
`approve` and `link` the pack is refreshed when it exists. Never edit the generated files; people may add documents,
lessons, gate results, a review report and a workflow, which the export leaves alone.

| Kit item | In the pack |
|---|---|
| REQ, DEC, API | REQ, DEC, API items |
| CON (constraint) | a rule, RUL with the same number; link it to a requirement with `koa.py link` |
| MOD (module) | a component, CMP |
| TERM | a row of `GLOSSARY.md` |
| RISK, ASM | rows RSK, ASM of `RAID_REGISTER.md` |
| unsourced items, conflicts, questions | rows of `GAP_REGISTER.md` |

## Project workflow (BPMN 2.0)

Each project can have its own workflow without changing the Kit. Draw it in BPMN 2.0 (bpmn.io or Camunda Modeler),
one lane per role, a task name of a verb and a noun, approval steps marked `koa:approval="true"`, and save it as
`kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn` (section 8 of the standard; an example is in
`tools/koa/standard/example-pack/`). The BPMN file is the source and a protected path: the approver changes it.

```bash
python3 tools/koa/workflow.py sync        # WORKFLOW.md: the step table generated from the BPMN file
python3 tools/koa/workflow.py status      # steps, the log, and the step that can run now
python3 tools/koa/workflow.py start|done|block <step> --evidence "..."
python3 tools/koa/workflow.py approve|reject <step> --by "<name>"     # a person, in their own terminal
```

Claude reads the current step, does only that step and records it with `workflow.py`. The script refuses a step out
of order and DONE on an approval step; the hook blocks `approve` and `reject` for Claude and blocks hand edits of the
log; GT-KB checks the log again. This is follow-the-file, not a BPMN engine: nothing runs tasks, timers or messages.

## Output standard

Reports, decisions, designs and work documents follow `templates/koa-output/KOA_OUTPUT_STANDARD.md`: a mode (Brief at
most 250 words for management, Working by default, Audit on request), one of four templates (report brief, decision
record, design note, work document), plain-language rules, document control (id, version, revision history) and a
14-check quality gate shown as one `QA:` line. The core rules (`.claude/rules/kit/00-core.md`) point Claude there.

## GT-KB

`koa.py check` is the gate GT-KB:
- **FAIL** when an approved item's source file changed or is gone (approve again if the quote is still there, or extract again).
- **FAIL** when the Markdown pack exists and is not what `export-md` would write now, or fails a check of the standard
  (`check_knowledge.py`, KC-01 to KC-20: links, quotes found in their sources, documents and versions, BPMN rules,
  step tables, the workflow log's order and approvals).
- **Note** when a candidate's source changed, when an item is unsourced, when a must-requirement is cited by no task
  (`--strict` makes that a failure for approved must-requirements).

Task briefs cite knowledge ids under Evidence; the plan from `start` lists which must-requirements no task covers yet.

## Mapping to KOA

`gates/koa-gate-map.yaml` maps KOA's modules (K00–K14, with the package's names), gates (G00–G11), states and seven
principles to the Kit's gates and files. The module names and gates come from KOA-M365-Agent's spec, which is checked
against the core of the KOA package.

| KOA | Kit |
|---|---|
| K01 source intake and provenance | `build_kb.py`: `kb/sources/`, SHA-256, manifest, index |
| K02 registry, K03 knowledge model and lifecycle | stable ids; candidate → approved → stale → superseded; the pack's index |
| K04 scan to knowledge | `koa.py extract` + `write` with quote checks |
| K08 review and assurance | reviewer agents; `check_knowledge.py` |
| K09 project isolation and adapters | one repo per project; the Markdown pack |
| K11 artifact contracts and templates | `templates/`, `templates/koa-output/` |
| COMPACT_V3 prompt contract | task briefs with 7 required fields; GT-IN |
| G02, G03 knowledge and trace | GT-KB |
| G10 authorized acceptance | GT-HUMAN, `DECISIONS.md`; workflow approvals by a person |
| PASS, FAIL, NOT_RUN, STALE | the same gate results |

## Shared with KOA-M365-Agent

`koa-shared.json` (the same file in both repositories) lists what the two share: `tools/koa/check_knowledge.py`,
`tools/koa/koa_bpmn.py`, `tools/koa/check_shared.py`, `tools/koa/standard/` (the knowledge standard, its templates and
the example pack), the four templates in `templates/koa-output/` and five sections of `KOA_OUTPUT_STANDARD.md`.
`python3 tools/koa/check_shared.py` fails when one of them changed here only; `--other <checkout>` compares with the
other repository. A change to a shared file is made in both repositories.
