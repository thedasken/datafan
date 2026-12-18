default:
    @just --list

build:
    docker compose build

up:
    docker compose up -d --wait

offline-pack archive="datafan-images.tar":
    ./scripts/offline.sh pack {{quote(archive)}}

offline-up archive="datafan-images.tar":
    ./scripts/offline.sh up {{quote(archive)}}

test-validation:
    python3 -m unittest tests.test_validation tests.test_e2e_runner -v

type-check:
    uv sync --locked --no-install-project
    uvx ty@1.4.0 check --python .venv datafan tests

test-e2e jobs="2":
    python3 -m tests.run_e2e --jobs {{quote(jobs)}}

down:
    docker compose down

logs:
    docker compose logs

ps:
    docker compose ps

generate-secrets:
    ./scripts/generate-secrets.sh

restart *services:
    docker compose restart {{services}}

psql:
    docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

reset:
    ./scripts/reset.sh
