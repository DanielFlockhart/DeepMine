#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
mkdir -p .local/data/sources
if [[ ! -f .env ]]; then
    (umask 077; printf 'DM_ADMIN_CODE=%s\nDM_DB_PASSWORD=%s\nDM_UID=%s\nDM_GID=%s\n' "$(openssl rand -hex 20)" "$(openssl rand -hex 20)" "$(id -u)" "$(id -g)" >.env)
    echo "Use DM_ADMIN_CODE in .env to create the first administrator."
fi
set -a
source .env
set +a
case "${1:-local}" in
    local)
        if [[ ! -x .local/console/bin/uvicorn ]]; then
            uv venv --allow-existing --python 3.13 .local/console
            uv pip install --python .local/console/bin/python -r requirements-console.txt
        fi
        (
            cd web
            if [[ ! -x node_modules/.bin/esbuild || package-lock.json -nt node_modules/.package-lock.json ]]; then
                npm ci
            fi
            npm run bundle
        )
        DM_STATIC=web/public-build exec .local/console/bin/uvicorn deepmine.api:app --port 8000
        ;;
    compose) docker compose up --build -d ;;
    worker|compose-worker)
        if [[ "$1" = compose-worker ]]; then export DATABASE_URL="postgresql://deepmine:$DM_DB_PASSWORD@127.0.0.1:5438/deepmine"; fi
        if [[ -z "${DM_AGENT_IMAGE:-}" ]]; then
            docker build -t deepmine-dashboard .
        fi
        exec .venv/bin/python -m deepmine.worker ;;
    *) echo "Usage: ./run.sh [local|compose|worker|compose-worker]"; exit 2 ;;
esac
