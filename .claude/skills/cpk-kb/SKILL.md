---
name: cpk-kb
description: Build or refresh kb/ (sourced knowledge, KOA rules) from the project's documents on this machine, OneDrive or SharePoint, and from the code. Use when a project has no kb yet, when source documents changed, when GT-KB reports stale items, or when someone says "build the kb", "update the knowledge".
---
<!-- kb has two layers: kb/sources/ are automatic Markdown copies of the documents (the script writes them, never edit);
     kb/knowledge.json holds the knowledge items, each with sources and quotes; kb/*.md are generated views of it. -->

# Build the knowledge base

1. **Where are the documents?** (one question, with a suggestion)
   - On this machine or in the repo: use that folder.
   - On SharePoint or OneDrive: simplest is to sync the library with OneDrive ("Sync" in SharePoint) and use the
     synced folder. No admin rights needed.
   - To let Claude read SharePoint directly: see `templates/mcp/README.md` (Claude's Microsoft 365 connector or
     Microsoft's Work IQ MCP). Both need the tenant admin's consent.
2. **Check the rules before copying.** Company or customer documents may not be allowed in a repo or an AI tool.
   Ask whether the user is allowed; if unclear, write it in `OPEN.md` and stop here.
   Ask which folders or name patterns to skip (`--exclude`), e.g. contracts, personal data.
3. **Convert:** `python tools/kb/build_kb.py --src "<folder>" [--source-url-base "<SharePoint link of the folder>"]`.
   Run `--dry-run` first so the user sees the list. Later runs convert only new or changed files.
   If the converter is missing, give the install command (`pip install "markitdown[pdf,docx,pptx,xlsx]"`); do not install it.
4. **Check the result:** read `kb/INDEX.md`; files with "error" or "empty" (often scanned PDFs): suggest
   `--engine docling` or skip them.
5. **Extract knowledge:** `python tools/koa/koa.py extract [--code]` (Claude, read-only), then
   `python tools/koa/koa.py write`. Every item needs a quote that the script finds in its source; items without one
   become "unsourced" and go to OPEN.md, never into kb as facts. Conflicts between sources go to OPEN.md too.
6. **Report:** documents converted, files with errors, new or changed items, stale items, questions now in `OPEN.md`,
   and which items the approver may want to approve (`python tools/koa/koa.py approve <ID> --by <name>`).

Rules:
- Never edit `kb/sources/` or `kb/knowledge.json` by hand; fix the source document and run again.
- Never approve knowledge items yourself; only the approver does.
- No keys, passwords or personal data in kb.
- To keep kb/sources out of git (sensitive documents), add `kb/sources/` to `.gitignore` and record the decision in `DECISIONS.md`.
