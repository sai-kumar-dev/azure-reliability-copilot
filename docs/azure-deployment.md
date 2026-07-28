# Azure deployment

Prerequisites: Azure subscription, Azure CLI, Bash, Python 3.12, and permission to create resource
groups and role assignments. Azure resources can incur costs.

1. `az login` and select the intended subscription with `az account set`.
2. Review environment-variable defaults in `scripts/provision_azure.sh`.
3. Run `CONFIRM_AZURE_DEPLOY=YES bash scripts/provision_azure.sh`.
4. Deploy through the GitHub OIDC workflow or `az webapp deploy` with an application zip.
5. Confirm `https://<app>.azurewebsites.net/health/live` and `/health/ready`.
6. Generate traffic, wait briefly for ingestion, then inspect Application Insights Failures,
   Performance, Logs, Application Map, and Live Metrics when available.

Important app settings are `APP_ENV=production`, `ENABLE_AZURE_MONITOR=true`,
`OTEL_SERVICE_NAME=azure-reliability-copilot`, and the secret
`APPLICATIONINSIGHTS_CONNECTION_STRING`. Startup command: `bash startup.sh`.

Configure GitHub using [OIDC instructions](../scripts/configure_github_oidc.md). For Azure OpenAI,
manually provide endpoint, deployment, API version, and API key and set
`ENABLE_AI_SUMMARIZER=true`, `AI_PROVIDER=azure_openai`; use Key Vault references in production.
No Azure OpenAI resource is provisioned by this project.

Cleanup requires the explicit command documented in the README. Verify the named resource group
before running it.
