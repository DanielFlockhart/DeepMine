#!/usr/bin/env bash
# GCE runs this as root. The game runs as an unprivileged user with no Docker socket.
set -euo pipefail
meta() {
  curl --retry 4 -fsS -H 'Metadata-Flavor: Google' "http://metadata.google.internal/computeMetadata/v1/$1"
}
attr() { meta "instance/attributes/$1"; }
[[ $(attr dm-eula) == accepted ]]
project=$(meta project/project-id)
image=$(attr dm-image)
registry=europe-west2-docker.pkg.dev
[[ $image == "$registry/$project/deepmine/dashboard@sha256:"* && ${image##*:} =~ ^[a-f0-9]{64}$ ]]
if ! command -v docker >/dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get -o Acquire::Retries=4 update
  apt-get -o Acquire::Retries=4 install -y docker.io
fi
systemctl enable --now docker
home=/srv/deepmine
install -d -o 10001 -g 10001 -m 0750 "$home"
sha=20079a472e74225dc17f924ae69eb7710b372f58
if ! echo "$sha  $home/server.jar" | sha1sum --check --status; then
  curl -fLsS --retry 4 "https://piston-data.mojang.com/v1/objects/$sha/server.jar" -o /run/dm-server.jar
  echo "$sha  /run/dm-server.jar" | sha1sum -c -
  install -m 0644 /run/dm-server.jar "$home/server.jar"
fi
echo 'eula=true' > "$home/eula.txt"
if [[ ! -x /opt/dm-java/bin/java ]]; then
  jdk=$(docker create eclipse-temurin:25-jdk)
  docker cp "$jdk:/opt/java/openjdk" /opt/dm-java
  docker rm "$jdk"
fi
if ! docker image inspect "$image" >/dev/null 2>&1; then
  export DOCKER_CONFIG
  DOCKER_CONFIG=$(mktemp -d /run/dm-auth.XXXXXXXX)
  trap 'docker logout "$registry" >/dev/null' EXIT
  meta instance/service-accounts/default/token | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])' |
    docker login -u oauth2accesstoken --password-stdin "$registry"
  docker pull "$image"
  docker logout "$registry"
  trap - EXIT
  unset DOCKER_CONFIG
fi
cat >/etc/deepmine-lobby.env <<ENV
DM_FIRESTORE_PROJECT=$project
DM_LOBBY_API=$(attr dm-api)
DM_LOBBY_IP=$(attr dm-ip)
DM_LOBBY_NAMES=$(attr dm-names)
DM_LOBBY_BIND=0.0.0.0
DM_LOBBY_DATA=/lobby
DM_LOBBY_RAM=2G
ENV
cat >/etc/systemd/system/deepmine-lobby.service <<UNIT
[Unit]
Description=DeepMine Java lobby
ConditionPathExists=/run/deepmine-lobby-configured
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target
[Service]
Restart=always
RestartSec=10
TimeoutStopSec=110
ExecStartPre=-/usr/bin/docker rm -f deepmine-lobby
ExecStart=/usr/bin/docker run --rm --name deepmine-lobby --network host --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --log-opt max-size=10m --log-opt max-file=3 --env-file /etc/deepmine-lobby.env -v $home:/lobby -v /opt/dm-java:/java:ro -e PATH=/java/bin:/usr/local/bin:/usr/bin:/bin $image python -m deepmine.lobby_server
ExecStop=/usr/bin/docker stop -t 90 deepmine-lobby
[Install]
WantedBy=multi-user.target
UNIT
# A reboot must use this boot's allowlist before systemd can start the listener.
touch /run/deepmine-lobby-configured
systemctl daemon-reload
systemctl enable deepmine-lobby
systemctl restart deepmine-lobby
for _ in {1..60}; do
  if docker logs deepmine-lobby 2>&1 | grep -F 'DeepMine lobby ready' >/dev/null; then
    echo "DeepMine-ready-$(attr dm-boot)" >/dev/ttyS0
    exit 0
  fi
  sleep 5
done
exit 1
