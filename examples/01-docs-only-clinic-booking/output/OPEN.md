# Open items and questions for the approver

| ID | Date | Question or item | Claude's suggestion | Status |
|---|---|---|---|---|
| MODELS | 2026-12-30 | Models per role use the balanced profile, picked by default. Check them: `python tools/cpk/cpk_init.py models` | Keep balanced, or `models --profile save` to spend less | open |
| KQ-7f1aff | 2026-12-30 | Can patients choose a doctor, or only a time? | Let patients choose a doctor, with 'any doctor' as the default. | open |
| KQ-a79e31 | 2026-12-30 | Which SMS provider sends the reminders? | Wait for the provider's name and API before the reminder task starts. | open |
| REQ-007 | 2026-12-30 | No source found for: Online payment. Patients pay a deposit online when booking. | Point to a source document or drop it | open |
| PQ-d18ff8 | 2026-12-30 | Who signs in at the front desk, one shared account or one per person? | One account per person, kept signed in for the shift. | open |
