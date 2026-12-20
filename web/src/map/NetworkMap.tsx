import { Map as MapLibreMap, setWorkerUrl, type FilterSpecification } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef, type RefObject } from "react";
import type { AnalysisHighlight } from "../analysis/highlight";
import { analysisFilters, analysisLayers } from "./analysisLayers";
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
  /** Where to move the map next (a search result or a typed position). */
  focus: MapFocus | null;
  /** The analysis result to draw (isolation or trace highlights), or null. */
  highlight: AnalysisHighlight | null;
  /** Where to move the map for an analysis dock row. */
  analysisFocus: MapFocus | null;
  /** The map once its style has loaded (null once it is gone), for Edit Mode. */
  onLoad?: (map: MapLibreMap | null) => void;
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

const setBasemap = (map: MapLibreMap, basemap: Basemap) => {
  setVisibility(map, basemapVisibility(basemap));
};
const setLayers = (map: MapLibreMap, shown: ReadonlySet<LayerGroup>) => {
  setVisibility(map, layerVisibility(shown));
};
const setHighlight = (map: MapLibreMap, highlight: AnalysisHighlight | null) => {
  setFilters(map, analysisFilters(highlight));
};

/** Keeps the latest `value` for the map's load handler and applies it to the loaded map. */
function useApplied<T>(
  map: RefObject<MapLibreMap | null>,
  value: T,
  apply: (map: MapLibreMap, value: T) => void,
): RefObject<T> {
  const latest = useRef(value);
  useEffect(() => {
    latest.current = value;
    if (map.current) apply(map.current, value);
  }, [map, value, apply]);
  return latest;
}

/**
 * The MapLibre map over styles/network.json: the chosen basemap (attribution follows it), the
 * network layers switched on in Layers & legend, and their filters. A click selects the feature
 * under it, and the selection is highlighted, as is an analysis result. A new `focus` (or
 * `analysisFocus`) moves the map there.
 */
export function NetworkMap(props: Props) {
  const { selection, onSelect } = props;
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const basemap = useApplied(map, props.basemap, setBasemap);
  const shown = useApplied(map, props.shown, setLayers);
  const filters = useApplied(map, props.filters, setFilters);
  const highlight = useApplied(map, props.highlight, setHighlight);
  const { selected, select } = useSelection(map, selection, onSelect);
  useFocus(map, props.focus);
  useFocus(map, props.analysisFocus);
  const loaded = useRef(props.onLoad);

  useEffect(() => {
    if (!container.current) return;
    const report = loaded.current;
    const instance = new MapLibreMap({
      container: container.current,
      style: networkStyle(window.location.origin),
    });
    void instance.once("load", () => {
      map.current = instance;
      setBasemap(instance, basemap.current);
      setLayers(instance, shown.current);
      setFilters(instance, filters.current);
      for (const layer of analysisLayers()) instance.addLayer(layer);
      setHighlight(instance, highlight.current);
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
    // All refs (stable): the map is still created once.
  }, [basemap, shown, filters, highlight, select, selected]);

  return <div ref={container} className="map" data-testid="map" />;
}
