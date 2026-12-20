import type { ExpressionSpecification, FilterSpecification, StyleSpecification } from "maplibre-gl";
import type { components } from "../api/schema";

export type FilterField = components["schemas"]["FilterField"];
export type OptionValue = components["schemas"]["OptionValue"];

/** The filter fields per filter layer, as GET /api/filters returns them. */
export type FilterCatalogue = Record<string, FilterField[]>;

/** The filter layers (network.<layer>_filtered): Pipes, each node type, Customers. */
export const FILTER_LAYERS = [
  "pipes",
  "valves",
  "junctions",
  "hydrants",
  "bulk_meters",
  "pumps",
  "reservoirs",
  "sources",
  "customers",
] as const;

export type FilterLayer = (typeof FILTER_LAYERS)[number];

/** An inclusive range; either end may be open. */
export interface Range {
  min?: number;
  max?: number;
}

/**
 * One layer's filter spec (docs/spec/ui.md § Filters): field → the values it may take (OR) or an
 * inclusive range. Fields combine with AND. The server reads the same spec.
 */
export type FilterSpec = Record<string, OptionValue[] | Range>;

export type FilterSpecs = Partial<Record<FilterLayer, FilterSpec>>;

/** The node type short code (tile property `type`) of each node layer. */
const NODE_TYPE_CODES: Partial<Record<FilterLayer, string>> = {
  valves: "V",
  junctions: "J",
  hydrants: "H",
  bulk_meters: "M",
  pumps: "P",
  reservoirs: "R",
  sources: "S",
};

/** The style layers (styles/network.json) each filter layer draws on. */
const STYLE_LAYERS: Record<string, readonly FilterLayer[]> = {
  "pipes-transmission": ["pipes"],
  "pipes-distribution": ["pipes"],
  "pipes-service": ["pipes"],
  "nodes-valves": ["valves"],
  "nodes-other": ["junctions", "hydrants", "bulk_meters", "pumps", "reservoirs", "sources"],
  customers: ["customers"],
};

/** Whether a spec constrains anything (the legend's "filtered" badge). */
export function isFiltered(spec: FilterSpec | undefined): boolean {
  return spec !== undefined && Object.keys(spec).length > 0;
}

function fieldCondition(
  field: FilterField,
  wanted: OptionValue[] | Range,
): ExpressionSpecification {
  const value: ExpressionSpecification = ["get", field.property];
  if (Array.isArray(wanted)) {
    // A value with no option (e.g. a Zone since removed) matches nothing, as on the server.
    const codes = field.options
      .filter((option) => wanted.includes(option.value))
      .map((option) => option.code);
    return ["in", value, ["literal", codes]];
  }
  const bounds: ExpressionSpecification[] = [["has", field.property]];
  if (wanted.min !== undefined) bounds.push([">=", value, wanted.min]);
  if (wanted.max !== undefined) bounds.push(["<=", value, wanted.max]);
  return ["all", ...bounds];
}

/** The MapLibre expression of one layer's spec; fields the catalogue lacks are ignored. */
function specCondition(spec: FilterSpec, fields: readonly FilterField[]): ExpressionSpecification {
  const conditions = fields.flatMap((field) => {
    const wanted = spec[field.field];
    return wanted === undefined ? [] : [fieldCondition(field, wanted)];
  });
  return ["all", ...conditions];
}

function layerCondition(
  layers: readonly FilterLayer[],
  catalogue: FilterCatalogue,
  specs: FilterSpecs,
): ExpressionSpecification | undefined {
  const filtered = layers.filter((layer) => isFiltered(specs[layer]));
  if (filtered.length === 0) return undefined;
  const conditionOf = (layer: FilterLayer) =>
    specCondition(specs[layer] ?? {}, catalogue[layer] ?? []);
  const [only] = layers;
  if (layers.length === 1 && only) return conditionOf(only);
  // A style layer drawing several node types: each type passes its own spec.
  return [
    "any",
    ...layers.map((layer): ExpressionSpecification => {
      const ofType: ExpressionSpecification = ["==", ["get", "type"], NODE_TYPE_CODES[layer] ?? ""];
      return filtered.includes(layer) ? ["all", ofType, conditionOf(layer)] : ofType;
    }),
  ];
}

/**
 * The MapLibre filter of every filterable style layer for the specs: the style's own filter
 * AND the translated spec. Applied with `setFilter`, so filtering needs no tile refetch.
 */
export function styleLayerFilters(
  style: StyleSpecification,
  catalogue: FilterCatalogue,
  specs: FilterSpecs,
): Record<string, FilterSpecification | undefined> {
  return Object.fromEntries(
    Object.entries(STYLE_LAYERS).map(([id, layers]) => {
      const layer = style.layers.find((candidate) => candidate.id === id);
      const own = layer && "filter" in layer ? layer.filter : undefined;
      const condition = layerCondition(layers, catalogue, specs);
      if (!condition) return [id, own];
      return [id, own ? ["all", own as ExpressionSpecification, condition] : condition];
    }),
  );
}
