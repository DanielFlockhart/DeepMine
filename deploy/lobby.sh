#!/usr/bin/env bash
# Run from Cloud Shell or another Bash shell with an authenticated gcloud CLI.
set -euo pipefail
cd "$(dirname "$0")"
project=deepmine-67959
region=europe-west2
zone=europe-west2-b
name=deepmine-lobby
network=deepmine-arenas
account="$name@$project.iam.gserviceaccount.com"
worker="deepmine-worker@$project.iam.gserviceaccount.com"
machine=${LOBBY_MACHINE:-e2-standard-2}
names=${LOBBY_NAMES:-}
clients=${LOBBY_CLIENTS:-0.0.0.0/0}
gc() { gcloud --quiet --project="$project" "$@"; }
compute() { gc compute "$@"; }
fail() { echo "$*" >&2; exit 1; }
[[ $machine == e2-standard-2 || $machine == e2-medium ]] || fail 'Select e2-standard-2 or e2-medium'
case ${1:-plan} in
  plan)
    echo "$project | $zone | $machine | 30 GB pd-balanced | reserved IPv4 | daily snapshots for 7 days"
    echo "Lobby from $clients on TCP 25565 and 25566. Arena TCP 25565 from lobby service account only."
    echo "Java online mode. Accounts: ${names:-unset, deployment blocked}. No changes made."
    exit 0 ;;
  status)
    compute instances describe "$name" --zone="$zone" --format='table(name,status,machineType.basename(),networkInterfaces[0].accessConfigs[0].natIP)'
    compute disks describe "$name" --zone="$zone" --format='value(resourcePolicies)'
    exit 0 ;;
  apply) [[ ${2:-} == --accept-eula ]] || fail 'Review the Minecraft EULA first' ;;
  *) fail 'Use plan, status, or apply --accept-eula' ;;
esac
python3 - "$names" "$clients" <<'PY'
import ipaddress,re,sys
names,clients=sys.argv[1:]
if names!="*" and (len(names)>255 or any(not re.fullmatch("[A-Za-z0-9_]{1,16}",n) or n.lower() in ("red","blue") for n in names.split(","))):
    sys.exit("Set LOBBY_NAMES to comma-separated Java account names or explicitly choose *")
ipaddress.IPv4Network(clients)
PY
api=$(gc run services describe deepmine --region="$region" --format='value(status.url)')
image=$(gc run services describe deepmine --region="$region" --format=json | python3 -c '
import json,sys
env=json.load(sys.stdin)["spec"]["template"]["spec"]["containers"][0]["env"]
print(next(x["value"] for x in env if x["name"]=="DM_WORKER_IMAGE"))')
[[ $api =~ ^https://[a-zA-Z0-9.-]+\.run\.app$ ]] || fail 'Check the Cloud Run URL'
[[ $image == "$region-docker.pkg.dev/$project/deepmine/dashboard@sha256:"* && ${image##*:} =~ ^[a-f0-9]{64}$ ]] || fail 'Deploy the dashboard first'
gc iam service-accounts describe "$worker" >/dev/null
if ! gc iam service-accounts describe "$account" >/dev/null 2>&1; then
  gc iam service-accounts create "$name" --display-name="DeepMine lobby"
fi
subject=$(gc iam service-accounts describe "$account" --format='value(uniqueId)')
[[ $subject =~ ^[0-9]+$ ]] || fail 'Invalid service account'
gc artifacts repositories add-iam-policy-binding deepmine --location="$region" \
  --member="serviceAccount:$account" --role=roles/artifactregistry.reader >/dev/null
compute networks describe "$network" >/dev/null 2>&1 ||
  compute networks create "$network" --subnet-mode=custom
subnet() {
  compute networks subnets describe "$1" --region="$region" >/dev/null 2>&1 ||
    compute networks subnets create "$1" --region="$region" --network="$network" --range="$2" --enable-private-ip-google-access
  [[ $(compute networks subnets describe "$1" --region="$region" --format='value(ipCidrRange)') == "$2" ]] || fail 'Unexpected subnet range'
}
subnet "$network" 10.81.0.0/24
subnet "$name" 10.82.0.0/28
firewall() {
  local rule=$1
  shift
  if compute firewall-rules describe "$rule" >/dev/null 2>&1; then
    [[ $(compute firewall-rules describe "$rule" --format='value(network.basename())') == "$network" ]] || fail 'Unexpected firewall network'
    compute firewall-rules update "$rule" "$@"
  else
    compute firewall-rules create "$rule" --network="$network" --direction=INGRESS "$@"
  fi
}
firewall "$name-to-arena" --source-service-accounts="$account" --target-service-accounts="$worker" --allow=tcp:25565
firewall "$name-iap" --source-ranges=35.235.240.0/20 --target-service-accounts="$account" --allow=tcp:22
compute resource-policies describe "$name" --region="$region" >/dev/null 2>&1 ||
  compute resource-policies create snapshot-schedule "$name" --region="$region" --daily-schedule \
    --start-time=03:00 --max-retention-days=7 --on-source-disk-delete=apply-retention-policy
compute addresses describe "$name" --region="$region" >/dev/null 2>&1 ||
  compute addresses create "$name" --region="$region"
ip=$(compute addresses describe "$name" --region="$region" --format='value(address)')
[[ $ip =~ ^[0-9.]+$ ]] || fail 'No static address'
boot=$(python3 -c 'import uuid; print(uuid.uuid4())')
metadata="^|^dm-boot=$boot|dm-api=$api|dm-image=$image|dm-ip=$ip|dm-names=$names|dm-eula=accepted|block-project-ssh-keys=TRUE|enable-oslogin=TRUE"
if compute instances describe "$name" --zone="$zone" >/dev/null 2>&1; then
  vm() { compute instances describe "$name" --zone="$zone" --format="value($1)"; }
  [[ $(vm 'serviceAccounts[0].email') == "$account" && $(vm 'networkInterfaces[0].accessConfigs[0].natIP') == "$ip" &&
     $(vm 'machineType.basename()') == "$machine" ]] || fail 'Unexpected VM configuration. Check the machine type and identity.'
  if [[ $(vm status) != TERMINATED ]]; then
    compute instances stop "$name" --zone="$zone"
  fi
  # Apply any tighter client restrictions before restarting an existing listener.
  if compute firewall-rules describe "$name-players" >/dev/null 2>&1; then
    firewall "$name-players" --source-ranges="$clients" --target-service-accounts="$account" --allow=tcp:25565,tcp:25566
  fi
  compute instances add-metadata "$name" --zone="$zone" --metadata="$metadata" --metadata-from-file=startup-script=lobby-startup.sh
  compute instances start "$name" --zone="$zone"
else
  compute instances create "$name" --zone="$zone" --machine-type="$machine" --subnet="$name" --address="$ip" \
    --image-project=ubuntu-os-cloud --image-family=ubuntu-2404-lts-amd64 --boot-disk-size=30GB \
    --boot-disk-type=pd-balanced --no-boot-disk-auto-delete --service-account="$account" --scopes=cloud-platform \
    --metadata="$metadata" --metadata-from-file=startup-script=lobby-startup.sh
fi
policies=$(compute disks describe "$name" --zone="$zone" --format='value(resourcePolicies)')
if [[ $policies != *"/resourcePolicies/$name"* ]]; then
  compute disks add-resource-policies "$name" --zone="$zone" --resource-policies="$name"
fi
# Only publish the address after the new boot has started both listeners.
echo "Waiting for Minecraft on $ip. The VM and disk are now billable."
for _ in {1..60}; do
  if compute instances get-serial-port-output "$name" --zone="$zone" 2>/dev/null | grep -F "DeepMine-ready-$boot" >/dev/null; then
    firewall "$name-players" --source-ranges="$clients" --target-service-accounts="$account" --allow=tcp:25565,tcp:25566
    gc run services update deepmine --region="$region" \
      --update-env-vars="^|^DM_LOBBY_IP=$ip|DM_LOBBY_SUB=$subject|DM_LOBBY_NAMES=$names"
    echo "Join $ip:25565 with Java 26.4.1. Check the directory with /trigger schedule."
    exit 0
  fi
  sleep 10
done
fail 'Lobby failed readiness. Check the serial logs. VM, address and disk charges continue until stopped or removed.'
