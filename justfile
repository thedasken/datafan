set dotenv-load

default:
    @just --list

build:
    docker compose build

up:
    docker compose up -d --wait

build-up: build up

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

[positional-arguments]
ingest bucket ldap rh:
    uv run --project app/backend --locked --no-dev python -m backend.ingestion --bucket "$1" -- "$2" "$3"

[positional-arguments]
test *args:
    uv run --directory app/backend --locked pytest "$@"

reset:
    ./scripts/reset.sh

verify: up
    uv run --directory app/backend --locked ruff format --check .
    uv run --directory app/backend --locked ruff check .
    uv run --directory app/backend --locked mypy src tests
    just test
