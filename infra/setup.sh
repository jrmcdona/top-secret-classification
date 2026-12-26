#!/usr/bin/env bash
# Prepares Azure for Dragnet. Run it once, in Azure Cloud Shell (Bash), from the top folder of the repo:
#   bash infra/setup.sh
# It shows what it will create and asks first. It is safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

REPO=${REPO:-jrmcdona/top-secret-classification}
GROUP=${GROUP:-dragnet}
export LOCATION=${LOCATION:-eastus2}

say() { printf '\n%s\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }

SUBSCRIPTION=$(az account show --query id -o tsv) || stop "Sign in first: az login"
TENANT=$(az account show --query tenantId -o tsv)

# Repositories made after 15 July 2026 sign in with their permanent numbers as well as their names.
INFO=$(curl -fsS "https://api.github.com/repos/$REPO") || stop "GitHub didn't answer for $REPO. Try again in a few minutes."
read -r OWNER_ID REPO_ID CREATED < <(python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["owner"]["id"], r["id"], r["created_at"][:10])' <<<"$INFO")
if [[ $CREATED > 2026-07-14 ]]; then
  export GITHUB_SUBJECT="repo:${REPO%/*}@$OWNER_ID/${REPO#*/}@$REPO_ID:ref:refs/heads/main"
else
  export GITHUB_SUBJECT="repo:$REPO:ref:refs/heads/main"
fi

cat <<TEXT

Subscription:    $(az account show --query name -o tsv)
Region:          $LOCATION
Resource group:  $GROUP

This will create, in that resource group:
  Cosmos DB (free tier, limited to what is free), six model deployments, a container registry (Basic),
  a Container Apps environment, a log workspace, Application Insights, a key vault, storage for images, and two identities without passwords:
  one for the API and the agents, one for GitHub.
Recordings stay switched off until the repository has a variable VOICE with the value true.

These cost money: about 5 US dollars a month for the registry, models by the token, and about 30 to 100 dollars a month
if the containers are left on. infra/demo.sh switches them off. These are estimates, so set a budget alert.
To remove it all later: az group delete --name $GROUP
TEXT
if [[ $(az group exists --name "$GROUP") == true ]]; then
  say "Note: a resource group called $GROUP already exists. These will be added to it. GitHub will be able to change everything in it."
fi
read -rp "Type yes to continue: " OK
[[ $OK == yes ]] || stop "Nothing was created."

say "The release officer's passcode, at least 20 characters. It won't show as you type."
echo "Press Enter to skip, if it is already stored."
read -rsp "Passcode: " OFFICER_PASSCODE; echo
[[ -z $OFFICER_PASSCODE || ${#OFFICER_PASSCODE} -ge 20 ]] || stop "That is too short. Nothing was created."
export OFFICER_PASSCODE

say "Creating. This takes a few minutes."
for p in Microsoft.App Microsoft.CognitiveServices Microsoft.ContainerRegistry Microsoft.DocumentDB Microsoft.Insights Microsoft.Storage Microsoft.KeyVault Microsoft.ManagedIdentity Microsoft.OperationalInsights; do
  az provider register --namespace "$p" --wait --output none
done
az group create --name "$GROUP" --location "$LOCATION" --output none
az deployment group create --resource-group "$GROUP" --name dragnet-models --template-file infra/models.bicep --output none
CLIENT_ID=$(az deployment group create --resource-group "$GROUP" --name dragnet-setup --parameters infra/main.bicepparam \
  --query properties.outputs.githubClientId.value -o tsv)
unset OFFICER_PASSCODE

cat <<TEXT

Azure is ready. Last step, in GitHub: Settings > Secrets and variables > Actions.

Secrets
  AZURE_CLIENT_ID        $CLIENT_ID
  AZURE_TENANT_ID        $TENANT
  AZURE_SUBSCRIPTION_ID  $SUBSCRIPTION

Variables
  AZURE_RESOURCE_GROUP   $GROUP        (add this one last: it turns deployment on)

The next push to main deploys. The demo stays on or off, as it was. To switch it on: bash infra/demo.sh on
TEXT
