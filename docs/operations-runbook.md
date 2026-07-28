# Operations runbook

## Start and exercise

Install development requirements and run `python -m uvicorn app.main:app`. Check `/health/live`
and `/health/ready`. Generate a controlled mix with `scripts/generate_demo_traffic.py`.

## Observe and diagnose

- Confirm stdout contains one JSON object per application event.
- In Application Insights, check request volume first, then Failures/Exceptions and Performance.
- Use KQL latency percentiles and slow-request queries to inspect latency.
- Copy `X-Request-ID` from a response and use the request-ID trace query; use `operation_Id` to
  join requests and exceptions.
- If telemetry is absent: confirm the connection string app setting exists (do not print it),
  `ENABLE_AZURE_MONITOR=true`, outbound connectivity, diagnostic logs, and ingestion delay.
- If logs duplicate: ensure there is only Azure Monitor distro configuration and no second Azure
  logging handler/exporter.
- For App Service 503: inspect deployment logs, startup command, Python runtime, dependency
  installation, `PORT`, health endpoint, and application stdout.

Disable export with `ENABLE_AZURE_MONITOR=false`. Switch to deterministic summaries with
`ENABLE_AI_SUMMARIZER=false` or `AI_PROVIDER=local`.

If a credential is compromised, revoke/rotate it in Azure, update App Service or Key Vault
reference and GitHub environment secrets, restart, confirm health, and inspect audit logs. Never
paste secrets into tickets. Remove all resources only with the explicit destroy command after
verifying the resource-group name.

## Session console and providers

Generate scenarios, filter the request table, open a timeline, and export request/session evidence.
Analysis is user-triggered. Configure Gemini with `GEMINI_API_KEY`/`GEMINI_MODEL`, Groq with
`GROQ_API_KEY`/`GROQ_MODEL`, or manually enable Azure OpenAI with its four settings and
`ENABLE_AZURE_OPENAI=true`. Check `/api/ai/status` without exposing keys. Use
`AI_ALLOW_CLOUD_PROVIDERS=false` for offline mode.

Test fallback safely with mocked tests or by disabling a provider—never damage a real key.
Quota/authentication/transport failures may place that process's provider in cooldown; wait for
expiry or restart in development. `force_refresh=true` bypasses analysis cache. Invalid structured
output and timeouts fall through to the next provider/local. Remove a compromised App Service
setting, rotate it at the provider, update secure storage, and restart.

Reset clears only process-local telemetry/cache. Restart and each worker/instance have independent
state. Application Insights/KQL remain the durable investigation path. Missing telemetry checks:
connection string presence, export toggle, stdout, ingestion delay, and instance/worker selection.
