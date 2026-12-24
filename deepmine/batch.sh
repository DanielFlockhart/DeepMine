#!/bin/bash
# This runs only on a dedicated Batch VM. No agent receives the Docker socket or host network.
set -euo pipefail
umask 077
if ! command -v docker >/dev/null || ! command -v python3 >/dev/null; then
  apt-get update -q
  DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io python3 curl
fi
if [[ -n "$DM_GPU" ]]; then
  nvidia-smi -L
  if ! command -v nvidia-ctk >/dev/null; then
    apt-get update -q
    apt-get install -y curl gnupg
    curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
    echo 'deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://nvidia.github.io/libnvidia-container/stable/deb/amd64 /' > /etc/apt/sources.list.d/nvidia-container-toolkit.list
    apt-get update -q
    apt-get install -y nvidia-container-toolkit
  fi
  nvidia-ctk runtime configure --runtime=docker
  systemctl restart docker
fi
work=/var/lib/deepmine
mkdir -p "$work"
export DOCKER_CONFIG="$work/auth"
mkdir -p "$DOCKER_CONFIG"
curl -fsS -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])' \
  | docker login --username oauth2accesstoken --password-stdin "${DM_AGENT_IMAGE%%/*}"
docker pull "$DM_AGENT_IMAGE"
docker logout "${DM_AGENT_IMAGE%%/*}"
jdk=$(docker create eclipse-temurin:25-jdk)
docker cp "$jdk:/opt/java/openjdk" "$work/java"
docker rm "$jdk"
if [[ -n "${DM_LOBBY_IP:-}" ]]; then
  DM_ARENA_IP=$(curl -fsS -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/ip)
  export DM_ARENA_IP
elif [[ -n "$DM_SPECTATORS" ]]; then
  metadata=http://metadata.google.internal/computeMetadata/v1/instance
  DM_INSTANCE=$(curl -fsS -H 'Metadata-Flavor: Google' "$metadata/name")
  zone=$(curl -fsS -H 'Metadata-Flavor: Google' "$metadata/zone")
  export DM_INSTANCE DM_ZONE="${zone##*/}"
fi
gpu=()
if [[ -n "$DM_GPU" ]]; then gpu=(--gpus all); fi
docker run --rm --network host "${gpu[@]}" \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$(command -v docker):/usr/local/bin/docker:ro" \
  -v "$work:$work" -e DM_DATA="$work/data" -e DM_GAME="$work/game" \
  -e DM_FIRESTORE_PROJECT -e DM_BUCKET -e DM_CUP_ID -e DM_JOB_ID -e DM_AGENT_IMAGE -e DM_GPU -e DM_INSTANCE -e DM_ZONE -e DM_SPECTATORS -e DM_JOIN_SECONDS=90 -e DM_ARENA_IP -e DM_LOBBY_IP \
  "$DM_AGENT_IMAGE" sh -ec 'export PATH="/var/lib/deepmine/java/bin:$PATH"
    python bridge/setup.py --accept-eula
    exec python -m deepmine.worker'
