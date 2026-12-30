---
source: "project-docs/project-brief.md"
source_url: ""
sha256: 9bd930effec447d4cc0d95a361e08d71360944eab5352514681f332f36b50bd6
converted_at: 2026-12-30T08:01:47+00:00
engine: plain
---

# invoice-reader: project brief (sample document)

## 1. Goal
The tool reads supplier invoices in PDF form and exports one CSV row per invoice for the accounting team.

## 2. Fields
- Invoice number: the code the seller issues, unique per seller.
- Invoice date: the date the invoice was issued, not the payment date.
- Seller: the legal name of the seller.

## 3. Amounts
- Total: the amount payable, including VAT.
- VAT: the total value-added tax on the invoice.
- Money amounts must be exact to the cent; rounding errors are not acceptable.

## 4. Limits
- Invoices are processed on the company's machines; no invoice may be sent to an outside service.
