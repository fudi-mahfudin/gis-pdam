# Architecture and stack

This file summarises the decided stack. The lock-in reasons live in the ADRs:

- [ADR 0001](../adr/0001-custom-app-on-postgis.md): a custom web app on PostGIS + pgRouting, with network integrity enforced in the DB.
- [ADR 0002](../adr/0002-valves-split-pipes.md): typed Nodes and Pipes, with inline assets splitting Pipes.
- [ADR 0003](../adr/0003-network-logic-in-postgis.md): network logic, analysis and tile functions in PostGIS, schema owned by dbmate.
- [ADR 0004](../adr/0004-maplibre-terra-draw-own-snapping.md): MapLibre GL JS + terra-draw with our own snapping. OpenLayers is the fallback.

## Shape

```
browser (web/: React + TS + MapLibre + terra-draw)
   │  same-origin HTTPS, cookie session
proxy (Caddy: TLS, serves web/ build, routes /api /tiles /admin /healthz → api)
   │
api (Django + GeoDjango + Django Ninja, gunicorn): auth, roles, call db functions, serialise
   │  SET LOCAL app.user = '<username>' in every write transaction
db (PostgreSQL + PostGIS + pgRouting): schema `network` = tables, triggers, analysis, tiles, reports
   ▲
QGIS Desktop / DBeaver (optional, personal DB logins in network_editor / network_viewer)
```

**The rule:** `api/` holds no network logic. Every integrity rule, split/merge, analysis, report, filter translation and tile lives in `db/` as SQL/PL/pgSQL, so every client gets the same behaviour.

## Repo layout

```
db/          dbmate migrations (schema network, staging), SQL functions, Staging Contract, pytest suite
api/         Django project: apps accounts, endpoints, tiles; Ninja routers; pytest suite
web/         React + TS + Vite SPA; generated OpenAPI client; Vitest + Playwright
styles/      MapLibre style JSON (Maputnik-compatible): basemap sources, layer styles, attribution
generator/   seeded Python generator for synthetic data (Karawaci, --area kota-tangerang)
deploy/      compose files, Caddyfile, db image Dockerfile, backup service, perf harness (deploy/perf), .env.example, ops doc
docs/adr/    ADRs
docs/spec/   this spec
GLOSSARY.md  domain language
justfile     up, down, test, lint, perf, gen-client, dev-seed, gen-data, fetch-data, load-data, backup, restore, upgrade, db-user
```

## Tooling and versions

- Python 3.12+ with **uv**, Ruff, mypy. Node LTS with **pnpm**, ESLint, `tsc --strict`.
- PostgreSQL 17 or 18, PostGIS 3.5+, **pgRouting 4.x**. The walking-skeleton slice pinned **PostgreSQL 18.6, PostGIS 3.6.4 and pgRouting 4.0.3** (`deploy/db/Dockerfile`; a `db/` test checks them). The `db` image is built `FROM postgis/postgis` (by digest) with pgRouting from PGDG. postgis/postgis is published for amd64 only, so on arm64 hosts Docker runs the `db` image under emulation.
- **dbmate** owns the `network` and `staging` schemas (plain SQL migrations). Django migrations cover only Django's own tables. Django maps `network` tables with `managed = False`.
- **CI:** GitHub Actions on every push runs `just lint` and `just test` for all layers. Playwright end-to-end tests run from the walking-skeleton slice onward, first on the fixture Zones and on the Karawaci dataset (via `just fetch-data`) from the Load slice onward.

## Coordinates and tolerances

- Storage: **EPSG:32748** (WGS 84 / UTM 48S) for every geometry, and for the generator's GeoPackage.
- API GeoJSON is EPSG:4326. Tiles are EPSG:3857. Other CRSs are reprojected on import (by ogr2ogr, into staging).
- DB connection tolerance: **1 cm**. The DB rewrites Pipe endpoints to the exact Node coordinate. UI snapping is about **10 px**.

## Editing pipeline

1. The browser snaps (our snapping module behind terra-draw's synchronous `toCustom`, flatbush over GeoJSON loaded for the viewport bbox in Edit Mode). It sends **intents**, never split or merged geometry.
2. `api/` opens a transaction, runs `SET LOCAL app.user`, and calls the operation. For a free Pipe endpoint, it creates a Junction in the same transaction.
3. `db/` triggers enforce the rules. Splits, merges and Customer reassignment happen there.
4. Every write returns a **change set**: `{created, updated, deleted}` per layer, with features and their new `version`.
   - *(S7)* Shape: `network.change_set()` in [schema.md](schema.md#other-db-functions). The browser applies it to the snapping index, selects `feature`, and reloads the network tiles by giving their URLs a new `v` parameter (MapLibre 6.23's `refreshTiles` does not reload tiles shown above the source's maxzoom, z16). It reloads after the new selection is drawn: the highlight's `setFilter` re-lays out the loaded tiles, and a reload in flight then can be overwritten with the old tile.
5. A rejected write raises a **rule code** in `DETAIL`. `api/` maps it to HTTP **422** `{rule, message, feature_ids}`, except `STALE_VERSION`, which maps to **409**. *(code review S2)* A write PostgreSQL aborts for a concurrent one (`40P01`, `40001`) is **409** `CONCURRENT_WRITE` (retryable), never a 500. The full code catalogue is in [schema.md § Rule codes](schema.md#rule-codes).

Optimistic locking, audit and Asset Codes are in [schema.md](schema.md).

## API

Django Ninja produces a typed OpenAPI document. `web/` uses a client generated from it. Auth uses same-origin cookie sessions (no JWT). Roles are Django groups `admin`, `editor` and `viewer`, enforced on every endpoint. Endpoint names below are indicative. The slice that builds an endpoint fixes its final path in the OpenAPI document.

| Endpoint | Roles | Purpose |
|---|---|---|
| `GET /api/{layer}/{id}` | all | One feature with derived values; `layer` ∈ pipes, nodes, customers, zones. *(S6)* One typed route per layer (`getPipe`, `getNode`, `getCustomer`, `getZone`) over `network.feature()`; 404 for an unknown id |
| `GET /api/{layer}?bbox=` | editor, admin | GeoJSON for the snapping index in Edit Mode. *(S7)* `listPipes`, `listNodes`: `bbox=west,south,east,north` (lon/lat), `network.edit_features()`. The browser loads it on every move from z14 (below that not every Pipe and Node is drawn) |
| `POST /api/{layer}` | editor, admin | Create (Pipe, Node, Customer). Returns a change set |
| `PATCH /api/{layer}/{id}` | editor, admin | Attributes and/or geometry; body carries `version`. Returns a change set. *(S8)* `updatePipe` `{version, attributes?, geometry? (LineString, lon/lat)}`, `updateNode` `{version, attributes?, point? ([lon, lat])}`; `attributes` carries only the changed ones → `network.update_pipe()` / `update_node()` |
| `DELETE /api/{layer}/{id}?version=` | editor, admin | Delete; a Node delete auto-merges or replaces with a Junction. Returns a change set. *(S8)* `deletePipe`, `deleteNode` → `network.delete_pipe()` / `delete_node()` |
| `POST /api/nodes/{id}/place-hydrant` *(S8)* | editor, admin | `placeHydrant`: `{version, node: {asset_status, diameter_mm?, installation_year?}}` → `network.place_hydrant()` |
| `POST /api/pipes/{id}/insert-node` | editor, admin | Split a Pipe with a new Node of the given type at a point. *(S7)* `insertNode`: `{version, point: [lon, lat], node: {node_type: Junction\|Valve\|Bulk Meter\|Pump, asset_status, …}}` → `network.insert_node()` |
| `POST /api/pipes` *(S7)* | editor, admin | `createPipe`: `{attributes, geometry (LineString, lon/lat), start, end}`, each end `{node_id}`, `{pipe_id, version}` or `{}` → `network.create_pipe()`; the auto-Junction at a free end is made by `db/` in the same transaction |
| `GET /api/coded-values` *(S7)* | all | `getCodedValues`: every coded-value domain with its values in order (`network.coded_values`), for the new-Pipe and new-Node pickers |
| `POST /api/customers/move-to-nearest` | editor, admin | Move a Pipe's Customers to the nearest eligible Pipe, then retry the original operation (50 m limit). *(S9)* `moveCustomersToNearest`: `{pipe_id, retry}`, `retry` `{operation: deletePipe, version}` or `{operation: updatePipe, version, attributes}`; both in one transaction (a rejected retry, e.g. 409 `STALE_VERSION`, moves nothing); *(code review T5)* one `db/` call, `network.move_customers_and_retry()`. Returns `{moved, move, retry}`: the moved Customers and the two change sets, applied in that order |
| Customers *(S9)* | editor, admin; `listPipeCustomers` all | `createCustomer` `POST /api/customers` `{attributes, point}`; `updateCustomer` `PATCH /api/customers/{id}` `{version, attributes?, point?}` (`attributes.pipe_id` is Reassign); `deleteCustomer` `DELETE /api/customers/{id}?version=`; `listCustomers` `GET /api/customers?bbox=` (Move/Delete, from z15); `nearestPipe` `GET /api/customers/nearest-pipe?lon=&lat=` (editor, admin; `{pipe_id, asset_code, distance_m}` or null); `listPipeCustomers` `GET /api/pipes/{id}/customers` (all roles; *Show Customers*). The Golongan Tarif is sent as its code |
| `GET /api/{layer}/{id}/history` | all | Edit History of a feature. *(S6)* `network.feature_history()`; 404 when the feature has no history |
| `POST /api/analysis/isolation` | all | `{pipe_id, failed_valve_ids[]}` → `{valves, isolated_pipes, unsupplied_pipes, customers}`. *(S10)* Also `pipe_id` and `failed_valves`; `network.isolate()`; 422 `FEATURE_NOT_FOUND` for an unknown Pipe |
| `POST /api/analysis/trace` | all | `{feature, direction: upstream\|downstream}`. *(S11)* `feature` is `{layer: pipes\|nodes, id}`; returns `{feature, direction, pipes, nodes}` from `network.trace()`; 422 `FEATURE_NOT_FOUND` for an unknown feature, 422 for a layer or direction outside the choices |
| `GET /api/search?q=&limit=` | all | `network.search()`; lat/lon paste is handled in the browser. *(S13)* `limit` 1–500, default 10 (the dropdown); 422 outside that range |
| `GET /api/filters` | all | *(S14)* `network.filter_options()`: the filter fields and options per layer, for the Filter sections |
| `GET /api/reports` | all | *(S15)* `network.report_options()`: the reports and their group-by fields, for the Reports dialog |
| `GET /api/reports/{name}?group_by=&filters=&zone_id=&format=xlsx` | all | Generic endpoint over a whitelisted registry (name → `db/` function + allowed params). *(S15)* `group_by` repeats, `filters` is the JSON `{layer: filter spec}` of the active filters, `zone_id` scopes to one Zone. An unknown name or param is 422; the allowed group-bys are whitelisted in `db/` (`network.report_fields`), which rejects others as `INVALID_GROUP_BY` (422). *(S16)* A report tab's XLSX is `POST /api/export/table` with `table: report`, not a `format` param |
| `POST /api/validation` | editor, admin | `network.validation_report()` |
| `POST /api/export` | all | Header Export (layers, scope, filters, GPKG/XLSX); written to `export_log`. *(S16)* `exportLayers`: `{layers, scope: whole\|extent, bbox? (lon/lat, with extent), filters {layer: spec}, format: gpkg\|xlsx}` → `network.export_features()` per layer; the file is an attachment. GPKG: ogr2ogr from GeoJSON, one layer per export layer, fid = feature id. XLSX: openpyxl, one sheet per layer named after it, columns `network.export_columns()`. 422 `EXPORT_TOO_LARGE` (cap in `settings.EXPORT_MAX_FEATURES`, budget `EXPORT_TIMEOUT_S` as a statement and ogr2ogr timeout; gunicorn's worker timeout is 150 s), `INVALID_FILTER` |
| `POST /api/export/table` | all | XLSX of a dock table (including the multi-sheet isolation export); written to `export_log`. *(S16)* `exportTable`: `{table, …}` with the request that produced the tab, and the table is recomputed by its `db/` function (the file holds what the database says, not what the browser sent): `isolation` (Export list: Summary, Valves to close, Affected Customers, Pipes), `isolation_customers`, `isolation_pipes` (`pipe_id`, `failed_valve_ids`); `trace` (`feature`, `direction`); `search` (`q`, 500 rows); `report` (`name`, `group_by`, `filters`, `zone_id`; logged as kind `report`); `validation` (Editors and Admins, 403 for a Viewer); `pipe_customers` (`pipe_id`); `moved_customers` (`from_pipe` Asset Code, `customer_ids`: the from-Pipe may be deleted by the retried write, so the browser names it). Headers are the `db/` keys |
| `GET /tiles/{layer}/{z}/{x}/{y}.pbf` | all | Calls `network.tile_<layer>(z, x, y)`; no cache |
| `/admin/` | admin | Django admin: users, groups, password reset, Golongan Tarif, Zone attributes, read-only `export_log`. *(S6)* A signed-in Editor or Viewer gets 403. Zone and Golongan Tarif writes go through `api/network/writes.py` (`app.user`, operation `admin`); nothing is deleted there, and Zones are not added there |
| `GET /healthz` | none | API + DB check; backs the Compose healthcheck |

## Tiles and basemap

- One `STABLE` tile function per layer in `db/` with the Martin-compatible signature `tile_<layer>(z, x, y)`. A Django view serves them, so auth needs no extra work. There is **no tile cache**, so edits appear on the next pan or zoom.
- Zoom gating: Zones always, Transmission/Primary Pipes from z12, all Pipes and Nodes from z14, Customers and Service Pipes from z15. At most 500 KB gzip per tile.
- Tile properties: id, version, and every filter field (see [ui.md § Filters](ui.md#filters)) as short codes. Customer name and address are never in tiles.
  - *(S5b)* The short codes are `network.coded_values.short_code` (unique per domain; e.g. Pipe Class `T`/`D`/`S`, Distribution Order `P`/`S`/`T`/`L`, Asset Status `P`/`I`/`A`). Nominal Diameter and Installation Year are numbers, Golongan Tarif is its code, and the Zone is the derived Zone's id (`network.pipe_zone_id`, `network.point_zone_id`); a NULL value is omitted. The property names per layer are in each tile function's `COMMENT ON FUNCTION`.
  - *(S5b)* The vector sources in `styles/` keep MapLibre's default `tileSize` (512), at which the map requests tiles at its own zoom, so the gating reads on screen exactly as in US-06.
- Basemaps (OSM, Esri World Imagery) are fetched by the browser directly from the providers. URLs and attribution live in `styles/`. There is no proxy.
- The Martin swap (behind Caddy/nginx `auth_request`, cache off) is a post-MVP option, triggered only by the Performance slice.

## Compose services

| Service | Image | Notes |
|---|---|---|
| `db` | own, FROM postgis/postgis + PGDG pgRouting | Port not published by default; optional LAN bind via `.env` (`DB_BIND`, `DB_LAN_CIDR`). `pg_hba` is regenerated at each start: TCP only with `scram-sha-256`, from loopback, the stack's network and `DB_LAN_CIDR` |
| `api` | own (uv, gunicorn, GDAL) | Runs `dbmate up` and Django migrations at start |
| `proxy` | Caddy | TLS: Let's Encrypt or `tls internal` via one `.env` switch; serves `web/` build |
| `backup` | own (PostgreSQL client tools + a stdlib Python tool, `deploy/backup/`) | Nightly `pg_dump -Fc` plus `pg_dumpall --roles-only` to a mounted host dir, retention 7/4/12, `export_log` purge. The same image runs `just backup`, `restore` and `db-user` |

There is no Martin, Redis or worker in the MVP.

## Tests

- `db/`: pytest + psycopg against a real PostGIS, with hand-made SQL network fixtures. This is the foundation of the suite. **Every rule code has a test** that proves the rejection.
- `api/`: permissions per role, error mapping (422/409), change sets, against the same DB with no mocks.
- `web/`: Vitest for units (snapping module, filter-spec → MapLibre expression). A few Playwright end-to-end tests on the Karawaci dataset. *(S5b)* The Karawaci tests need the GeoPackage (`just fetch-data`, or `PDAM_KARAWACI_GPKG`) and skip without it: `just test-db-api` loads it into a second database `karawaci` of the test stack for the `[db]` tests, and `just test-e2e` loads it with `just load-data --replace` before Playwright (otherwise Playwright runs on the fixture Zones). *(S14)* The app exposes its MapLibre map as `window.pdamMap`, so Playwright can ask what is rendered (`queryRenderedFeatures`), and `just test-e2e` passes `E2E_COMPOSE` so a test can compare with a `db/` function through `psql` in the stack.
- `generator/`: pytest for determinism (same seed → same checksum) and for "passes every DB rule" (load into a scratch DB).
- `[perf]`: `just perf` (S5b, `deploy/perf/`, stdlib Python) starts its own stack from the real images, loads the dataset (`PDAM_KARAWACI_GPKG`, default `generator/out/karawaci.gpkg`), and reports p50/p95 per named scenario for 5 concurrent signed-in clients; it fails on a missed target. *Tile*: every client fetches every tile a browser could ask for over the dataset at z12–z16 (each layer from its source minzoom), uncached. *Initial map load (cold)*: a fresh session fetches the page, its assets, `/api/auth/me` and every app tile of the initial view (1036×720 px at z13, 512 px tiles), six requests at a time; it measures the network and server side only, not the browser's rendering, and leaves out basemap tiles (third-party). The api keeps its DB connections (`CONN_MAX_AGE`): a new backend pays about 0.5 s for PostGIS's load and the tile functions' planning on its first tile. *(S17)* `just perf --dataset city` runs the same scenarios on the city-scale GeoPackage (`PDAM_CITY_GPKG`, default `generator/out/kota-tangerang.gpkg`) against the city column; both runs also time the Load (`load-data` row). At city scale each client fetches a fixed random draw of 600 of the tiles over the city (about Karawaci's 480; all of them would be some 5,900 per client), and the edit scenarios work inside Karawaci, so their untimed setup stays small. Results: [perf-results.md](perf-results.md).
- A slice is done when every layer it touches is green in CI.

## Data flow for datasets

- `just gen-data [--area karawaci|kota-tangerang] [--seed N]` writes one GeoPackage (see [dummy-data.md](dummy-data.md)).
- The Karawaci GeoPackage is published as a **GitHub Release asset** (ODbL, with OSM attribution). Its checksum is committed, and `just fetch-data` downloads and verifies it. CI never calls Overpass. When the generator changes, the dataset release version is bumped.
- `just load-data [--replace] <file.gpkg>` goes ogr2ogr → `staging` → `network.load_from_staging()` (see [dummy-data.md § Load](dummy-data.md#load)).

## Operations

- `just up`: start the stack (it creates `deploy/.env` from `.env.example` on first run). `just upgrade`: backup → pull/build → migrate → restart.
- `just dev-seed` (development and demo only): loads the fixture Zones from `db/fixtures/` and creates the users `admin` and `viewer`. `manage.py ensure_user <username> <role>` creates or resets one user with one role (it creates the first Admin on a new install).
- `just backup`: one backup now, the same as the nightly run. `just restore <file> [database]`: restore into an empty DB (created if missing; a DB with tables is refused). Roles missing on the cluster are recreated from the dump's `.roles.sql` companion, so a restore onto a new volume works. An automated test runs backup → restore into a scratch DB and checks row counts and `validation_report()`. The ops doc describes a quarterly manual drill.
- `just db-user add <username> editor|viewer` / `just db-user drop <username>`: a login role in `network_editor`/`network_viewer` with a random password printed once. The username must equal the Django username: `add` refuses a name with no Django user, and `drop` removes only such logins.
- `just load-data --replace` and `just upgrade` take a backup first (`just backup`). `just upgrade` does not touch git: the operator checks out the release first.
- App login: Django password validators (minimum 10 characters), django-axes (5 failures → 15 min per user+IP, counted from the 5th failure; the client IP is the one Caddy puts in `X-Forwarded-For`; a locked sign-in gets 429), sessions 8 h idle / 12 h max. No MFA, self-signup or email reset.
- `export_log` is purged after 2 years by a scheduled job in the `backup` service.
- Logs go to Docker stdout with `json-file` rotation. There is no monitoring stack.
- The ops doc (`deploy/OPERATIONS.md`) covers install, TLS modes and root-CA install on staff PCs, DB access (LAN bind or SSH tunnel), backups and the off-server copy, restore drill, upgrade, and DB logins.
