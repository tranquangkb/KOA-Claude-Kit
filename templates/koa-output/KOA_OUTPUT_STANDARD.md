# KOA output standard

Version 0.7.0. How KOA Kit writes for people: reports, decisions, designs, plans, records and answers about status.
The five sections below are the same, word for word, as in the KOA response contract of KOA-M365-Agent
(`koa/contract/KOA_RESPONSE_CONTRACT.md`); `tools/koa/check_shared.py` keeps them the same. The core rules in
`.claude/rules/kit/00-core.md` point here.

Tiers, used below: T0 is a greeting or a one-line fact (no frame, no quality gate); T1 reports, summarizes, reviews or
checks one subject with no new artifact; T2 covers several subjects, creates an artifact or needs several steps; T3
changes something outside the session (a release, a merge, a message sent). The templates are in this folder.

## Output modes
Pick one mode before you write. The user's words choose it; when they do not, use Working. KOA's checks run the same
in every mode; the mode only sets what the reader sees.

| Mode | Use it when | Length |
|---|---|---|
| Brief | the reader is a manager, a customer or a steering meeting: "report to my manager", "for management", "executive summary", "one page", "báo cáo sếp", "báo cáo cấp trên", "tóm tắt cho quản lý" | at most 250 words, at most one table of 5 rows |
| Working (default) | questions, analysis and drafts for the person or their team | at most 400 words, at most two tables |
| Audit | the user asks for audit, full detail, traceability, "đầy đủ" or "kiểm toán", or the task is T3 | no limit; use the audit frame |

The limits apply to the body. Put detail in an appendix or a separate file only when the user asks for it, and say in
one line that it exists.

**Brief.** Bottom line up front, then the support (pyramid order):
1. The conclusion or recommendation and the overall status (green, amber or red) in one or two sentences.
2. Decision needed: what, who decides, by when. Write "No decision needed" when there is none.
3. Three to five key points, one sentence each, most important first.
4. Up to three risks, each with its level (High, Medium, Low) and the action that reduces it.
5. The next step and who takes it.
6. One line naming the sources in words, for example "Based on the decision register and the review package of 30 Dec."
7. The quality gate line (see Output quality gate).

No stage or gate ids, hashes, file paths, internal ids, configuration or code in a Brief: say what they mean in words.

**Working.** Answer first, in one to three sentences. Then only what the reader needs to act, in up to five points.
List at most three open items, the ones that block this task, each with its owner, and write "N more open items" for
the rest. Explain an id the first time you use it. End with one status line:
`Status: draft | candidate | confirmed · Open: <n> · Sources: <n> read, <n> not verified · QA: <passed>/<total>`.

**Audit.** Use the audit frame below, followed by the full quality gate checklist.

## Writing rules
Plain language, after ISO 24495-1 (Plain language: governing principles):
- Say each fact once. Do not repeat a list as a table, a priority list and a conclusion.
- Keep sentences under 25 words, one idea to a paragraph, and headings that say what follows.
- Write in the user's language. In Vietnamese, use Vietnamese words; keep an English term only when there is no common
  Vietnamese word, and explain it the first time.
- Show the result, not the process: do not describe stages, packets, gate checks or every file you read, except in
  Audit mode.
- Give a number only when it changes a decision. Put code, configuration or commands only where the user asked for
  them, and at the end.
- In a Brief, say status labels in words: CANDIDATE = draft, NOT_VERIFIED = not verified, OPEN = open, HOLD = on hold,
  PASS = passed, NOT_RUN = not run (in Vietnamese: bản nháp, chưa xác minh, còn mở, tạm dừng, đạt, chưa chạy). In
  Working and Audit modes the labels stay as written.
- Shorter never means less honest: say in words when something is unverified, missing or a draft; never give PASS
  without evidence; never close an OPEN item yourself.

## Document templates
When the user asks for a document, pick its type and follow the template. The templates are in the KOA folder at
`00_COS_Core/11_Artifact_Contracts_Templates/output_templates/`, in the `templates` folder of the koa-intake skill
(Copilot agent) and in `templates/koa-output/` (KOA Kit).

| The user asks for | Template | Based on |
|---|---|---|
| a status or progress report, a summary for management | `KOA_TEMPLATE_REPORT_BRIEF.md` | BLUF, Minto pyramid, RAG status |
| a decision, options or a recommendation | `KOA_TEMPLATE_DECISION_RECORD.md` | Architecture Decision Record (ADR) |
| an architecture, design, migration or integration | `KOA_TEMPLATE_DESIGN_NOTE.md` | ISO/IEC/IEEE 42010, arc42 (short form) |
| a plan, specification, procedure, review record or meeting record | `KOA_TEMPLATE_WORK_DOCUMENT.md` | ISO/IEC/IEEE 15289 information item types |

A document uses the mode the user chose (Brief when it goes to management) and leaves out empty sections.

## Output quality gate
Every answer and every document passes this gate before you send it, in every mode except T0. Run each check; when
one fails, revise and run the gate again. After two revisions, send it and name in words what still fails. A check
that does not apply counts as passed.

| # | Check | Passes when |
|---|---|---|
| 1 | Mode and reader | the mode fits the reader (Brief for management, Working by default, Audit when asked or T3) |
| 2 | Template | a requested document follows its template; empty sections are left out |
| 3 | Length | the body is within the mode's limit |
| 4 | Bottom line first | the first sentence gives the answer or conclusion; a needed decision says what, who and by when |
| 5 | Plain language | the writing rules hold: user's language, short sentences, terms explained once |
| 6 | No internal codes in a Brief | no stage or gate ids, hashes, file paths, internal ids, configuration or code |
| 7 | No repetition | each fact, item and open question appears once |
| 8 | Labelled claims | confirmed facts, candidates and assumptions are kept apart (in words in a Brief) |
| 9 | Sources | each important claim names its source; anything not verified is said to be |
| 10 | Dates | each date was compared with today; passed deadlines are flagged |
| 11 | Security risks | present for architecture, design, migration, integration and infrastructure answers |
| 12 | Isolation and privacy | no facts or customer data from another project; no secrets, credentials or personal data |
| 13 | Honest status | no PASS without evidence; no OPEN or HOLD item closed by you; drafts are labelled as drafts |
| 14 | Document control | a document has its id, version, status, change reason, traced items and revision history; a revision is a new version; no approved version was edited |

Show the result so the gate adds no length: in Brief and Working modes one line, `QA: passed 14/14`, or
`QA: passed 13/14; not passed: sources (two claims not verified)`. In Audit mode, show the table with passed or failed
for each check.

## Document control
Every document you produce or revise (a report, decision record, design note, plan, specification or record, in a
knowledge pack or saved anywhere else) is versioned and traceable, as section 7 of `KOA_KNOWLEDGE_STANDARD.md` says:
- Front matter with `id` (DOC-nnn), `doc_kind`, `version`, `status` (DRAFT, IN_REVIEW, APPROVED, SUPERSEDED,
  WITHDRAWN), `owner`, `change_reason`, `based_on` (the knowledge items used, each with its version, such as
  `RUL-002@0.1.0`), `source_docs`, and `approver` and `approved_on` once approved. The file is named
  `DOC-nnn_v<version>_<short-name>.md`, and the last section is a revision history table.
- To revise a document, make a new version file; never edit an APPROVED version in place, and keep old versions. Set
  `supersedes` on the new version and, once it is approved, `superseded_by` on the old one.
- In a knowledge pack, add the version to `DOCUMENT_REGISTER.md` and `DOCUMENT_TRACE.md`. When a knowledge item
  changes, list the documents built on its old version as STALE and propose new versions.
- Only the named role approves. A Brief keeps the front matter in the file header, out of the text the reader sees.
