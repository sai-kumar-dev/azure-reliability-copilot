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
