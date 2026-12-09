#!/usr/bin/env bash
set -euo pipefail

command -v openssl >/dev/null || { echo "error: openssl is required" >&2; exit 1; }

echo "SeaweedFS Access Key : $(openssl rand -hex 16)"
echo "SeaweedFS Secret Key : $(openssl rand -hex 16)"
echo "PostgreSQL Password  : $(openssl rand -hex 16)"