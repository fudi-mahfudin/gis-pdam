import type { FilterSpecification, LayerSpecification } from "maplibre-gl";
import type { Layer } from "../api/client";

/** The selected feature: its layer and id (the tile feature id is the table id). */
export interface Selection {
  layer: Layer;
  id: number;
}

/** A rendered feature as MapLibre's queryRenderedFeatures reports it. */
export interface RenderedFeature {
  source: string;
  id?: string | number | undefined;
}

/** Selectable layers, most specific first: a point wins over the Pipe it is on. */
const PRIORITY: readonly Layer[] = ["customers", "nodes", "pipes", "zones"];

/** The feature a click selects among those rendered under it, or null. */
export function pickFeature(features: readonly RenderedFeature[]): Selection | null {
  for (const layer of PRIORITY) {
    const hit = features.find((feature) => feature.source === layer && feature.id !== undefined);
    if (hit) return { layer, id: Number(hit.id) };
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
