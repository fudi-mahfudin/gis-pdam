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
    python3 scripts/check_file_length.py api db/tests deploy/backup deploy/tests generator scripts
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
    (cd db && uv run --frozen pytest)
    {{test_compose}} run --rm --no-deps api pytest

# Start the test db and apply every migration (keep it running for fast reruns of `_pytest-*`).
_test-stack:
    {{test_compose}} up -d --build --wait db
    {{test_compose}} build api
    {{test_compose}} run --rm --no-deps api sh -c "dbmate --wait up && python manage.py migrate --noinput"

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
    (cd web && pnpm install --frozen-lockfile --silent)
    (cd web && E2E_BASE_URL="https://localhost:{{e2e_https_port}}" E2E_PASSWORD="e2e-password-123" pnpm run e2e)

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
