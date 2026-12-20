import type { Map as MapLibreMap } from "maplibre-gl";
import { useEffect, useRef, type RefObject } from "react";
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
    const view = { point, project: (lngLat: [number, number]) => map.project(lngLat) };
    onSelect(pickFeature(features, view));
  });
}

/** Highlights `selection` (or nothing) on a map prepared by `selectOnClick`. */
export function showSelection(map: MapLibreMap, selection: Selection | null): void {
  for (const source of SOURCES) {
    map.setFilter(`selected-${source}`, highlightFilter(selection, source));
  }
}

/**
 * Keeps the latest `selection` and `onSelect` for the map's load and click handlers, and
 * redraws the highlight on `map` (once it is loaded) whenever the selection changes.
 */
export function useSelection(
  map: RefObject<MapLibreMap | null>,
  selection: Selection | null,
  onSelect: (selection: Selection | null) => void,
) {
  const selected = useRef(selection);
  const select = useRef(onSelect);
  useEffect(() => {
    select.current = onSelect;
  }, [onSelect]);
  useEffect(() => {
    selected.current = selection;
    if (map.current) showSelection(map.current, selection);
  }, [map, selection]);
  return { selected, select };
}
