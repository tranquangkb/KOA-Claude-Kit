## Structure
- Split documents by purpose (Diátaxis): tutorials, how-to guides, reference, explanation; one topic per file.
- Source documents in `sources/` are never edited; approved versions in `approved/` are never overwritten, a new
  version gets a new number.

## Writing
- Short sentences, active voice, addressed to the reader; terms follow the glossary in `kb/glossary.md`.
- Every claim cites a knowledge item (REQ-001...) or a source in `kb/sources/`; anything without a source is marked
  as an inference.
- Markdown: one H1, no skipped heading levels, relative links, tables with a header row (markdownlint in GT-CLEAN).

## BPMN processes
- BPMN 2.0: one pool or lane per participant; start and end events.
- Task names are verb + noun ("Approve application"); gateway branches have conditions; bpmnlint passes.

## Limits
- No TODO left in `deliverables/` at delivery.

## Sources
- https://developers.google.com/style
- https://diataxis.fr/
- https://github.com/DavidAnson/markdownlint
- https://www.omg.org/spec/BPMN/2.0/
- https://github.com/bpmn-io/bpmnlint
