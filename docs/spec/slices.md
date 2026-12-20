# MVP slices

The MVP is built as **19 vertical slices** (S5 is split into S5a and S5b). Each slice is one session for the user plus an AI coding agent. Stories (`US-nn`) are in [prd.md](prd.md), rules and rule codes in [schema.md](schema.md), behaviour in [ui.md](ui.md), and stack and API in [architecture.md](architecture.md).

## Order and dependencies

```
S1 Walking skeleton
├── S2 Network schema & topology rules ─┐
├── S3 Generator A: network ── S4 Generator B: Customers ─┤
│                                       └── S5a Load ── S5b View the network
│                                             └── S6 Select, form, History
│                                                   ├── S7 Editing I (ADR 0004 gate) ── S8 Editing II ── S9 Customers & fixes
│                                                   ├── S10 Valve Isolation ── S11 Trace
│                                                   │        └── S12 Validation Report
│                                                   ├── S13 Search
│                                                   └── S14 Filters ── S15 Reports
│                                                                 └── S16 Export (also needs S9, S10, S12, S13)
│                                                                        └── S17 Performance (after S1–S16)
└── S18 Ops hardening (any time after S1; required before the MVP is done)
```

| # | Slice | Depends on | Stories |
|---|---|---|---|
| S1 | Walking skeleton | – | US-01 (login), US-02, US-04 |
| S2 | Network schema & topology rules | S1 | foundation |
| S3 | Generator A: network | S1 | US-30 (data) |
| S4 | Generator B: Customers | S3 | US-30 (data) |
| S5a | Load | S2, S4 | US-30 |
| S5b | View the network | S5a | US-04, US-05, US-06 |
| S6 | Select, form, History | S5b | US-07, US-08 |
| S7 | Editing I: draw & split (**ADR 0004 gate**) | S6 | US-09, US-10, US-11, US-16, US-17 (topology) |
| S8 | Editing II: save, move, delete | S7 | US-12, US-13 (Nodes, vertices), US-14, US-17 |
| S9 | Customers & fixable rejections | S8 | US-13 (Customers), US-15, US-16 (fix actions) |
| S10 | Valve Isolation | S6 | US-19, US-20 |
| S11 | Trace Upstream / Downstream | S10 | US-21 |
| S12 | Validation Report | S10 | US-18 |
| S13 | Search | S6 | US-23, US-24 |
| S14 | Filters | S5b | US-25 |
| S15 | Reports | S14 | US-26 |
| S16 | Export | S9, S10, S12, S13, S15 | US-22, US-27, US-28, US-29 |
| S17 | Performance at city scale | S1–S16 | NFR |
| S18 | Ops hardening | S1 | US-01 (lockout), US-03, US-31…34 |

**Suggested build order:** S1 → S2 ∥ S3 → S4 → S5a → S5b → S6 → S7 → S8 → S9 → S10 → S11 → S12 → S13 → S14 → S15 → S16 → S18 → S17. After S6, slices whose dependencies are done may run in parallel sessions. S7 stays first after S6 because it retires the biggest technical risk (ADR 0004).

**Deliberate exception:** S2 is horizontal (`db/` only, no UI). ADR 0003 makes `db/` the core, and its foundation is cheapest to prove with pytest and SQL fixtures. Split/merge (rules 4–5) and the Customer rules (6–7) are **not** in S2. They are built in S7–S9, together with the UI that uses them.

## Definition of Done (every slice)

- `just lint` and `just test` are green in CI (GitHub Actions) for every layer the slice touches.
- Every rule code the slice introduces has a `db/` test that proves the rejection, and an entry in [schema.md § Rule codes](schema.md#rule-codes).
- `GLOSSARY.md` is updated if the slice touches domain language, and the Staging Contract is updated if it touches staging.
- The slice's Karawaci performance targets pass with `just perf` (introduced in S5b): p95, 5 concurrent clients. On a dev machine stronger than the reference server, the numbers are indicative, and S17 confirms them on a reference-sized VM.
- The demo script runs by hand on the stack started with `just up`.

Acceptance lines name the test layer in brackets: `[db]` pytest against PostGIS, `[api]` Django tests, `[web]` Vitest, `[e2e]` Playwright, `[gen]` generator tests, `[ops]` scripted ops test, `[perf]` `just perf`.

---

## S1 · Walking skeleton

**Goal:** prove the whole chain db → api → proxy → web with one tile layer, before any domain logic.

**In scope**
- Repo layout (`db/ api/ web/ styles/ generator/ deploy/`). `justfile` with `up`, `test` and `lint`. GitHub Actions running lint and tests.
- `deploy/`: Compose with `db` (own image FROM postgis/postgis + PGDG pgRouting; **pin PostgreSQL, PostGIS and pgRouting versions**), `api` (uv, gunicorn, GDAL; runs `dbmate up` and Django migrations at start) and `proxy` (Caddy, `tls internal` for dev). `.env.example`.
- `db/`: dbmate set up; schema `network` with a **Zone table only**; fixture with 2 Zone polygons in Karawaci; `network.tile_zones(z, x, y)` (`STABLE`, Martin-compatible signature).
- `api/`: Django + GeoDjango + Ninja; apps `accounts`, `endpoints`, `tiles`; groups `admin`/`editor`/`viewer` created by migration; session login/logout; `GET /tiles/zones/{z}/{x}/{y}.pbf`; `GET /healthz`; OpenAPI document.
- `web/`: React + TS + Vite + MapLibre. Login page. A full-width map with OSM / Esri World Imagery / none (attribution shown) from `styles/`, and the Zones layer. Generated API client. The header shows the user and role.

**Out of scope:** every other table, django-axes and the session policy (S18).

**Acceptance**
- Given a clean machine with Docker, when `just up` runs, then all services are healthy and `/healthz` returns 200 with DB ok. `[ops]`
- Given no session, when `/api/...` or `/tiles/...` is requested, then the response is 401 (API) or 302 to the login page (pages). `[api]`
- Given a user in group `viewer`, when they log in, then the map shows the 2 fixture Zones over OSM, and switching to Esri imagery shows Esri attribution. `[e2e]`
- `tile_zones` returns a valid MVT for a tile over the fixture and an empty tile elsewhere. `[db]`
- An Admin can create a user and assign a group in `/admin/`. `[api]`

**Demo:** `just up` → open the site → log in as viewer → pan the Zones, switch basemaps → `/admin/` as admin.

## S2 · Network schema & topology rules

**Goal:** the `network` schema with its foundational integrity rules, audit and locking, proven in `db/` alone.

**In scope (`db/` only)**
- Tables: Node (typed, with type-specific attributes), Pipe, Customer, Zone (extend S1), Golongan Tarif (seeded with the Tirta Benteng codes). Coded-value domains, the Nominal Diameter list, a sequence per Asset Code type, and Asset Code generation.
- Rules **1, 2, 3, 8, 9, 12**: endpoint snapping/rewrite within 1 cm, degree rules, no Zone overlap, coded domains, and Distribution Order consistency. Customer → Pipe required and must be Distribution/Service. Nomor Sambungan unique.
- `version` trigger on every table. `audit_log` + `audit_tx` with the generic trigger, the `app.user` / `current_user` actor, and append-only grants.
- DB roles `network_editor`, `network_viewer` and the loader role. The loader-only audit-skip setting.
- SQL network fixtures (a small loop, a tee, a dead end, a Valve, a Customer) for this and later slices.

**Out of scope:** splits and merges (S7/S8), delete rules (S8), Customer status rules (S9), any API or UI.

**Rule codes:** `ENDPOINT_WITHOUT_NODE`, `NODE_DEGREE`, `ZONE_OVERLAP`, `INVALID_VALUE`, `CUSTOMER_PIPE_CLASS`, `NOMOR_SAMBUNGAN_TAKEN`.

**Acceptance**
- Given a Pipe whose endpoint is 5 mm from a Node, when it is inserted, then its endpoint equals the Node coordinate exactly. At 5 cm it is rejected with `ENDPOINT_WITHOUT_NODE`. `[db]`
- Given a Valve with 2 Pipes, when a third Pipe ends on it, then `NODE_DEGREE` is raised. A Hydrant with a second Pipe raises the same code. `[db]`
- Given two overlapping Zones, then `ZONE_OVERLAP` is raised. `[db]`
- Given any UPDATE on any `network` table, then `version` increases by 1 and `audit_log` has one row with old and new values, geometry included. The actor is `app.user` when set, else `current_user`. `[db]`
- Given role `network_editor`, when it tries to UPDATE or DELETE `audit_log`, then it is denied. `[db]`
- Generated Asset Codes follow `PIP-000001`… per type. `[db]`

**Demo:** run the `db/` test suite, then insert and update a Pipe in psql and show the `audit_log` rows.

## S3 · Generator A: network

**Goal:** a deterministic synthetic network for Karawaci in the Staging Contract layout. It can run in parallel with S2.

**In scope (`generator/`)**
- An OSM fetch script with the pinned snapshot timestamp and checksum (raw data not committed). `just gen-data [--area karawaci] [--seed N]`.
- Per [dummy-data.md](dummy-data.md): Zones from kelurahan; Pipes on roads with class, diameter, material and year rules; the Source → Transmission → Reservoir → Pumps chain; isolating and other Valves; inoperable share; closed Zone boundaries with Bulk-Metered inflows; Hydrants on stubs; Junctions at every tee; Asset Codes; Asset Status mix (Planned/Abandoned) for Pipes.
- Output: a GeoPackage in EPSG:32748 with layers `golongan_tarif`, `zones`, `nodes` and `pipes`, named as in the draft Staging Contract, which this slice writes in `db/STAGING_CONTRACT.md`. ODbL attribution.

**Out of scope:** Customers and Service Pipes, the manifest (S4), loading (S5a).

**Acceptance**
- The same seed and the same snapshot produce a byte-identical GeoPackage (checksum test). `[gen]`
- Every Pipe endpoint coincides with a Node, degrees match the node-type rules, every tee is a Junction, and Zones do not overlap. This is checked in Python, with no DB needed yet. `[gen]`
- Every Zone is reachable from the Source with closed boundary Valves treated as closed, and each Zone has 1–2 Bulk Meters with its Metered Zone. `[gen]`
- Pipe km per Distribution Order roughly matches the road km per class from the OSM profile (within 10%). `[gen]`

**Demo:** `just gen-data`, then open the GeoPackage in QGIS.

## S4 · Generator B: Customers

**Goal:** complete the synthetic dataset with ~16k Customers and the deliberate findings manifest.

**In scope (`generator/`)**
- Customer placement (buildings first, then frontage fill), connection (direct within 25 m, otherwise shared Service Pipes), Golongan Tarif, Customer Status, meter, dates, names and addresses, Nomor Sambungan, all per [dummy-data.md](dummy-data.md).
- 10–20 deliberate Validation Report findings and the `manifest` layer.
- Customer/Pipe status consistency (rule 7) respected by construction.
- Publish the Karawaci GeoPackage as a GitHub Release asset, commit its checksum, and add `just fetch-data`.

**Out of scope:** loading into the DB (S5a), `--area kota-tangerang` (S17).

**Acceptance**
- 15–17k Customers. Every kelurahan gets Customers in proportion to its residential + living_street road length (±30%), including the seven building-poor kelurahan. `[gen]`
- No frontage point lies inside a building or non-residential landuse. `[gen]`
- Every Customer's Pipe is Distribution or Service. Every Active or Temporarily Closed Customer is on an In Service Pipe. `[gen]`
- Golongan Tarif and Customer Status shares are within ±2 points of the targets. `[gen]`
- Determinism (same checksum) still holds. `just fetch-data` verifies the published checksum. `[gen]`

**Demo:** `just gen-data`, then in QGIS look at Customers in Cimone (a building-poor kelurahan) and at Service Pipes.

## S5a · Load

**Goal:** the Karawaci dataset (or any file meeting the Staging Contract) gets into the DB with one command, through every integrity rule.

**In scope**
- `db/`: the `staging` schema and `network.load_from_staging()` per [dummy-data.md § Load](dummy-data.md#load) (dependency order, one transaction, through the triggers, optional set-based checks at the end, sequences `setval`'d, one `audit_tx` with `load`). Finalise `db/STAGING_CONTRACT.md`.
- CLI: `just load-data <file>` and `just load-data --replace <file>` (confirmation; the backup step becomes real in S18, and until then it prints a warning). Post-load summary (feature counts; finding counts once S12 exists).
- CI: a job fetches the Karawaci dataset (`just fetch-data`) and loads it.

**Rule codes:** `INVALID_ASSET_CODE`, `NOMOR_SAMBUNGAN_MISSING` (and `NOMOR_SAMBUNGAN_TAKEN` raised on Load).

**Acceptance**
- Given an empty DB, when `just load-data karawaci.gpkg` runs, then it commits in ≤ 5 min and prints counts matching the GeoPackage. `audit_tx` has exactly one `load` row, and every feature has `version = 1`. `[ops]`
- Given a non-empty DB, `just load-data` refuses. `--replace` asks for confirmation and then replaces. `[ops]`
- Given a staging row with Asset Code `ABC-12`, the whole Load aborts with `INVALID_ASSET_CODE`, naming the row, and `network` is unchanged. `[db]`
- A missing Nomor Sambungan aborts with `NOMOR_SAMBUNGAN_MISSING`, and a duplicate with `NOMOR_SAMBUNGAN_TAKEN`, each naming the row. `[db]`
- After a Load, creating a new Pipe gets the next Asset Code after the highest one loaded. `[db]`

**Demo:** `just fetch-data && just load-data` → read the summary → run it again and see it refuse.

## S5b · View the network

**Goal:** every layer of the loaded network is visible on the map. This is the first real end-to-end slice for users.

**In scope**
- `db/`: tile functions for every layer with zoom gating and filter fields as short-code properties (no names or addresses).
- `api/`: tile routes for every layer.
- `styles/` + `web/`: styles per layer (Pipes by Pipe Class, Valves, other Nodes, Customers, Zones) and the sidebar **Layers & legend** section with on/off toggles.
- `just perf`: a small harness (Python, 5 concurrent clients, p95 per named scenario) used by this and later slices.
- CI: Playwright runs on the loaded Karawaci dataset from here on.

**Acceptance**
- At z11 only Zones are drawn, at z12 Transmission/Primary appear, at z14 all Pipes and Nodes, at z15 Customers and Service Pipes. Customer tiles contain no name or address property. `[db]`
- No tile in a z12–z16 sample over Karawaci exceeds 500 KB gzip. `[db]`
- Toggling a layer in Layers & legend hides and shows it. `[e2e]`

**Perf:** tile p95 ≤ 300 ms; initial map load ≤ 3 s cold. `[perf]`

**Demo:** open the map → zoom from city to street level → toggle layers.

## S6 · Select, form, History

**Goal:** any user can inspect any feature and its history. This completes the Viewer's map.

**In scope**
- `api/`: `GET /api/{layer}/{id}` with derived values (length, Start → End Node, connected Pipes, Customers on a Pipe, a Customer's Pipe and Zone, Customer name and address). `GET /api/{layer}/{id}/history`.
- `web/`: click-to-select with a highlight; the sidebar **Feature** section with a read-only form (coded labels, *derived* marks, Distribution Order only for Distribution); the **History** subsection (newest first, old → new, "geometry changed", "Loaded from <file> on <date>").
- `api/` admin: Golongan Tarif and Zone attributes editable in Django admin, with writes setting `app.user`.

**Acceptance**
- Given a Viewer, when they click a Pipe, then the form shows its attributes, length, Start/End Node Asset Codes and Customer count, and every field is read-only. `[e2e]`
- Given a Customer, when selected, then name and address appear (fetched, not from tiles). `[api]`
- Given a Pipe updated in psql as user `x`, when its History is opened, then the newest entry shows actor `x`, operation `direct`, and the changed field old → new. `[api]`
- Given a freshly loaded feature, History shows "Loaded from karawaci.gpkg on <date>". `[api]`
- Viewers get 403 on any write route, and the Admin group can reach `/admin/`. `[api]`

*(S6)* S6 adds no `/api` write route, so the `[api]` 403 test enumerates the unsafe operations of the OpenAPI document (all but `auth`) and covers each route later slices add; for `/admin/` it checks that an Editor's or Viewer's write is refused with 403 and changes nothing.

**Demo:** log in as viewer → click a Valve, a Pipe and a Customer → open History → edit a Zone name in admin → see it in History.

## S7 · Editing I: draw & split (ADR 0004 gate)

**Goal:** Editors draw Pipes and split them with Nodes in the browser. This **retires the ADR 0004 risk** (MapLibre + terra-draw + our own snapping).

**In scope**
- `db/`: rule **4** (split: the longer piece keeps id and Asset Code, Customers move to the nearer piece), `insert-node` as one function with `FOR UPDATE` and a target `version` check; creating a Pipe whose end lies on a Pipe splits it into a tee. Change-set output.
- `api/`: `POST /api/pipes`, `POST /api/pipes/{id}/insert-node`, `GET /api/{layer}?bbox=`. Auto-Junction at a free endpoint. `SET LOCAL app.user`. `audit_tx` operations. Mapping to 422/409.
- `web/`: the **Edit Mode** toggle (Editors/Admins, red while on); header tools **Draw Pipe** and **Place Node on Pipe**; terra-draw for drawing; **our snapping module** (flatbush over the bbox GeoJSON, ≈10 px vertex + edge snap behind `toCustom`, full-degree Nodes excluded); applying change sets to the map and the index; the **rejection banner** with rule code; new features selected straight away; the tool hint.

**Rule codes:** `STALE_VERSION` (topology), `FEATURE_NOT_FOUND`. *(S7)* Also `POINT_NOT_ON_PIPE` (schema.md § Rule codes).

**Acceptance**
- Given Edit Mode, when an Editor draws a Pipe from an existing Junction to the middle of another Pipe, then that Pipe is split at a new Junction, the new Pipe connects to it, and the map shows all three Pipes without a reload. `[e2e]`
- Given a free end, when drawing finishes there, then a Junction is created in the same transaction. `[api]`
- Given a Pipe with 10 Customers, when a Valve is placed 30% along it, then the longer piece keeps the Asset Code, the shorter piece gets a new one, each Customer is on the nearer piece, and History shows one `insert-node` operation. `[db]`
- Given two Editors splitting the same Pipe, the second gets `STALE_VERSION` or `FEATURE_NOT_FOUND` and a banner offering reload. `[api]`
- The snapping module snaps to a vertex within 10 px, to a segment within 10 px, and never to a Valve that already has 2 Pipes. `[web]`
- A Viewer sees no Edit Mode toggle. Their write calls return 403. `[e2e]`

**Perf:** edit round-trip p95 ≤ 500 ms. `[perf]`

**Go/no-go gate:** in Chrome and Firefox, on the Karawaci dataset, snapping is reliable, drawing to a Pipe makes a tee, Place Valve splits, and round-trip p95 ≤ 500 ms. If the gate fails and one extra session cannot fix it, write an ADR superseding ADR 0004, switch the editor to OpenLayers (`Draw`/`Modify`/`Snap` on a bbox-loaded vector source), and revise S8–S9 before continuing.

**Demo:** Edit Mode → draw a Pipe into an existing Distribution Pipe → place a Valve → open its History.

## S8 · Editing II: save, move, delete

**Goal:** complete Pipe and Node editing.

**In scope**
- `db/`: rule **5** (merge on degree-2 Node delete; a Valve/Bulk Meter/Pump with mismatched Pipes is replaced by a Junction; a mismatched Junction is rejected), rule **6** (Pipe with Customers cannot be deleted), rule **10** (degree ≥ 3 / dead-end Node delete rejected; orphan Junctions removed with their Pipe). Optimistic locking on PATCH/DELETE. Moving a Node moves its Pipe ends. Vertex edits keep endpoints bound.
- `api/`: `PATCH` (attributes and/or geometry, with `version`) and `DELETE ?version=` for Pipes and Nodes, returning change sets.
- `web/`: an editable form in Edit Mode with Save/Cancel and "Discard changes?"; the **Move** tool (drag Node, drag interior Pipe vertices); the **Delete** tool; the `STALE_VERSION` banner with **Reload feature** that keeps the unsaved input visible; any own write clears an analysis result (once S10 exists) with the toast.

**Rule codes:** `MERGE_MISMATCH`, `NODE_HAS_PIPES`, `PIPE_HAS_CUSTOMERS`, `STALE_VERSION` (PATCH/DELETE). *(S8)* Also `HYDRANT_NOT_ON_DEAD_END` (Place Hydrant on a dead-end Junction, moved here from S7).

**Acceptance**
- Given a Valve between two matching Pipes, when deleted, then the Pipes merge into one carrying all their Customers (one `audit_tx`). With mismatched Pipes, the Valve becomes a Junction. `[db]`
- Given a degree-2 Junction with mismatched Pipes, delete raises `MERGE_MISMATCH`. A tee Junction raises `NODE_HAS_PIPES`. `[db]`
- Given a Pipe with Customers, delete raises `PIPE_HAS_CUSTOMERS`, and the banner shows the code. `[e2e]`
- Given Editor A loads a Pipe and Editor B saves it, when A saves, then 409 `STALE_VERSION`, the banner offers Reload, and A's typed values stay visible. `[e2e]`
- Dragging a Node moves the ends of all its Pipes. Dragging a Pipe's interior vertex never moves its endpoints. `[e2e]`

**Perf:** edit round-trip p95 ≤ 500 ms (PATCH, delete with merge). `[perf]`

*(S8)* `just perf` measures it as the scenario "save/delete trip" (half PATCH of a Pipe, half deleting a just-placed Valve, so its two pieces merge). The `[e2e]` lines are in `web/e2e/saving.spec.ts` (Chromium; the Firefox gate stays S7's `editing.spec.ts`), with "after the user's own edit, the isolation result is cleared and the toast is shown" carried over from S10.

**Demo:** change a Pipe's material, move a Junction, delete a Valve (merge), try to delete a Pipe with Customers.

## S9 · Customers & fixable rejections

**Goal:** Editors maintain Customers, and the rejections that have a fix offer it.

**In scope**
- `db/`: rule **7** (Customer/Pipe status consistency, both directions). `network.move_customers_to_nearest(pipe_id)` (nearest eligible Pipe other than this one, 50 m limit, one transaction).
- `api/`: Customer `POST`/`PATCH`/`DELETE`; `POST /api/customers/move-to-nearest` (move, then retry the original operation); nearest-eligible-Pipe lookup.
- `web/`: the **Add Customer** tool (Pipe pre-filled with the nearest eligible Pipe, **Pick on map**, required Nomor Sambungan); moving a Customer keeps its Pipe and shows the "Nearest Pipe is now PIP-…, [Reassign]" hint; banner fix actions **Show Customers (n)** and **Move n Customers to nearest Pipe and retry**; dock tabs *Show Customers* and *Moved Customers*. Whichever of S9 or S10 runs first builds the results dock itself (tabs, three heights, row click-to-zoom).
- Re-run the Karawaci Load test: the generator output must still pass with rule 7 active.

**Rule codes:** `PIPE_HAS_ACTIVE_CUSTOMERS`, `CUSTOMER_PIPE_STATUS`, `NO_PIPE_NEARBY` (and `NOMOR_SAMBUNGAN_TAKEN` from the form).

**Acceptance**
- Given a Pipe with 3 Active Customers, when set to Abandoned, then `PIPE_HAS_ACTIVE_CUSTOMERS`. "Move 3 Customers to nearest Pipe and retry" moves them, abandons the Pipe, and opens *Moved Customers (3)*. `[e2e]`
- Given one of those Customers is 60 m from any other eligible Pipe, then the whole operation is rejected with `NO_PIPE_NEARBY` naming it, and nothing changes. `[db]`
- An Active Customer cannot be attached to a Planned Pipe (`CUSTOMER_PIPE_STATUS`). A Disconnected one can. `[db]`
- Add Customer pre-fills the nearest In Service Distribution/Service Pipe. A duplicate Nomor Sambungan shows `NOMOR_SAMBUNGAN_TAKEN`. `[e2e]`
- The Karawaci dataset still loads cleanly. `[ops]`

**Perf:** edit round-trip p95 ≤ 500 ms (including move-to-nearest for ≤ 20 Customers). `[perf]`

*(S9)* `just perf` measures it as the scenario "move-to-nearest trip" (a Pipe with 1–20 Customers: move them and abandon it). The `[e2e]` lines (and the demo's Move + Reassign) are in `web/e2e/customers.spec.ts` (Chromium). It adds Customers, so it runs as its own Playwright project after the rest (`chromium-customers`), where the counts other tests read are not changing under them. Decision: the fix moves every Customer on the Pipe, not only the Active and Temporarily Closed ones (ui.md § Rejection banner).

**Demo:** add a Customer, move it next to another Pipe and Reassign, abandon a Pipe with Customers using the fix action.

## S10 · Valve Isolation

**Goal:** any user isolates a broken Pipe and sees Valves, Pipes and Customers.

**In scope**
- `db/`: the analysis graph (In Service only, Valves as zero-length edges, Normal Position = Closed always closed, closable = Gate/Butterfly & Operable minus failed); Isolation Segments on pgRouting 4 (precomputed and refreshed, or per call: choose by the perf target and record the choice in the migration comment); `isolate(pipe_id, failed_valve_ids[])` per [schema.md § Analysis](schema.md#analysis-semantics). Hand-made SQL fixtures: a loop, a dead-end branch, an inoperable Valve, a closed boundary Valve, a Reservoir between Source and network.
- `api/`: `POST /api/analysis/isolation`.
- `web/`: **Isolate break on this Pipe** in the Feature section; map highlights (red / orange / yellow rings / black rings / Customer halos); dock tabs *Summary & Valves* (counts, Valve chips with **failed to close** that recompute immediately, Clear), *Affected Customers (n)* and *Pipes (n)*; any own edit clears the result with the toast.

**Out of scope:** Export list (S16), trace (S11).

**Acceptance**
- On the loop fixture, isolating a Pipe returns exactly the bounding Valves and the segment's Pipes. Pipes beyond a now-cut dead-end branch are returned as `unsupplied_pipes`. `[db]`
- Given a bounding Valve that is inoperable, then the next Valve beyond it is used instead and the segment grows. Marking an operable Valve as failed gives the same result as making it inoperable. `[db]`
- Disconnected Customers are never in `customers`. Planned and Abandoned Pipes never carry supply. `[db]`
- On Karawaci, an Editor selects a Pipe, runs Isolate, ticks one Valve as failed, and sees the counts, map and tables update. Clicking a Customer row zooms to it. `[e2e]`
- After the user's own edit, the result is cleared and the toast is shown. `[e2e]`

**Perf:** Valve Isolation including the Customer list, p95 ≤ 1 s. `[perf]`

**Demo:** pick a Tertiary Pipe → Isolate → mark a Valve failed → read the affected Customers.

## S11 · Trace Upstream / Downstream

**Goal:** answer "where does this get its water" and "what depends on this".

**In scope**
- `db/`: `trace(feature, 'upstream' | 'downstream')` for Pipes and Nodes per the analysis semantics (Downstream = unreachable from the Source if X is removed; Upstream = shortest path(s) from the Source).
- `api/`: `POST /api/analysis/trace`.
- `web/`: **↑ Upstream / ↓ Downstream** actions; green path or affected set on the map; the *Pipes (n)* dock tab with effect Upstream/Downstream; cleared on own edit.

**Acceptance**
- On fixtures: Downstream of a Pipe in a loop is empty (there is still another feed). Downstream of the only Pipe into a dead-end branch is the whole branch. Upstream of a Customer's Pipe starts at the Source and passes the Reservoir. `[db]`
- From a Node in Karawaci, Upstream draws a green path to the Source. `[e2e]`

**Perf:** p95 ≤ 1 s (same budget as isolation). `[perf]`

**Demo:** Upstream from a Hydrant; Downstream from a Pump.

## S12 · Validation Report

**Goal:** Editors find data problems that no rule rejects.

**In scope**
- `db/`: `network.validation_report()` with the 8 checks in [schema.md](schema.md#validation-report-checks), returning `{check_code, severity, feature, message}`. A test that every `manifest` entry of the Karawaci dataset is found.
- `api/`: `POST /api/validation` (Editors/Admins).
- `web/`: **Validate** in the Edit Mode header; *Validation (n)* dock tab with row click-to-zoom.
- `just load-data` post-load summary adds finding counts per `check_code`.

**Acceptance**
- Each of the 8 checks has a fixture that triggers it and one that does not. `[db]`
- On the Karawaci dataset, every manifest entry appears in the report with the right `check_code`. `[db]`
- A Viewer cannot call validation (403) and sees no Validate button. `[api]`

**Perf:** Validation Report p95 ≤ 10 s. `[perf]`

**Demo:** Validate → open a "Pipes crossing without a Node" finding → zoom to it.

## S13 · Search

**Goal:** find any Customer, asset or Zone from one box.

**In scope**
- `db/`: pg_trgm indexes; `network.search(q, limit)` over the 7 keys (Nomor Sambungan, Legacy Code, Asset Code, Customer name, Customer address, Zone code/name, Meter Serial), with exact code matches ranked first and Customers of every status included.
- `api/`: `GET /api/search`.
- `web/`: header search with a debounced dropdown (≤ 10, grouped by type), pick → zoom + select (a Zone zooms to its extent), **Enter** → *Search results (n)* dock tab (cap 500), decimal `lat, lon` paste → zoom + temporary marker.

**Acceptance**
- `KRW-03-000123` returns that Customer first. A partial name returns case-insensitive substring matches. `VLV-0001` finds Valves by Asset Code prefix/substring. `[db]`
- A Disconnected Customer is found. `[db]`
- Pasting `-6.18, 106.62` zooms there and drops a marker, with no API call. `[e2e]`
- Enter on "jalan" opens the dock tab with at most 500 rows. Clicking a row selects the feature. `[e2e]`

**Perf:** search-as-you-type p95 ≤ 200 ms. `[perf]`

**Demo:** search a Nomor Sambungan, a street name, a Zone, a coordinate.

## S14 · Filters

**Goal:** per-layer attribute filters that drive the map now and exports/reports later.

**In scope**
- `db/`: `network.<layer>_filtered(spec jsonb)` for Pipes, each Node type and Customers: the single place a filter spec becomes SQL. Unknown fields are rejected.
- `web/`: a **Filter** section per layer in Layers & legend with the fixed fields from [ui.md § Filters](ui.md#filters) (multi-selects, ranges); filter spec → MapLibre expression; "filtered" badge and Reset; localStorage persistence.
- The tile properties from S5b cover every filter field (verify, extend if needed).

**Acceptance**
- The same spec gives the same feature set on the map (rendered features in a fixed view) as from `pipes_filtered()` (ids). `[e2e]` + `[db]`
- AND across fields, OR within a field, inclusive ranges. `[db]` + `[web]`
- The filter survives a reload. Reset clears it and the badge. `[e2e]`
- Changing a filter triggers no tile requests. `[e2e]`

**Demo:** show only ACP Pipes older than 1995; only Temporarily Closed R2 Customers in one Zone.

## S15 · Reports

**Goal:** the four fixed reports as dock tables.

**In scope**
- `db/`: `report_pipe_length`, `report_customer_count`, `report_asset_count`, `report_zone_summary` (`STABLE`; `group_by text[]`, `filters jsonb`, `zone_id`), built on the `*_filtered()` functions.
- `api/`: `GET /api/reports/{name}` over a whitelisted registry (name → function + allowed group-bys/params). Unknown names or params → 422.
- `web/`: the header **Reports** dialog (report, group-by 1–2, scope) → *Report: <name>* dock tab with a total row and a "Filters applied: …" line.

**Out of scope:** XLSX export of report tabs (S16).

**Acceptance**
- On fixtures, Pipe Length by Material sums to the total network km. Zone Summary has one row per Zone with the documented columns. `[db]`
- An active Customer filter changes Customer Count, and the result shows "Filters applied: …". `[e2e]`
- `GET /api/reports/drop_table` → 422. A group-by not in the registry → 422. `[api]`

**Perf:** Zone Summary over the whole network p95 ≤ 2 s. `[perf]`

**Demo:** Pipe Length by Material × Installation decade; Zone Summary for ZN-05.

## S16 · Export

**Goal:** every export path, logged.

**In scope**
- `api/`: `POST /api/export` (layers, scope whole/extent, filters, GPKG via GDAL in EPSG:32748, or XLSX via openpyxl with one sheet per layer, lon/lat for points, Length and no geometry for Pipes); `POST /api/export/table` for dock tables, including the multi-sheet **Valve Isolation export** (Summary, Valves to close, Affected Customers, Pipes) and report tabs; synchronous streaming; caps of 250k features per layer and 120 s, with the rejection message; `export_log` writes; `export_log` read-only and Admin-only in Django admin.
- `db/`: the `export_log` table.
- `web/`: the header **Export** dialog (all roles); **Export XLSX** on every tabular dock tab (Affected Customers, Pipes, Search results, Report, Validation, Show/Moved Customers); **Export list** in Summary & Valves.

**Acceptance**
- An export of Pipes in the current extent with a Material filter contains exactly the ids from `pipes_filtered()` within the extent. The GPKG opens in QGIS in EPSG:32748. `[api]`
- The isolation export has 4 sheets whose counts match the on-screen counts, including failed Valves in Summary. `[api]`
- Every export writes one `export_log` row (actor, kind, layers or table, scope, filters, row counts). Non-Admins cannot see it in admin. `[api]`
- An export over the cap is rejected with the documented message. `[api]`
- A Viewer exports Affected Customers from the dock. `[e2e]`

**Demo:** isolate a Pipe → Export list → open the XLSX; header Export of Customers in one Zone as GPKG.

## S17 · Performance at city scale

**Goal:** prove the design target (200k Customers, 120k Pipes, 120k Nodes, ~100 Zones) on the reference server.

**In scope**
- `generator/`: `--area kota-tangerang` over all 13 kecamatan (frontage fallback where buildings are missing; not committed, no manifest).
- Run `just load-data --replace` at city scale (≤ 30 min). If it misses, apply the deferred set-based checks.
- Extend `just perf` with the city column of the NFR table and run it on a 4 vCPU / 8 GB VM.
- Fix misses with indexes, zoom gating, segment precomputation or query rewrites. **Martin check:** only if tiles miss after that, record the finding and propose the swap (Martin behind `auth_request`, cache off) as a post-MVP ADR.
- Write the results to `docs/spec/perf-results.md`.

**Acceptance**
- Every city-scale target in [prd.md § Non-functional requirements](prd.md#non-functional-requirements) is met, or the results file records the miss, its cause and the planned fix. `[perf]`
- Karawaci targets still pass (no regression). `[perf]`

**Demo:** `just perf --dataset city` → read the results table.

## S18 · Ops hardening

**Goal:** the system is safe to run on a PDAM server or VPS.

**In scope**
- `deploy/`: a `backup` service (nightly `pg_dump -Fc` to a mounted host dir, retention 7 daily / 4 weekly / 12 monthly); `export_log` purge after 2 years; TLS switch in `.env` (Let's Encrypt with a DNS name, or `tls internal`); optional DB LAN bind with `pg_hba` limited to the LAN CIDR and `scram-sha-256`; Docker `json-file` log rotation; Compose healthchecks on `/healthz`.
- `justfile`: `restore <file>`, `upgrade` (backup → pull/build → migrate → restart), `db-user add <username> editor|viewer` / `db-user drop <username>`; wire the pre-backup into `load-data --replace`.
- `api/`: django-axes (5 failures → 15 min per user+IP), password validators with a 10-character minimum, sessions 8 h idle / 12 h max.
- `deploy/OPERATIONS.md`: install, TLS modes, root-CA install on staff PCs, DB access (LAN bind / SSH tunnel), backups and the off-server copy (the operator's job), quarterly restore drill, upgrade, DB logins, and the note that every role can export personal data (UU PDP 27/2022), which is why `export_log` exists.

**Acceptance**
- An automated test runs backup → restore into a scratch DB → row counts equal and `validation_report()` gives the same finding counts. `[ops]`
- Retention keeps 7/4/12 over a simulated year of dumps. `[ops]`
- `just db-user add budi editor` creates a login that can edit through the triggers. Its edit appears in History with actor `budi` and operation `direct`. `drop` removes it. `[ops]`
- The 6th failed login within the window is locked for 15 min. A session idle for 8 h is expired. `[api]`
- With the default `.env`, the DB port is not reachable from the host network. `[ops]`

**Demo:** run the backup → `just restore` into a scratch DB; create a DB user and edit from QGIS; show lockout.
