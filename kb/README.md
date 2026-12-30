# kb/: sourced knowledge (KOA)

Three parts, all written by scripts:
- `kb/sources/`: Markdown copies of the source documents, made by `tools/kb/build_kb.py` (skill /cpk-kb, or
  `cpk_init.py start`). Each file records its source, SharePoint link if any, conversion date and SHA-256.
  `kb/INDEX.md` is the generated index. Never edit by hand.
- `kb/knowledge.json`: knowledge items (requirements REQ, constraints CON, decisions DEC, terms TERM, risks RISK,
  assumptions ASM, modules MOD, interfaces API). Each item has a stable id, a status (candidate, approved, stale,
  superseded) and sources with a quote that `tools/koa/koa.py` found in the source. Items without a found quote
  never become facts: they go to `OPEN.md` as unsourced.
- `kb/summary.md`, `requirements.md`, `constraints.md`, `glossary.md`, `decisions-in-sources.md` (and `code-map.md`
  for existing code): generated views of knowledge.json.

Commands: `python tools/koa/koa.py extract` (Claude, read-only) then `write`; `list`; `check` (gate GT-KB);
`approve <ID> --by <name>` (the approver only). Details: `docs/koa.md`.

In this sample the source is `project-docs/project-brief.md`.
