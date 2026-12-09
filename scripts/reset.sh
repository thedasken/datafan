#!/usr/bin/env bash
set -euo pipefail

read -r -p "Supprimer les volumes db-data et s3-data (donnees perdues) ? [o/N] " answer
if [ "$answer" = "o" ]; then
    docker compose down -v
else
    echo "annule"
fi