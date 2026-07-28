# Azure Reliability Copilot

An observable FastAPI reliability lab for deterministic failure investigation on Azure.

> An observable FastAPI reliability lab with bounded process-local telemetry, Azure Application
> Insights integration, KQL investigation workflows, and schema-validated AI analysis using
> Gemini, Groq, Azure OpenAI, and deterministic local fallback.

## Local Session Telemetry and AI analysis

The browser console records bounded request summaries and correlated business events for the
current process only (default 500 requests/1,000 events). It supports filters, timelines, JSON/CSV
session exports, per-request export, and user-triggered request/session analysis. It stores no
request bodies, arbitrary headers, cookies, credentials, stack traces, or raw logs.

Automatic analysis follows Gemini → Groq → deterministic local. Azure OpenAI is a manual option.
Every cloud result is schema validated; failures use safe reason codes and fall through without
breaking core reliability features. A two-call semaphore bounds cloud concurrency, terminal
failures open a 60-second process-local cooldown, and successful analyses use a bounded cache
keyed by session/request, provider mode, and telemetry revision. `force_refresh` bypasses cache.
Polling never calls AI, and provider clients are created lazily only after a user requests cloud
analysis. Set `AI_ALLOW_CLOUD_PROVIDERS=false` or select Local for offline-only operation.

Local telemetry is non-durable, clears at restart, and differs per worker or App Service instance.
Application Insights remains the durable distributed source of truth.

[![CI](https://github.com/OWNER/azure-reliability-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/azure-reliability-copilot/actions/workflows/ci.yml)

> Replace `OWNER` after creating the GitHub repository. This project has no claimed live deployment.

## Problem and solution

Production diagnosis depends on trustworthy correlation, latency, errors, and evidence—not
guesswork. This compact order simulator produces repeatable operational scenarios, JSON logs,
OpenTelemetry signals, Application Insights-ready telemetry, ten KQL investigations, and a
constrained incident summary. It stays useful locally without Azure or AI credentials.

Key features: five deterministic scenarios; validated `X-Request-ID`; structured UTC JSON logs;
Azure Monitor OpenTelemetry; Application Insights/KQL investigation; local and optional Azure
OpenAI summaries; Responsible AI safeguards; tests, CI, OIDC deployment, and non-root container.

## Architecture

```mermaid
flowchart LR
  B[Browser] --> F[FastAPI] --> S[Order service]
  F --> O[OpenTelemetry] --> A[Application Insights] --> K[KQL]
  I[Incident payload] --> L{Summarizer}
  L --> D[Local deterministic]
  L --> AI[Optional Azure OpenAI]
```

See [architecture](docs/architecture.md).

## Quick start

Python 3.12 is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
cp .env.example .env
python -m uvicorn app.main:app --reload
```

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

Open dashboard `http://localhost:8000`, OpenAPI `/docs`, liveness `/health/live`, and readiness
`/health/ready`.

## Demo flow

1. Start the app and open the dashboard.
2. Submit success, payment timeout, inventory failure, slow, and validation scenarios.
3. Run `python scripts/generate_demo_traffic.py --base-url http://localhost:8000`.
4. In Application Insights, inspect Failures, Performance, Logs, Application Map, and—where
   supported—Live Metrics.
5. Run [the KQL queries](docs/kql-queries.md).
6. Generate a sample incident summary and compare each conclusion with its evidence.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | Azure Reliability Copilot | Display name |
| `APP_ENV` | development | Environment metadata |
| `APP_VERSION` | 0.2.0 | Service version |
| `LOG_LEVEL` | INFO | Log threshold |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | empty | **Secret**, Azure export credential |
| `OTEL_SERVICE_NAME` | azure-reliability-copilot | Telemetry service name |
| `ENABLE_AZURE_MONITOR` | true | Attempt export when configured |
| `AZURE_OPENAI_ENDPOINT` | empty | Azure OpenAI endpoint |
| `AZURE_OPENAI_API_KEY` | empty | **Secret**, provider key |
| `AZURE_OPENAI_DEPLOYMENT` | empty | Model deployment |
| `AZURE_OPENAI_API_VERSION` | empty | API version |
| `SIMULATED_PAYMENT_TIMEOUT_MS` | 500 | Deterministic delay |
| `SIMULATED_SLOW_REQUEST_MS` | 1200 | Deterministic slow delay |
| `CORS_ALLOWED_ORIGINS` | empty | Comma-separated exact origins |

Current analysis settings are `ENABLE_AI_ANALYSIS`, `AI_PRIMARY_PROVIDER`,
`AI_SECONDARY_PROVIDER`, `AI_FINAL_FALLBACK_PROVIDER`, `AI_ALLOW_CLOUD_PROVIDERS`,
`AI_MAX_INPUT_CHARS`, `AI_MAX_EVIDENCE_ITEMS`, `AI_MAX_OUTPUT_TOKENS`,
`AI_MAX_CONCURRENT_REQUESTS`, `AI_PROVIDER_FAILURE_COOLDOWN_SECONDS`,
`AI_INCLUDE_PROVIDER_DIAGNOSTICS`, `GEMINI_API_KEY` (**secret**), `GEMINI_MODEL`,
`GEMINI_TIMEOUT_SECONDS`, `GEMINI_TEMPERATURE`, `GROQ_API_KEY` (**secret**), `GROQ_MODEL`,
`GROQ_TIMEOUT_SECONDS`, `GROQ_TEMPERATURE`, `GROQ_REASONING_EFFORT`,
`ENABLE_AZURE_OPENAI`, `SESSION_MAX_EVENTS`, `SESSION_MAX_REQUESTS`, and
`SESSION_POLL_INTERVAL_SECONDS`. Safe defaults and blank secret placeholders are in `.env.example`.

Direct cloud-provider checks are opt-in and never print keys:

```powershell
python scripts/verify_ai_providers.py --provider gemini
python scripts/verify_ai_providers.py --provider groq
```

A local fallback is intentionally reported as a failed direct cloud verification.

## Quality and containers

Run `python -m pytest`, `python -m pytest --cov=app --cov-fail-under=85`,
`python -m ruff check .`, `python -m ruff format --check .`, `python -m mypy app`, or `make verify`.
PowerShell uses the same `python -m ...` commands.

```bash
docker build -t azure-reliability-copilot .
docker run --rm -p 8000:8000 --env-file .env azure-reliability-copilot
```

## Azure deployment

Install Azure CLI, run `az login`, review costs/names, then:

```bash
CONFIRM_AZURE_DEPLOY=YES bash scripts/provision_azure.sh
```

The script creates a resource group, workspace-based Application Insights, Linux plan, and Web
App; sets the connection string as an app setting; and configures `bash startup.sh`. It does not
create Azure OpenAI. Follow [Azure deployment](docs/azure-deployment.md) and
[GitHub OIDC setup](scripts/configure_github_oidc.md). The workflow verifies health after deploy.
Remove resources with explicit confirmation:

```bash
CONFIRM_AZURE_DESTROY=YES AZURE_RESOURCE_GROUP=rg-reliability-copilot-dev bash scripts/destroy_azure.sh
```

Application Insights may take a short time to ingest telemetry. Use [KQL](docs/kql-queries.md);
for example: `requests | where timestamp > ago(30m) | summarize count() by name, success`.

## Responsible AI and security

The prompt is evidence-only, uses probabilistic language, minimizes data, validates model output,
requires human review, and has a deterministic local fallback. See [Responsible AI](docs/responsible-ai.md)
and [Security](SECURITY.md).

## Limitations and realistic next steps

Dependencies are simulated; there is no authentication or automatic Azure log retrieval; the
summary accepts prepared aggregates; Azure OpenAI is optional; and this is not an incident
management system. Alerting and remediation are out of scope. Reasonable next steps are read-only
Monitor queries, authenticated access, alert rules, modest charts, deployment slots, load tests,
and SLO tracking.

## Interview talking points

Determinism makes demos and tests reproducible; no persistent domain state means no database is
needed. The local summary ensures offline reliability. Middleware validates/generates one request
ID and propagates it through headers, logs, and spans. KQL links requests, traces, and exceptions
by operation ID. Responsible AI combines evidence constraints, uncertainty, validation, and human
review. A production version would add auth, SLOs, alerting, resilience policies, deployment slots,
and controlled Monitor access.

**Resume bullet:** “Built an observable FastAPI service with deterministic failure simulation,
request correlation, structured logging, Azure Application Insights instrumentation, and
KQL-based operational analysis; added an evidence-grounded incident summarizer with local fallback
and Responsible AI safeguards.”
