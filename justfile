# PDAM Water Network Web GIS. `just --list` shows every recipe.

set shell := ["bash", "-euo", "pipefail", "-c"]

# The dev/production stack (deploy/.env). PDAM_PROJECT and PDAM_ENV_FILE point the recipes
# at another stack, as the [ops] tests do with the end-to-end stack.
project := env("PDAM_PROJECT", "pdam")
env_file := env("PDAM_ENV_FILE", "deploy/.env")
# Setting DB_BIND in the env file is the one switch that publishes the db port (LAN bind).
db_port := `grep -qsE '^DB_BIND=.+' "${PDAM_ENV_FILE:-deploy/.env}" && echo " -f deploy/compose.db-port.yaml" || true`
compose := "docker compose --project-directory deploy -p " + project + " --env-file " + env_file + " -f deploy/compose.yaml" + db_port

# The db/ and api/ test stack: its own project, test-only env, db port published.
test_project := env("PDAM_TEST_PROJECT", "pdam-test")
test_compose := "docker compose --project-directory deploy -p " + test_project + " --env-file deploy/tests/test.env -f deploy/compose.yaml -f deploy/compose.test.yaml"

# The end-to-end stack: the real images, the way `just up` runs them, on other ports.
e2e_project := env("PDAM_E2E_PROJECT", "pdam-e2e")
e2e_compose := "docker compose --project-directory deploy -p " + e2e_project + " --env-file deploy/tests/test.env -f deploy/compose.yaml"
e2e_https_port := env("HTTPS_PORT", "18443")

# The performance stack: the real images on the e2e ports, under a project of its own.
perf_project := env("PDAM_PERF_PROJECT", "pdam-perf")
perf_compose := "docker compose --project-directory deploy -p " + perf_project + " --env-file deploy/tests/test.env -f deploy/compose.yaml"

default:
    @just --list

# Start the stack and wait until every service is healthy (creates deploy/.env on first run).
up:
    [ -f deploy/.env ] || cp deploy/.env.example deploy/.env
    {{compose}} up -d --build --wait

# Stop the stack (data volumes are kept).
down:
    {{compose}} down

# --- operations (deploy/OPERATIONS.md) ---------------------------------------------------------

# Take a backup now into BACKUP_DIR (as the nightly job does, retention included); prints its name.
backup:
    {{compose}} run --rm --no-deps backup python3 -m pdam_ops backup

# Restore a dump into an empty database (default: the stack's own, which must be empty).
restore file database="":
    #!/usr/bin/env bash
    set -euo pipefail
    dir=$(cd "$(dirname "{{file}}")" && pwd)
    name=$(basename "{{file}}")
    {{compose}} run --rm --no-deps -v "$dir:/restore:ro" backup \
        python3 -m pdam_ops restore "/restore/$name" {{ if database == "" { "" } else { quote(database) } }}

# Back up, rebuild the images on fresh base images, then restart (the api applies migrations).
upgrade: backup
    {{compose}} build --pull
    {{compose}} up -d --wait

# A DB login for QGIS/DBeaver: `db-user add <username> editor|viewer` or `db-user drop <username>`.
db-user action username kind="":
    {{compose}} run --rm --no-deps backup python3 -m pdam_ops db-user {{quote(action)}} {{quote(username)}} {{kind}}

# Load the fixture Zones and the dev users `admin` and `viewer` (password: PDAM_DEV_PASSWORD).
dev-seed password=env("PDAM_DEV_PASSWORD", "pdam-dev-password"):
    #!/usr/bin/env bash
    set -euo pipefail
    deploy/tests/seed.sh "{{compose}}" "{{password}}"

# --- lint -------------------------------------------------------------------------------------

# Every linter for every layer; zero violations allowed (CODING_STANDARDS.md § Lint).
lint: lint-repo lint-db lint-api lint-web lint-styles lint-deploy lint-gen

lint-repo:
    python3 scripts/check_file_length.py api db/tests deploy/backup deploy/perf deploy/tests generator scripts
    python3 scripts/check_orm_writes.py api
    cd db && uv run --frozen ruff check ../scripts && uv run --frozen ruff format --check ../scripts

lint-db:
    cd db && uv run --frozen ruff check . && uv run --frozen ruff format --check .
    cd db && uv run --frozen mypy
    cd db && uv run --frozen sqlfluff lint migrations fixtures

lint-api:
    cd api && uv run --frozen ruff check . && uv run --frozen ruff format --check .
    {{test_compose}} build api
    {{test_compose}} run --rm --no-deps api mypy
    {{test_compose}} run --rm --no-deps -T api python manage.py export_openapi_schema --indent 2 --sorted | diff -u web/src/api/openapi.json - || (echo "web/src/api/openapi.json is stale: run 'just gen-client'" && exit 1)

lint-web:
    cd web && pnpm install --frozen-lockfile --silent
    cd web && pnpm run typecheck && pnpm run lint && pnpm run format:check

lint-deploy:
    cd deploy && uv run --frozen ruff check . && uv run --frozen ruff format --check .
    cd deploy && uv run --frozen mypy

lint-styles:
    cd web && pnpm exec gl-style-validate ../styles/network.json

lint-gen:
    cd generator && uv run --frozen ruff check . && uv run --frozen ruff format --check .
    cd generator && uv run --frozen mypy

# --- test -------------------------------------------------------------------------------------

# Every suite: db/, api/, web/ and ops units, then end-to-end and the ops checks on a full stack.
test:
    #!/usr/bin/env bash
    set -euo pipefail
    just test-ops
    just test-db-api
    just test-gen
    just test-web
    just test-e2e

# db/ and api/ suites against one throwaway PostGIS; the stack is removed afterwards.
test-db-api:
    #!/usr/bin/env bash
    set -euo pipefail
    trap '{{test_compose}} down -v --remove-orphans' EXIT
    just _test-stack
    just _test-karawaci
    (cd db && uv run --frozen pytest)
    {{test_compose}} run --rm --no-deps api pytest

# Start the test db and apply every migration (keep it running for fast reruns of `_pytest-*`).
_test-stack:
    {{test_compose}} up -d --build --wait db
    {{test_compose}} build api
    {{test_compose}} run --rm --no-deps api sh -c "dbmate --wait up && python manage.py migrate --noinput"

# Load the Karawaci dataset (PDAM_KARAWACI_GPKG, default where `just fetch-data` puts it) into
# database `karawaci` of the test stack, for the db/ tests that need it; skipped without the file.
_test-karawaci:
    #!/usr/bin/env bash
    set -euo pipefail
    file=${PDAM_KARAWACI_GPKG:-generator/out/karawaci.gpkg}
    [ -f "$file" ] || { echo "No $file: the Karawaci db/ tests will skip."; exit 0; }
    dir=$(cd "$(dirname "$file")" && pwd)
    {{test_compose}} exec -T db sh -c \
        'dropdb -U "$POSTGRES_USER" --if-exists karawaci && createdb -U "$POSTGRES_USER" karawaci'
    {{test_compose}} run --rm --no-deps -T -v "$dir:/load:ro" api sh -c \
        'export DATABASE_URL=$(echo "$DATABASE_URL" | sed "s|/[^/?]*?|/karawaci?|") \
        && dbmate --wait up && python manage.py load_data "/load/$1"' sh "$(basename "$file")"

# `[ops]` checks that need no stack (backup retention).
test-ops:
    cd deploy && uv run --frozen pytest

# Generator tests; the Karawaci ones skip unless `just fetch-osm` has run (CI fetches the release asset).
test-gen:
    cd generator && uv run --frozen pytest

# Web unit tests (Vitest).
test-web:
    cd web && pnpm install --frozen-lockfile --silent
    cd web && pnpm run test

# `[ops]` and `[e2e]`: bring the real stack up like `just up`, check it, run Playwright, remove it.
# PDAM_KARAWACI_GPKG (default: where `just fetch-data` puts it) is the dataset Playwright runs on.
test-e2e:
    #!/usr/bin/env bash
    set -euo pipefail
    # The backups of this stack go to a directory of their own (parallel stacks never share).
    export BACKUP_DIR=$(mktemp -d)
    trap '{{e2e_compose}} run --rm --no-deps backup sh -c "rm -rf /backups/*" || true; {{e2e_compose}} down -v --remove-orphans' EXIT
    {{e2e_compose}} up -d --build --wait
    deploy/tests/check_stack.sh "{{e2e_compose}}" "https://localhost:{{e2e_https_port}}"
    deploy/tests/seed.sh "{{e2e_compose}}" "e2e-password-123"
    (cd deploy && PDAM_PROJECT="{{e2e_project}}" PDAM_ENV_FILE=deploy/tests/test.env uv run --frozen pytest tests/stack)
    # Playwright runs on the Karawaci dataset when it is present, else on the fixture Zones.
    file=${PDAM_KARAWACI_GPKG:-generator/out/karawaci.gpkg}
    dataset=fixture
    if [ -f "$file" ]; then
        echo replace | PDAM_PROJECT="{{e2e_project}}" PDAM_ENV_FILE=deploy/tests/test.env \
            just load-data --replace "$file"
        dataset=karawaci
    fi
    (cd web && pnpm install --frozen-lockfile --silent)
    # E2E_COMPOSE (run from the repo root) lets Playwright query the stack's database.
    (cd web && E2E_BASE_URL="https://localhost:{{e2e_https_port}}" E2E_PASSWORD="e2e-password-123" \
        E2E_DATASET=$dataset E2E_COMPOSE="{{e2e_compose}}" pnpm run e2e)

# The perf user is an Editor: the edit round-trip scenarios write (they run last).
# `just perf` is Karawaci (PDAM_KARAWACI_GPKG, default where `just fetch-data` puts it);
# `just perf --dataset city` is the city scale (PDAM_CITY_GPKG, default where
# `just gen-data --area kota-tangerang` puts it). Results: docs/spec/perf-results.md.
# `[perf]`: start a stack, time the Load, run p95 per scenario (5 clients) against the NFR table.
[positional-arguments]
perf *args:
    #!/usr/bin/env bash
    set -euo pipefail
    dataset=karawaci
    while [ $# -gt 0 ]; do
        case "$1" in
            --dataset) dataset=${2:-}; shift 2 || shift ;;
            --dataset=*) dataset=${1#--dataset=}; shift ;;
            karawaci|city) dataset=$1; shift ;;
            *) echo "usage: just perf [--dataset karawaci|city]" >&2; exit 2 ;;
        esac
    done
    case "$dataset" in
        karawaci) file=${PDAM_KARAWACI_GPKG:-generator/out/karawaci.gpkg}; make="just fetch-data" ;;
        city) file=${PDAM_CITY_GPKG:-generator/out/kota-tangerang.gpkg}; make="just gen-data --area kota-tangerang" ;;
        *) echo "usage: just perf [--dataset karawaci|city]" >&2; exit 2 ;;
    esac
    [ -f "$file" ] || { echo "$file: no such file (run \`$make\` first?)" >&2; exit 1; }
    # On a miss, the api's errors are shown before the stack goes (an HTTP 500 names no cause).
    trap 'status=$?; [ $status -eq 0 ] || {{perf_compose}} logs --no-log-prefix api 2>&1 | grep -E -A12 "^Traceback|ERROR" | tail -60 >&2 || true; {{perf_compose}} down -v --remove-orphans' EXIT
    {{perf_compose}} up -d --build --wait db api proxy
    {{perf_compose}} exec -T -e PDAM_USER_PASSWORD=perf-password-123 api python manage.py ensure_user perf editor
    dir=$(cd "$(dirname "$file")" && pwd)
    started=$(date +%s)
    {{perf_compose}} run --rm --no-deps -T -v "$dir:/load:ro" api \
        python manage.py load_data "/load/$(basename "$file")"
    load_seconds=$(( $(date +%s) - started ))
    (cd deploy/perf && python3 -m pdam_perf --base-url "https://localhost:{{e2e_https_port}}" \
        --username perf --password perf-password-123 --dataset "$dataset" --load-seconds "$load_seconds")

# Regenerate the OpenAPI document and the typed web/ client from the api.
gen-client:
    {{test_compose}} build api
    {{test_compose}} run --rm --no-deps -T api python manage.py export_openapi_schema --indent 2 --sorted > web/src/api/openapi.json
    cd web && pnpm run gen-client

# --- data -------------------------------------------------------------------------------------

# Download the pinned OSM extract (snapshot + checksum in generator/pdam_generator/areas.py).
fetch-osm area="karawaci" *args:
    cd generator && uv run --frozen python -m pdam_generator.fetch --area {{area}} {{args}}

# Generate the synthetic network GeoPackage: `just gen-data [--area karawaci] [--seed N]`.
gen-data *args:
    cd generator && uv run --frozen python -m pdam_generator {{args}}

# Download the published Karawaci GeoPackage to generator/out/ and verify its committed checksum.
fetch-data area="karawaci":
    cd generator && uv run --frozen python -m pdam_generator.fetch_data --area {{area}}

# The file defaults to the dataset `just fetch-data` downloads. --replace asks for confirmation,
# takes a backup (`just backup`), then replaces the network and its Edit History.
# Load a GeoPackage meeting the Staging Contract into the empty network: `just load-data [--replace] [file]`.
[positional-arguments]
load-data *args:
    #!/usr/bin/env bash
    set -euo pipefail
    replace=""
    file=generator/out/karawaci.gpkg
    for arg in "$@"; do
        case "$arg" in
            --replace) replace=--replace ;;
            -*) echo "usage: just load-data [--replace] [file.gpkg]" >&2; exit 2 ;;
            *) file=$arg ;;
        esac
    done
    [ -f "$file" ] || { echo "$file: no such file (run \`just fetch-data\` first?)" >&2; exit 1; }
    if [ -n "$replace" ]; then
        printf "Replace the whole network and its Edit History with %s? Type 'replace' to confirm: " "$file" >&2
        read -r answer || true
        [ "$answer" = "replace" ] || { echo "Not confirmed: nothing was changed." >&2; exit 1; }
        echo "Backing up first (just backup):"
        just backup
    fi
    dir=$(cd "$(dirname "$file")" && pwd)
    {{compose}} run --rm --no-deps -T -v "$dir:/load:ro" api \
        python manage.py load_data "/load/$(basename "$file")" $replace

# Maintainers: regenerate the Karawaci GeoPackage and publish it as the release asset fetch-data uses.
publish-data:
    #!/usr/bin/env bash
    set -euo pipefail
    cd generator
    uv run --frozen python -m pdam_generator --area karawaci --out out/karawaci.gpkg
    url=$(uv run --frozen python -c "from pdam_generator.areas import KARAWACI as a; print(a.dataset_url)")
    sha=$(uv run --frozen python -c "from pdam_generator.areas import KARAWACI as a; print(a.dataset_sha256)")
    [ "$(shasum -a 256 out/karawaci.gpkg | cut -d' ' -f1)" = "$sha" ] || { echo "out/karawaci.gpkg does not match dataset_sha256 in areas.py"; exit 1; }
    tag=$(basename "$(dirname "$url")")
    gh release create "$tag" out/karawaci.gpkg --title "Karawaci synthetic dataset ($tag)" \
        --notes "Generated by \`just gen-data\` (default seed). sha256 $sha. Derived from OpenStreetMap, ODbL 1.0."
