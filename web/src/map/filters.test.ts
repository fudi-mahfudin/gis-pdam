import { featureFilter, type FilterSpecification } from "@maplibre/maplibre-gl-style-spec";
import { describe, expect, it } from "vitest";
import { styleLayerFilters, type FilterCatalogue, type FilterSpecs } from "./filters";
import { networkStyle } from "./style";

// The shape GET /api/filters returns (network.filter_options()), cut down to what is used here.
const catalogue: FilterCatalogue = {
  pipes: [
    {
      field: "material",
      kind: "values",
      property: "mat",
      options: [
        { value: "PVC", code: "PVC" },
        { value: "DCIP", code: "DCIP" },
        { value: "ACP", code: "ACP" },
      ],
    },
    { field: "nominal_diameter", kind: "range", property: "dn", options: [] },
    { field: "installation_year", kind: "range", property: "year", options: [] },
    {
      field: "zone",
      kind: "values",
      property: "zone",
      options: [
        { value: "ZN-01", code: 1 },
        { value: "ZN-05", code: 5 },
      ],
    },
  ],
  valves: [
    {
      field: "operable",
      kind: "values",
      property: "op",
      options: [
        { value: true, code: true },
        { value: false, code: false },
      ],
    },
  ],
  junctions: [
    {
      field: "asset_status",
      kind: "values",
      property: "st",
      options: [
        { value: "Planned", code: "P" },
        { value: "In Service", code: "I" },
      ],
    },
  ],
  customers: [
    {
      field: "customer_status",
      kind: "values",
      property: "st",
      options: [
        { value: "Active", code: "A" },
        { value: "Temporarily Closed", code: "T" },
      ],
    },
  ],
};

const style = networkStyle("https://gis.example.id");

type Properties = Record<string, string | number | boolean>;

/** Whether style layer `layer` draws a feature with `properties` under `specs`. */
function draws(specs: FilterSpecs, layer: string, properties: Properties): boolean {
  const filter: FilterSpecification | undefined = styleLayerFilters(style, catalogue, specs)[layer];
  const feature = { type: 2 as const, properties, geometry: [] };
  return featureFilter(filter, "filter").filter({ zoom: 15 }, feature);
}

const pipe = (properties: Properties) => ({ cls: "D", ord: "S", ...properties });

describe("styleLayerFilters (filter spec → MapLibre filter)", () => {
  it("draws every feature of a layer with no filter", () => {
    expect(draws({}, "pipes-distribution", pipe({ mat: "ACP" }))).toBe(true);
    expect(draws({ pipes: {} }, "pipes-distribution", pipe({ mat: "ACP" }))).toBe(true);
  });

  it("keeps the layer's own filter", () => {
    expect(draws({}, "pipes-distribution", { cls: "S" })).toBe(false);
    expect(draws({ pipes: { material: ["ACP"] } }, "pipes-service", pipe({ mat: "ACP" }))).toBe(
      false,
    );
  });

  it("combines values within a field with OR", () => {
    const specs: FilterSpecs = { pipes: { material: ["PVC", "DCIP"] } };

    expect(draws(specs, "pipes-distribution", pipe({ mat: "PVC" }))).toBe(true);
    expect(draws(specs, "pipes-distribution", pipe({ mat: "DCIP" }))).toBe(true);
    expect(draws(specs, "pipes-distribution", pipe({ mat: "ACP" }))).toBe(false);
  });

  it("combines fields with AND, with inclusive ranges", () => {
    const specs: FilterSpecs = { pipes: { material: ["ACP"], installation_year: { max: 1995 } } };

    expect(draws(specs, "pipes-distribution", pipe({ mat: "ACP", year: 1980 }))).toBe(true);
    expect(draws(specs, "pipes-distribution", pipe({ mat: "ACP", year: 1995 }))).toBe(true);
    expect(draws(specs, "pipes-distribution", pipe({ mat: "ACP", year: 1996 }))).toBe(false);
    expect(draws(specs, "pipes-distribution", pipe({ mat: "PVC", year: 1980 }))).toBe(false);
  });

  it("bounds a range on both ends, inclusive", () => {
    const specs: FilterSpecs = { pipes: { nominal_diameter: { min: 100, max: 150 } } };

    expect(
      [90, 100, 150, 160].map((dn) => draws(specs, "pipes-transmission", { cls: "T", dn })),
    ).toEqual([false, true, true, false]);
  });

  it("drops a feature without a value for a constrained field", () => {
    const specs: FilterSpecs = { pipes: { installation_year: { min: 1900 } } };

    expect(draws(specs, "pipes-distribution", pipe({}))).toBe(false);
  });

  it("matches a Zone code on the Zone id the tile carries", () => {
    const specs: FilterSpecs = { pipes: { zone: ["ZN-05"] } };

    expect(draws(specs, "pipes-distribution", pipe({ zone: 5 }))).toBe(true);
    expect(draws(specs, "pipes-distribution", pipe({ zone: 1 }))).toBe(false);
  });

  it("matches a value that no longer has an option on nothing", () => {
    const specs: FilterSpecs = { pipes: { zone: ["ZN-99"] } };

    expect(draws(specs, "pipes-distribution", pipe({ zone: 5 }))).toBe(false);
  });
});

describe("styleLayerFilters on node and Customer layers", () => {
  it("filters Valves on a boolean field", () => {
    const specs: FilterSpecs = { valves: { operable: [false] } };

    expect(draws(specs, "nodes-valves", { type: "V", op: false })).toBe(true);
    expect(draws(specs, "nodes-valves", { type: "V", op: true })).toBe(false);
  });

  it("filters each other node type on its own spec", () => {
    const specs: FilterSpecs = { junctions: { asset_status: ["Planned"] } };

    expect(draws(specs, "nodes-other", { type: "J", st: "P" })).toBe(true);
    expect(draws(specs, "nodes-other", { type: "J", st: "I" })).toBe(false);
    expect(draws(specs, "nodes-other", { type: "H", st: "I" })).toBe(true);
    expect(draws(specs, "nodes-other", { type: "V", st: "P" })).toBe(false);
  });

  it("filters Customers", () => {
    const specs: FilterSpecs = { customers: { customer_status: ["Temporarily Closed"] } };

    expect(draws(specs, "customers", { st: "T" })).toBe(true);
    expect(draws(specs, "customers", { st: "A" })).toBe(false);
  });
});
