# Data schema, integrity rules and analysis semantics

Terms are defined in [`GLOSSARY.md`](../../GLOSSARY.md). Everything here lives in the PostgreSQL schema `network`, owned by dbmate migrations in `db/` ([ADR 0003](../adr/0003-network-logic-in-postgis.md)). All geometries are stored in EPSG:32748. Table and column names are for the implementing slice to choose. Attribute names, coded values, rules and rule codes are fixed by this spec.

## Common columns

Every `network` feature table (Nodes, Pipes, Customers, Zones, Golongan Tarif) has:

- `id`: internal key (bigint identity). It never changes, except that a split gives the shorter piece a new one.
- `version`: integer, starting at 1. A trigger bumps it on every UPDATE, whichever client made the change.
- **Legacy Code** (nullable text) on Nodes, Pipes and Customers. It is searchable.
- Notes (nullable text) on Nodes, Pipes and Customers.

## Entities

### Node (one supertype, typed)

Every Node has: **Asset Code** (unique per type), node type, point geometry, **Asset Status** (Planned / In Service / Abandoned), Installation Year (nullable), Legacy Code, Notes.

| Node type | Asset Code prefix | Degree (Pipes connected) | Type-specific attributes |
|---|---|---|---|
| Junction | `JCT-` | ≥ 1 (1 = dead end; 2 allowed at a material/diameter change) | none |
| Valve | `VLV-` | exactly 2 | Valve Kind (Gate, Butterfly, PRV, Check, Air Release, Washout); Normal Position (Open / Closed); Operable (yes/no); Diameter (mm) |
| Hydrant | `HYD-` | exactly 1 | Diameter (mm) |
| Bulk Meter | `BMT-` | exactly 2 | Diameter (mm); Serial; Metered Zone → Zone (optional) |
| Pump | `PMP-` | exactly 2 | Capacity (l/s); Head (m) |
| Reservoir | `RSV-` | ≥ 1 | Capacity (m³); Type (Ground / Elevated) |
| Source | `SRC-` | ≥ 1 | Name; Capacity (l/s). One Source in the MVP |

### Pipe

**Asset Code** (`PIP-`), line geometry, **Start Node → Node**, **End Node → Node**, **Pipe Class** (Transmission / Distribution / Service), **Distribution Order** (Primary / Secondary / Tertiary / Pelayanan; required when Pipe Class is Distribution, empty otherwise), **Material** (PVC, HDPE, DCIP, Steel, GIP, ACP, Unknown), **Nominal Diameter** (mm, a coded list of standard sizes from 15 to 800: 15, 20, 25, 32, 40, 50, 63, 75, 90, 100, 110, 150, 160, 200, 225, 250, 300, 315, 350, 400, 450, 500, 600, 700, 800; fixed by S2, and it covers every size the generator emits), **Asset Status**, Installation Year (nullable), Length (derived, m), Legacy Code, Notes.

No elevation, roughness or pressure is stored. Hydraulic modelling is out of scope.

### Customer

**Nomor Sambungan** (required, unique free text; the generator uses `KRW-ZZ-NNNNNN`), point geometry at the meter, Name, Address, **Golongan Tarif → lookup**, **Customer Status** (Active / Temporarily Closed / Disconnected), Connection Date, Meter Serial, Meter Size (½", ¾", 1", 1½", 2"), Meter Brand, Meter Installation Year, **Pipe → Pipe** (required), Legacy Code, Notes.

Derived and not stored: the attach point on the Pipe, the Zone, the kelurahan (= the Zone name in the dummy data).

### Zone

Code, name, polygon, **Supply Zone** (text label, e.g. "Zona 2"). One level only: each Zone is one *sel dasar*/DMA.

### Golongan Tarif (lookup)

Code, name, **Kelompok** (I / II / III / Khusus). It is seeded by migration with the Tirta Benteng codes (Perwal 70/2022): S1, S2, R1 (I); R2, R3, R4, R5 (II); IP, N1, N2, N3, N4, IND, BSH (III); K (Khusus). No prices are stored. Admins edit it in Django admin.

### Coded values and attribute storage (fixed by S2)

- Coded values are stored as the exact words of this spec (`In Service`, `Air Release`, `Temporarily Closed`, `½"`, …) and listed in `network.coded_values (domain, value, sort_order)`. Clients read the lists from there. The Staging Contract uses the same words.
- Nodes are one table, `network.nodes`, with a `node_type` column. A type-specific attribute set on another node type (e.g. a Junction with a Valve Kind) is `INVALID_VALUE`. On a Valve, Valve Kind, Normal Position and Operable are required (analysis needs them); every other type-specific attribute is optional.
- *(S5b)* Each coded value also has a `short_code` (unique per domain), the code tiles carry and styles match on.
- Required coded attributes: Node type and Asset Status (Nodes); Pipe Class, Material, Nominal Diameter and Asset Status (Pipes); Customer Status (Customers); Kelompok (Golongan Tarif). A missing one is `INVALID_VALUE`. Golongan Tarif, Name and Address are optional on a Customer.

## Relationships

- Pipe → Start Node, End Node (required, many-to-one).
- Customer → Pipe (required, many-to-one). The Pipe must be Distribution or Service.
- Bulk Meter → Metered Zone (optional).
- Customer, Pipe, Node → Zone are **spatial and derived**. A Pipe belongs to the Zone holding most of its length, and a feature outside every Zone has no Zone.

## Integrity rules (enforced in the DB)

1. Two Pipes connect only through a shared Node. Crossing Pipes without a Node are **allowed** (they are at different depths) and are reported by validation check 3.
2. Every Pipe endpoint coincides (1 cm tolerance) with its Start or End Node, and the DB rewrites the endpoint to the exact Node coordinate. An endpoint with no Node is rejected. A Pipe written with no Start or End Node id (e.g. digitised in QGIS) takes the Node within 1 cm of that endpoint. Through the API, a free endpoint first gets an auto-created Junction in the same transaction.
3. Node degree as in the table above. A tee is always a Junction, and a Valve is never at a tee. The DB enforces the **maximum** (Hydrant 1; Valve, Bulk Meter, Pump 2) on every Pipe write and on a change of node type. The minimum is not enforced, since a Node may be left with fewer Pipes for a while; validation check 7 reports Nodes with no Pipes.
4. **Split:** placing a Valve, Bulk Meter, Pump or Junction on a Pipe (or ending a new Pipe on one) splits that Pipe at the point. The **longer piece keeps the original id and Asset Code**, and the shorter piece gets a new one. Each Customer on the Pipe moves to the nearer piece.
5. **Merge:**
   - Deleting a degree-2 Node merges its two Pipes if Pipe Class, Distribution Order, Material, Nominal Diameter and Asset Status all match. Customers move to the merged Pipe.
   - If they do not match, deleting a Valve, Bulk Meter or Pump replaces it with a Junction, and deleting a Junction is rejected.
6. A Pipe with Customers cannot be deleted.
7. Active and Temporarily Closed Customers must be on an In Service Pipe. Disconnected Customers may be on any Pipe. A Pipe cannot be set to Abandoned (or Planned) while Active or Temporarily Closed Customers remain on it.
   *(S9)* Both directions are triggers, so a direct write (QGIS) is checked too: a Customer insert, or a change of its Pipe or Customer Status, raises `CUSTOMER_PIPE_STATUS` (naming the Pipe); a Pipe leaving In Service raises `PIPE_HAS_ACTIVE_CUSTOMERS` (naming the Pipe). A split or merge keeps the Asset Status, so it never trips either.
8. Zones must not overlap. Full coverage is not required.
9. Coded-value domains apply to every enumeration above. Distribution Order is required for exactly the Distribution Pipes.
10. Deleting a Node of degree ≥ 3, or the Node at a dead end, is rejected. Delete the Pipe first. Deleting a Pipe also deletes any Junction it leaves with no Pipes. Other orphaned Node types stay, and validation check 7 reports them.
11. **Optimistic locking:** a write through the API carries the `version` the client saw, and a mismatch is rejected. Topology operations lock the rows they touch with `SELECT … FOR UPDATE` and check the target Pipe's `version`.
    - *(code review S2)* Every network write takes the analysis graph's advisory lock (`network.lock_graph()`) **before** any row lock: the edit functions through `network.lock_pipe()`/`lock_node()`/`lock_customer()` (and `move_customers_to_nearest()`), any other write to `nodes`, `pipes` or `customers` (QGIS, DBeaver) through a BEFORE statement trigger, and the Load before its table locks. Writes to the network therefore run one at a time, and two overlapping edits queue rather than deadlock: the later one meets this rule (`STALE_VERSION`, `FEATURE_NOT_FOUND`). Should PostgreSQL still abort a write for a concurrent one (deadlock `40P01`, serialization failure `40001`), `api/` answers 409 `CONCURRENT_WRITE`: nothing was written and the editor may retry.
12. Asset Codes are generated by the DB from one sequence per type (prefix + 6 digits) and are read-only in the form. A write that supplies an Asset Code (the Load) keeps it; the Load must then move each sequence past the highest loaded code.

### Rule codes

Each rejection raises an exception with the code in `DETAIL`. `api/` returns HTTP 422 `{rule, message, feature_ids}` (409 for `STALE_VERSION`). **Each code has a `db/` test.** Codes marked † were named when this spec was assembled; the rest come from the decision tickets.

| Code | Rule | Raised when |
|---|---|---|
| `ENDPOINT_WITHOUT_NODE` | 2 | A Pipe endpoint does not coincide with a Node |
| `NODE_DEGREE` | 3 | A Node would have the wrong number of Pipes, e.g. a Pipe ending on a full Valve ("a tee must be a Junction") |
| `MERGE_MISMATCH` | 5 | Deleting a degree-2 Junction whose Pipes differ |
| `PIPE_HAS_CUSTOMERS` | 6 | Deleting a Pipe with Customers |
| `PIPE_HAS_ACTIVE_CUSTOMERS` † | 7 | Setting a Pipe to Abandoned/Planned while Active or Temporarily Closed Customers remain |
| `CUSTOMER_PIPE_STATUS` † | 7 | An Active or Temporarily Closed Customer on a Pipe that is not In Service |
| `CUSTOMER_PIPE_CLASS` † | relationships | A Customer on a Transmission Pipe |
| `ZONE_OVERLAP` † | 8 | Zone polygons overlap |
| `INVALID_VALUE` † | 9 | A value outside its coded domain, or a Distribution Order inconsistent with the Pipe Class |
| `NODE_HAS_PIPES` | 10 | Deleting a Node of degree ≥ 3 or at a dead end |
| `STALE_VERSION` | 11 | The `version` sent does not match (HTTP 409) |
| `FEATURE_NOT_FOUND` | 11 | The target id no longer exists, e.g. after a concurrent split |
| `HYDRANT_NOT_ON_DEAD_END` | 3 (S8) | Place Hydrant on a Node that is not a Junction with exactly one Pipe (ui.md § Place Node on Pipe) |
| `POINT_NOT_ON_PIPE` | 4 (S7) | A Node placed on a Pipe (or a drawn Pipe ending on one) at a point more than 1 m from the Pipe, or within 1 cm of one of its Nodes (the split needs two pieces) |
| `NO_PIPE_NEARBY` | move-to-nearest | A Customer is more than 50 m from any eligible Pipe |
| `NOMOR_SAMBUNGAN_TAKEN` | Customer | Duplicate Nomor Sambungan (editor or Load) |
| `NOMOR_SAMBUNGAN_MISSING` | Customer | Empty Nomor Sambungan (Load; *(S9)* also the editor's `create_customer()`/`update_customer()`) |
| `INVALID_ASSET_CODE` | 12 | A loaded Asset Code does not match `XXX-NNNNNN` for its type |
| `ASSET_CODE_TAKEN` | 12 | A Load file repeats an Asset Code |
| `NETWORK_NOT_EMPTY` | Load | A Load without `--replace` into a network that has Zones, Nodes, Pipes or Customers |
| `INVALID_FILTER` | Filters (S14) | A filter spec that is not a JSON object, names a field the layer lacks, or gives a field the wrong shape (a list for a values field, `{min, max}` numbers for a range) |
| `INVALID_GROUP_BY` | Reports (S15) | A report group-by the report does not offer (`network.report_fields`), a repeated one, or more or fewer than the report takes |
| `EXPORT_TOO_LARGE` | Export (S16) | More than the cap (250k) of features in one layer of an export (`network.export_features()`). `api/` answers an export past its 120 s budget with the same code. The message ends "narrow the filters/extent or use QGIS" |
| `CONCURRENT_WRITE` | 11 (code review S2) | Not raised by `db/`: `api/` answers a write PostgreSQL aborted for a concurrent one (SQLSTATE `40P01` deadlock, `40001` serialization failure) with it, as HTTP 409. Nothing was written; retry. Its `[db]` test is that overlapping edits end in `STALE_VERSION` rather than a deadlock (`db/tests/test_concurrent_edits.py`) |

The implementing slice may add codes. It adds each one to this table along with its test.

## Audit and logs

- **`network.audit_log`** (`table_name`, `feature_id`, `op` I/U/D, `actor`, `at`, `txid`, `old jsonb`, `new jsonb`): written by one generic trigger on every `network` feature table. It **includes geometry**. `actor = coalesce(nullif(current_setting('app.user', true), ''), current_user)`: a session that once set `app.user` reads `''`, not NULL, in later transactions. It is append-only (`network_editor` has no UPDATE/DELETE on it) and kept forever.
- **`network.audit_tx`** (`txid`, `actor`, `at`, `operation`, `source`): one row per transaction, labelling it (`insert-node`, `delete-pipe`, `edit`, `move-customers`, `load`, …, or `direct` for QGIS/DBeaver writes). The writer names the operation with `set_config('app.operation', '<name>', true)`; unset means `direct`. A split therefore reads as one operation.
- *(S7)* `network.insert_node()` and `network.create_pipe()` name their own operations (`insert-node`, `create-pipe`), so a direct call from psql is labelled the same. A rejection may name its features: `network.reject(rule, message, feature_ids)` puts `{"feature_ids": [...]}` in HINT, which `api/` returns as `feature_ids`.
- *(S6)* Edits in Django admin (Zone attributes, Golongan Tarif) are labelled `admin`.
- *(S6)* **History of a loaded feature:** the Load writes no per-row audit, so a feature whose `audit_log` has no `I` row came in with the latest Load, and its History ends with "Loaded from <file> on <date>" (`file` = `audit_tx.source` without its ` sha256:…` suffix). Changed reference fields (`pipe_id`, `start_node_id`, …) show the ids, not Asset Codes.
- **Load:** one `audit_tx` with `operation = 'load'` and `source` = file name + SHA-256. Per-row audit is skipped through the setting `app.skip_audit = on`, which only the loader role may use: any other role writing with it set is rejected (`insufficient_privilege`). Every loaded feature starts at `version = 1`.
- **`export_log`** (actor, at, kind header/table/report, layers or table name, scope, filters, row counts): kept separate from `audit_log` and purged after 2 years. Admin-only and read-only in Django admin.
  - *(S16)* Columns `id, at, actor, kind, layers text[] (header), table_name (table: the dock table, e.g. isolation_customers; report: report:<name>), format gpkg|xlsx, scope jsonb, filters jsonb, row_counts jsonb`. `scope` is `{scope: whole}` or `{scope: extent, bbox}` for a header export, else the request that produced the table; `filters` are the specs that applied (the exported layers' or the report's); `row_counts` are rows per layer or sheet (a Summary sheet is not counted). `api/` writes one row per export that produced a file (*(code review T8)* through `network.log_export()`); a rejected export writes none. It is not a feature table, so it has no audit trigger. The backup service purges it on `at`.

## DB roles

- `network_editor`: read/write on `network` feature tables (through the triggers), read on `audit_log` and `audit_tx`.
- `network_viewer`: read only.
- *(code review S1)* Neither reads `export_log`: it is Admin-only, so only the `api` role reads and writes it (Django admin). There is no default privilege on schema `network`: a migration that adds a table grants on it what `network_viewer` and `network_editor` may do.
- `network_loader`: a member of `network_editor` that may set the audit-skip setting and write `staging`.
- The audit triggers run as the writer, so `network_editor` has INSERT (never UPDATE or DELETE) on `audit_log` and `audit_tx`.
- `api` connects with its own role. Personal logins for QGIS/DBeaver are members of `network_editor` or `network_viewer`, created by `just db-user`.

## Analysis semantics

- **Analysis graph:** only In Service Pipes and Nodes. A Valve expands into a zero-length valve edge between its two Pipes. Valves with Normal Position = Closed are always closed. Filters never apply to analysis.
- **Closable Valves:** Gate and Butterfly with Operable = yes, minus any Valves the user marked as failed. PRV and Check Valves are treated as always open. Air Release and Washout are never closed.
- **Isolation Segment:** a connected set of Pipes left after removing the edges of all closable Valves. Segments are computed with pgRouting 4 (`pgr_connectedComponents` and related functions; `pgr_createTopology` no longer exists, and PostGIS Topology is not used). They may be precomputed and refreshed after writes, or computed per call. The Valve Isolation slice picks the approach that meets the performance target.
- **Valve Isolation** `isolate(pipe_id, failed_valve_ids[])`:
  - Input: one Pipe (the break).
  - Output: `valves`, the closable Valves bounding its Isolation Segment (with failed Valves passed over, so the segment grows to the next ones); `isolated_pipes`, the segment's Pipes; `unsupplied_pipes`, Pipes no longer reachable from the Source once those Valves are closed; `customers`, the Active and Temporarily Closed Customers on any of those Pipes.
  - Supply comes from the Source only. Reservoirs pass water through.
  - *(S10)* `network.isolate(pipe_id, failed_valve_ids)` returns jsonb `{pipe_id, failed_valves, valves, isolated_pipes, unsupplied_pipes, customers}`; `failed_valves` lists the failed Valves so their chips stay. Valves carry `{id, asset_code, valve_kind, diameter_mm, lon, lat}`, Pipes `{id, asset_code, pipe_class, distribution_order, nominal_diameter_mm, material, customer_count, bbox}` and Customers `{id, nomor_sambungan, name, address, golongan_tarif, customer_status, pipe {id, asset_code}, lon, lat}` (EPSG:4326). `unsupplied_pipes` leaves out Pipes that had no supply before (e.g. behind a normally closed Valve), and the segment itself is shut off, so a segment holding the Source cuts everything. A Node that is not In Service conducts nothing (each Pipe end on it is a dead end); a Pipe that is not In Service isolates nothing (empty lists). An unknown Pipe is `FEATURE_NOT_FOUND`. Segments are computed per call (`pgr_breadthFirstSearch` over `network.analysis_edges`); the failed Valves of each request change them, so they are not precomputed. *(S17)* At city scale the view costs ~0.8 s per read, so each call first copied it into a temporary table. *(Issue 23)* The graph is now precomputed: `network.analysis_edges` is a table, and the S10 view is kept as `network.analysis_edges_derived`, the definition the table always equals. Statement-level triggers on `pipes` and `nodes` refresh the rows a write touches (the edges of every Pipe on each touched Node, and those Nodes' valve edges; in full after a `TRUNCATE`), serialised by one advisory lock held until commit. The Load defers the upkeep (`app.defer_analysis_edges`, loader only, like `app.skip_audit`) and rebuilds the table in full at its end. Clients only read the table. `isolate()`, `trace()` and the Validation Report read it, so no call builds a graph and `isolate()` and `trace()` are `STABLE` again (see [perf-results.md](perf-results.md)).
- **Downstream of X** `trace(X, 'downstream')`: everything that becomes unreachable from the Source when X (a Pipe or Node) is removed.
- **Upstream of X** `trace(X, 'upstream')`: the shortest path or paths from the Source to X. In a looped network this is one feed among several.
- Both ignore hydraulic flow direction.
- *(S11)* `network.trace(layer, feature_id, direction)` (`layer` `pipes` or `nodes`) returns jsonb `{feature {layer, id}, direction, pipes, nodes}`; Pipes as in `isolate()`, Nodes `{id, asset_code, node_type, lon, lat}`. **Upstream:** from each In Service Source that reaches it, the shortest path (pgRouting Dijkstra over `network.analysis_edges`, cost = Pipe length, valve edges 0) to the nearer end of the feature; a traced Pipe is on its own path. `nodes` are in path order from the Source, path by path (nearest Source first), so a path ends at the traced Node or the traced Pipe's far end. **Downstream:** the Pipes and Nodes (the feature itself excluded) reached from the Source before and not after the feature is removed; a removed Node takes every Pipe end on it out of the graph, and a Valve counts as one Node. Pipes that had no supply before are never listed. A feature that is not In Service, or that no Source reaches, gives empty lists; Upstream of a Source is empty. Every open In Service Valve conducts (closability does not matter). An unknown feature is `FEATURE_NOT_FOUND`. Computed per call, like isolation.

## Other `db/` functions

| Function | Purpose |
|---|---|
| `network.tile_<layer>(z, x, y)` | `STABLE` MVT per layer, zoom-gated, filter fields as properties |
| `network.feature(layer, id)` | *(S6)* One feature as jsonb with its derived values (length, Start/End Node, Customer count, connected Pipes, Golongan Tarif, Pipe, Zone) and GeoJSON in EPSG:4326; NULL if absent |
| `network.feature_history(layer, id)` | *(S6)* The Edit History of one feature, newest first: `at, actor, operation, change (created/updated/deleted/loaded), changes [{field, old, new}], geometry_changed, file`. Changes never list `geom`, `version` or `length_m` |
| `network.pipe_zone_id(geom)`, `network.point_zone_id(geom)` | The derived Zone of a Pipe (most of its length) or of a Node/Customer; NULL outside every Zone |
| `network.search(q, limit)` | pg_trgm case-insensitive substring over the search keys (see [ui.md § Search](ui.md#search)); exact code matches rank first. *(S13)* Rows `layer, id, code, label, matched, matched_value, bbox` (`code` the Nomor Sambungan, Asset Code or Zone code; `label` the Customer name, Pipe Class, node type or Zone name; `matched` the best matching key; `bbox` `[west, south, east, north]` in EPSG:4326 for the zoom). Order: a match of the whole value first, then a prefix, then a substring, for every key (so an exact Zone name ranks with exact codes); within each, Zones, Nodes, Pipes, Customers, then by code. `%` and `_` in `q` are literal; an empty `q` returns nothing. *(S17)* Each key and match class reads only its first `limit` rows by code (exact, since the result is ordered by code within a class); whole-value matches use a `lower()` index per key |
| `network.search_rows(q, limit)`, `network.validation_rows()` | *(code review T6)* The *Search results* and *Validation (n)* tab rows for their XLSX as jsonb arrays, in `search()` / `validation_report()` order: `search()`'s columns, and `{check_code, severity, layer, code, message}` |
| `network.<layer>_filtered(spec jsonb)` | One per layer; the only place a filter spec becomes SQL. Used by Export and reports. *(S14)* Layers: `pipes`, `customers`, and one per node type (`valves`, `junctions`, `hydrants`, `bulk_meters`, `pumps`, `reservoirs`, `sources`); each returns `SETOF` its table's rows. The spec is `{field: [values…] \| {min, max}}`; values are the coded values, the Golongan Tarif code, the Zone code (of the derived Zone) or `true`/`false` (Operable). A feature with no value for a constrained field fails it; a value with no match matches nothing. Unknown fields or wrong shapes raise `INVALID_FILTER` |
| `network.filter_options()` | *(S14)* The fixed filter fields per layer (`network.filter_fields`): `{layer: [{field, kind values\|range, property, options [{value, code}]}]}`. `property` and `code` are what the tiles carry, so a client turns a spec into a MapLibre filter without knowing the mapping |
| `network.report_pipe_length(group_by text[], filters jsonb, zone_id)` and siblings | The four reports, `STABLE`. *(S15)* `report_pipe_length`, `report_customer_count`, `report_asset_count`, `report_zone_summary`, built on the `*_filtered()` functions. `filters` is `{layer: filter spec}` (the user's specs per filter layer); each report applies the layers it counts and ignores the rest. `zone_id` NULL is the whole network, else the features whose derived Zone it is. The group-by fields per report are `network.report_fields` (Pipe Length 1–2, Customer Count 1–2, Asset Count 0–2 besides node type, Zone Summary none). Each returns `{report, columns, rows, total, filters}`: `columns` are the group-bys then the measures, a missing group value is null, `total` sums the measures, `filters` are the specs that applied. Zone Summary columns: `zone`, `zone_name`, `supply_zone`, `pipe_km`, `customers_active`, `customers_temporarily_closed`, `customers_disconnected`, `valves`, `inoperable_valves`, `bulk_meters`. *(S17)* The Zone Summary finds each feature's derived Zone set-based (Zones driving one spatial join per layer), with the same answer as one `point_zone_id()`/`pipe_zone_id()` per feature. Raise `INVALID_GROUP_BY`, `INVALID_FILTER` |
| `network.report_options()` | *(S15)* The reports for the Reports dialog: `[{name, group_by, min_group_by, max_group_by, filter_layers}]` |
| `network.validation_report()` | Returns `{check_code, severity, feature, message}` for the 8 checks below. *(S12)* One row per finding, `STABLE`; `severity` per the table below; `feature` is jsonb `{layer (nodes, pipes or customers), id, code (Asset Code or Nomor Sambungan), bbox [west, south, east, north] in EPSG:4326}`; `message` names the other feature involved where there is one. Ordered by check number, then layer and code. Raises no rule codes |
| `network.insert_node(pipe_id, version, at, node)` | *(S7)* Rule 4 as one function: locks the Pipe (`FOR UPDATE`), checks `version`, creates the Node (attributes as `network.nodes` columns in jsonb) at the point of the Pipe nearest `at`, and splits the Pipe there. The new piece copies every attribute (Legacy Code and Notes included). A Customer equally near both pieces stays on the longer. Returns the change set. Raises `FEATURE_NOT_FOUND`, `STALE_VERSION`, `POINT_NOT_ON_PIPE` and the Node rules |
| `network.create_pipe(pipe, geom, start_at, end_at)` | *(S7)* Draw a Pipe. Each end is `{node_id}`, `{pipe_id, version}` (split at a new tee Junction) or `{}` (the Node within 1 cm, else a new Junction). Every Pipe an end lies on is locked and version-checked first; both ends may lie on the same Pipe. New Junctions take the Pipe's Asset Status. Returns the change set |
| `network.edit_features(layer, west, south, east, north)`, `network.edit_feature(layer, id)` | *(S7)* The editor's GeoJSON (EPSG:4326) of Pipes/Nodes (*(S9)* and Customers, for Move and Delete) in a lon/lat bbox, and of one feature: properties `id`, `version`, `asset_code` and `pipe_class`, `start_node_id`, `end_node_id` (Pipes), `node_type`, `full` (Nodes: degree at its type's maximum, rule 3), `pipe_id` (Customers) |
| `network.update_pipe(pipe_id, version, attrs, geom)`, `network.update_node(node_id, version, attrs, at)` | *(S8)* The form's Save and the Move tool (rule 11: lock, check `version`). `attrs` holds only the attributes to change (a key set to null clears it); a read-only key (Asset Code, node type, Start/End Node, length, version) is `INVALID_VALUE`. `geom` (a Pipe's new line) or `at` (a Node's new point) is NULL to keep it. A Pipe's endpoints must stay within 1 cm of its Nodes (rule 2, `ENDPOINT_WITHOUT_NODE`), so a vertex edit never moves them; a moved Node takes the ends of all its Pipes along (they are listed as updated). Customers keep their Pipe. Operations `edit`, or `move-node` for a moved Node |
| `network.delete_pipe(pipe_id, version)` | *(S8)* Rules 6, 10 and 11, operation `delete-pipe`. A Junction left with no Pipes is deleted (`deleted.nodes`); other end Nodes are `updated`. `feature` is the deleted Pipe (the editor clears the selection). A direct `DELETE` gets `PIPE_HAS_CUSTOMERS` and `NODE_HAS_PIPES` from triggers, and its orphan Junctions are removed by a deferred trigger at commit (after a merge has handed the far Node on) |
| `network.delete_node(node_id, version)` | *(S8)* Rules 5, 10 and 11, operation `delete-node`. No Pipes: deleted. A dead end or degree ≥ 3: `NODE_HAS_PIPES`. Degree 2 with matching Pipes: they merge into the **longer** one, which keeps its id, Asset Code, direction and other attributes (Installation Year, Legacy Code, Notes) and takes the shorter one's Customers; `feature` is the merged Pipe. Mismatched: a Junction is `MERGE_MISMATCH`; any other node type (not only Valve, Bulk Meter and Pump: also a degree-2 Reservoir or Source) is replaced by a new Junction with its Asset Status, and `feature` is that Junction |
| `network.place_hydrant(junction_id, version, node)` | *(S8)* A new Hydrant (attributes in jsonb) at the point of a dead-end Junction takes its Pipe, and the Junction is deleted; no split. Operation `place-hydrant`. Raises `HYDRANT_NOT_ON_DEAD_END` |
| `network.change_set(ids, layer, id)` | *(S7)* `{created, updated, deleted}` per layer (`pipes`, `nodes`, `customers`): created and updated as `edit_feature()` Features with their new `version`, deleted as ids, plus `feature` = `{layer, id}`, the write's subject (the editor selects it). `updated.nodes` also lists existing end Nodes of a drawn Pipe, whose Pipes changed |
| `network.move_customers_to_nearest(pipe_id)` | One transaction; 50 m limit (`NO_PIPE_NEARBY`). *(S9)* Moves **every** Customer on the Pipe, whatever its Customer Status (so *n* in the banner is the Pipe's Customer count), each to `nearest_pipe(its point, its Pipe)`; operation `move-customers`; locks the Pipe and its Customers, but takes no `version` (the retried operation checks it in the same transaction). Returns `{moved, change_set}`: `moved` as `customer_rows()` (`pipe` = the new Pipe) plus `from_pipe {id, asset_code}` and `distance_m`, ordered by Nomor Sambungan; `change_set` lists them as updated, `feature` the Pipe. `NO_PIPE_NEARBY` names (`feature_ids`) every Customer with no eligible Pipe within 50 m. An unknown Pipe is `FEATURE_NOT_FOUND` |
| `network.move_customers_and_retry(pipe_id, retry)` | *(code review T5)* The banner's **Move n Customers to nearest Pipe and retry** as one call (so QGIS reaches it too): `move_customers_to_nearest(pipe_id)`, then the rejected operation `retry` (`{operation: deletePipe, version}` → `delete_pipe`, `{operation: updatePipe, version, attributes}` → `update_pipe` with the line kept), in the calling transaction. Returns `{moved, move, retry}` (the moved Customers and both change sets); raises the rule codes of both |
| `network.nearest_pipe(at, excluded_pipe_id)` | *(S9)* The eligible Pipe nearest a point: Distribution or Service, In Service, not `excluded_pipe_id` (NULL: none). One row `(pipe_id, asset_code, distance_m)`, or none; any distance. Add Customer's pre-fill, the Reassign hint and the move all use it |
| `network.create_customer(customer, at)`, `network.update_customer(customer_id, version, attrs, at)`, `network.delete_customer(customer_id, version)` | *(S9)* Add Customer, the form's Save / Move / Reassign, and Delete, each returning a change set (`feature` the Customer). Attributes as `network.customers` columns, except the Golongan Tarif by its code (`golongan_tarif`; an unknown code is `INVALID_VALUE`); `pipe_id` in `attrs` is Reassign, and a moved Customer (`at`) keeps its Pipe. A read-only key (`id`, `version`, `geom`) is `INVALID_VALUE`, an empty Nomor Sambungan `NOMOR_SAMBUNGAN_MISSING` (the editor's too, not only the Load's). Operations `create-customer`, `edit` or `move-customer`, `delete-customer`; rule 11 as for Pipes and Nodes |
| `network.pipe_customers(pipe_id)`, `network.customer_rows(customer_ids)` | *(S9)* The *Show Customers* rows: every Customer on the Pipe (any status) in the shape of `isolate()`'s Customers |
| `network.export_features(layer, spec, bbox, max_features)`, `network.export_columns(layer)` | *(S16)* The header Export of one layer (`pipes`, `customers`, `zones` or a node layer as for the `*_filtered()` functions): the features passing `spec` (`<layer>_filtered()`; Zones take only `{}`) that meet the lon/lat `bbox` [west, south, east, north] (NULL: whole network), ordered by Asset Code / Nomor Sambungan / Zone code. Rows `(properties jsonb, geometry json)`: `properties` keyed by `export_columns(layer)` (the sheet's column order), with codes for references (Start/End Node, Pipe, Zone, Golongan Tarif, Metered Zone), `length_m` for Pipes and `lon`, `lat` (EPSG:4326) for points; a node layer has only its type's attributes. `geometry` is GeoJSON in EPSG:32748 (mm). Raises `EXPORT_TOO_LARGE` above `max_features`, `INVALID_FILTER` |
| `network.moved_customer_rows(customer_ids)` | *(S16)* The *Moved Customers* rows for their XLSX: `customer_rows()` plus `distance_m` to each Customer's (new) Pipe |
| `network.log_export(actor, kind, layers, table_name, format, scope, filters, row_counts)` | *(code review T8)* Writes one `export_log` row (§ Audit and logs) and returns it as jsonb. Only the `api` role may call it (no EXECUTE for `public`) |
| `network.load_from_staging(source, replace)` | The Load (see [dummy-data.md § Load](dummy-data.md#load)); returns the feature count per table. Loader role only |
| `network.lock_graph()` | *(code review S2)* The analysis graph's advisory lock until commit, which every network write takes before any row lock (rule 11) |

## Validation Report checks

These are findings, not rejections: they break no enforced rule.

| # | `check_code` | Finding | Feature reported | Severity *(S12)* |
|---|---|---|---|---|
| 1 | `PIPE_CLASS_ADJACENCY` | Pipe Class adjacency: e.g. a Service Pipe tapped off a Transmission Pipe; Distribution joined straight to Transmission without a Reservoir or Bulk Meter | the non-Transmission Pipe | Error |
| 2 | `NO_ZONE` | Features with no Zone | the Node, Pipe or Customer | Warning |
| 3 | `PIPE_CROSSING` | Pipes crossing without a Node | each Pipe of the pair | Warning |
| 4 | `CUSTOMER_FAR_FROM_PIPE` | Customers more than 50 m from their Pipe | the Customer | Error |
| 5 | `UNSUPPLIED_PIPE` | In Service Pipes unreachable from the Source | the Pipe | Error |
| 6 | `OPEN_ZONE_BOUNDARY` | Pipes crossing a Zone boundary with no Closed Valve or Bulk Meter at the boundary | the Pipe | Error |
| 7 | `NODE_WITHOUT_PIPES` | Nodes with no Pipes | the Node | Warning |
| 8 | `MERGEABLE_JUNCTION` | Junctions of degree 2 whose Pipes have identical attributes (should be merged) | the Junction | Warning |

The `check_code` values were named by S4, because the generator's `manifest` lists its deliberate findings by them; S12 implements the checks with these codes. Check 2 follows § Relationships: a Pipe with any length in a Zone has a Zone, so only the Source (outside every Zone by design) and features placed outside on purpose are found.

*(S12)* How each check reads the data, so that it finds the generator's manifest exactly and nothing else on Karawaci:

- **Severity:** *Error* where analysis or a Customer list comes out wrong (checks 1, 4, 5, 6), *Warning* where the data is untidy but analysis is unaffected (2, 3, 7, 8).
- Checks 1, 2, 3, 6, 7 and 8 look at every Pipe and Node whatever its Asset Status; check 5 only at In Service Pipes.
- **1:** a non-Transmission Pipe sharing a Node with a Transmission Pipe, unless that Node is a Reservoir or a Bulk Meter.
- **2:** a Node or Customer intersecting no Zone; a Pipe with no length (> 0) inside any Zone. The Source is reported like any other Node.
- **3:** two Pipes that cross (`ST_Crosses`). A Pipe ending on another one's line touches it and is not reported.
- **5:** reachability from the In Service Source over `network.analysis_edges` (S10), so a normally Closed Valve passes nothing and a Node that is not In Service conducts nothing. With no In Service Source, every In Service Pipe is reported.
- **6:** a Pipe *enters* a Zone when one piece of it inside the Zone is longer than 3 m (the generator's tolerance: a boundary Node sits ~1 m inside one Zone, and a road clipping a Zone corner by under 3 m is no crossing). A Pipe entering two Zones is reported. So are the Pipes (each entering one Zone) that meet Pipes entering another Zone at a Node other than a Bulk Meter or a Closed Valve.
- **8:** a Junction with exactly two Pipe ends from two different Pipes whose Pipe Class, Distribution Order, Material, Nominal Diameter and Asset Status match (the rule 5 merge keys).
