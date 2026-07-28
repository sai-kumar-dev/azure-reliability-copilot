# Configure GitHub-to-Azure OIDC

1. Create an Entra application and service principal:
   `az ad app create --display-name github-azure-reliability-copilot`, then
   `az ad sp create --id <app-id>`.
2. Assign the service principal `Website Contributor` on the specific Web App (or its
   resource group if the workflow must manage sibling resources). Avoid subscription-wide Owner.
3. Add a federated credential whose issuer is `https://token.actions.githubusercontent.com`,
   subject is `repo:<owner>/<repo>:environment:production`, and audience is
   `api://AzureADTokenExchange`. See `az ad app federated-credential create`.
4. Create a protected GitHub environment named `production`.
5. Add repository/environment secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and
   `AZURE_SUBSCRIPTION_ID`. Add repository variable `AZURE_WEBAPP_NAME`.
6. Run **Deploy Azure** manually and approve the protected environment when configured.

No client secret or publish profile is required. Match the subject exactly to the repository
and environment; a mismatch causes `azure/login` to fail.
