<!-- Prompt for the security-reviewer agent, run in a separate read-only session when the change touches sensitive
     files (security_review.triggers in .claude/roles.yaml). The answer follows tools/orchestrator/review_schema.json. -->
Security review of branch task/{task_id} against main for task {task_id}: {title}.
You only read; you edit no file. Rules: `.claude/rules/kit/pack-security.md`.

Sensitive files changed: {sensitive_files}
Gate evidence (with GT-SEC if it ran): {evidence_dir}
Your input already holds the diff main...task/{task_id} and the gate summary. You have no Bash; read files with Read, Grep.

Check against the OWASP Top 10: access control, cryptography, injection, insecure design, misconfiguration,
vulnerable components, authentication, data and software integrity, logging and monitoring, SSRF.
Also: keys or passwords in code, logs or tests; IAM permissions, network rules, open ports in infrastructure; images running as root.

Answer exactly per the schema: verdict "PASS" or "FAIL"; FAIL when an issue is "high". Each issue has file:line and a fix.
