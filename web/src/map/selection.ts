import type { FilterSpecification, LayerSpecification, MapGeoJSONFeature } from "maplibre-gl";
import type { Layer } from "../api/client";
import { distance, toLine, type Xy } from "../edit/hits";

/** The selected feature: its layer and id (the tile feature id is the table id). */
export interface Selection {
  layer: Layer;
  id: number;
}

/** A rendered feature as MapLibre's queryRenderedFeatures reports it. */
export interface RenderedFeature {
  source: string;
  id?: string | number | undefined;
  geometry?: MapGeoJSONFeature["geometry"] | undefined;
}

/** Where a click was (px), and how the map projects a lon/lat to its pixels. */
export interface ClickView {
  point: Xy;
  project: (lngLat: [number, number]) => Xy;
}

/** Selectable layers, most specific first: a point wins over the Pipe it is on. */
const PRIORITY: readonly Layer[] = ["customers", "nodes", "pipes", "zones"];

const lngLat = (position: number[]): [number, number] => [position[0] ?? 0, position[1] ?? 0];

/** How far `geometry` is drawn from the click (px); 0 for an area (the click is inside it). */
function distanceFrom(geometry: RenderedFeature["geometry"], { point, project }: ClickView) {
  const line = (positions: number[][]) =>
    toLine(
      point,
      positions.map((p) => project(lngLat(p))),
    );
  switch (geometry?.type) {
    case "Point":
      return distance(point, project(lngLat(geometry.coordinates)));
    case "MultiPoint":
      return Math.min(...geometry.coordinates.map((p) => distance(point, project(lngLat(p)))));
    case "LineString":
      return line(geometry.coordinates);
    case "MultiLineString":
      return Math.min(...geometry.coordinates.map(line));
    default:
      return 0;
  }
}

/**
 * The feature a click selects among those rendered under it, or null: the most specific layer
 * wins, and within it the feature drawn nearest the click (ui.md § Selection).
 */
export function pickFeature(
  features: readonly RenderedFeature[],
  view: ClickView,
): Selection | null {
  for (const layer of PRIORITY) {
    let best: { id: number; distance: number } | null = null;
    for (const feature of features) {
      if (feature.source !== layer || feature.id === undefined) continue;
      const d = distanceFrom(feature.geometry, view);
      if (best === null || d < best.distance) best = { id: Number(feature.id), distance: d };
    }
    if (best) return { layer, id: best.id };
  }
  return null;
}

const SELECTED = "#00e5ff";
const NOTHING: FilterSpecification = ["==", ["id"], -1];

/** The style layers that draw the selection highlight, one per selectable source. */
export function highlightLayers(): LayerSpecification[] {
  const common = { filter: NOTHING } as const;
  return [
    {
      ...common,
      id: "selected-zones",
      type: "line",
      source: "zones",
      "source-layer": "zones",
      paint: { "line-color": SELECTED, "line-width": 4 },
    },
    {
      ...common,
      id: "selected-pipes",
      type: "line",
      source: "pipes",
      "source-layer": "pipes",
      paint: { "line-color": SELECTED, "line-width": 7, "line-opacity": 0.8 },
    },
    ...(["nodes", "customers"] as const).map((source): LayerSpecification => ({
      ...common,
      id: `selected-${source}`,
      type: "circle",
      source,
      "source-layer": source,
      paint: {
        "circle-radius": 9,
        "circle-color": "rgba(0, 0, 0, 0)",
        "circle-stroke-color": SELECTED,
        "circle-stroke-width": 3,
      },
    })),
  ];
}

/** The filter of `source`'s highlight layer: the selected feature, or nothing. */
export function highlightFilter(selection: Selection | null, source: Layer): FilterSpecification {
  return selection?.layer === source ? ["==", ["id"], selection.id] : NOTHING;
}
