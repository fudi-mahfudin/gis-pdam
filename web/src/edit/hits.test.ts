import { describe, expect, it } from "vitest";
import { hitFeature, type HitPipe, type HitPoint } from "./hits";
import type { Projection } from "./snapping";

// A flat view: 1 px = 1e-5 degrees, y down like a screen.
const view: Projection = {
  project: (lng, lat) => ({ x: lng * 1e5, y: -lat * 1e5 }),
  unproject: (x, y) => ({ lng: x / 1e5, lat: -y / 1e5 }),
};
const at = (x: number, y: number): [number, number] => [x / 1e5, -y / 1e5];

// A Pipe (0,100) → (100,50) → (200,100) between two Nodes; the Valve at (200, 100) is full.
const nodes: HitPoint[] = [
  { id: 1, version: 2, lngLat: at(0, 100) },
  { id: 2, version: 1, lngLat: at(200, 100) },
];
const pipes: HitPipe[] = [
  { id: 10, version: 4, coordinates: [at(0, 100), at(100, 50), at(200, 100)] },
];
// A Customer at (50, 85), near the Pipe's first segment.
const customers: HitPoint[] = [{ id: 30, version: 3, lngLat: at(50, 85) }];
const all = { nodes, customers, pipes };
const MOVE = { tolerance: 10, vertices: true };
const DELETE = { tolerance: 10, vertices: false };

describe("hitFeature", () => {
  it("finds a Node within 10 px, full or not, before the Pipe ending there", () => {
    expect(hitFeature({ x: 196, y: 104 }, view, all, MOVE)).toEqual({
      kind: "node",
      id: 2,
      version: 1,
      lngLat: at(200, 100),
    });
  });

  it("finds a Pipe's inner vertex for Move, never an endpoint", () => {
    expect(hitFeature({ x: 103, y: 54 }, view, all, MOVE)).toEqual({
      kind: "vertex",
      id: 10,
      version: 4,
      index: 1,
      coordinates: pipes[0]?.coordinates,
    });
  });

  it("finds a Pipe by its line for Delete", () => {
    expect(hitFeature({ x: 150, y: 80 }, view, all, DELETE)).toEqual({
      kind: "pipe",
      id: 10,
      version: 4,
    });
  });

  it("finds a Customer before the Pipe under it, and a Node before a Customer", () => {
    const customer = { kind: "customer", id: 30, version: 3, lngLat: at(50, 85) };
    expect(hitFeature({ x: 50, y: 80 }, view, all, DELETE)).toEqual(customer);
    expect(hitFeature({ x: 52, y: 86 }, view, all, MOVE)).toEqual(customer);
    const crowded = { ...all, customers: [{ id: 31, version: 1, lngLat: at(4, 100) }] };
    expect(hitFeature({ x: 2, y: 100 }, view, crowded, MOVE)?.kind).toBe("node");
  });

  it("finds nothing more than 10 px away", () => {
    expect(hitFeature({ x: 100, y: 70 }, view, all, MOVE)).toBeNull();
    expect(hitFeature({ x: 50, y: 60 }, view, all, DELETE)).toBeNull();
  });
});
