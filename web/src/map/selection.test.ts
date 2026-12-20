import { describe, expect, it } from "vitest";
import { highlightFilter, highlightLayers, pickFeature } from "./selection";

/** A click at pixel (100, 100) on a map that draws 1 px per 0.00001° (about 1.1 m). */
const view = {
  point: { x: 100, y: 100 },
  project: ([lon, lat]: [number, number]) => ({ x: lon * 1e5, y: lat * 1e5 }),
};
const at = (x: number, y: number) => ({ type: "Point" as const, coordinates: [x / 1e5, y / 1e5] });
const line = (...xy: [number, number][]) => ({
  type: "LineString" as const,
  coordinates: xy.map(([x, y]) => [x / 1e5, y / 1e5]),
});

describe("pickFeature", () => {
  it("prefers a point over the Pipe under it, and a Pipe over its Zone", () => {
    const zone = { source: "zones", id: 1 };
    const pipe = { source: "pipes", id: 7, geometry: line([90, 100], [110, 100]) };
    const valve = { source: "nodes", id: 3, geometry: at(103, 100) };

    expect(pickFeature([zone, pipe, valve], view)).toEqual({ layer: "nodes", id: 3 });
    expect(pickFeature([zone, pipe], view)).toEqual({ layer: "pipes", id: 7 });
    expect(pickFeature([zone], view)).toEqual({ layer: "zones", id: 1 });
  });

  it("picks the nearest of the Nodes under the click (a Hydrant 2.4 m from its Junction)", () => {
    const junction = { source: "nodes", id: 1, geometry: at(98, 100) };
    const hydrant = { source: "nodes", id: 2, geometry: at(100, 100) };

    expect(pickFeature([junction, hydrant], view)).toEqual({ layer: "nodes", id: 2 });
    expect(pickFeature([hydrant, junction], view)).toEqual({ layer: "nodes", id: 2 });
  });

  it("picks the nearest of the Pipes under the click", () => {
    const far = { source: "pipes", id: 7, geometry: line([90, 104], [110, 104]) };
    const near = { source: "pipes", id: 8, geometry: line([100, 90], [101, 110]) };

    expect(pickFeature([far, near], view)).toEqual({ layer: "pipes", id: 8 });
  });

  it("ignores basemaps and features without an id", () => {
    expect(pickFeature([{ source: "osm", id: 5 }, { source: "pipes" }], view)).toBeNull();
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
