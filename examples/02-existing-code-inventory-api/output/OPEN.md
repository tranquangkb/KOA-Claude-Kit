# Open items and questions for the approver

| ID | Date | Question or item | Claude's suggestion | Status |
|---|---|---|---|---|
| MODELS | 2026-12-30 | Models per role use the balanced profile, picked by default. Check them: `python tools/cpk/cpk_init.py models` | Keep balanced, or `models --profile save` to spend less | open |
| KC-5c86b8 | 2026-12-30 | Sources disagree: Reorder request. The business rules say the system creates a reorder request; the code only returns a flag and creates nothing. | Decide which source wins; record in DECISIONS.md | open |
| KQ-ba3f28 | 2026-12-30 | Who counts as a warehouse manager, and where is that recorded? | Add a role field to users and check it before any manual adjustment. | open |
| CON-002 | 2026-12-30 | No source found for: Database password. The database uses a password. | Point to a source document or drop it | open |
