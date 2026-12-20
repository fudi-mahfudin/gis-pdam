#!/usr/bin/env bash
# [ops] S1: every service of a stack is healthy and /healthz returns 200 with DB ok.
# Usage: check_stack.sh "<docker compose command>" <base url>
set -euo pipefail
compose=$1
base_url=$2

for service in db api proxy backup; do
    health=$($compose ps --format '{{.Health}}' "$service")
    if [ "$health" != "healthy" ]; then
        echo "FAIL: service $service is '$health', expected healthy" >&2
        exit 1
    fi
done

body=$(curl --silent --show-error --insecure --fail-with-body "$base_url/healthz")
if ! grep -q '"db": "ok"' <<<"$body"; then
    echo "FAIL: /healthz body was: $body" >&2
    exit 1
fi
echo "ok: db, api, proxy and backup healthy; /healthz $body"
