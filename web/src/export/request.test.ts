import { describe, expect, it } from "vitest";
import { layersExport } from "./request";

const specs = { pipes: { material: ["ACP"] }, customers: {} };

describe("layersExport", () => {
  it("sends the chosen layers in catalogue order with the active filters", () => {
    const choice = { layers: ["zones", "pipes"] as const, scope: "whole", format: "gpkg" } as const;

    expect(layersExport({ ...choice, layers: [...choice.layers] }, specs, null)).toEqual({
      layers: ["pipes", "zones"],
      scope: "whole",
      filters: specs,
      format: "gpkg",
    });
  });

  it("sends the map extent for the current extent", () => {
    const bbox = [106.6, -6.2, 106.7, -6.1];

    expect(
      layersExport({ layers: ["customers"], scope: "extent", format: "xlsx" }, specs, bbox),
    ).toMatchObject({ scope: "extent", bbox });
  });
});
