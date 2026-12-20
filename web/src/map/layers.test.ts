import { describe, expect, it } from "vitest";
import { LAYER_GROUPS, layerVisibility, legendSwatches } from "./layers";
import { networkStyle } from "./style";

const style = networkStyle("https://gis.example.id");

describe("layerVisibility", () => {
  it("hides only the style layers of the groups switched off", () => {
    const shown = new Set(LAYER_GROUPS.filter((group) => group !== "zones"));

    const visibility = layerVisibility(shown);

    expect(visibility["zones-fill"]).toBe("none");
    expect(visibility["zones-line"]).toBe("none");
    expect(visibility["pipes-distribution"]).toBe("visible");
    expect(visibility.customers).toBe("visible");
  });

  it("covers every network layer of the style and no basemap", () => {
    const networkLayers = style.layers
      .filter((layer) => "source" in layer && !["osm", "esri"].includes(layer.source))
      .map((layer) => layer.id);

    expect(Object.keys(layerVisibility(new Set())).sort()).toEqual(networkLayers.sort());
  });
});

describe("legendSwatches", () => {
  it("reads one colour for a single-colour layer", () => {
    expect(legendSwatches(style, "transmission")).toEqual([{ colour: "#6a3d9a" }]);
  });

  it("reads a colour per code from a match expression", () => {
    expect(legendSwatches(style, "distribution")).toEqual([
      { code: "P", colour: "#e31a1c" },
      { code: "S", colour: "#ff7f00" },
      { code: "T", colour: "#33a02c" },
      { code: "L", colour: "#9e9ac8" },
    ]);
  });
});
