#!/usr/bin/env bash
# Stop the stack and delete its volumes (db-data, s3-data). All local data is lost.
set -euo pipefail

read -r -p "Supprimer les volumes db-data et s3-data (donnees perdues) ? [o/N] " answer
if [ "$answer" = "o" ]; then
    docker compose down -v
else
    echo "annule"
fi
