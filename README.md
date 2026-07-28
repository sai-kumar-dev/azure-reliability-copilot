# Azure Reliability Copilot

An observable FastAPI reliability lab for deterministic failure investigation on Azure.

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
| `APP_VERSION` | 0.1.0 | Service version |
| `LOG_LEVEL` | INFO | Log threshold |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | empty | **Secret**, Azure export credential |
| `OTEL_SERVICE_NAME` | azure-reliability-copilot | Telemetry service name |
| `ENABLE_AZURE_MONITOR` | true | Attempt export when configured |
| `ENABLE_AI_SUMMARIZER` | false | Enable selected AI provider |
| `AI_PROVIDER` | local | `local` or `azure_openai` |
| `AZURE_OPENAI_ENDPOINT` | empty | Azure OpenAI endpoint |
| `AZURE_OPENAI_API_KEY` | empty | **Secret**, provider key |
| `AZURE_OPENAI_DEPLOYMENT` | empty | Model deployment |
| `AZURE_OPENAI_API_VERSION` | empty | API version |
| `SIMULATED_PAYMENT_TIMEOUT_MS` | 500 | Deterministic delay |
| `SIMULATED_SLOW_REQUEST_MS` | 1200 | Deterministic slow delay |
| `CORS_ALLOWED_ORIGINS` | empty | Comma-separated exact origins |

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
