# Security policy

## Supported version

Only the latest `0.2.x` revision is supported while this portfolio MVP is maintained.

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

Gemini, Groq, and Azure OpenAI calls are server-side only; keys never enter browser assets.
Production should use managed secret storage/Key Vault references, restrictive App Service
settings access, and documented rotation. Prompts and raw provider responses are not logged.
Sanitization, input/output bounds, schema validation, cloud concurrency limits, cooldown, and
local-only/cloud-disable modes reduce exposure and quota abuse. Exports remain accessible to any
network client because this MVP intentionally has no authentication; protect the service before
using non-synthetic telemetry.
