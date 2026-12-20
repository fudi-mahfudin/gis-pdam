import { describe, expect, it } from "vitest";
import { highlightFilter, highlightLayers, pickFeature } from "./selection";

describe("pickFeature", () => {
  it("prefers a point over the Pipe under it, and a Pipe over its Zone", () => {
    const zone = { source: "zones", id: 1 };
    const pipe = { source: "pipes", id: 7 };
    const valve = { source: "nodes", id: 3 };

    expect(pickFeature([zone, pipe, valve])).toEqual({ layer: "nodes", id: 3 });
    expect(pickFeature([zone, pipe])).toEqual({ layer: "pipes", id: 7 });
    expect(pickFeature([zone])).toEqual({ layer: "zones", id: 1 });
  });

  it("ignores basemaps and features without an id", () => {
    expect(pickFeature([{ source: "osm", id: 5 }, { source: "pipes" }])).toBeNull();
  });
});

describe("highlightLayers", () => {
  it("draws the selected feature on top of its own layer only", () => {
    const layers = highlightLayers();
    const pipes = layers.find((layer) => "source" in layer && layer.source === "pipes");

    expect(pipes?.id).toBeDefined();
    expect(highlightFilter({ layer: "pipes", id: 7 }, "pipes")).toEqual(["==", ["id"], 7]);
    expect(highlightFilter({ layer: "pipes", id: 7 }, "nodes")).toEqual(["==", ["id"], -1]);
    expect(highlightFilter(null, "pipes")).toEqual(["==", ["id"], -1]);
  });
});
