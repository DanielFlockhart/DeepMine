#!/usr/bin/env bash
# Exercise the deployment logic without credentials or network calls.
set -euo pipefail
cd "$(dirname "$0")"
bash -n lobby.sh
bash -n lobby-startup.sh
export MOCK_DIR
MOCK_DIR=$(mktemp -d)
export PATH="$MOCK_DIR:$PATH"
cat > "$MOCK_DIR/gcloud" <<'SCRIPT'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$MOCK_DIR/log"
case "$*" in
  *"run services describe"*"status.url"*) echo "https://deepmine-test.run.app" ;;
  *"run services describe"*) printf '{"spec":{"template":{"spec":{"containers":[{"env":[{"name":"DM_WORKER_IMAGE","value":"europe-west2-docker.pkg.dev/deepmine-67959/deepmine/dashboard@sha256:%064d"}]}]}}}}\n' 1 ;;
  *"iam service-accounts describe"*"uniqueId"*) echo 123456 ;;
  *"subnets describe deepmine-lobby"*"ipCidrRange"*) echo 10.82.0.0/28 ;;
  *"subnets describe deepmine-arenas"*"ipCidrRange"*) echo 10.81.0.0/24 ;;
  *"addresses describe"*"value(address)"*) echo 192.0.2.3 ;;
  *"firewall-rules describe"*) [[ -f "$MOCK_DIR/serial" ]] && echo deepmine-arenas || exit 1 ;;
  *"instances describe"*)
    [[ -f "$MOCK_DIR/serial" ]] || exit 1
    case "$*" in
      *"value(serviceAccounts[0].email)"*) echo deepmine-lobby@deepmine-67959.iam.gserviceaccount.com ;;
      *"natIP"*) echo 192.0.2.3 ;;
      *"machineType"*) echo e2-standard-2 ;;
      *"status"*) echo RUNNING ;;
    esac ;;
  *"resource-policies describe"*) exit 1 ;;
  *"instances create"*|*"instances add-metadata"*) echo "$*" | sed -E 's/.*dm-boot=([^|]+).*/DeepMine-ready-\1/' > "$MOCK_DIR/serial" ;;
  *"get-serial-port-output"*) cat "$MOCK_DIR/serial" ;;
esac
SCRIPT
chmod +x "$MOCK_DIR/gcloud"
bash lobby.sh plan
if bash lobby.sh apply || LOBBY_NAMES=Red bash lobby.sh apply --accept-eula; then exit 1; fi
[[ ! -f "$MOCK_DIR/log" ]]
LOBBY_NAMES=Player1,Player2 bash lobby.sh apply --accept-eula
grep -Fq -- 'DM_LOBBY_IP=192.0.2.3|DM_LOBBY_SUB=123456|DM_LOBBY_NAMES=Player1,Player2' "$MOCK_DIR/log"
grep -Fq -- '--source-service-accounts=deepmine-lobby@deepmine-67959.iam.gserviceaccount.com --target-service-accounts=deepmine-worker@deepmine-67959.iam.gserviceaccount.com --allow=tcp:25565' "$MOCK_DIR/log"
grep -Fq -- 'disks add-resource-policies' "$MOCK_DIR/log"
grep -Fq -- '--no-boot-disk-auto-delete' "$MOCK_DIR/log"
LOBBY_NAMES=Player1 LOBBY_CLIENTS=192.0.2.1/32 bash lobby.sh apply --accept-eula
[[ $(grep -Fc 'instances create' "$MOCK_DIR/log") == 1 ]]
grep -Fq -- 'dm-names=Player1|' "$MOCK_DIR/log"
grep -Fq -- 'firewall-rules update deepmine-lobby-players --source-ranges=192.0.2.1/32' "$MOCK_DIR/log"
grep -Fq -- 'instances start deepmine-lobby' "$MOCK_DIR/log"
