#!/usr/bin/env bash
# Sobe a aplicação web do Ralph em http://localhost:8000 (login padrão do projeto: ralph / ralph).
# Pré-requisitos: Docker e Node (para gerar CSS/JS uma vez: npm install && node node_modules/.bin/gulp).
# Uso: scripts/run_ralph_docker.sh [--demodata]   (--demodata popula o banco com dados de exemplo)
set -euo pipefail
cd "$(dirname "$0")/.."

[ -d src/ralph/static/vendor ] || { echo "Gere os estáticos antes: npm install && node node_modules/.bin/gulp"; exit 1; }

NET=ralph-verival
docker network inspect $NET >/dev/null 2>&1 || docker network create $NET >/dev/null
docker start ralph-pg >/dev/null 2>&1 || docker run -d --name ralph-pg --network $NET \
  -e POSTGRES_USER=ralph_ng -e POSTGRES_PASSWORD=ralph_ng -e POSTGRES_DB=ralph_ng postgres:17-alpine >/dev/null
docker start ralph-redis >/dev/null 2>&1 || docker run -d --name ralph-redis --network $NET redis:7-alpine >/dev/null

DEMO=""; [ "${1:-}" = "--demodata" ] && DEMO="uv run dev_ralph demodata"

TTY=""; [ -t 0 ] && TTY="-it"
docker run --rm $TTY --name ralph-web --network $NET -p 8000:8000 -v "$PWD":/app -v ralph-venv:/venv -w /app \
  -e UV_PROJECT_ENVIRONMENT=/venv -e DJANGO_SETTINGS_MODULE=ralph.settings.dev \
  -e DATABASE_ENGINE=django.db.backends.postgresql -e DATABASE_OPTIONS='{}' \
  -e DATABASE_HOST=ralph-pg -e DATABASE_PORT=5432 \
  -e DATABASE_USER=ralph_ng -e DATABASE_PASSWORD=ralph_ng -e DATABASE_NAME=ralph_ng \
  -e REDIS_HOST=ralph-redis -e REDIS_PASSWORD= \
  python:3.10-bookworm bash -c "
    set -e
    command -v uv >/dev/null || pip install -q uv
    dpkg -s libldap2-dev >/dev/null 2>&1 || (apt-get update -qq && apt-get install -y -qq libldap2-dev libsasl2-dev >/dev/null)
    uv sync -q
    uv run dev_ralph migrate --noinput
    uv run dev_ralph sitetree_resync_apps
    uv run python docker/provision/createsuperuser.py
    $DEMO
    uv run dev_ralph runserver 0.0.0.0:8000 --insecure
  "
