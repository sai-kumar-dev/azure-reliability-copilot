# Azure Reliability Copilot

[![CI](https://github.com/sai-kumar-dev/azure-reliability-copilot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sai-kumar-dev/azure-reliability-copilot/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115.12-009688)
[![License](https://img.shields.io/github/license/sai-kumar-dev/azure-reliability-copilot)](LICENSE)
[![Release v0.2.1](https://img.shields.io/badge/release-v0.2.1-blue)](https://github.com/sai-kumar-dev/azure-reliability-copilot/releases/tag/v0.2.1)
![Tests](https://img.shields.io/badge/tests-116%20passed-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-92.54%25-brightgreen)

An observable FastAPI reliability lab for deterministic failure simulation, correlated
process-local telemetry, Azure Application Insights investigation workflows, and schema-validated
AI analysis using Gemini, Groq, Azure OpenAI, and deterministic local fallback.

The project demonstrates reliability engineering, request and event correlation, structured
telemetry, failure and latency investigation, responsible AI analysis, Azure observability
readiness, resilient provider fallback, and production-minded testing and security.

Local telemetry is bounded, process-local, and non-durable: it clears when the process restarts
and is isolated per worker. Application Insights is the intended durable, distributed source of
truth. Cloud AI analysis is advisory, while deterministic local analysis remains available
without API keys. This repository does not claim a verified Azure deployment or live Application
Insights ingestion.

## Key capabilities

### Reliability simulation

- Five deterministic order scenarios: successful order, payment timeout, inventory failure, slow
  successful request, and controlled validation rejection.
- Canonical failure types and repeatable timing controls make tests and demonstrations
  reproducible.

### Observability

- Validated request-ID propagation across response headers, structured JSON logs, spans, request
  summaries, and correlated business-event timelines.
- OpenTelemetry instrumentation with optional Azure Monitor/Application Insights export and KQL
  investigation workflows.
- Bounded process-local telemetry with business versus internal request categorization.
- Session reliability metrics, relative request timelines, and status, route, failure, success,
  health, static, and internal filters.
- JSON and CSV session exports plus per-request JSON export.

### AI analysis

- User-triggered request and session analysis with Gemini as the primary provider, Groq as cloud
  fallback, and deterministic local analysis as the final fallback.
- Optional Azure OpenAI manual path, provider cooldown, bounded cloud concurrency, and a
  revision-aware bounded analysis cache.
- Provider-specific structured-output schemas with Pydantic validation.

### Security and Responsible AI

- Recursive telemetry sanitization, bounded inputs and outputs, server-side secrets, safe provider
  failure classifications, and no raw prompt or response logging.
- Evidence-grounded advisory language, stated limitations, human validation, and a cloud-disable
  local-only mode.

### Engineering quality

- Typed FastAPI/Pydantic implementation, pinned dependencies, CI, automated tests, coverage
  enforcement, Ruff formatting/linting, Mypy, and non-root container configuration.

## Architecture

```mermaid
flowchart TD
    Browser[Browser Dashboard]
    API[FastAPI Application]
    Middleware[Request Correlation Middleware]
    Order[Order Simulation Service]
    Store[Bounded Session Telemetry Store]
    Local[Deterministic Local Analyzer]
    Orchestrator[AI Analysis Orchestrator]
    Gemini[Google Gemini]
    Groq[Groq GPT-OSS]
    AzureAI[Azure OpenAI Optional]
    Logs[Structured JSON Logs]
    OTel[OpenTelemetry]
    AppInsights[Azure Application Insights]
    KQL[KQL Investigation]

    Browser --> API
    API --> Middleware
    Middleware --> Order
    Middleware --> Store
    Order --> Store
    API --> Orchestrator
    Store --> Local
    Orchestrator --> Gemini
    Gemini -. fallback .-> Groq
    Groq -. fallback .-> Local
    Orchestrator -. manual mode .-> AzureAI
    Middleware --> Logs
    Middleware --> OTel
    OTel --> AppInsights
    AppInsights --> KQL
```

Dashboard polling and control requests are excluded from business metrics, but internal traffic
remains logged and traced. Analysis cache keys include session revision, analysis scope, request
or session identity, and provider mode. Gemini and Groq use separate provider-specific schema
adapters. A local fallback is reported as fallback—not as successful cloud verification.

See the detailed [architecture](docs/architecture.md).

## Reliability metric semantics

| Metric | Meaning |
|---|---|
| `total_business_requests` | Completed order-simulation requests only |
| `successful_requests` | Business requests with successful HTTP outcomes |
| `client_error_requests` | Client rejections, including HTTP 422 validation outcomes |
| `server_error_requests` | Business requests with server-side failure outcomes |
| `server_error_rate_percentage` | Server errors divided by total business requests |
| `slow_successful_requests` | Successful requests whose latency crosses the slow threshold |
| `average_latency_ms` | Mean latency across included business requests |
| `p95_latency_ms` | Nearest-rank 95th percentile business-request latency |
| `dominant_server_failure` | Most frequent canonical server failure type |

HTTP 422 outcomes are controlled client rejections, not infrastructure failures. Slow HTTP 201
scenarios count as slow successes and cannot become the dominant server failure. Dashboard
polling, analysis, export, reset, health, static, and other control traffic do not affect business
metrics.

## Provider-specific structured output

Gemini uses the official `google-genai` SDK with `response_json_schema`; Groq uses its strict JSON
Schema response format. Groq schemas recursively set `additionalProperties: false` on every
object and explicitly require every property. Each provider has its own adapter rather than one
universal transformed schema, and every returned object is validated again with the appropriate
Pydantic model.

Live request and session structured-output calls were verified directly for both providers:

- Gemini: `gemini-3.6-flash` with `google-genai==2.14.0`
- Groq: `openai/gpt-oss-120b` with `groq==1.6.0`

Provider failures expose safe classifications. API keys, raw prompts, provider response bodies,
authorization data, and hidden reasoning are not exposed.

## Quick start

Python 3.12 is the official CI and container target. A compatible newer local Python may work,
but it is not the official target.

```powershell
cd "C:\path\to\azure-reliability-copilot"

python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

Open the dashboard at `http://localhost:8000`, OpenAPI at `/docs`, liveness at `/health/live`,
and readiness at `/health/ready`. API keys are optional; the deterministic local analyzer works
without cloud credentials.

## Configuration

Defaults below match the application and [.env.example](.env.example). Empty values are
unconfigured.

### Application

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `Azure Reliability Copilot` | Display name |
| `APP_ENV` | `development` | Environment metadata |
| `APP_VERSION` | `0.2.1` | Service version |
| `LOG_LEVEL` | `INFO` | Log threshold |
| `OTEL_SERVICE_NAME` | `azure-reliability-copilot` | Telemetry service name |

### Azure Monitor

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_AZURE_MONITOR` | `true` | Enable export when configured |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | empty | **Secret:** Azure Monitor export credential |

### General AI controls

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_AI_SUMMARIZER` | `false` | Enable the legacy incident-summary analyzer |
| `AI_PROVIDER` | `local` | Legacy incident-summary provider (`local` or `azure_openai`) |
| `ENABLE_AI_ANALYSIS` | `true` | Enable request/session analysis |
| `AI_PRIMARY_PROVIDER` | `gemini` | Automatic primary provider |
| `AI_SECONDARY_PROVIDER` | `groq` | Automatic cloud fallback |
| `AI_FINAL_FALLBACK_PROVIDER` | `local` | Final deterministic fallback |
| `AI_ALLOW_CLOUD_PROVIDERS` | `true` | Permit user-triggered cloud calls |
| `AI_MAX_INPUT_CHARS` | `12000` | Sanitized input bound |
| `AI_MAX_EVIDENCE_ITEMS` | `20` | Evidence item bound |
| `AI_MAX_OUTPUT_TOKENS` | `1200` | Provider output-token setting |
| `AI_MAX_CONCURRENT_REQUESTS` | `2` | Cloud concurrency bound |
| `AI_PROVIDER_FAILURE_COOLDOWN_SECONDS` | `60` | Process-local provider cooldown |
| `AI_INCLUDE_PROVIDER_DIAGNOSTICS` | `false` | Include safe diagnostic metadata |

### Gemini

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | **Secret:** server-side Gemini credential |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Gemini model |
| `GEMINI_TIMEOUT_SECONDS` | `12` | Request timeout |
| `GEMINI_TEMPERATURE` | `0.1` | Generation temperature |

### Groq

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | empty | **Secret:** server-side Groq credential |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model |
| `GROQ_TIMEOUT_SECONDS` | `10` | Request timeout |
| `GROQ_TEMPERATURE` | `0.1` | Generation temperature |
| `GROQ_REASONING_EFFORT` | `low` | GPT-OSS reasoning effort |

### Azure OpenAI

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_AZURE_OPENAI` | `false` | Enable the optional manual provider |
| `AZURE_OPENAI_ENDPOINT` | empty | Azure OpenAI endpoint |
| `AZURE_OPENAI_API_KEY` | empty | **Secret:** server-side Azure OpenAI credential |
| `AZURE_OPENAI_DEPLOYMENT` | empty | Deployment name |
| `AZURE_OPENAI_API_VERSION` | empty | API version |

### Session telemetry

| Variable | Default | Purpose |
|---|---|---|
| `SESSION_MAX_EVENTS` | `1000` | Process-local event bound |
| `SESSION_MAX_REQUESTS` | `500` | Process-local request bound |
| `SESSION_POLL_INTERVAL_SECONDS` | `2` | Dashboard polling interval |

### Simulation settings

| Variable | Default | Purpose |
|---|---|---|
| `SIMULATED_PAYMENT_TIMEOUT_MS` | `500` | Payment-timeout delay |
| `SIMULATED_SLOW_REQUEST_MS` | `1200` | Slow-success delay |

### CORS

| Variable | Default | Purpose |
|---|---|---|
| `CORS_ALLOWED_ORIGINS` | empty | Comma-separated exact origins |

The legacy incident-summary settings are separate from request/session analysis.

## Responsible AI

AI providers receive only sanitized, bounded telemetry. Numerical reliability metrics are
calculated deterministically; models explain supplied evidence but do not establish final root
cause. Models cannot browse, call tools, or remediate incidents, and human validation is required.
Local-only mode prevents cloud AI calls. Cloud providers have distinct data-handling, retention,
and quota terms. No prompt or complete provider response is logged by default.

See [Responsible AI safeguards](docs/responsible-ai.md) and [Security](SECURITY.md).

## Quality and verification

Verified for release `v0.2.1`:

```text
116 automated tests
92.54% statement coverage
Ruff formatting passed
Ruff lint passed
Mypy passed
Local verification script passed
Live Gemini request and session structured output verified
Live Groq request and session structured output verified
```

The automated tests do not call real cloud APIs. Real provider calls were verified separately
with the direct verifier. Azure App Service deployment and Application Insights ingestion are not
yet claimed as verified. Docker is configured but is not claimed as verified until an engine
build succeeds.

```powershell
python -m compileall -q app tests scripts
python -m ruff format --check .
python -m ruff check .
python -m mypy app
python -m pytest
python -m pytest --cov=app --cov-report=term-missing --cov-report=xml --cov-fail-under=85
python scripts/verify_local.py
```

Direct provider verification requires valid server-side API keys:

```powershell
python scripts/verify_ai_providers.py --provider gemini --mode request
python scripts/verify_ai_providers.py --provider gemini --mode session
python scripts/verify_ai_providers.py --provider groq --mode request
python scripts/verify_ai_providers.py --provider groq --mode session
```

## Three-minute demo

1. Reset the local business session.
2. Leave dashboard polling active and show that it does not change business metrics.
3. Trigger success, validation rejection, payment timeout, inventory failure, and slow success.
4. Show client errors, server errors, slow successes, and P95 latency.
5. Open a request and inspect its correlated event timeline.
6. Analyze that request using Gemini.
7. Analyze the session using Groq.
8. Explain the separate Gemini and Groq schema adapters.
9. Select Local mode or remove provider keys to demonstrate deterministic fallback.
10. Export request telemetry and session JSON/CSV.
11. Explain why Application Insights remains the durable, distributed source of truth.

## Azure readiness

The repository contains Azure provisioning, OIDC deployment, and KQL investigation guidance, but
this release does not claim that Azure App Service deployment or Application Insights ingestion
has been verified. Review costs and naming before using the scripts. See
[Azure deployment](docs/azure-deployment.md), [GitHub OIDC setup](scripts/configure_github_oidc.md),
and [KQL queries](docs/kql-queries.md).

## Portfolio and resume wording

**Portfolio description**

> An observable FastAPI reliability lab with bounded process-local telemetry, Azure Application
> Insights integration, KQL investigation workflows, and schema-validated AI analysis using
> Gemini, Groq, Azure OpenAI, and deterministic local fallback.

**Resume bullet before verified Azure deployment**

> Built an observable FastAPI reliability service with deterministic failure simulation,
> correlated process-local telemetry, structured logging, request/session analysis, and
> provider-specific schema-validated AI using Gemini, Groq, and deterministic local fallback;
> validated with 116 tests and 92.5% statement coverage.

**Resume bullet after verified Azure deployment — use only after deployment verification**

> Built and deployed an observable FastAPI reliability service on Azure App Service, correlating
> requests, operational events, failures, and latency through Application Insights; implemented
> KQL investigations and schema-validated AI analysis with Gemini, Groq, and deterministic local
> fallback, supported by 116 tests and 92.5% coverage.

The post-deployment bullet is not currently valid.

## Limitations

Dependencies are simulated. The lab has no authentication, persistent local telemetry, automatic
Azure log retrieval, or incident remediation. Process-local state differs across workers.
Production use would require authentication and authorization, tenant isolation, restrictive
CORS/networking, durable operational telemetry, alerting, secret management, rate limiting,
retention controls, and load/security testing.
