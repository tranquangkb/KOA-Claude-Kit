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
