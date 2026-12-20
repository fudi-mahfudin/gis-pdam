# UI: main screen and behaviour

The layout is variant **A3**, chosen from a two-round prototype. The clickable prototype is a **visual reference only** (fake data, in-memory rules). It lives on the throwaway branch `prototype/map-ui` under `.scratch/pdam-webgis/assets/09-map-ui-prototype/app/`. Run it with `pnpm --dir <that path> install && pnpm --dir <that path> dev` and open `?variant=A3`. Its code is not reused, and the branch is never merged. Where this file and the prototype differ, this file wins.

Desktop only, minimum 1366×768.

## Layout

```
┌ Header: logo · Search · [edit tools, Edit Mode only] · [Validate] ··· [Reports] [Export] [Edit Mode] · user·role ┐
├ Left sidebar (~330 px, accordion) ┬ Map (fills the rest) ─────────────────────────────────────────────────────┤
│ ▸ active tool hint (Edit Mode)    │  scale bottom-left, zoom bottom-right                                      │
│ ▾ Feature · <Asset Code>          │  banner top-centre (rejections, toasts)                                    │
│   attribute form (stacked)        │  snap hint while drawing                                                   │
│   actions (Isolate / ↑ / ↓ …)     │                                                                            │
│   ▸ History                       │                                                                            │
│ ▾ Layers & legend (+ Filter)      │                                                                            │
├───────────────────────────────────┴────────────────────────────────────────────────────────────────────────────┤
│ Results dock: [tab] [tab (n)] … ··································· [Export XLSX]  height ▁ ▄ █                  │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Header:** search box. The edit tools, shown only in Edit Mode. **Validate** (Editors and Admins, in Edit Mode). **Reports** and **Export** (all roles). The **Edit Mode** toggle (Editors and Admins). The user and role.
- **Left sidebar:** an accordion with two sections:
  - **Feature:** the attribute form, the actions for the selected feature, and a collapsible **History** subsection.
  - **Layers & legend:** on/off per layer (Zones; Pipes per Pipe Class; Valves; other Nodes; Customers), the basemap choice (OSM / Esri World Imagery / none, with attribution), and a collapsible **Filter** section per layer.
- **Map:** MapLibre, fills the rest.
- **Results dock:** QGIS attribute-table style tabs, three heights (collapsed / mid ≈ ⅓ / tall ≈ ⅔). It opens to mid when a result arrives. Clicking a row zooms to and selects that feature. **Every tabular tab has Export XLSX.** Tabs: *Summary & Valves*, *Affected Customers (n)*, *Pipes (n)* (isolation/trace); *Search results (n)*; *Report: <name>*; *Validation (n)*; *Show Customers (n)*; *Moved Customers (n)*.

## Viewer vs Editor

- **Viewer:** no Edit Mode toggle, no tools, no Validate. Read-only form. Search, layers, filters, isolation, trace, reports and export are the same as for an Editor.
- **Editor/Admin outside Edit Mode:** the same read-only screen as a Viewer, plus the toggle.

## Selection and attribute form

- Clicking a feature selects it and opens the Feature section. Customer name and address are fetched on selection (they are not in tiles).
  - *(S6)* A click hits features within 5 px; a Customer or Node wins over the Pipe under it, and a Pipe over its Zone. Clicking empty map clears the selection. The selection is drawn in cyan over its layer.
  - *(code review S3)* Among the hits of the winning layer, the one drawn nearest the click wins (a point by its distance, a Pipe by its line, in screen pixels), not the first one rendered: a Hydrant 2.4 m from its Junction is picked when the click is on the Hydrant.
- The form is built from [schema.md](schema.md): coded-value dropdowns for every enumeration, free text and numbers otherwise. Asset Code and node type are read-only. Distribution Order is shown only when Pipe Class is Distribution.
- Derived values are read-only and marked *derived*: Pipe length, Start → End Node, Customers on the Pipe, the Customer's Pipe and Zone, and Pipes connected to a Node.
- **History:** newest first: time, actor, operation, and changed fields as old → new. Geometry changes appear only as "geometry changed". A loaded, never-edited feature shows "Loaded from <file> on <date>". There is no revert. History is visible to every role.

## Edit Mode

- An explicit toggle, coloured red while on. The form becomes editable with **Save** (one PATCH carrying `version`) and **Cancel**. Unsaved changes prompt "Discard changes?" when the user selects another feature or leaves Edit Mode.
- Every operation commits at once: no drafts, no undo. Recovery is manual, using History.
- **Tools:**
  - **Draw Pipe:** click vertices, with a ≈10 px snap to Nodes (vertex) and Pipes (edge). Ending on a Pipe makes a tee (Junction), and ending on a Node connects to it. A free end gets a Junction automatically. Double-click/Enter finishes, Esc cancels. Nodes whose degree is full (Valve, Bulk Meter, Pump, Hydrant) are not offered as snap targets.
  - **Place Node on Pipe:** a type picker (Valve, Junction, Bulk Meter, Pump). The DB splits the Pipe. A **Hydrant** is placed on a dead-end Junction and replaces it, with no split. **Reservoirs and the Source** are not created in the web MVP; they enter through the Load or QGIS Desktop.
  - *(S7)* While a tool is active, the sidebar shows what it creates: Draw Pipe the new Pipe's Pipe Class, Distribution Order, Material, Nominal Diameter and Asset Status (first Distribution, Tertiary, PVC, 100 mm, In Service); Place Node on Pipe the node type and, for a Valve, Valve Kind, Normal Position and Operable (first Gate, Open, Yes), and Asset Status. Place Node snaps to Pipes only (not to Nodes); a click on no Pipe shows a hint. Map clicks do not select while a tool is active. Below z14 the tools show "Zoom in further to edit". *(S8)* The Hydrant-on-dead-end-Junction case is built in S8: Hydrant is the last entry of the node-type picker, and with it chosen a click snaps to Nodes (not Pipes) and replaces the dead-end Junction there; anything else is rejected by `db/` (`HYDRANT_NOT_ON_DEAD_END`).
  - **Add Customer:** click at the meter. Pipe is pre-filled with the nearest eligible Pipe (Distribution or Service, In Service), and **Pick on map** changes it. Nomor Sambungan is required and typed by hand.
  - *(S9)* Add Customer is a header tool. Its form sits under the tool hint: the Pipe (pre-filled once the click is made; "No eligible Pipe" otherwise) with **Pick on map** (the next click on a Pipe, within ≈10 px, sets it), Nomor Sambungan, Customer Status (first Active), Name, Address and Golongan Tarif (its code). Save is enabled with a Pipe and a Nomor Sambungan; a rejected save keeps the input, and a saved Customer is selected. The meter is marked on the map until saved.
  - **Move:** drag a Node (its Pipe ends follow), drag a Pipe's interior vertices (its endpoints stay bound to their Nodes), or drag a Customer. A moved Customer keeps its Pipe. If another Pipe is now closer, a hint offers "Nearest Pipe is now PIP-…, [Reassign]".
  - *(S9)* Move and Delete pick Customers too (loaded with the viewport from z15, where they are drawn): a Node first, then a Customer, then the Pipe. "Nearest Pipe is now PIP-…, [Reassign]" floats below the banner (top-centre) until Reassign or Dismiss; "nearest" is `network.nearest_pipe()`. In Edit Mode a selected Customer gets the editable form (its attributes; the Pipe only changes by Reassign or Add Customer, Golongan Tarif as its code).
  - **Delete.**
  - *(S8)* **Move** and **Delete** pick within ≈10 px: a Node first (a full one too), then for Move a Pipe's inner vertex, for Delete a Pipe's line. Move drags hold off map panning and show the dragged point (or the Pipe's new line); a release less than 3 px from the press moves nothing. Delete commits at once (no confirmation: every operation commits at once). A deleted selection is cleared; a merge selects the merged Pipe, a Junction put in a deleted Valve's place is selected.
  - *(S8)* The editable form covers Pipes and Nodes (Customers are S9): coded dropdowns, numbers and text for the attributes `network.update_pipe()`/`update_node()` take, the rest read-only as outside Edit Mode. Save sends only the changed attributes; Cancel restores the saved values. A Pipe Class other than Distribution clears Distribution Order. "Discard changes?" is the browser's confirm dialog. After a rejected save the input stays in the form, and the banner lists it ("Your unsaved input: Material: HDPE"); **Reload feature** reloads the feature, the snapping data and the tiles, and the banner keeps that line until dismissed.
  - A one-line hint for the active tool sits at the top of the sidebar.
- After a write, the change set updates the map and the snapping index. A created feature becomes the selection.
- **Any write by this user clears** the current isolation or trace result, with a toast "Analysis cleared because the network changed". Other users' edits do not clear it. There is no real-time push: other users' changes appear on the next pan, zoom or refresh.
- Zone geometry is not editable in the web MVP. Admins edit Zone attributes in Django admin.

## Rejection banner

- Top-centre over the map. It shows the **rule code** and a plain message, and stays until dismissed. Clicking a referenced feature id selects it.
- **Fix actions:**
  - `PIPE_HAS_CUSTOMERS` / `PIPE_HAS_ACTIVE_CUSTOMERS`: **Show Customers (n)** (dock tab) and **Move n Customers to nearest Pipe and retry**. The move is one transaction: each Customer goes to the nearest eligible Pipe other than this one, and then the original operation is retried. If any Customer is more than 50 m from one, the whole operation is rejected with `NO_PIPE_NEARBY`, naming those Customers. On success, a **Moved Customers (n)** dock tab opens for review. *(S9)* *n* is every Customer on the Pipe, and all of them move (Disconnected ones too). The retried operation is the rejected one (Delete, or the form's Save with the same attributes); a rejection raised by a write with no retry (e.g. a direct API call) offers Show Customers only. *Moved Customers (n)* lists Nomor Sambungan, Name, Address, Golongan Tarif, Customer Status, From Pipe, Pipe and Distance (m).
  - `STALE_VERSION`: **Reload feature**. The user's unsaved input stays visible in the banner so it can be copied.
  - `FEATURE_NOT_FOUND` (e.g. after a concurrent split): reload and place the Node again.
  - *(code review S2)* `CONCURRENT_WRITE` (another edit was saved at the same moment; nothing was saved): **Reload feature**, as for `STALE_VERSION`, then try again.

## Valve Isolation and trace

- With a Pipe selected, the Feature section offers **Isolate break on this Pipe**, plus **↑ Upstream** and **↓ Downstream** (also on Nodes).
- **Map highlights:** isolated Pipes red; Pipes that additionally lose supply orange; Valves to close as large yellow rings; failed Valves as black rings; a halo on affected Customers; trace path green.
- **Summary & Valves:** counts (Valves to close, Pipes isolated, Pipes losing supply, Customers affected). Each Valve is a chip with a **failed to close** checkbox, and ticking it recomputes immediately. Also **Export list** (one multi-sheet XLSX: Summary with time, actor, starting Pipe, failed Valves and counts; Valves to close; Affected Customers; Pipes), and **Clear**.
- **Affected Customers:** Nomor Sambungan, Name, Address, Golongan Tarif, Customer Status, Pipe. Disconnected Customers are excluded.
- **Pipes:** Asset Code, effect (Isolated / Loses supply / Upstream / Downstream), Class, Ø, Material, Customer count.
- Analysis always uses the whole network and ignores filters.
- *(S10)* A new isolation opens *Summary & Valves*; ticking a Valve updates the three tabs in place, so the user stays on the tab they read. Clicking a Valve chip zooms to and selects that Valve. Clear (or the user's own write) closes the three tabs. Every write path in `web/` calls `networkChanged()` (`web/src/analysis/networkChanges.ts`) once per change set; S10 has no write path yet, so S8 wires it and adds its `[e2e]` test.
- *(S11)* **↑ Upstream** / **↓ Downstream** sit under the form of a selected Pipe or Node. A trace opens the *Pipes (n)* tab (effect Upstream or Downstream, a line saying which, and **Clear**) and draws its Pipes as a green line and its Nodes as green dots; Upstream and Downstream both use green. One analysis result shows at a time: a trace clears an isolation and the other way round. Clear or the user's own write clears the trace (the write with the same toast).

## Search

- One header box. Keys: Nomor Sambungan, Legacy Code, Asset Code, Customer name, Customer address, Zone code/name, Meter Serial. Case-insensitive substring matching, with exact code matches ranked first. Customers of every status are found.
- A dropdown shows up to 10 matches grouped by type (Customer / Pipe / Node / Zone). Picking one zooms to and selects it (a Zone zooms to its extent). **Enter** opens a **Search results (n)** dock tab (cap 500).
- Pasting decimal `lat, lon` (e.g. `-6.18, 106.62`) zooms there and drops a temporary marker. DMS and UTM are not supported.
- *(S13)* The dropdown asks after 250 ms without typing, from 3 characters on (trigram matching needs 3; a 1–2 character query matches most Customers). Enter searches whatever is typed. A pasted position is gone to at once (the paste event), and so is a typed one on Enter; the marker stays until the next search result or position. Picking zooms to the feature's extent (points at z18). The *Search results* tab is replaced by the next Enter. Dock tabs can be closed (×); the last one closed hides the dock.

## Filters

A fixed field set per layer (no expression builder). Fields combine with AND, and values within a field with OR (multi-select). Ranges are inclusive.

| Layer | Fields |
|---|---|
| Pipes | Pipe Class, Distribution Order, Material, Nominal Diameter (range), Installation Year (range), Asset Status, Zone |
| Nodes (per type) | Asset Status, Zone; Valves also Valve Kind, Normal Position, Operable |
| Customers | Customer Status, Golongan Tarif, Kelompok, Meter Size, Zone |
| Zones | none |

- One JSON **filter spec** per layer (field → values or `{min, max}`). For display it becomes a MapLibre filter expression, so filtering is instant with no tile refetch. Export and reports send the same spec to the server.
- Filtered-out features are hidden. A filtered layer shows a "filtered" badge in the legend and a **Reset** button.
- Filters persist in localStorage, not in the URL.
- *(S14)* Nodes have one Filter section per node type (the "Other Nodes" layer draws each type under its own filter). A filter section's "filtered" badge and **Reset** sit on its collapsed header. Field keys and values are those of [schema.md § Other `db/` functions](schema.md#other-db-functions) (`network.<layer>_filtered`); the Zone is chosen by code.

## Reports

- The header **Reports** button opens a dialog: report, group-by (1–2 fields where applicable), scope (whole network or one Zone).
  1. **Pipe Length** (km): group-by Pipe Class, Distribution Order, Material, Nominal Diameter, Installation decade, Asset Status, Zone.
  2. **Customer Count:** group-by Zone, Customer Status, Golongan Tarif, Kelompok, Meter Size.
  3. **Asset Count:** Nodes per type, group-by Asset Status, Zone, Valve Kind, Operable.
  4. **Zone Summary** (fixed): one row per Zone with Pipe km, Customers per status, Valves and inoperable Valves, Bulk Meters, Supply Zone.
- The result opens as a **Report: <name>** dock tab: a table with a total row, a "Filters applied: …" line, and Export XLSX. Active layer filters apply. There are no charts and no PDF.
- *(S15)* Asset Count always groups by node type, so its group-by is 0–2 more fields. Installation decade reads "1990s" (1990–1999). Each report applies only its own layers' filters (Pipe Length: Pipes; Customer Count: Customers; Asset Count: each node type; Zone Summary: Pipes, Customers, Valves, Bulk Meters), and "Filters applied" names exactly those, or "none". Rerunning a report replaces its tab. A rejected run shows its rule code in the dialog.
- *(S15)* The results dock is built here: tabs with a close button, and the three heights; it appears with its first tab.

## Export

- **Header Export** (all roles) opens a dialog: layers (Pipes, Nodes per type, Customers, Zones), scope (whole network / current map extent), format **GeoPackage** (all chosen layers in one file, EPSG:32748) or **XLSX** (one sheet per layer; points get lon/lat WGS84 columns; Pipes carry Length (m) and no geometry). Active layer filters always apply.
- Above 250k features per layer, or past 120 s, the export is rejected with "narrow the filters/extent or use QGIS".
- Every export (header, dock table, report) is recorded in `export_log`.
- *(S16)* The dialog starts with no layer ticked, whole network and GeoPackage; Export is enabled once a layer is ticked, and the dialog closes when the download starts. A rejection shows its message in the dialog. A tabular dock tab's **Export XLSX** sits in the dock bar (right of the tabs) and exports the shown tab; *Summary & Valves* has no table, so its **Export list** button is in the tab. The sheet columns are the `db/` keys (`nomor_sambungan`, `asset_code`, …), not the on-screen headings.

## Validation

- **Validate** (Editors/Admins, Edit Mode header) runs `validation_report()` and opens a **Validation (n)** dock tab: check, severity, feature, message. Clicking a row zooms to the feature. It is exportable, ignores filters, and is not in the Reports dialog.
