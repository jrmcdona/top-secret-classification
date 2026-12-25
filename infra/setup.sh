#!/usr/bin/env bash
# Prepares Azure for Dragnet. Run it once, in Azure Cloud Shell (Bash), from the top folder of the repo:
#   bash infra/setup.sh
# It shows what it will create and asks first. It creates no models. It is safe to run again.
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
  a container registry (Basic), a Container Apps environment, a log workspace, a key vault,
  and two identities without passwords: one for the app, one for GitHub.

These cost money, about 20 US dollars a month once the app is running. That is an estimate, so set a budget alert.
To remove it all later: az group delete --name $GROUP
TEXT
if [[ $(az group exists --name "$GROUP") == true ]]; then
  say "Note: a resource group called $GROUP already exists. These will be added to it. GitHub will be able to change everything in it."
fi
read -rp "Type yes to continue: " OK
[[ $OK == yes ]] || stop "Nothing was created."

say "Supabase: Project > Connect > the pooler connection string, with your password in it. It won't show as you paste it."
echo "Press Enter to skip, if it is already stored."
read -rsp "Connection string: " DATABASE_URL; echo
export DATABASE_URL
if [[ -n $DATABASE_URL ]]; then
  [[ $DATABASE_URL =~ ^postgres(ql)?:// ]] || stop "That doesn't start with postgresql://. Nothing was created."
  [[ $DATABASE_URL != *"[YOUR-PASSWORD]"* ]] || stop "Put your database password in place of [YOUR-PASSWORD]. Nothing was created."
  if command -v psql >/dev/null; then
    if ! PGCONNECT_TIMEOUT=15 psql "$DATABASE_URL" -Atqc "select 1" >/dev/null; then stop "The database didn't accept that. Nothing was created."; fi
    PGCONNECT_TIMEOUT=15 psql "$DATABASE_URL" -Atqc "select 1 from dragnet.items limit 1" >/dev/null 2>&1 ||
      say "The database works, but it has no Dragnet tables yet. Apply supabase/migrations/ before the first deployment."
  fi
fi

say "Creating. This takes a few minutes."
for p in Microsoft.App Microsoft.ContainerRegistry Microsoft.KeyVault Microsoft.ManagedIdentity Microsoft.OperationalInsights; do
  az provider register --namespace "$p" --wait --output none
done
az group create --name "$GROUP" --location "$LOCATION" --output none
OUT=$(az deployment group create --resource-group "$GROUP" --name dragnet-setup --parameters infra/main.bicepparam \
  --query "[properties.outputs.githubClientId.value, properties.outputs.appPrincipalId.value]" -o tsv)
unset DATABASE_URL
CLIENT_ID=$(sed -n 1p <<<"$OUT"); APP_ID=$(sed -n 2p <<<"$OUT")

say "Your AI resources in $LOCATION, and the models deployed in them:"
mapfile -t AI < <(az cognitiveservices account list --query "[?location=='$LOCATION' && (kind=='AIServices' || kind=='OpenAI')].[name, resourceGroup, id]" -o tsv)
if [[ ${#AI[@]} -eq 0 ]]; then
  echo "None found in this subscription."
else
  for i in "${!AI[@]}"; do
    IFS=$'\t' read -r NAME RG _ <<<"${AI[$i]}"
    printf '\n%d. %s\n' "$((i + 1))" "$NAME"
    az cognitiveservices account deployment list --name "$NAME" --resource-group "$RG" \
      --query "[].{deployment:name, model:properties.model.name, version:properties.model.version, type:sku.name}" -o table || true
  done
  echo
  read -rp "Which one may the app use? Type its number, or press Enter for none: " N
  if [[ $N =~ ^[1-9][0-9]*$ ]] && ((N <= ${#AI[@]})); then
    IFS=$'\t' read -r NAME _ ID <<<"${AI[$((N - 1))]}"
    az role assignment create --assignee-object-id "$APP_ID" --assignee-principal-type ServicePrincipal \
      --role "Cognitive Services User" --scope "$ID" --output none
    echo "The app may now call the models in $NAME. It needs no key."
  else
    echo "No model access was given. Run this again to add it."
  fi
fi

cat <<TEXT

Azure is ready. Last step, in GitHub: Settings > Secrets and variables > Actions.

Secrets
  AZURE_CLIENT_ID        $CLIENT_ID
  AZURE_TENANT_ID        $TENANT
  AZURE_SUBSCRIPTION_ID  $SUBSCRIPTION

Variables
  SUPABASE_URL           https://<your project>.supabase.co
  AZURE_RESOURCE_GROUP   $GROUP        (add this one last: it turns deployment on)

The next push to main deploys.
TEXT
