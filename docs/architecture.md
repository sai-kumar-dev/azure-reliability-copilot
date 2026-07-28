# Architecture

## Context, goals, and non-goals

This portfolio MVP demonstrates an observable Azure-oriented FastAPI workload. It prioritizes
repeatable failures, correlation, investigation, and evidence-grounded summaries. Authentication,
databases, real commerce dependencies, queues, Kubernetes, automated remediation, and log
retrieval are non-goals.

## Components and lifecycle

```mermaid
sequenceDiagram
  Browser->>Correlation middleware: HTTP + optional X-Request-ID
  Correlation middleware->>FastAPI: validated/generated ID
  FastAPI->>Order service: typed command
  Order service-->>FastAPI: result or typed error
  FastAPI-->>Browser: JSON/problem + X-Request-ID
  Correlation middleware->>OpenTelemetry: duration/status/correlation
  OpenTelemetry-->>Application Insights: requests, traces, exceptions
```

Configuration owns validated environment values. The HTTP layer owns contracts and safe errors.
The order service owns deterministic simulation. Logging emits JSON to stdout. Telemetry exports
only when safely configured. Summarizers consume aggregate telemetry; Azure OpenAI falls back to
local logic.

Incident flow: payload validation → provider selection → evidence-only summary → Pydantic output
validation → response with limitations. Correlation uses a context variable for logs, a safe
response header, and the active span.

| Simulation | Delay | Result |
|---|---:|---|
| none | none | 201 |
| payment_timeout | configured | 504 |
| inventory_failure | none | 503 |
| slow_request | configured | 201 |
| validation_error | none | 422 |

Security boundaries are HTTP validation, secret-only environment configuration, constrained AI
input, sanitized boundary exceptions, and least-privilege deployment identity. Trade-offs include
in-process simulation and prepared telemetry: excellent repeatability, but no proof of real
dependency behaviour. Production evolution would add authentication, read-only Monitor queries,
SLOs/alerts, deployment slots, and policy-controlled remediation.
