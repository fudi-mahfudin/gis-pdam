# Performance results (S17)

Targets: [prd.md § Non-functional requirements](prd.md#non-functional-requirements) (p95, 5 concurrent users). Harness: `just perf` (Karawaci) and `just perf --dataset city`, described in [architecture.md § Tests](architecture.md#tests).

## Where these numbers come from

**Not the reference server.** The acceptance environment is a 4 vCPU / 8 GB amd64 Linux VM with an SSD. No such VM was available for this slice, so every number below was measured on a dev machine: an arm64 Mac (Docker Desktop, 10 CPUs and 16 GB for its VM), where the `db` image (amd64 only, see `deploy/db/Dockerfile`) runs **under emulation**. Emulation makes CPU-bound database work several times slower, so these numbers are pessimistic for the database-heavy rows. They are not proof that the reference server meets the targets. **Open item:** run `just perf` and `just perf --dataset city` on a reference-sized VM and replace the tables below.

## The city-scale dataset

`just fetch-osm kota-tangerang` (Overpass, undated, fetched 2026-12-20; never pinned or published), then `just gen-data --area kota-tangerang` (default seed): 103 Zones (every kelurahan of the 13 kecamatan), 116,669 Nodes, 128,571 Pipes, 198,387 Customers. That is the design target (about 100 Zones, 120k Pipes, 120k Nodes, 200k Customers). The Customers are 0.8% short of the 200,000 asked for, because a few kelurahan ran out of building and frontage sites. Generation took 103 s and 2.5 GB of RAM. The extract has 474k buildings, so building centroids alone could hold the Customers; the frontage fallback is still used where the buildings of a kelurahan run out. The dataset passes every DB integrity rule (the Load commits). Its Validation Report holds 16 findings: the same deliberate ones Karawaci gets (13), plus 3 extra `OPEN_ZONE_BOUNDARY` (Karawaci has 1, the city 4). These 3 are unintended. The generator's Zone-crossing logic misses a few cases at city scale. They do not matter for performance, and no test checks them, because the city GeoPackage has no `manifest`. **Open item** for the generator.

IPA Sitanala, the Source of Karawaci, lies inside the city, and the generator needs the Source outside every Zone, with a straight Transmission Pipe that crosses no road. The city Source is therefore about 300 m past the western city boundary (106.5971, -6.1464), about 3 km from Sitanala (`generator/pdam_generator/areas.py`).

## City scale (`just perf --dataset city`)

Final run after issue 23 (precomputed analysis graph), dev machine with emulated db (see above). Two runs gave the same picture; the second is shown:

| Operation | Target | p50 | p95 | Result here |
|---|---|---|---|---|
| Vector tile (uncached), 600 tiles × 5 clients | ≤ 800 ms | 15 ms | 85 ms | met |
| Valve Isolation incl. Customer list | ≤ 3 s | 2.82 s | 3.03 s | **missed by 1%** |
| Trace Upstream / Downstream (held to the isolation target) | ≤ 3 s | 1.45 s | 2.32 s | met |
| Edit round-trip + change set (Place Valve / Draw Pipe) | ≤ 1 s | 32 ms | 48 ms | met |
| Save / delete round-trip | ≤ 1 s | 20 ms | 35 ms | met |
| Move-to-nearest round-trip | ≤ 1 s | 18 ms | 28 ms | met |
| Search-as-you-type | ≤ 300 ms | 29 ms | 91 ms | met |
| Report (Zone Summary, whole network) | ≤ 10 s | 7.78 s | 7.97 s | met |
| Validation Report | ≤ 60 s | 21.0 s | 23.5 s | met |
| Initial map load (cold, LAN) | ≤ 3 s | 618 ms | 700 ms | met |
| `load-data` (one transaction, then VACUUM ANALYZE) | ≤ 30 min | 161 s | | met |

The Martin trigger in prd.md (§ Tiles: "only if the city-scale test misses the tile targets after indexing and zoom gating") is not met: tiles are at a tenth of their target, so the Django tile view stays.

### What the first run found, and the fixes

The first city run (before any S17 fix) gave: Valve Isolation p95 9.5 s, trace 6.4 s, search-as-you-type 891 ms, Zone Summary ~15 s for one call alone, and the Validation Report failed with HTTP 500. The fixes:

| Miss | Cause | Fix (where) | After |
|---|---|---|---|
| Validation Report HTTP 500 under 5 clients | The db container had Docker's default 64 MB `/dev/shm`; parallel query workers failed with `could not resize shared memory segment … No space left on device`. Postgres also ran on its defaults (128 MB `shared_buffers`, 4 MB `work_mem`) | `shm_size: 1gb` and memory settings sized for the reference server, overridable from `.env` (`deploy/compose.yaml`, `deploy/OPERATIONS.md § Install`) | p95 26.7 s |
| Zone Summary ~15 s for one call (8.7 s p95 after the tuning) | One `point_zone_id()` / `pipe_zone_id()` call per feature (330k calls): each tests a point against an unprepared kelurahan polygon, inside a function scan that cannot run in parallel | Set-based derived Zones: the Zones drive one spatial join per layer, so each polygon is prepared once; same answer, proven against the per-feature functions on Karawaci (`db/migrations/20261220002800_zone_summary_set_based.sql`, `db/tests/test_reports_karawaci.py`) | 4.3 s for one call, p95 8.0 s |
| Search p95 891 ms | A short term ("TNG", "Jal", "VLV") matches most rows of a layer, and every match was ranked and looked up before the limit | Each key and match class reads only its first `limit` rows by code (exact, since results are ordered by code within a class), with a `lower()` index per key for whole-value matches (`20261220002900_search_top_n.sql`; `db/tests/test_search_karawaci.py` compares it with the S13 query) | 30 ms warm, but p95 1.55 s |
| Search p95 1.55 s right after a Load | Right after the Load, the trigram (GIN) indexes still hold their pending lists and the planner has no statistics until autovacuum gets to them | `load_data` runs `VACUUM (ANALYZE)` on the network tables after the Load commits (`api/load/management/commands/load_data.py`; `[ops]` test in `deploy/tests/stack/test_load_data.py`) | p95 88 ms |
| Valve Isolation 9.5 s, trace 6.4 s | Each call read the view `network.analysis_edges` four or five times (every breadth-first search, then the joins), at ~0.8 s per read at city scale | Each call copies the view once into a temporary table and searches that (`network.build_analysis_graph()`, `20261220003000_analysis_graph_per_call.sql`, `20261220003100_trace_graph_per_call.sql`); `isolate()` and `trace()` become `VOLATILE` | 4.5 s and 3.7 s: still missed here |

### Valve Isolation and trace before issue 23 (S17)

- **Measured here:** one `isolate()` call alone takes 2.1 s: 1.0 s to build the graph, about 0.3 s for each of the three breadth-first searches (most of it pgRouting loading 184k edges), and the joins. One downstream trace takes 1.8 s and one upstream trace 1.0 s. With 5 clients on the api's 3 gunicorn workers, requests queue, which gives a p95 of 4.5 s and 3.7 s.
- **Why it may pass on the reference server:** the work is CPU-bound inside the emulated `db` container, and that is the part that runs native on amd64. It is not proven.
- **Planned fix if the reference VM misses:** precompute the graph. Keep `network.analysis_edges` as a table refreshed by statement-level triggers on `pipes` and `nodes` (recompute the edges of the Pipes on each touched Node; a full refresh after a Load), serialised by one advisory lock, so no call builds it. A trial here, with the graph already built, gave 1.4 s for one isolation, 1.1 s for a downstream trace and 0.35 s for an upstream trace. The searches from the Source that do not depend on the break ("supplied before") could then be cached the same way. [schema.md § Analysis semantics](schema.md#analysis-semantics) already allows segments to be "precomputed and refreshed after writes".

### Issue 23: the precomputed graph

`network.analysis_edges` is now a table kept current by statement-level triggers on `pipes` and `nodes` (the S10 view stays as `network.analysis_edges_derived`; `20261220003200_analysis_edges_table.sql`, `…3300_isolation_reads_graph_table.sql`, `…3400_trace_reads_graph_table.sql`; tests in `db/tests/test_analysis_edges.py`). No call builds a graph any more.

| Operation (city, p95) | S17 | Issue 23 (run 1 / run 2) |
|---|---|---|
| Valve Isolation | 4.53 s | 3.03 s / 3.03 s |
| Trace | 3.71 s | 2.34 s / 2.32 s |
| Validation Report (reads the table too) | 26.7 s | 23.4 s / 23.5 s |
| Edit round-trip (the triggers' cost) | 37 ms | 48 ms / 48 ms |
| `load-data` (full graph refresh at the end) | 158 s | 162 s / 161 s |

**Trace now meets 3 s here. Valve Isolation misses by about 30 ms (1%) in both runs.** What is left in an isolation call is the three `pgr_breadthFirstSearch` calls. Each one loads the whole edge table (184k edges) into pgRouting, at about 0.3 s each under emulation. Five clients share the api's 3 gunicorn workers, so requests queue, and that queueing makes up the gap between p50 (2.8 s) and p95. Building the graph cost ~1.0 s per call, and that is gone. The next step is the one S17 named: the "supplied before" search from the Source does not depend on the break, so it could be cached the same way (one fewer search per isolation). It is not done here, because issue 23 asks only for the precomputed graph. On the reference VM the searches run natively, so the target is probably met there. **Open item:** confirm on the reference VM, or cache the Source search.

## Karawaci (`just perf`): no regression

Same dev machine, after issue 23:

| Operation | Target | p50 | p95 | Result |
|---|---|---|---|---|
| Vector tile (uncached), 480 tiles × 5 clients | ≤ 300 ms | 14 ms | 62 ms | met |
| Valve Isolation incl. Customer list | ≤ 1 s | 155 ms | 174 ms | met |
| Trace (held to the isolation target) | ≤ 1 s | 85 ms | 131 ms | met |
| Edit round-trip + change set | ≤ 500 ms | 32 ms | 50 ms | met |
| Save / delete round-trip | ≤ 500 ms | 19 ms | 30 ms | met |
| Move-to-nearest round-trip | ≤ 500 ms | 15 ms | 23 ms | met |
| Search-as-you-type | ≤ 200 ms | 22 ms | 45 ms | met |
| Report (Zone Summary, whole network) | ≤ 2 s | 214 ms | 234 ms | met |
| Validation Report | ≤ 10 s | 1.59 s | 1.66 s | met |
| Initial map load (cold, LAN) | ≤ 3 s | 220 ms | 242 ms | met |
| `load-data` | ≤ 5 min | 16 s | | met |

Before S17 (same machine, this branch's base), p95: tile 55 ms, initial map load 216 ms, search 63 ms, Zone Summary 1,038 ms, Valve Isolation 599 ms, trace 397 ms, Validation Report 1,650 ms, edit round-trips ≤ 45 ms; `load-data` 12 s. The Zone Summary went from 1,038 ms to 231 ms and Valve Isolation from 599 ms to 274 ms. The Validation Report is about 0.2 s slower (1.65 s to 1.85 s, with its SQL unchanged: run-to-run variation), and `load-data` is 3 s slower (the new indexes, then VACUUM ANALYZE).

After S17 (before issue 23), p95: Valve Isolation 274 ms, trace 227 ms, edit round-trip 27 ms, save/delete 17 ms, Validation Report 1.85 s; `load-data` 15 s. The triggers add about 15 to 25 ms to each edit round-trip, which is still a tenth of the 500 ms target.

### Code review fixes (S2: the graph lock first)

Same dev machine, `just perf` after the code-review fixes, p95: tile 60 ms, initial map load 244 ms, search 43 ms, Zone Summary 232 ms, Valve Isolation 165 ms, trace 128 ms, Validation Report 1.73 s, edit round-trip 70 ms, save/delete 39 ms, move-to-nearest 30 ms; `load-data` 15 s. Every target is met. The edit round-trip is about 20 ms slower (50 ms to 70 ms; p50 32 ms to 40 ms): every network write now takes the graph lock before its row locks, so the 5 clients' writes run one at a time instead of overlapping (schema.md rule 11). That is still a seventh of the 500 ms target. The city run was not repeated.
