# Coding standards

These are the standards a reviewer checks a change against. They hold for every layer: `db/`, `api/`, `web/`, `generator/`, `styles/` and `deploy/`.

Two kinds of rule live here:

- **Judgement rules**: no tool can check these, so the reviewer enforces them. Most of this file is judgement rules.
- **Mechanical rules**: these are listed under [Lint](#lint) and enforced by `just lint`. The lint configuration is part of these standards, so a change that loosens it is a standards change and needs its own justification in the PR.

Where this file and `docs/spec/` disagree on *what* to build, the spec wins. This file only governs *how* it is built.

---

## Architecture boundaries

### Network logic lives in `db/`

Every integrity rule, split/merge, Customer reassignment, analysis, report, filter translation, validation check and tile is SQL or PL/pgSQL in `db/` ([ADR 0003](docs/adr/0003-network-logic-in-postgis.md)). The test: if QGIS writing straight to the database would bypass the behaviour, it is in the wrong layer.

If a change seems to need network logic in `api/` or `web/`, stop and raise it. Don't build it there "for now".

### `api/` is thin

`api/` handles auth, roles, transactions and serialisation. It calls `db/` functions and maps their results and errors. It makes no topology, supply or rule decisions.

- Every network write runs in one transaction that begins with `SET LOCAL app.user = '<username>'`. Write that once in a shared helper and have every write endpoint use it.
- Never write `network` tables through the Django ORM. That means no `save()`, `delete()`, `update()`, `bulk_create()` or `bulk_update()` on `managed = False` models. ORM writes skip the `version` check and the change set.
- ORM reads are fine for simple lookups, such as one feature by id or a plain list. Analysis, search, reports, filters, exports and tiles always go through their `db/` function.
- Every endpoint declares its roles explicitly. There is no implicit "authenticated is enough" default.

### `web/` sends intents

`web/` holds presentation, the snapping module, and the translation of a filter spec into a MapLibre expression. Nothing else.

- `web/` sends **intents** ("insert a Valve on Pipe 42 at this point"), never split or merged geometry. It applies the **change set** the API returns and does not predict it.
- `web/` never computes topology, Downstream/Upstream, Isolation Segments or rule checks, not even as a "preview".
- All `/api` access goes through the client generated from the OpenAPI document. Hand-written `fetch` to `/api` is banned. `/tiles` URLs live in the style and are not fetched by hand.
- All user-facing strings live in one strings module and are used by key. Keep them out of components inline, so the UI can be translated later without hunting for text.

### `generator/` is deterministic and offline

- The same seed and the same input produce byte-identical output. Pull randomness only from one seeded RNG passed in, and never from the module-level `random`. Derive time from the seed, not from the wall clock.
- The generator's output must pass every DB rule. A generator fix never relaxes a rule.
- CI never calls Overpass or any other network service. OSM input comes from the pinned, checksummed release asset.

---

## Rejections and rule codes

This project's version of "use tagged errors, not raw `Error`":

- Every rejection of a network write is raised in `db/` with its **rule code** in `DETAIL`. The codes are catalogued in `docs/spec/schema.md § Rule codes`.
- `api/` maps rule codes to HTTP: 422 `{rule, message, feature_ids}`, and 409 for `STALE_VERSION`. `api/` never invents its own domain rejection. An unknown code is a bug and surfaces as a 500, not a guessed 422.
- A new rule code arrives in the same change as its catalogue entry in `schema.md` and its `[db]` test proving the rejection.
- Never catch a database exception in `api/` just to re-raise it as a generic error. Either map the rule code or let it propagate.
- `web/` shows rejections by rule code. It does not parse `message` to decide anything.

---

## `db/`

### Migrations (dbmate)

- Migrations are forward-only once merged. Never edit a merged migration; write a new one.
- A change to a function is a new migration with `CREATE OR REPLACE`. Every migration has a `down` block, used only in development.
- dbmate owns the `network` and `staging` schemas. Django migrations touch only Django's own tables.

### Functions

- Every function lives in schema `network` (or `staging` for load helpers) and is called schema-qualified.
- Declare volatility explicitly (`IMMUTABLE`, `STABLE` or `VOLATILE`) and choose the strictest one that is true. Tile, search, report and analysis functions are `STABLE`.
- Pin `SET search_path` on every function.
- Functions are `SECURITY INVOKER`. `SECURITY DEFINER` needs a comment saying why (for example, the loader's audit-skip setting) and a pinned `search_path`.
- Every function another layer calls has a `COMMENT ON FUNCTION` that states its contract: inputs, output shape, and the rule codes it can raise.
- Triggers that enforce a rule raise the rule code. A trigger never silently "fixes" invalid input, except where the spec says the DB rewrites it (for example, snapping Pipe endpoints to the exact Node coordinate within 1 cm).

### Geometry

- Store geometry in EPSG:32748. Reproject only at the edges: GeoJSON out in EPSG:4326, tiles in EPSG:3857, imports into `staging`.
- Metric work (lengths, distances, the 1 cm tolerance, the 50 m limit) runs on EPSG:32748 geometry, never on 4326 degrees.
- A topology operation locks the rows it touches (`SELECT … FOR UPDATE`) and checks the target `version` before it changes anything.

### Writes return change sets

Every write operation returns a change set (`{created, updated, deleted}` per layer, with each feature's new `version`). The API never rebuilds one by re-querying afterwards.

---

## Domain language

- Use the terms in `GLOSSARY.md` in identifiers, table and column names, test names, comments, commit messages and UI text. Avoid the alternatives it lists (for example, `customer`, never `pelanggan` or `subscriber`).
- Terms the glossary defines in Indonesian keep their Indonesian name in code: `nomor_sambungan`, `golongan_tarif`, `kelompok`.
- A concept the glossary lacks is a signal. Either you are inventing language (reconsider) or there is a gap. Raise it rather than coining a term in code.

---

## Interfaces and design

### Deep modules

Give a module a small interface over a deep implementation. Avoid shallow pass-through layers, such as a service class that only forwards to one `db/` function. In `api/`, an endpoint calling the `db/` function directly is the default.

### Design for testability

1. Accept dependencies instead of creating them (a DB connection, an RNG, a clock, a map instance).
2. Return results instead of producing side effects where you can. Keep I/O at the edges.
3. Keep the surface area small. Never widen a public interface only so a test can reach in.

### No test-only parameters

Don't add underscore or "internal" parameters that exist only so tests can override something (`_now=None`, `_tolerance=None`). Make the dependency a real, required input, or configure it through settings or a fixture, and set it differently in tests and production.

### Optional parameters

Scrutinise optional parameters: they cause bugs by omission. An optional parameter needs a default that is correct for every caller, not just the first one. Prefer correctness over backwards compatibility; nothing outside this repo depends on these interfaces.

---

## Comments and docstrings

- Required:
  - `COMMENT ON FUNCTION` for every `db/` function another layer calls.
  - A docstring on every Ninja router and endpoint. These feed the OpenAPI document.
  - A doc comment on every non-trivial public export in `web/` (for example, the snapping module and the filter-spec translator).
- A comment explains *why*, never *what*. Point to the ADR, rule code or spec section that forces a non-obvious choice (`-- rule 4, ADR 0002: inline assets split Pipes`).
- Don't write comments that restate the code, and don't leave commented-out code.

---

## Lint

`just lint` must pass with **zero violations** in every layer. There is no baseline and no ratchet: the repo starts clean and stays clean.

### Tools

| Layer | Tools |
|---|---|
| `api/`, `generator/`, `db/` tests | Ruff (lint + format check), mypy `--strict` with `django-stubs` |
| `web/` | `tsc --strict` (plus `noUncheckedIndexedAccess`), ESLint with `typescript-eslint` `strict-type-checked` and `react-hooks`, Prettier check |
| `db/` SQL | sqlfluff, dialect `postgres` |
| `styles/` | the MapLibre style spec validator |

### Mechanical rules (configured in S1)

These rules belong in tool configuration, not in review. When no off-the-shelf rule exists, add a small check script that `just lint` runs.

- **Size budget:** at most 300 lines per file, 50 lines per function, complexity 15, 20 statements per function and 10 imports per module.
  - In `web/`: ESLint `max-lines`, `max-lines-per-function`, `complexity`, `max-statements` and `import/max-dependencies`.
  - In Python: Ruff `C901`, `PLR0912`, `PLR0915` and `PLR0913`, plus a line-count check script.
  - Exempt from the budget: dbmate migrations, SQL and test fixtures, and generated code (the OpenAPI client).
  - Split helpers into their own module before you hit a limit. Don't wait until you have.
- **Disable comments need a reason:**
  - `# noqa`, `# type: ignore`, `eslint-disable`, `@ts-expect-error` and `-- noqa` must name the specific rule and give a reason on the same line.
  - Blanket forms are errors: Ruff `PGH004`, mypy `warn_unused_ignores`, ESLint `eslint-comments/require-description` and `@typescript-eslint/ban-ts-comment` (allow-with-description).
  - `@ts-ignore` is banned outright.
- **No manual `fetch` to `/api` in `web/`:** use `no-restricted-syntax` or `no-restricted-globals`, allowed only inside the generated client.
- **No ORM writes to `network` models in `api/`:** a check script flags `.save()`, `.delete()`, `.update()` and `bulk_*` on `managed = False` models.
- **No `any` in `web/`:** `typescript-eslint` `no-explicit-any` and the `no-unsafe-*` family.
- **No `print` in `api/`:** Ruff `T20`. Use the logger. The generator CLI is exempt.

A violation is fixed in the code. Raising a limit or adding a per-file override needs a justification in the PR.

---

## Testing

### Where tests live

| Layer | Suite | Notes |
|---|---|---|
| `db/` | pytest + psycopg against a real PostGIS, with hand-made SQL network fixtures | The foundation of the suite |
| `api/` | Django tests against the same real DB | Role permissions, 422/409 mapping, change sets |
| `web/` | Vitest for units, Playwright for end-to-end | Playwright runs on the fixture Zones, and on Karawaci from the Load slice onward |
| `generator/` | pytest | Determinism (same seed → same checksum) and "passes every DB rule" |

Acceptance lines in `docs/spec/slices.md` name their layer (`[db]`, `[api]`, `[web]`, `[e2e]`, `[gen]`, `[ops]`, `[perf]`). Each line gets a test in that layer.

### Core principle

Tests verify **behaviour through public interfaces**, not implementation details. In `db/` the public interface is the SQL a client can issue (functions, table writes through the triggers), so test a rule by attempting the write a client would make and asserting the rule code.

Red flags:

- mocking your own modules
- testing private helpers directly
- asserting call counts or call order
- tests that break on a behaviour-neutral refactor
- test names that describe *how* rather than *what*
- verifying through a side door, such as reading `audit_log` to prove an update happened when the returned change set already says so (unless the test is about audit itself)

### Project-specific musts

- **Every rule code has a `[db]` test** that proves the rejection.
- Every endpoint has a permission test for each role (Admin, Editor, Viewer, and no session).
- Analysis tests (Valve Isolation, trace, Isolation Segments) use small hand-drawn fixture networks whose expected answer a reader can check by eye, including a loop, a failed Valve and a normally closed Valve.

### Mocking

- Mock only at system boundaries: time, randomness, basemap providers, Overpass, and the browser map canvas when a real one isn't practical.
- **Never mock the database.** `db/` and `api/` tests run against real PostGIS (see the architecture spec).
- Never mock your own modules.

### TDD in vertical slices

Work one test, then one implementation (RED → GREEN), then repeat. Don't write every test up front. Never refactor while RED.

### Never weaken the suite

- Never delete, skip or loosen a test to get CI green. Fix the code, or raise the spec question.
- Never widen the public API for a test.
- A flaky test is a bug. Fix it or quarantine it with a linked issue, never with a silent retry.

---

## Commits and PRs

- Use Conventional Commits with the layer as scope: `feat(db): …`, `fix(api): …`, `test(web): …`, `docs: …`. Use `chore`/`ci` for tooling.
- One slice per PR. The PR title names the slice ID (`S7: Editing I: draw & split`).
- A spec correction travels in the same change as the code that needed it (see `docs/spec/README.md § Working rules`).
- A PR is ready when the slice's acceptance lines and the Definition of Done in `docs/spec/slices.md` pass.
