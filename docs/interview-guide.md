# Interview guide

## 30 seconds

This is a FastAPI reliability lab that deterministically simulates five order outcomes, correlates
requests and business events through JSON logs and OpenTelemetry, supports Application Insights
and KQL investigation workflows, and provides schema-validated Gemini, Groq, Azure OpenAI, and
deterministic local analysis.

## Two minutes and architecture

A small browser calls typed FastAPI endpoints. Middleware validates or creates a request ID,
measures latency, and enriches logs/spans. The service uses configured async delays and typed
exceptions—never randomness. Central handlers return RFC 7807-style responses. Azure Monitor is
optional and fails open. Sanitized telemetry passes through provider-specific Gemini or Groq
schemas and Pydantic validation; provider failures fall back safely to deterministic local
analysis. Azure OpenAI remains an optional manual path. GitHub CI enforces format, lint, typing,
tests, and coverage; OIDC deployment avoids long-lived Azure credentials.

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

## Three-minute live demo

1. Reset the session and show that polling does not affect business metrics.
2. Trigger success, validation, timeout, inventory, and slow scenarios.
3. Compare client errors, server errors, slow successes, and P95 latency.
4. Open a correlated request timeline and analyze the request with Gemini.
5. Analyze the session with Groq and explain the separate schema adapters.
6. Select Local mode to demonstrate deterministic fallback.
7. Export request and session telemetry.
8. Explain why Application Insights remains the durable distributed source.

Be explicit that dependencies are simulated and Azure deployment is not currently claimed.

## Portfolio and resume wording

**Portfolio description:** An observable FastAPI reliability lab with bounded process-local
telemetry, Azure Application Insights integration, KQL investigation workflows, and
schema-validated AI analysis using Gemini, Groq, Azure OpenAI, and deterministic local fallback.

**Resume bullet before verified Azure deployment:** Built an observable FastAPI reliability
service with deterministic failure simulation, correlated process-local telemetry, structured
logging, request/session analysis, and provider-specific schema-validated AI using Gemini, Groq,
and deterministic local fallback; validated with 116 tests and 92.5% statement coverage.

**Resume bullet after verified Azure deployment — use only after deployment verification:** Built
and deployed an observable FastAPI reliability service on Azure App Service, correlating requests,
operational events, failures, and latency through Application Insights; implemented KQL
investigations and schema-validated AI analysis with Gemini, Groq, and deterministic local
fallback, supported by 116 tests and 92.5% coverage.

The post-deployment bullet is not currently valid.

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
