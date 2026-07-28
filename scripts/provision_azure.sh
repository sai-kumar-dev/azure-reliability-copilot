#!/usr/bin/env bash
set -euo pipefail
: "${CONFIRM_AZURE_DEPLOY:=NO}"
: "${AZURE_LOCATION:=eastus}"
: "${AZURE_RESOURCE_GROUP:=rg-reliability-copilot-dev}"
: "${AZURE_APP_NAME:=reliability-copilot-${RANDOM}-${RANDOM}}"
: "${AZURE_APP_SERVICE_PLAN:=plan-reliability-copilot}"
: "${AZURE_LOG_ANALYTICS_WORKSPACE:=log-reliability-copilot}"
: "${AZURE_APPLICATION_INSIGHTS_NAME:=appi-reliability-copilot}"
: "${AZURE_APP_SERVICE_SKU:=B1}"
command -v az >/dev/null || { echo "Azure CLI is required."; exit 1; }
az account show >/dev/null || { echo "Run az login first."; exit 1; }
echo "Azure resources can incur costs."
echo "Plan: $AZURE_RESOURCE_GROUP in $AZURE_LOCATION; web app $AZURE_APP_NAME; SKU $AZURE_APP_SERVICE_SKU"
[[ "$CONFIRM_AZURE_DEPLOY" == "YES" ]] || { echo "Set CONFIRM_AZURE_DEPLOY=YES to continue."; exit 1; }
az group create -n "$AZURE_RESOURCE_GROUP" -l "$AZURE_LOCATION" >/dev/null
az monitor log-analytics workspace create -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_LOG_ANALYTICS_WORKSPACE" -l "$AZURE_LOCATION" >/dev/null
WORKSPACE_ID="$(az monitor log-analytics workspace show -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_LOG_ANALYTICS_WORKSPACE" --query id -o tsv)"
az monitor app-insights component create -g "$AZURE_RESOURCE_GROUP" -a "$AZURE_APPLICATION_INSIGHTS_NAME" -l "$AZURE_LOCATION" --workspace "$WORKSPACE_ID" >/dev/null
CONNECTION="$(az monitor app-insights component show -g "$AZURE_RESOURCE_GROUP" -a "$AZURE_APPLICATION_INSIGHTS_NAME" --query connectionString -o tsv)"
az appservice plan create -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_APP_SERVICE_PLAN" --is-linux --sku "$AZURE_APP_SERVICE_SKU" >/dev/null
az webapp create -g "$AZURE_RESOURCE_GROUP" -p "$AZURE_APP_SERVICE_PLAN" -n "$AZURE_APP_NAME" --runtime "PYTHON:3.12" >/dev/null
az webapp config appsettings set -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_APP_NAME" --settings \
  APP_ENV=production ENABLE_AZURE_MONITOR=true OTEL_SERVICE_NAME=azure-reliability-copilot \
  APPLICATIONINSIGHTS_CONNECTION_STRING="$CONNECTION" SCM_DO_BUILD_DURING_DEPLOYMENT=true >/dev/null
az webapp config set -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_APP_NAME" --startup-file "bash startup.sh" >/dev/null
echo "Created https://${AZURE_APP_NAME}.azurewebsites.net"
echo "Cleanup: CONFIRM_AZURE_DESTROY=YES AZURE_RESOURCE_GROUP=$AZURE_RESOURCE_GROUP bash scripts/destroy_azure.sh"
