#!/usr/bin/env bash
# Load the fixture Zones and create the users `admin` (Admin) and `viewer` (Viewer).
# Usage: seed.sh "<docker compose command>" <password>
set -euo pipefail
compose=$1
password=$2
root=$(cd "$(dirname "$0")/../.." && pwd)

$compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
    < "$root/db/fixtures/zones.sql"
for role in admin viewer; do
    $compose exec -T -e PDAM_USER_PASSWORD="$password" api python manage.py ensure_user "$role" "$role"
done
