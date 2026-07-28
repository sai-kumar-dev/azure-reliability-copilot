#!/usr/bin/env bash
set -euo pipefail
: "${AZURE_RESOURCE_GROUP:=}"
: "${CONFIRM_AZURE_DESTROY:=NO}"
[[ -n "$AZURE_RESOURCE_GROUP" ]] || { echo "AZURE_RESOURCE_GROUP must be set."; exit 1; }
echo "Resource group to delete: $AZURE_RESOURCE_GROUP"
[[ "$CONFIRM_AZURE_DESTROY" == "YES" ]] || { echo "Set CONFIRM_AZURE_DESTROY=YES to continue."; exit 1; }
az group delete --name "$AZURE_RESOURCE_GROUP" --yes --no-wait
echo "Deletion requested for $AZURE_RESOURCE_GROUP."
