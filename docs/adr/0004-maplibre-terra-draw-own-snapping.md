# MapLibre GL JS + terra-draw, with our own snapping module

The map is MapLibre GL JS. It renders vector tiles with WebGL and takes Maputnik-authored style JSON directly, and those styles live in `styles/`. Browser editing uses terra-draw (MIT) **only for drawing**. Snapping is our own small module behind terra-draw's synchronous `toCustom` hook. In edit mode, the editor loads GeoJSON for the viewport bbox and puts it in a flatbush spatial index. The module snaps to Nodes (vertex) and to Pipe segments (edge) within about 10 px. The browser never splits or merges geometry. It sends intents such as "insert a Valve at this point on Pipe X", and the database does the split (ADR 0003). The DB connection tolerance is 1 cm, and the DB rewrites endpoints to the exact Node coordinate.

## Considered Options

- **OpenLayers**: native `Snap` (edge + vertex), `Modify` and `Draw` are mature. Snapping still needs a bbox-loaded Vector source, because Snap does not work on VectorTile. Maputnik styles need ol-mapbox-style, and PBF glyphs must be swapped for web fonts. OpenLayers is the **fallback** if the editing slice fails on MapLibre.
- **maplibre-geoman**: snapping to external sources is a paid Pro feature, and so is splitting.
- **terra-draw's built-in snapping**: it snaps only to features in terra-draw's own store. Loading tens of thousands of Pipes into that store is unproven.

## Consequences

- terra-draw is effectively maintained by one person. We limit the exposure by keeping snapping, and everything that matters about topology, in our own tested module and in the DB.
- Editing is an early vertical slice, so the fallback decision comes before much map code exists.
