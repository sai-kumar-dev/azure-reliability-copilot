# Interview guide

## 30 seconds

This is a FastAPI reliability lab that deterministically simulates five order outcomes, correlates
every request through JSON logs and OpenTelemetry, exports safely to Application Insights, and
uses KQL plus an evidence-grounded local or Azure OpenAI summary to support investigation.

## Two minutes and architecture

A small browser calls typed FastAPI endpoints. Middleware validates or creates a request ID,
measures latency, and enriches logs/spans. The service uses configured async delays and typed
exceptions—never randomness. Central handlers return RFC 7807-style responses. Azure Monitor is
optional and fails open. Incident aggregates pass validation into a deterministic summarizer or
Azure OpenAI; provider/validation errors fall back locally. GitHub CI enforces format, lint,
typing, tests, and coverage; OIDC deploy avoids long-lived Azure credentials.

## Likely technical questions

1. **Why middleware?** One boundary consistently owns correlation and total latency.
2. **Why deterministic failures?** Reproducible tests, demos, and telemetry comparisons.
3. **How are exceptions correlated?** Active spans share operation IDs; request IDs appear in
   approved log dimensions and response headers.
4. **Why Azure Monitor distro?** Supported OpenTelemetry-based Azure integration without obsolete
   OpenCensus handlers or duplicate exporters.
5. **What keeps secrets safe?** Environment settings, safe metadata responses, sanitized errors,
   no request-body logging, and OIDC.

## Trade-off questions

1. No database: there is no persistence requirement; it reduces irrelevant failure modes.
2. In-process simulation: credible observability demo, not real dependency resilience proof.
3. BaseHTTPMiddleware: readable MVP boundary; production load testing could motivate pure ASGI.
4. Prepared telemetry: strong data minimization; no live Monitor insight retrieval.
5. Local fallback: reliable and explainable, though less flexible than an LLM.

Responsible AI means evidence-only inputs, uncertainty, constrained output, data minimization,
fallback, and human validation. Azure observability means requests/traces/exceptions, percentiles,
custom failure dimensions, request IDs, and operation-ID joins.

## Live demo

Check readiness; submit success; trigger 504 and 503; show JSON log/request ID; trigger slow 201;
generate traffic; run a KQL query if Azure is available; summarize the sample; compare evidence.
If Azure is unavailable, use local JSON logs, response headers, deterministic scenarios, and the
local summary. Be explicit that dependencies and Azure deployment are simulated/not claimed.

## Current design answers

Process-local telemetry makes the demo immediate and bounded without a database; it is not a
distributed source of truth. Gemini is primary for schema-constrained explanation, Groq provides
provider diversity, and deterministic local analysis guarantees offline operation. Python—not an
LLM—calculates metrics. Schema validation and sanitized aggregates prevent raw-log disclosure and
unsupported output. Cooldown protects quotas after terminal failures; revision-aware caching avoids
repeating identical analysis. No worker, WebSocket, or queue is needed for two-second browser
polling. Multiple App Service workers have separate stores/caches, so production investigation
uses Application Insights. Secrets remain server-side and should use Key Vault references.

Future read-only Application Insights querying would use managed identity, allowlisted KQL
templates, bounded time ranges, tenant authorization, and the same sanitization boundary.
