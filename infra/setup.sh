#!/usr/bin/env bash
# Puts NightFlight online. Run it from your own computer, after "az login".
# Safe to run again: it only changes what is different.
#
#   ./infra/setup.sh
#   REGION=koreacentral ./infra/setup.sh     another region, only before the first success

set -euo pipefail
cd "$(dirname "$0")/.."

REGION="${REGION:-austriaeast}"
GROUP="nightflight"
REPO="Akash-Balaji003/NightFlight"
IMAGES="ghcr.io/akash-balaji003/nightflight"

stop() { echo; echo "STOPPED: $1" >&2; exit 1; }
step() { echo; echo "== $1"; }

step "Checking that everything is ready"
command -v az > /dev/null || stop "the Azure tool is missing, run: brew install azure-cli"
az account show > /dev/null 2>&1 || stop "you are not logged in, run: az login"
FILES="replay.json forecast.json champion.joblib training_table.csv"
for file in $FILES; do
  [ -f "data/live/$file" ] || stop "data/live/$file is missing, run: uv run ml/export_champion.py"
done
for image in web daily; do
  token=$(curl -s "https://ghcr.io/token?scope=repository:${IMAGES#ghcr.io/}-$image:pull" \
    | sed -n 's/.*"token":"\([^"]*\)".*/\1/p')
  curl -sf -o /dev/null -H "Authorization: Bearer $token" \
    -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json" \
    "https://ghcr.io/v2/${IMAGES#ghcr.io/}-$image/manifests/latest" \
    || stop "the image nightflight-$image is not there or not public yet"
done
echo "logged in, data and images found"

step "Looking up the numbers of the GitHub repository"
# new repositories are recognised by their name and number, so nobody can take over the name
info=$(curl -sf "https://api.github.com/repos/$REPO") || stop "$REPO is not public"
subject=$(printf '%s' "$info" | python3 -c '
import json, sys
repo = json.load(sys.stdin)
owner = repo["owner"]
print("repo:%s@%s/%s@%s:ref:refs/heads/main" % (owner["login"], owner["id"], repo["name"], repo["id"]))')
echo "$subject"

step "Switching on the Azure services we use (takes a few minutes the first time)"
for service in Microsoft.App Microsoft.OperationalInsights Microsoft.Storage Microsoft.ManagedIdentity; do
  az provider register --namespace "$service" --wait --output none
  echo "$service"
done
az extension add --name containerapp --upgrade --yes --only-show-errors

step "Creating everything in $REGION (about 5 minutes)"
az group create --name "$GROUP" --location "$REGION" --output none
az deployment group create --resource-group "$GROUP" --name nightflight \
  --template-file infra/main.bicep --output none \
  --parameters webImage="$IMAGES-web" dailyImage="$IMAGES-daily" githubSubject="$subject"
output() {
  az deployment group show --resource-group "$GROUP" --name nightflight \
    --query "properties.outputs.$1.value" --output tsv
}
url=$(output url)
storage=$(output storageName)

step "Copying the data and the champion to the shared folder"
key=$(az storage account keys list --resource-group "$GROUP" --account-name "$storage" \
  --query "[0].value" --output tsv)
for file in $FILES; do
  # the online files change by themselves later, so an old copy from this computer must not win
  there=$(AZURE_STORAGE_KEY="$key" az storage file exists --account-name "$storage" \
    --share-name live --path "$file" --only-show-errors --query exists --output tsv)
  if [ "$there" = "true" ]; then
    echo "$file is already there, kept"
    continue
  fi
  AZURE_STORAGE_KEY="$key" az storage file upload --account-name "$storage" --share-name live \
    --source "data/live/$file" --path "$file" --no-progress --only-show-errors --output none
  echo "$file copied"
done

step "Running the daily job once, to see that it works"
job() { az containerapp job "$@" --resource-group "$GROUP" --name nightflight-daily --only-show-errors; }
job start --output none
status=""
for _ in $(seq 1 40); do
  sleep 10
  status=$(job execution list --query "[0].properties.status" --output tsv)
  case "$status" in Succeeded | Failed) break ;; esac
done
echo "${status:-no answer yet}"
[ "$status" = "Succeeded" ] || echo "Look at the job nightflight-daily in the Azure portal, under Execution history"

step "Waking up the site"
curl -s --retry 10 --retry-delay 6 --retry-all-errors --max-time 60 "$url/api/health" || true
echo

cat <<DONE

Your site: $url

Last step: give GitHub these three values, then every push goes online by itself.
Open https://github.com/$REPO/settings/variables/actions and choose "New repository variable":

  AZURE_CLIENT_ID        $(output githubClientId)
  AZURE_TENANT_ID        $(az account show --query tenantId --output tsv)
  AZURE_SUBSCRIPTION_ID  $(az account show --query id --output tsv)

These are addresses, not passwords.
DONE
