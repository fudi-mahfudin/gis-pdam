# MVP spec: PDAM Water Network Web GIS

This is the build-ready spec for an internal Web GIS used by a single PDAM. The MVP visualises and edits the water network and its Customers, runs Valve Isolation and Upstream/Downstream tracing, and offers search, filters, reports and exports. It is built and accepted on synthetic data for Karawaci (Kota Tangerang).

## Reading order for a coding agent

1. [`GLOSSARY.md`](../../GLOSSARY.md): the domain language. Use these terms in code, UI text and tests, and avoid the listed alternatives.
2. [prd.md](prd.md): problem, roles, scope, user stories (`US-nn`) and non-functional targets.
3. [architecture.md](architecture.md): stack, repo layout, editing pipeline, API, tiles, Compose, tests, operations. Lock-in reasons are in the ADRs: [0001](../adr/0001-custom-app-on-postgis.md), [0002](../adr/0002-valves-split-pipes.md), [0003](../adr/0003-network-logic-in-postgis.md), [0004](../adr/0004-maplibre-terra-draw-own-snapping.md).
4. [schema.md](schema.md): entities, integrity rules, **rule codes**, audit, analysis semantics, `db/` functions and validation checks.
5. [ui.md](ui.md): screen layout and behaviour.
6. [dummy-data.md](dummy-data.md): the synthetic dataset, the Staging Contract and the Load.
7. [slices.md](slices.md): the 19 slices with order, dependencies, scope and acceptance. **Read the whole of your slice, plus the Definition of Done.**

## Working rules

- One slice per session. A slice is done when its acceptance lines and the Definition of Done pass in CI.
- Network logic lives in `db/` (ADR 0003). If a slice seems to need network logic in `api/` or `web/`, stop and raise it.
- If a slice contradicts this spec, or the spec is silent on something the slice needs, record the question rather than guessing. Fix the spec in the same change as the code.
- Planning history (why each decision was made) is in `.scratch/pdam-webgis/` (map and closed tickets). It is not needed to build.
