import type { Map as MapLibreMap, VectorTileSource } from "maplibre-gl";
import type { ChangeSet } from "../api/client";

/**
 * Makes MapLibre fetch `source`'s tiles again. The server caches no tiles, but MapLibre keeps
 * loaded ones in memory; `refreshTiles` does not reload tiles shown above the source's maxzoom
 * (overzoomed, MapLibre 6.23), so the tile URL gets a new `v` parameter (the api ignores it).
 */
function reloadSource(map: MapLibreMap, source: string): void {
  const tiles = map.getSource<VectorTileSource>(source);
  if (!tiles) return;
  const version = String(Date.now());
  tiles.setTiles(tiles.tiles.map((url) => `${url.replace(/\?v=\d+$/, "")}?v=${version}`));
}

export function refreshNetwork(map: MapLibreMap, changeSet: ChangeSet | null): void {
  reloadSource(map, "pipes");
  reloadSource(map, "nodes");
  const { created, updated, deleted } = changeSet ?? {};
  const customers =
    (created?.customers.length ?? 0) +
    (updated?.customers.length ?? 0) +
    (deleted?.customers.length ?? 0);
  if (!changeSet || customers > 0) reloadSource(map, "customers");
}

/** How long the screen takes to apply a new selection (React render, then setFilter). */
const SELECTION_SETTLES_MS = 150;

/**
 * Reloads the network tiles once the new selection is drawn. The selection highlight changes
 * layer filters, which makes MapLibre lay its loaded tiles out again from the data it holds; a
 * reload in flight at that moment can be overwritten with the old tile.
 */
export function refreshAfterSelection(map: MapLibreMap, changeSet: ChangeSet): void {
  setTimeout(() => {
    refreshNetwork(map, changeSet);
  }, SELECTION_SETTLES_MS);
}
