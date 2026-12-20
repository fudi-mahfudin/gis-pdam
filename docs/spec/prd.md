# PRD: PDAM Water Network Web GIS (MVP)

Domain terms (capitalised) are defined in [`GLOSSARY.md`](../../GLOSSARY.md). Architecture choices are recorded in [`docs/adr/`](../adr/). This PRD is the product contract. The other spec files hold the detail: [architecture](architecture.md), [schema](schema.md), [dummy data](dummy-data.md), [UI](ui.md) and [slices](slices.md).

## Problem

A single Indonesian municipal water utility (PDAM) keeps its pipe network and customer records in scattered drawings and spreadsheets. When a Pipe breaks, nobody can quickly answer three questions: which Valves to close, which other Pipes lose supply, and which Customers have to be told. Engineering staff need one map of the network that they can keep up to date. Management and customer service need to look things up and export lists, without being able to change anything.

## Users and roles

| Role | Who | Can |
|---|---|---|
| **Admin** | IT / GIS lead | Everything an Editor can, plus user management, Golongan Tarif, `export_log`, DB logins, operations |
| **Editor** | Engineering staff | View, search, analyse and export; edit network and Customer data in Edit Mode; run the Validation Report |
| **Viewer** | Management, customer service | View, search, analyse (Valve Isolation, trace), reports and export. No edits |

The system is internal only. Every user logs in and there is no public access.

## Goals

1. A single, trustworthy map of the network (Pipes, Nodes, Zones) and of Customers, editable in the browser.
2. Network integrity that no client can break, whether the web app, QGIS Desktop or DBeaver (ADR 0001, ADR 0003).
3. Valve Isolation from a broken Pipe in about a second, producing the list of Valves to close and of affected Customers that the outage notice is based on.
4. Simple search, filters, reports and exports for non-GIS staff.
5. Self-hosted on one modest server with Docker Compose, built one vertical slice at a time by the user working with AI coding agents.

## Non-goals (out of scope for the MVP)

- Public or customer-facing access.
- Hydraulic modelling and simulation (EPANET and similar). No pressures, elevations or flow directions are stored.
- Real-time SCADA/telemetry integration.
- Two-way integration with the billing system.
- Offline mobile or field apps. Desktop browsers only.
- Multi-PDAM SaaS or multi-tenancy.
- An admin UI for map styles. Styles are files in `styles/`.
- In-app data import (Admin upload, append/merge). Data enters through `just load-data` and the Staging Contract.
- PDF reports, charts and a printable map layout. QGIS Desktop covers printing.
- Undo, drafts and edit sessions. Real-time push of other users' edits.
- Zone geometry editing in the browser (QGIS Desktop only).
- MFA, self-signup, email password reset. HA, WAL/PITR, a monitoring stack.

## User stories

Stories are numbered so that every slice in [slices.md](slices.md) can cite the stories it delivers. Every story is delivered by at least one slice.

### Access

- **US-01** As any user, I log in with a username and password, and I am locked out for 15 minutes after 5 failed attempts.
- **US-02** As an Admin, I create users, assign them a role, and reset their passwords in Django admin.
- **US-03** As any user, my session ends after 8 h idle or 12 h at most.

### Map

- **US-04** As any user, I see the network on a full-width map over an OSM or Esri World Imagery basemap (with attribution), or with no basemap.
- **US-05** As any user, I switch layers on and off (Zones, Pipes by Pipe Class, Valves, other Nodes, Customers) and read the legend.
- **US-06** As any user, I see detail appear as I zoom in: Zones always, Transmission/Primary Pipes from z12, all Pipes and Nodes from z14, Customers and Service Pipes from z15.

### Select and history

- **US-07** As any user, I click a feature to see its attributes in the sidebar, derived values included (length, Start → End Node, connected Pipes, Customers on a Pipe, a Customer's Pipe and Zone).
- **US-08** As any user, I see a feature's Edit History: when, who, which operation, and old → new values.

### Edit (Editors and Admins, in Edit Mode only)

- **US-09** As an Editor, I turn Edit Mode on and off explicitly. Outside it, my map is read-only.
- **US-10** As an Editor, I draw a new Pipe that snaps to Nodes and Pipes. Ending on a Pipe makes a tee (a Junction), and a free end gets a Junction automatically.
- **US-11** As an Editor, I place a Valve, Junction, Bulk Meter or Pump on a Pipe, which splits it. The longer piece keeps its Asset Code, and Customers move to the nearer piece.
- **US-12** As an Editor, I edit a feature's attributes in a form with coded-value dropdowns and save them in one step, or cancel.
- **US-13** As an Editor, I move a Node (its Pipe ends follow), move a Pipe's interior vertices, or move a Customer.
- **US-14** As an Editor, I delete Pipes and Nodes. Deleting a degree-2 Node merges its Pipes when their attributes match, and a Valve, Bulk Meter or Pump with mismatched Pipes is replaced by a Junction.
- **US-15** As an Editor, I add a Customer at its meter. Its Pipe is pre-filled with the nearest eligible Pipe, and I can pick another on the map.
- **US-16** As an Editor, when an edit is rejected I see a banner with the rule code and a plain message. Where a fix exists, the banner offers it, for example "Move n Customers to nearest Pipe and retry".
- **US-17** As an Editor, if someone else changed the feature since I loaded it, my save is refused (`STALE_VERSION`), I can reload, and my unsaved input stays visible so I can copy it.
- **US-18** As an Editor, I run the Validation Report on demand and click through its findings.

### Analysis (all roles)

- **US-19** As any user, I select a Pipe and run Valve Isolation, which shows the Valves to close, the Pipes isolated, the Pipes that additionally lose supply, and the affected Customers.
- **US-20** As any user, I mark a Valve as "failed to close" and the result recomputes at once.
- **US-21** As any user, I trace Upstream (shortest feed path from the Source) or Downstream (what loses supply if this is cut) from a Pipe or Node.
- **US-22** As any user, I export a Valve Isolation result as one multi-sheet XLSX to use for an outage notice.

### Search, filters, reports

- **US-23** As any user, I search by Nomor Sambungan, Legacy Code, Asset Code, Customer name or address, Zone code/name or Meter Serial, and jump to the result.
- **US-24** As any user, I paste `lat, lon` into the search box to jump to that location.
- **US-25** As any user, I filter each layer on a fixed set of attributes. Filters persist across reloads and apply to exports and reports.
- **US-26** As any user, I run the four reports (Pipe Length, Customer Count, Asset Count, Zone Summary) for the whole network or one Zone, and export them as XLSX.

### Export

- **US-27** As any user, I export chosen layers for the whole network or the current extent, with the active filters, as GeoPackage or XLSX.
- **US-28** As any user, I export any table in the results dock as XLSX.
- **US-29** As an Admin, I can see who exported what and when (`export_log`), because exports carry Customers' personal data (UU PDP 27/2022).

### Data and operations (Admin, CLI)

- **US-30** As an Admin, I load the synthetic Karawaci dataset, or a PDAM's real data prepared to the Staging Contract, into an empty database, or replace the existing data, with one command.
- **US-31** As an Admin, I get nightly backups with 7 daily / 4 weekly / 12 monthly retention, and I can restore one with one command.
- **US-32** As an Admin, I create and drop personal DB logins (editor/viewer) for QGIS Desktop and DBeaver. Their edits obey the same rules and show in Edit History.
- **US-33** As an Admin, I upgrade the system with one command, which backs up first.
- **US-34** As an Admin, I choose Let's Encrypt or internal-CA TLS with one setting, and the DB port stays closed unless I open it to the LAN.

## Functional requirements

These are grouped by area. The behaviour detail lives in the file named.

| Area | Stories | Detail |
|---|---|---|
| Network model and integrity rules, rule codes | US-10…17 | [schema.md](schema.md) |
| Analysis semantics (Isolation Segment, Valve Isolation, Upstream/Downstream) | US-19…22 | [schema.md § Analysis](schema.md#analysis-semantics) |
| Layout, dock, banners, forms, Edit Mode | US-04…18 | [ui.md](ui.md) |
| Search, filters, reports, export | US-23…29 | [ui.md](ui.md), [architecture.md § API](architecture.md#api) |
| Load, Staging Contract, synthetic data | US-30 | [dummy-data.md](dummy-data.md) |
| Ops | US-01…03, US-31…34 | [architecture.md § Operations](architecture.md#operations) |

## Non-functional requirements

**Scale target:** all of Kota Tangerang, that is 200k Customers, 120k Pipes, 120k Nodes and ~100 Zones. Two datasets are used for measuring. The **Karawaci** dataset (~16k Customers) is the acceptance dataset, and the **city-scale** dataset (`just gen-data --area kota-tangerang`, not committed) is used only for performance tests.

**Reference server (documented minimum):** 4 vCPU, 8 GB RAM, SSD, Linux.

**Performance** (p95, reference server, 5 concurrent users). The Karawaci column holds acceptance criteria of the slice that touches each operation. The city column is checked in the Performance slice.

| Operation | Karawaci | City scale |
|---|---|---|
| Vector tile (uncached) | ≤ 300 ms | ≤ 800 ms |
| Valve Isolation incl. Customer list | ≤ 1 s | ≤ 3 s |
| Edit round-trip + change set | ≤ 500 ms | ≤ 1 s |
| Search-as-you-type | ≤ 200 ms | ≤ 300 ms |
| Report (Zone Summary, whole network) | ≤ 2 s | ≤ 10 s |
| Validation Report | ≤ 10 s | ≤ 60 s |
| Initial map load (cold, LAN) | ≤ 3 s | ≤ 3 s |
| `load-data` (one transaction) | ≤ 5 min | ≤ 30 min |

**Tiles:** zoom-gated as in US-06, ≤ 500 KB gzip per tile. Tile properties carry only the filter fields, as short codes. Customer name and address are never in tiles. Martin replaces the Django tile view only if the city-scale test misses the tile targets after indexing and zoom gating.

**Exports:** synchronous, 120 s timeout, at most 250k features per layer. Larger exports are rejected with "narrow the filters/extent or use QGIS".

**Backups:** nightly `pg_dump -Fc`, retention 7/4/12, RPO 24 h. An automated backup → restore test, plus a quarterly manual drill. Copying backups off the server is the operator's job (documented).

**Security:** TLS always on (Let's Encrypt or `tls internal`). Django password validators with a minimum of 10 characters and no forced rotation. django-axes (5 failures → 15 min lock per user+IP). Sessions 8 h idle / 12 h max. The DB port is not published by default. An optional bind to the LAN interface comes with `pg_hba` limited to the LAN CIDR and `scram-sha-256`. On a VPS, access is by SSH tunnel only.

**Retention:** `audit_log` is kept forever. `export_log` is kept 2 years and then purged automatically. It is Admin-only and read-only.

**Browsers:** desktop Chrome, Edge and Firefox (last two versions), at a minimum of 1366×768. Tablets and phones are best-effort and untested.

**Operations:** single server, no HA, business-hours use, planned downtime is acceptable. Logs go to Docker stdout (`json-file` rotation). `/healthz` checks the API and the DB.

## Success criteria for the MVP

- Every slice in [slices.md](slices.md) is done, with CI green.
- On the Karawaci dataset: an Editor can draw, split, edit and delete without breaking any rule. A Viewer can isolate a Pipe and export the Customer list in under a minute end to end. The Validation Report finds every finding in the generator's manifest.
- The city-scale dataset meets the city column of the performance table, or the Performance slice records why it does not and the planned fix.
