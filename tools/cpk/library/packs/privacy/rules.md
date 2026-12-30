## Personal data
- List the personal data the project handles (which fields, for what, how long kept) in `kb/`.
- Collect and keep only what the recorded purpose needs; delete or anonymise when it expires.
- Mask personal data in logs, error reports and test data; tests use fake data.
- Encrypt personal data in transit and at rest; access by role.
- Never put real customer data into prompts, kb or evidence without permission.

## Sources
- https://gdpr-info.eu/art-5-gdpr/
- https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
