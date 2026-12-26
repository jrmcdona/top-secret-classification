#!/usr/bin/env bash
# Switches the agents on or off:  bash infra/demo.sh on|off
# Off, they cost nothing. The API is always on, and takes tips either way. What they were working on waits in Cosmos DB.
# The agents are stopped, not scaled to zero: without an address to call, Azure leaves the last copy running.
set -euo pipefail
GROUP=${GROUP:-dragnet}
case ${1:-} in on) DO=start WANT=Running ;; off) DO=stop WANT=Stopped ;; *) echo "Usage: bash infra/demo.sh on|off" >&2; exit 1 ;; esac
ID=$(az group show --name "$GROUP" --query id -o tsv | tr -d '\r') || { echo "No resource group called $GROUP in this subscription. Check: az account show" >&2; exit 1; }
FAILED=0; PIDS=()
AGENTS=$(az containerapp list --resource-group "$GROUP" --query "[?starts_with(name, 'dragnet-') && name!='dragnet-api'].name" -o tsv | tr -d '\r')
[[ -n $AGENTS ]] || { echo "No agents found. Nothing was started or stopped." >&2; exit 1; }
for APP in $AGENTS; do
  az rest --method post --url "https://management.azure.com$ID/providers/Microsoft.App/containerApps/$APP/$DO?api-version=2024-03-01" --output none & PIDS+=($!)
done
for P in "${PIDS[@]}"; do wait "$P" || FAILED=1; done
[[ $FAILED == 0 ]] || { echo "Not every app was switched. Run it again." >&2; exit 1; }
for _ in $(seq 30); do  # it takes a while to happen, so look before saying so
  LEFT=$(az containerapp list --resource-group "$GROUP" --query "length([?name!='dragnet-api' && properties.runningStatus!='$WANT'])" -o tsv | tr -d '\r')
  [[ $LEFT == 0 ]] && { echo "The demo is $1."; exit 0; }
  sleep 4
done
echo "$LEFT agents are not $WANT yet. Look again in a minute: az containerapp list -g $GROUP -o table" >&2; exit 1
