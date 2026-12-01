#!/usr/bin/env bash
# Roda a suíte de testes do Ralph usando só Docker (espelha o CI em .github/workflows).
# Uso: scripts/run_tests_docker.sh [labels de teste...]
#   sem argumentos  -> suíte completa (mesma lista do `mise run coverage`)
#   ex.: scripts/run_tests_docker.sh ralph.licences ralph.assets.tests.test_models
set -euo pipefail
cd "$(dirname "$0")/.."

NET=ralph-verival
docker network inspect $NET >/dev/null 2>&1 || docker network create $NET >/dev/null
docker start ralph-pg >/dev/null 2>&1 || docker run -d --name ralph-pg --network $NET \
  -e POSTGRES_USER=ralph_ng -e POSTGRES_PASSWORD=ralph_ng -e POSTGRES_DB=ralph_ng postgres:17-alpine >/dev/null
docker start ralph-redis >/dev/null 2>&1 || docker run -d --name ralph-redis --network $NET redis:7-alpine >/dev/null

LABELS="${*:-ralph.admin ralph.access_cards ralph.accounts ralph.accessories ralph.assets ralph.attachments ralph.back_office ralph.configuration_management ralph.dashboards ralph.data_center ralph.dhcp ralph.deployment ralph.licences ralph.domains ralph.trade_marks ralph.sim_cards ralph.supports ralph.security ralph.lib.foundation ralph.lib.table ralph.networks ralph.data_importer ralph.dc_view ralph.reports ralph.virtual ralph.operations ralph.lib.external_services ralph.lib.transitions ralph.lib.permissions ralph.lib.custom_fields ralph.lib.hooks ralph.notifications ralph.ssl_certificates ralph.lib.mixins ralph.tests ralph.lib.custom_fields.tests ralph.lib.permissions.tests ralph.lib.polymorphic.tests ralph.lib.mixins.tests ralph.switchports.tests}"

# Venv fica num volume nomeado: a 1ª execução instala as dependências, as seguintes reaproveitam.
docker run --rm --network $NET -v "$PWD":/app -v ralph-venv:/venv -w /app \
  -e UV_PROJECT_ENVIRONMENT=/venv -e DJANGO_SETTINGS_MODULE=ralph.settings.test \
  -e TEST_DB_ENGINE=psql -e DATABASE_ENGINE=django.db.backends.postgresql \
  -e DATABASE_HOST=ralph-pg -e DATABASE_PORT=5432 \
  -e DATABASE_USER=ralph_ng -e DATABASE_PASSWORD=ralph_ng -e DATABASE_NAME=ralph_ng \
  -e REDIS_HOST=ralph-redis -e REDIS_PASSWORD= \
  python:3.10-bookworm bash -c "
    set -e
    command -v uv >/dev/null || pip install -q uv
    dpkg -s libldap2-dev >/dev/null 2>&1 || (apt-get update -qq && apt-get install -y -qq libldap2-dev libsasl2-dev >/dev/null)
    uv sync -q --group test
    uv run --group test coverage run \$(uv run which test_ralph) test $LABELS --keepdb --noinput
    uv run --group test coverage report | tail -1
  "
