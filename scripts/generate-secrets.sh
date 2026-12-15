#!/usr/bin/env bash
# Generate local dev secrets and print them in .env format.
# Output is not written to disk: copy the values into .env (gitignored).
set -euo pipefail

command -v openssl >/dev/null || { echo "error: openssl is required" >&2; exit 1; }

echo "SeaweedFS Access Key : $(openssl rand -hex 16)"
echo "SeaweedFS Secret Key : $(openssl rand -hex 16)"
echo "PostgreSQL Password  : $(openssl rand -hex 16)"
