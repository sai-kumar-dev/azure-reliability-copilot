# Security policy

## Supported version

Only the latest `0.1.x` revision is supported while this portfolio MVP is maintained.

Report vulnerabilities using GitHub private vulnerability reporting after the repository owner
enables it. Repository owner: configure a separate security contact before public release; do not
open a public issue containing exploit details or secrets.

Secrets belong in local `.env` (ignored), App Service settings/Key Vault references, or protected
GitHub environment secrets. Never commit, log, return, or paste API keys and connection strings.
Logs exclude request bodies and product identifiers from spans; production retention and access
must follow organizational privacy policy.

Dependencies are pinned and should be reviewed monthly and on security advisories, with CI run
before merging updates.

Known limitations: no authentication, rate limiting, WAF, tenant isolation, persistent audit
store, or automatic secret rotation. Before production, add Entra authentication/authorization,
rate limits, restrictive CORS and network access, Key Vault managed identity, TLS/domain controls,
dependency/container scanning, signed artifacts, hardened headers, threat modeling, alerts,
backups where state is introduced, and an incident-response owner.
