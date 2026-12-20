# Synthetic dataset, Staging Contract and Load

Terms are defined in [`GLOSSARY.md`](../../GLOSSARY.md), and entities and attributes in [schema.md](schema.md).

## Why synthetic, and why Karawaci

The MVP is built and accepted on synthetic data for Kecamatan Karawaci (Kota Tangerang), derived from OSM. Real PDAM data enters later through the Staging Contract. An OSM profile (snapshot 2026-12-20) found:

- **Boundaries are good:** Karawaci is rel 11220156 (admin_level 6, 13.17 km²), and all 16 kelurahan are present at admin_level 7, covering 100% of it with no overlaps.
- **Roads are good:** 279.5 km in total (residential 111.9, living_street 71.7, service 54.5, tertiary 15.7, primary 14.5, trunk 7.6, secondary 0.6).
- **Buildings are badly incomplete:** 9,102 in total, 99.5% `building=yes`, and seven kelurahan nearly empty. Customer placement therefore needs a fallback.

Domain facts used: Permen PU 18/2007 pipe classes; Tirta Benteng tariff codes (Perwal 70/2022); Karawaci is in Zona 2, fed by IPA Sitanala (500 l/s).

## Generator

- `generator/`, Python, run as `just gen-data [--area karawaci|kota-tangerang] [--seed N]`. It has a fixed default seed: the same seed and the same OSM snapshot give byte-identical output (tested by checksum).
- **Input:** a pinned OSM extract of the area. Raw OSM is not committed (ODbL). A fetch script with the snapshot timestamp and checksum is committed (`just fetch-osm`, `generator/pdam_generator/fetch.py`): it queries Overpass with `date:` set to the snapshot, keeps only the elements, sorts them and checks the SHA-256 of that normalised JSON, so server timestamps do not break the checksum. The normalised Karawaci extract is published once as the GitHub Release asset `osm-karawaci-20261220`; `fetch-osm` tries it first, and CI uses only it (`--release-only`), so CI never calls Overpass. Overpass mirrors are flaky; `maps.mail.ru/osm/tools/overpass` worked on 2026-12-20, and other mirrors can return different data for the same query.
- **Output:** one GeoPackage in **EPSG:32748**, one layer per staging table (see the Staging Contract). It also carries a `manifest` table listing the deliberate validation findings, and the ODbL attribution.
- **Distribution:** the Karawaci GeoPackage is published as a GitHub Release asset. Its checksum is committed, and `just fetch-data` downloads and verifies it. The city-scale output is never committed or published and has no manifest.
- **Scale:** Customers per Zone is a parameter. `--area kota-tangerang` runs over all 13 kecamatan and must finish in reasonable time at 200k Customers. The road-frontage fallback covers the missing buildings.

### Zones

16 Zones, one per kelurahan, taken as-is from the OSM admin_level 7 polygons. Codes are `ZN-01…ZN-16`, named after the kelurahan, with Supply Zone "Zona 2". (City scale: one Zone per kelurahan of the city, roughly 100.)

### Pipes

- Routed on OSM road centrelines for trunk, primary, secondary, tertiary, residential and living_street. `service` roads are skipped. One Pipe chain per road, with no parallel mains on wide roads. All road loops are kept.
- Pipes are split at road intersections (tee → Junction) and wherever a Node is placed. Roads that cross with no shared OSM node (bridges) are joined at a Junction too, so the data has no crossings without a Node besides the deliberate ones (S4).
- Roads are clipped 0.5 m inside the outer Zone boundary, so every road-end Node lies in a Zone. Road islands not connected to the main network are dropped (they could never be supplied).

| OSM highway | Pipe Class / Distribution Order | Nominal Diameter (mm) |
|---|---|---|
| trunk, primary | Distribution / Primary | 300–400 |
| secondary, tertiary | Distribution / Secondary | 150–200 |
| residential | Distribution / Tertiary | 100 (some 75) |
| living_street | Distribution / Pelayanan | 50–75 |

- **Transmission** only from the Source to the Reservoir: DCIP, 600–700 mm.
- **Material** follows diameter and age: ≥300 mm DCIP or Steel; 100–250 mm PVC, with some HDPE and, on old pipes, ACP; ≤75 mm PVC, HDPE or GIP; ~3% Unknown.
- **Installation Year** ranges over 1985–2024. Old materials (ACP, GIP) get older years.

### Source, Reservoir, Pumps

- Source: IPA Sitanala (500 l/s) at its approximate real location just north of the kecamatan, outside every Zone.
- A Transmission Pipe runs to **one ground Reservoir** on the northern edge. The Reservoir sits 30 m off the Primary main nearest the Source, and a Bulk Meter with no Metered Zone sits on the Transmission Pipe 1 m inside the Zone it enters.
- Pumps: one right after the Reservoir at the start of the Primary mains, and one booster on a Primary main toward the south. Capacities and heads are plausible fixed values. The Reservoir main runs Reservoir → Pump → Check Valve → the Bulk Meter metering the Reservoir's own Zone → the Primary main.

### Valves

- **Isolating:** at every distribution tee, on every leg except one (chosen at random), ~3 m from the tee so the Valve sits on a Pipe. Extra Valves go every ~500 m on long Primary/Secondary Pipes. Butterfly for ≥300 mm, Gate below that.
- **Other:** Air Release every ~1 km on Primary mains; Washout on ~30% of Tertiary/Pelayanan dead ends; a Check Valve at each Pump; one PRV on a Primary main far from the Reservoir.
- **Inoperable:** ~5% of isolating Valves.
- **Zone boundaries (DMA behaviour):** every Pipe crossing a Zone boundary gets a Valve with Normal Position = Closed, except at 1–2 inflow points per Zone, taken from the shortest paths from the Reservoir. Each inflow point gets a **Bulk Meter** with that Zone as its Metered Zone. Every Zone must stay reachable from the Source.
  - The boundary Node sits on the Pipe ~1 m (at most 1.5 m) inside one of the two Zones, so its own Zone is unambiguous. A road that clips a boundary corner by less than 3 m does not count as a crossing.
  - Kelurahan boundaries often run along roads, so a Zone's roads can fall into several pieces that touch only other Zones (about 160 pieces in Karawaci, most under 100 m). Each piece needs one open crossing, or its Pipes would be unsupplied (validation check 5). Inflows are opened outward from the Reservoir, nearest first: the first entry into a Zone, and a second one into another piece of at least 300 m, get the Zone's metered Bulk Meters. Every other open crossing gets a **Bulk Meter with no Metered Zone** (about 115 in Karawaci). So no In Service Pipe is unsupplied and no Pipe links two Zones without a Closed Valve or Bulk Meter.

### Hydrants

About every 300 m along Primary, Secondary and Tertiary Pipes. Each one sits at the end of its own stub Pipe (2–3 m, 75 mm, Distribution / Pelayanan), which leaves a new Junction on the Pipe it branches from. A Hydrant is skipped where its stub would leave the Zone or cross another Pipe. The stub tee gets no isolating Valves (the tee rule applies to road tees).

### Customers

- **Count:** ~16,000 for Karawaci. Each kelurahan's share is proportional to its residential + living_street road length, with ±30% seeded noise.
- **Placement:** OSM building centroids first. Each kelurahan is then filled to its quota with **frontage points** along residential/living_street roads: both sides, ~8–12 m spacing, 10–20 m back from the centreline. Frontage points never overlap a building or sit in non-residential landuse (industrial, cemetery, water). No third-party footprint data is used.
- **Connection:** a Customer within 25 m of a Distribution Pipe attaches to it directly. Customers further away are grouped (e.g. along skipped `service` roads), and each group gets one shared Service Pipe (25–50 mm) from the nearest Distribution Pipe. Expect a few hundred Service Pipes.
- **Golongan Tarif:** R2 45%, R3 25%, R4 8%, R1 5%, R5 2%, N1–N4 8%, S1/S2 2%, IP 1.5%, BSH 1%, IND 0.5%, K a handful. N, IND and IP are biased toward trunk/primary/secondary frontage, and R toward residential roads.
- **Customer Status:** Active 88%, Temporarily Closed 7%, Disconnected 5%.
- **Meter:** ½" for ~95%, with larger sizes going to N, IND and IP. Meter Installation Year is never before the Connection Date, and ~30% are more than 5 years old (overdue for *tera ulang*).
- **Connection Date:** 1990–2024.
- **Names and addresses:** synthetic Indonesian names (Faker `id_ID`). Addresses are OSM street name + number + RT/RW + kelurahan, and unnamed roads get synthetic "Gg. …" names.

### Codes

- Asset Codes are sequential per type: `PIP-000001`, `VLV-000001`, `JCT-…`, `HYD-…`, `BMT-…`, `PMP-…`, `RSV-…`, `SRC-…`.
- Nomor Sambungan is `KRW-ZZ-NNNNNN` (ZZ = Zone number). This is the generator's convention only; the DB does not validate the format.

### Asset Status mix and deliberate findings

- ~2% of Pipes are Planned (extensions): the last Pipe before a Tertiary/Pelayanan dead end, with its dead-end Junction also Planned and no Installation Year. ~1% are Abandoned: old ACP pipes (1985–1995), each replaced by a new In Service Pipe between the same two Junctions; the old Pipe lies 1.5 m beside it. All of these still satisfy the Customer/Pipe status rules.
- The whole dataset **must pass every DB integrity rule**. A failure means the generator is wrong.
- **10–20 Validation Report findings** are seeded on purpose and listed in the `manifest` (check code + feature Asset Code/Nomor Sambungan). Examples: a Service Pipe tapped directly off the Transmission Pipe; features outside every Zone; crossing Pipes without a Node. A test proves `validation_report()` finds every manifest entry.

## Staging Contract

The **Staging Contract** (`db/STAGING_CONTRACT.md`, shipped by the Load slice) documents the `staging` schema: one table per layer (`golongan_tarif`, `zones`, `nodes`, `pipes`, `customers`), with columns, types and coded values matching [schema.md](schema.md). Nodes are one layer with a `node_type` column. Pipes reference their Start/End Node by Asset Code, and Customers reference their Pipe by Asset Code. Geometry is in EPSG:32748. The generator's GeoPackage is its living example: its layer and column names **are** the contract.

Real PDAM data: an Admin maps it to the contract with QGIS Desktop or `ogr2ogr` (which reprojects any CRS), then runs `just load-data --replace`. There is no in-app import.

## Load

- `just load-data <file.gpkg>`: refuses unless `network` is empty. `just load-data --replace <file.gpkg>`: asks for confirmation, takes a backup, truncates every `network` table (including `audit_log` and `audit_tx`), then loads.
- Path: `ogr2ogr` → `staging` → `network.load_from_staging()`. It inserts in dependency order (Golongan Tarif → Zones → Nodes → Pipes → Customers) **through the integrity triggers**, in **one transaction**. Triggers are never disabled. Because Nodes go in before Pipes, no splits fire.
- The loader **may** defer per-row checks and run equivalent set-based checks at the end of the same transaction, raising the same rule codes. Integrity is never relaxed.
- The first rule violation aborts the whole Load and reports its rule code and the staging row.
- **Asset Codes** are kept from the file when they match `XXX-NNNNNN` for their type. Empty ones are generated from the sequence, and any other format aborts with `INVALID_ASSET_CODE`. Afterwards each per-type sequence is `setval`'d past the highest code loaded. A PDAM's own codes that do not fit go into **Legacy Code**.
- **Nomor Sambungan** is never generated: missing → `NOMOR_SAMBUNGAN_MISSING`, duplicate → `NOMOR_SAMBUNGAN_TAKEN`.
- **Audit:** one `audit_tx` (`operation = 'load'`, source = file name + SHA-256), no per-row audit, every feature at `version = 1`. Edit History for a feature not yet edited shows "Loaded from <file> on <date>".
- **Post-load summary:** after commit, it runs `validation_report()` and prints feature counts per table and finding counts per `check_code`. Findings never fail a Load.
- **Time:** ≤ 5 min for Karawaci, ≤ 30 min at city scale.
