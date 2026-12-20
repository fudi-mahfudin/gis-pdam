import { Map as MapLibreMap, setWorkerUrl, type FilterSpecification } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef } from "react";
import { useFocus, type MapFocus } from "./focus";
import { layerVisibility, type LayerGroup } from "./layers";
import { selectOnClick, showSelection, useSelection } from "./selectOnClick";
import type { Selection } from "./selection";
import { basemapVisibility, networkStyle, type Basemap } from "./style";

// MapLibre finds its worker next to its own module, which bundling breaks; point it at the
// copy Vite emits.
setWorkerUrl(workerUrl);

/** The style layer filters to apply (`styleLayerFilters`), by style layer id. */
export type LayerFilters = Record<string, FilterSpecification | undefined>;

interface Props {
  basemap: Basemap;
  shown: ReadonlySet<LayerGroup>;
  filters: LayerFilters;
  selection: Selection | null;
  onSelect: (selection: Selection | null) => void;
  /** The map once its style has loaded (null once it is gone), for Edit Mode. */
  onLoad?: (map: MapLibreMap | null) => void;
  /** Where to move the map next (a search result or a typed position). */
  focus: MapFocus | null;
}

declare global {
  interface Window {
    /** The live map, for the end-to-end tests to query what it renders. */
    pdamMap?: MapLibreMap;
  }
}

function setVisibility(map: MapLibreMap, visibility: Record<string, "visible" | "none">): void {
  for (const [layer, value] of Object.entries(visibility)) {
    map.setLayoutProperty(layer, "visibility", value);
  }
}

function setFilters(map: MapLibreMap, filters: LayerFilters): void {
  // setFilter re-evaluates the loaded tiles; it never refetches them (ui.md § Filters).
  for (const [layer, filter] of Object.entries(filters)) map.setFilter(layer, filter ?? null);
}

function showView(
  map: MapLibreMap,
  basemap: Basemap,
  shown: ReadonlySet<LayerGroup>,
  filters: LayerFilters,
): void {
  setVisibility(map, basemapVisibility(basemap));
  setVisibility(map, layerVisibility(shown));
  setFilters(map, filters);
}

/**
 * The MapLibre map over styles/network.json: the chosen basemap (attribution follows it), the
 * network layers switched on in Layers & legend, and their filters. A click selects the feature
 * under it, and the selection is highlighted. A new `focus` moves the map there.
 */
export function NetworkMap({ basemap, shown, filters, selection, onSelect, focus, onLoad }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const chosen = useRef(basemap);
  const layers = useRef(shown);
  const filtered = useRef(filters);
  const { selected, select } = useSelection(map, selection, onSelect);
  const loaded = useRef(onLoad);
  useFocus(map, focus);

  useEffect(() => {
    if (!container.current) return;
    const report = loaded.current;
    const instance = new MapLibreMap({
      container: container.current,
      style: networkStyle(window.location.origin),
    });
    void instance.once("load", () => {
      map.current = instance;
      showView(instance, chosen.current, layers.current, filtered.current);
      selectOnClick(instance, (picked) => {
        select.current(picked);
      });
      showSelection(instance, selected.current);
      window.pdamMap = instance;
      report?.(instance);
    });
    // The results dock changes the map's height, not the window's.
    const resized = new ResizeObserver(() => instance.resize());
    resized.observe(container.current);
    return () => {
      report?.(null);
      resized.disconnect();
      map.current = null;
      delete window.pdamMap;
      instance.remove();
    };
    // Both are refs (stable): the map is still created once.
  }, [select, selected]);

  useEffect(() => {
    chosen.current = basemap;
    if (map.current) setVisibility(map.current, basemapVisibility(basemap));
  }, [basemap]);

  useEffect(() => {
    layers.current = shown;
    if (map.current) setVisibility(map.current, layerVisibility(shown));
  }, [shown]);

  useEffect(() => {
    filtered.current = filters;
    if (map.current) setFilters(map.current, filters);
  }, [filters]);

  return <div ref={container} className="map" data-testid="map" />;
}
