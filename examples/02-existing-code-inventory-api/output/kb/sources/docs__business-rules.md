---
source: "docs/business-rules.md"
source_url: ""
sha256: 00718ee299adcc0da2bb1403c142cc83c5fb70dab6a68087e84c044dea6171bf
converted_at: 2026-12-30T09:07:45+00:00
engine: plain
---

# Inventory business rules

- Stock can never go below zero; an order that would do so is rejected.
- When stock of an item falls below its reorder level, the system creates a reorder request.
- Only warehouse managers may adjust stock by hand, and every adjustment needs a reason.
