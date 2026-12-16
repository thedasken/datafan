default:
    @just --list

build:
    docker compose build

up:
    docker compose up -d --wait

test-validation:
    python3 -m unittest tests.test_validation -v

test-e2e:
    python3 -m unittest discover -s tests -p 'test_*_e2e.py' -v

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
