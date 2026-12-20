# Network logic and analysis live in PostGIS, in a schema owned by plain SQL migrations

The network core lives in the database as one module, `db/`. It holds the integrity triggers and constraints (ADR 0001), the analysis functions (Valve Isolation, Upstream/Downstream tracing, Isolation Segments on pgRouting) and the vector-tile functions. The Django app (`api/`) holds no network logic. It authenticates, authorises, calls these functions and serialises the results. The `network` schema is owned by **dbmate** migrations in plain SQL, and Django maps those tables with `managed = False`. Django migrations cover only Django's own tables.

We chose this so that every client gets the same behaviour: the web app, QGIS Desktop and DBeaver all call the same functions, and nobody can bypass the rules. Research measured isolation in SQL at roughly 43 ms on 100k Pipes. The whole core can also be tested on its own, with pytest and psycopg against a real PostGIS, without starting Django.

## Interface of `db/`

- Tables in schema `network`.
- Analysis functions, e.g. `isolate(pipe_id, failed_valve_ids[])` and `trace(feature, direction)`.
- Tile functions `tile_<layer>(z, x, y)`. They are `STABLE` and use the signature Martin expects, so Martin could serve them later without any SQL change.
- **Stable rule codes**: every rejected edit raises an exception whose `DETAIL` carries a machine-readable code (e.g. `PIPE_HAS_CUSTOMERS`, `ENDPOINT_WITHOUT_NODE`). The API maps these to HTTP 422 `{rule, message, feature_ids}`. Each code has a test that proves the rejection.
- **Acting user**: in every write transaction the app runs `SET LOCAL app.user = '<username>'`. Direct tools log in with personal database logins that belong to either `network_editor` or `network_viewer`, and triggers fall back to `current_user`.

## Considered Options

- **Analysis in Python (networkx in the backend)**: rejected. QGIS and DBeaver users could not run it, and it would need a graph cache kept in step with edits.
- **Django migrations owning everything (`RunSQL`)**: rejected. It ties the network core to Django and makes the `db/` tests start Django.

## Consequences

- A large share of the logic is PL/pgSQL. Its tests are the foundation of the suite and never mock the database.
- Writes can change rows the caller never touched, because splits, merges and Customer moves happen in the DB. Every write endpoint therefore returns a change set (created, updated and deleted features per layer).
