#!/usr/bin/env bash
# Run from the reviewed main checkout in Google Cloud Shell, in a dedicated project.
set -euo pipefail
cd "$(dirname "$0")/.."
project=${1:?Pass the dedicated Google Cloud project ID}
region=${2:-europe-west2}
google_cloud() { gcloud --project="$project" --quiet "$@"; }
number=$(google_cloud projects describe "$project" --format='value(projectNumber)')
runtime="deepmine-api@$project.iam.gserviceaccount.com"
deployer="deepmine-deploy@$project.iam.gserviceaccount.com"
registry="$region-docker.pkg.dev"
image="$registry/$project/deepmine/dashboard:$(git rev-parse HEAD)"

google_cloud services enable run.googleapis.com artifactregistry.googleapis.com \
  firestore.googleapis.com secretmanager.googleapis.com iam.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com cloudresourcemanager.googleapis.com

if ! google_cloud firestore databases describe --database='(default)' >/dev/null 2>&1; then
  google_cloud firestore databases create --location="$region" --type=firestore-native
fi
if ! google_cloud artifacts repositories describe deepmine --location="$region" >/dev/null 2>&1; then
  google_cloud artifacts repositories create deepmine --repository-format=docker --location="$region"
fi
google_cloud artifacts repositories set-cleanup-policies deepmine --location="$region" \
  --policy=deploy/cleanup.json --no-dry-run

for account in deepmine-api deepmine-deploy; do
  google_cloud iam service-accounts describe "$account@$project.iam.gserviceaccount.com" >/dev/null 2>&1 ||
    google_cloud iam service-accounts create "$account"
done
if ! google_cloud secrets describe deepmine-admin >/dev/null 2>&1; then
  openssl rand -hex 32 | tr -d '\n' | google_cloud secrets create deepmine-admin \
    --replication-policy=automatic --data-file=-
fi
google_cloud secrets add-iam-policy-binding deepmine-admin \
  --member="serviceAccount:$runtime" --role=roles/secretmanager.secretAccessor
google_cloud projects add-iam-policy-binding "$project" --condition=None \
  --member="serviceAccount:$runtime" --role=roles/datastore.user >/dev/null

# Only this workflow on the original repository's main branch may assume the deploy identity.
pool=deepmine-ci
if ! google_cloud iam workload-identity-pools describe "$pool" --location=global >/dev/null 2>&1; then
  google_cloud iam workload-identity-pools create "$pool" --location=global
fi
if ! google_cloud iam workload-identity-pools providers describe github \
  --workload-identity-pool="$pool" --location=global >/dev/null 2>&1; then
  google_cloud iam workload-identity-pools providers create-oidc github \
    --workload-identity-pool="$pool" --location=global \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id" \
    --attribute-condition="assertion.repository_owner_id == '57047926' && assertion.repository_id == '1507578719' && assertion.ref == 'refs/heads/main' && assertion.event_name in ['push','workflow_dispatch'] && assertion.workflow_ref == 'DanielFlockhart/DeepMine/.github/workflows/dashboard.yml@refs/heads/main'"
fi
google_cloud iam service-accounts add-iam-policy-binding "$deployer" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/attribute.repository_id/1507578719"
google_cloud iam service-accounts add-iam-policy-binding "$runtime" \
  --member="serviceAccount:$deployer" --role=roles/iam.serviceAccountUser
google_cloud artifacts repositories add-iam-policy-binding deepmine --location="$region" \
  --member="serviceAccount:$deployer" --role=roles/artifactregistry.writer

google_cloud auth configure-docker "$registry"
docker build --platform linux/amd64 -t "$image" .
docker run --rm -v "$PWD/tests:/app/tests:ro" "$image" python -m pytest -q tests
docker push "$image"
google_cloud run deploy deepmine --region="$region" --image="$image" --port=8000 \
  --service-account="$runtime" --set-env-vars="DM_FIRESTORE_PROJECT=$project" \
  --set-secrets=DM_ADMIN_CODE=deepmine-admin:1 --allow-unauthenticated \
  --min=0 --max=1 --cpu=1 --cpu-throttling --memory=512Mi --concurrency=8
google_cloud run services add-iam-policy-binding deepmine --region="$region" \
  --member="serviceAccount:$deployer" --role=roles/run.developer
url=$(google_cloud run services describe deepmine --region="$region" --format='value(status.url)')
curl -fsS --retry 3 "$url/" -o /dev/null
curl -fsS --retry 3 "$url/api/tour" -o /dev/null
printf 'Dashboard %s\nGitHub Actions variables\nGCP_PROJECT_ID=%s\nGCP_PROJECT_NUMBER=%s\nGCP_REGION=%s\n' \
  "$url" "$project" "$number" "$region"
