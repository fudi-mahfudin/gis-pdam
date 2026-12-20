# PDAM Water Network

Internal Web GIS for a single Indonesian municipal water utility (PDAM). It covers the piped distribution network and the customers it serves.

## Organisation and users

**PDAM**:
The municipal water utility operating the network; the single organisation using the system.
_Avoid_: company, tenant

**Admin / Editor / Viewer**:
The three roles. An Admin manages users and configuration. An Editor changes network and customer data. A Viewer only views, searches and exports.

## Network

**Node**:
A point where the network has a typed asset or where Pipes meet: a Valve, Hydrant, Bulk Meter, Pump, Reservoir, the Source, or a Junction.
_Avoid_: vertex, point feature

**Junction**:
A Node with no asset, where Pipes meet, a Pipe ends, or a Pipe's material or diameter changes.
_Avoid_: tee, fitting, connection point

**Pipe**:
A linear network asset carrying water between exactly two Nodes, classed as Transmission, Distribution or Service. Two Pipes are connected only where they share a Node; Pipes that cross without one are not connected.
_Avoid_: line, main (unqualified)

**Pipe Class**:
The role of a Pipe in the network: Transmission (Source to Reservoir or distribution network), Distribution, or Service.
_Avoid_: pipe type, category

**Distribution Order**:
The level of a Distribution Pipe in the Permen PU 18/2007 hierarchy: Primary (*JDU*), Secondary (*pembawa*), Tertiary (*pembagi*) or Pelayanan.
_Avoid_: rank, tier

**Service Pipe**:
The pipe that connects a Customer's meter to a Distribution Pipe (Indonesian: *pipa dinas*); drawn only for shared or long connections.
_Avoid_: house connection pipe, SR pipe, *pipa pelayanan* (that is a Distribution Order, not a Service Pipe)

**Valve**:
A Node on exactly two Pipes that can be closed to stop flow between them.

**Valve Kind**:
What a Valve is: Gate or Butterfly (isolating), PRV, Check, Air Release (*katup udara*) or Washout (*penguras*). Only Gate and Butterfly Valves are closed in Valve Isolation.
_Avoid_: valve type, valve function

**Normal Position**:
Whether a Valve is normally Open or Closed; a normally closed Valve (e.g. on a Zone boundary) is treated as closed in every analysis.
_Avoid_: current status, state

**Operable**:
Whether a Valve can actually be closed; an inoperable Valve is passed over and the next operable Valve is used instead.
_Avoid_: working, functional

**Hydrant**:
A Node at the end of a single Pipe, used for firefighting or flushing (*hidran kebakaran*).
_Avoid_: *hidran umum* (a public tap, not a Hydrant)

**Bulk Meter**:
A Node on exactly two Pipes that meters the flow through them (*meter induk*, *meter distrik*). It may be the inflow meter of one Zone, its Metered Zone.
_Avoid_: district meter, flow meter

**Pump**:
A Node on exactly two Pipes that raises pressure (booster).
_Avoid_: booster station (as a separate term)

**Reservoir**:
A Node where water is stored; water passes through it but it does not count as supply.
_Avoid_: tank, *ground/elevated reservoir* (as separate terms)

**Source**:
The only Node that counts as supply; in the MVP, the treatment plant (*IPA*) is modelled as a single Source.
_Avoid_: IPA (as an entity), plant

**Asset Code**:
The human-readable identifier of a network asset, unique per type (e.g. `VLV-000123`).
_Avoid_: asset ID, tag

**Legacy Code**:
An identifier an asset or Customer carried in the PDAM's earlier records, kept for reference and search alongside its Asset Code or Nomor Sambungan.
_Avoid_: old ID, original code

**Asset Status**:
The lifecycle state of a Pipe or Node: Planned, In Service or Abandoned (left in the ground). Only In Service assets carry water.
_Avoid_: condition, state

**Zone**:
A polygon dividing the service area into a hydraulically bounded district metered area (DMA, Indonesian *sel dasar*). Zones never overlap. Customers belong to the Zone they lie in, and a Pipe to the Zone holding most of its length.
_Avoid_: DMA (as a separate term), area, region, *sel utama*

**Supply Zone**:
The PDAM's numbered supply area (*zona*, e.g. Zona 2) that a Zone falls in; a label, not a polygon.
_Avoid_: Zone (unqualified)

**Valve Isolation**:
Determining which Pipes, and therefore which Customers, lose supply when a given set of Valves is closed. Supply is judged from the Source alone, so storage in Reservoirs is ignored.
_Avoid_: shutdown analysis, outage trace

**Isolation Segment**:
The set of Pipes bounded by operable isolating Valves; the smallest part of the network that can be shut off.
_Avoid_: section, block, isolation zone

**Downstream**:
Everything that loses supply from the Source if a given Pipe or Node is cut. Hydraulic flow direction is ignored.
_Avoid_: flow direction (it is not hydraulic)

**Upstream**:
The shortest path or paths from the Source to a given Pipe or Node. In a looped network this is one feed among several, not the only one.
_Avoid_: feed (unqualified)

## Customers

**Customer**:
A metered connection to the network, mapped as a point at its meter and carrying that meter's details. It is identified by its *nomor sambungan* and attached to exactly one Distribution or Service Pipe.
_Avoid_: subscriber, client, account, connection, customer meter, *pelanggan* (in code/docs)

**Nomor Sambungan**:
The unique identifier of a Customer.
_Avoid_: customer ID, *nomor pelanggan*, *ID pelanggan*

**Customer Status**:
Active, Temporarily Closed (*tutup sementara*, *segel*) or Disconnected (*putus*, *bongkar*). Applicants without a meter (*calon pelanggan*) are not Customers.
_Avoid_: *pasang baru* (that is Active)

**Golongan Tarif**:
The tariff group a Customer is billed under, by its code (e.g. R2, N1); each belongs to one Kelompok.
_Avoid_: tariff class, category

**Kelompok**:
The national tariff band a Golongan Tarif belongs to: I, II, III or Khusus (Permendagri 21/2020).
_Avoid_: tariff level

## Editing

**Edit Mode**:
The explicit state in which an Editor may change network and customer data; outside it every user sees the same read-only map. Each change made in Edit Mode takes effect immediately; there are no drafts and no undo.
_Avoid_: edit session, draft

**Edit History**:
The permanent record of every change to a feature: when, by whom, which operation, and the old and new values. It is read-only and never edited.
_Avoid_: audit log (in UI text), changelog, versions

**Load**:
Replacing the whole network and customer dataset at once from a prepared file, such as the synthetic Karawaci data or a PDAM's existing records. It is recorded in Edit History as one event, not as a change to each feature.
_Avoid_: import (unqualified), migration, sync

**Validation Report**:
An on-demand list of findings about the network that break no enforced rule but need review, such as a Service Pipe tapped off a Transmission Pipe, Pipes crossing without a Node, or a feature outside every Zone.
_Avoid_: error report, QA check
