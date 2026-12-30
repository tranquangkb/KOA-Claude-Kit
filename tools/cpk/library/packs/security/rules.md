## Input and output
- Validate every input at the edge against an allow list (type, length, format); reject rather than repair.
- Database queries use parameters or an ORM, never string concatenation; system commands never include user input.
- Encode output for its context (HTML, URL, JSON); never put input into raw templates.
- When calling URLs a user supplies, block internal addresses (SSRF).

## Authentication and authorisation
- Deny by default; check permissions on the server for every request, never trust the client.
- Hash passwords with Argon2id or bcrypt; never MD5 or SHA-1 for passwords; sessions and tokens expire.

## Secrets and configuration
- Never put keys, passwords or tokens in code, logs, tests or commits; read them from the environment or a secret
  manager (GT-SEC runs gitleaks).
- Secure defaults: debug off, TLS on, security headers, least privilege for service accounts.

## Dependencies and supply chain
- Pinned versions with a lock file; no dependency with high-severity vulnerabilities (GT-SEC runs trivy, pip-audit,
  npm audit, govulncheck).
- Each release has a CycloneDX SBOM in `evidence/` (fits the SBOM and vulnerability handling duties of the EU CRA).

## Errors and logging
- Error messages to users never reveal stack traces or system details.
- Log security events (sign-in, permission changes, access denied), never sensitive data.

## When to call security-reviewer
- Changes to authentication, authorisation, cryptography, file upload handling, queries, system commands, infrastructure config.

## Sources
- https://owasp.org/www-project-top-ten/
- https://owasp.org/www-project-application-security-verification-standard/
- https://cheatsheetseries.owasp.org/
- https://github.com/gitleaks/gitleaks
- https://semgrep.dev/docs/
- https://trivy.dev/latest/docs/
- https://cyclonedx.org/
