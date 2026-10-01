# Security policy

## Never share credentials

Do not place secrets in agent chat, issues, pull requests, commits, screenshots, generated reports, or example files. This includes private keys, access tokens, service-role keys, database passwords, connection strings, `.env` contents, recovery codes, and signing credentials.

When a secret is detected:

1. Stop packaging and release work.
2. Report only the rule, file, and line. Never reproduce the value.
3. Revoke or rotate the credential in its provider dashboard.
4. Remove it from the working tree and Git history when necessary.
5. Re-run the scan before continuing.

Do not send the exposed value or its replacement in a support request.

## Scanner boundary

The bundled scanner detects high-confidence patterns and risky `.env` files. A passing scan does not prove that a repository contains no secret. Provider-side secret scanning, least-privilege credentials, protected branches, code review, and careful packaging remain necessary.
