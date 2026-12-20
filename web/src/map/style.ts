import type { StyleSpecification } from "maplibre-gl";
import styleJson from "../../../styles/network.json";

/** A basemap choice in Layers & legend (docs/spec/ui.md). */
export type Basemap = "osm" | "esri" | "none";

export const BASEMAPS: readonly Basemap[] = ["osm", "esri", "none"];

/** The style layer that draws each basemap (styles/network.json). */
const BASEMAP_LAYERS = { osm: "basemap-osm", esri: "basemap-esri" } as const;

type Visibility = "visible" | "none";

/**
 * The network style with the app's own tile URLs made absolute against `origin`.
 *
 * The style keeps `/tiles/...` relative so it works on any host; MapLibre needs absolute URLs.
 */
export function networkStyle(origin: string): StyleSpecification {
  // styles/network.json is checked by the style-spec validator in `just lint`.
  const style = structuredClone(styleJson) as unknown as StyleSpecification;
  for (const source of Object.values(style.sources)) {
    if ("tiles" in source) {
      source.tiles = source.tiles.map((url) => (url.startsWith("/") ? origin + url : url));
    }
  }
  return style;
}

/** The `visibility` of each basemap layer when `choice` is selected. */
export function basemapVisibility(choice: Basemap): Record<string, Visibility> {
  return Object.fromEntries(
    Object.entries(BASEMAP_LAYERS).map(([basemap, layer]) => [
      layer,
      basemap === choice ? "visible" : "none",
    ]),
  );
}
