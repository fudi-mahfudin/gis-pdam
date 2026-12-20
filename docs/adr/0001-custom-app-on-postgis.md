# Build a custom web app on PostGIS + pgRouting instead of adopting a Web GIS platform

No candidate platform (NextGIS Web CE, QGIS Server + Lizmap, GeoNode, GeoServer) has valve isolation or tracing built in, so the same PostGIS + pgRouting network core has to be built whichever we choose. We build a custom web app around that core rather than adopting a platform. The app is built by one developer working with AI coding agents, one vertical slice per session. A custom app keeps every layer, form, style and analysis as testable code in one repo. Lizmap, the fastest platform, keeps about half of its configuration in `.qgs`/`.cfg` files made in QGIS Desktop, which agents can neither produce nor verify. It would also need custom JS anyway to show Valve Isolation results (the isolated pipes plus the table of affected Customers).

**Network integrity is enforced in the database, not only in the app.** This covers splitting Pipes at Valves, from/to node keys, the required Pipe on every Customer, and coded-value domains, all done with constraints and triggers. This keeps optional external tools safe on the same database: QGIS Desktop for bulk edits and imports, DBeaver or pgAdmin for attribute fixes, and Maputnik for map styles. These tools are supported "when needed" but are not MVP deliverables. Map styles live as files in the repo, and the MVP has no admin UI for styles.

## Considered Options

- **QGIS Server + Lizmap**: fastest to a first demo (editing with snapping, QGIS form widgets, group rights, exports are all built in). Rejected because its configuration needs a QGIS Desktop GUI step, the Action module returns a single feature, so the core isolation UX would be custom JS bolted on outside its architecture, and upgrades are coupled across Lizmap, QGIS Server and the plugin.
- **NextGIS Web CE**: strong editing, but it needs a niche custom component and its own image build. Its bundled PostgreSQL 12 is unsuitable for the network database, its CE domains are weak, and its community is small.
- **GeoNode, GeoServer + custom frontend**: ruled out. GeoNode is a catalogue product with the heaviest extension path, and GeoServer + custom frontend costs as much as a custom app plus a Java server.
- **No spike before deciding**: the real risk (an editor that snaps and splits pipes at Valves) exists only in the custom option, so a platform spike would not test it. It is retired by making editing an early vertical slice.

## Consequences

- Browser editing with snapping, forms, roles, search and reports must all be built, which is the largest upfront cost. Research estimated roughly 8–12 weeks, against 2–3 for Lizmap.
- Detailed stack choices (backend framework, map library, tile serving, auth) are decided separately.
