import type { LayerSpecification, StyleSpecification } from "maplibre-gl";

/** A layer the user switches on and off in Layers & legend (docs/spec/ui.md § Layout). */
export type LayerGroup =
  "zones" | "transmission" | "distribution" | "service" | "valves" | "otherNodes" | "customers";

/** The style layers (styles/network.json) that draw each group, legend colour first. */
const GROUP_LAYERS: Record<LayerGroup, readonly string[]> = {
  zones: ["zones-line", "zones-fill"],
  transmission: ["pipes-transmission"],
  distribution: ["pipes-distribution"],
  service: ["pipes-service"],
  valves: ["nodes-valves"],
  otherNodes: ["nodes-other"],
  customers: ["customers"],
};

/** The groups in legend order. */
export const LAYER_GROUPS = Object.keys(GROUP_LAYERS) as LayerGroup[];

type Visibility = "visible" | "none";

/** The `visibility` of every network style layer when only the `shown` groups are on. */
export function layerVisibility(shown: ReadonlySet<LayerGroup>): Record<string, Visibility> {
  return Object.fromEntries(
    LAYER_GROUPS.flatMap((group) =>
      GROUP_LAYERS[group].map((id) => [id, shown.has(group) ? "visible" : "none"] as const),
    ),
  );
}

/** One legend swatch: a colour, and the short code it stands for when the layer has several. */
export interface Swatch {
  code?: string;
  colour: string;
}

function colourOf(layer: LayerSpecification): unknown {
  if (layer.type === "line") return layer.paint?.["line-color"];
  if (layer.type === "circle") return layer.paint?.["circle-color"];
  if (layer.type === "fill") return layer.paint?.["fill-color"];
  return undefined;
}

/** `["match", input, code, colour, …, fallback]` → a swatch per code (the fallback is dropped). */
function matchSwatches(expression: readonly unknown[]): Swatch[] {
  const swatches: Swatch[] = [];
  for (let i = 2; i + 1 < expression.length; i += 2) {
    const [code, colour] = [expression[i], expression[i + 1]];
    if (typeof code === "string" && typeof colour === "string") swatches.push({ code, colour });
  }
  return swatches;
}

/**
 * The legend swatches of a group, read from its first style layer's colour, so the legend can
 * never drift from what the map draws.
 */
export function legendSwatches(style: StyleSpecification, group: LayerGroup): Swatch[] {
  const first = GROUP_LAYERS[group][0];
  const layer = style.layers.find((candidate) => candidate.id === first);
  const colour = layer ? colourOf(layer) : undefined;
  if (typeof colour === "string") return [{ colour }];
  if (Array.isArray(colour) && colour[0] === "match") return matchSwatches(colour);
  return [];
}
