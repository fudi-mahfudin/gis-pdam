import type { FilterSpecs } from "../map/filters";
import type { ExportLayer, LayersExport } from "./download";

/** The header Export's layers, in the dialog's order (ui.md § Export). */
export const EXPORT_LAYERS: readonly ExportLayer[] = [
  "pipes",
  "valves",
  "junctions",
  "hydrants",
  "bulk_meters",
  "pumps",
  "reservoirs",
  "sources",
  "customers",
  "zones",
];

/** What the Export dialog has chosen. */
export interface ExportChoice {
  layers: ExportLayer[];
  scope: LayersExport["scope"];
  format: LayersExport["format"];
}

/**
 * The header Export request: the chosen layers (in dialog order), the scope with the map's
 * `extent` [west, south, east, north] when it is the current extent, and the active filters,
 * which always apply.
 */
export function layersExport(
  choice: ExportChoice,
  specs: FilterSpecs,
  extent: number[] | null,
): LayersExport {
  const layers = EXPORT_LAYERS.filter((layer) => choice.layers.includes(layer));
  const request: LayersExport = {
    layers,
    scope: choice.scope,
    filters: specs,
    format: choice.format,
  };
  return choice.scope === "extent" && extent ? { ...request, bbox: extent } : request;
}
