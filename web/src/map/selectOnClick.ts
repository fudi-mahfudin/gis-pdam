import type { Map as MapLibreMap } from "maplibre-gl";
import type { Layer } from "../api/client";
import { highlightFilter, highlightLayers, pickFeature, type Selection } from "./selection";

/** How far from the cursor a click still hits a feature (px). */
const CLICK_TOLERANCE = 5;

const SOURCES: readonly Layer[] = ["zones", "pipes", "nodes", "customers"];

/**
 * Adds the selection highlight to `map` and calls `onSelect` with the feature under each click
 * (null on empty map). The selection itself is held by the caller; see `showSelection`.
 */
export function selectOnClick(map: MapLibreMap, onSelect: (selection: Selection | null) => void) {
  for (const layer of highlightLayers()) map.addLayer(layer);
  map.on("click", ({ point }) => {
    const features = map.queryRenderedFeatures([
      [point.x - CLICK_TOLERANCE, point.y - CLICK_TOLERANCE],
      [point.x + CLICK_TOLERANCE, point.y + CLICK_TOLERANCE],
    ]);
    onSelect(pickFeature(features.map(({ source, id }) => ({ source, id }))));
  });
}

/** Highlights `selection` (or nothing) on a map prepared by `selectOnClick`. */
export function showSelection(map: MapLibreMap, selection: Selection | null): void {
  for (const source of SOURCES) {
    map.setFilter(`selected-${source}`, highlightFilter(selection, source));
  }
}
