import { describe, expect, it } from "vitest";
import { SnapIndex, type Projection } from "./snapping";

// A flat view: 1 px = 1e-5 degrees, origin at (106.6, -6.2), y down like a screen.
const SCALE = 1e5;
const view: Projection = {
  project: (lng, lat) => ({ x: (lng - 106.6) * SCALE, y: (-6.2 - lat) * SCALE }),
  unproject: (x, y) => ({ lng: 106.6 + x / SCALE, lat: -6.2 - y / SCALE }),
};
const at = (x: number, y: number): [number, number] => {
  const { lng, lat } = view.unproject(x, y);
  return [lng, lat];
};

// A Pipe along y = 100 from x = 0 to x = 200 (px), with a Junction at each end, a Valve with
// two Pipes (full) at (300, 300), and a Junction at (100, 400).
const index = new SnapIndex(
  [
    { id: 1, lngLat: at(0, 100), full: false },
    { id: 2, lngLat: at(200, 100), full: false },
    { id: 3, lngLat: at(300, 300), full: true },
    { id: 4, lngLat: at(100, 400), full: false },
  ],
  [
    { id: 10, version: 3, coordinates: [at(0, 100), at(200, 100)] },
    { id: 11, version: 1, coordinates: [at(250, 300), at(300, 300), at(350, 300)] },
  ],
);
const DRAW = { tolerance: 10, nodes: true };

describe("SnapIndex.snap", () => {
  it("snaps to a Node within 10 px", () => {
    const snap = index.snap({ x: 107, y: 406 }, view, DRAW);

    expect(snap?.target).toEqual({ kind: "node", id: 4 });
    expect(snap?.position).toEqual(at(100, 400));
  });

  it("does not snap to a Node more than 10 px away", () => {
    expect(index.snap({ x: 108, y: 408 }, view, DRAW)).toBeNull();
  });

  it("snaps to a Pipe segment within 10 px, at the nearest point on it", () => {
    const snap = index.snap({ x: 60, y: 109 }, view, DRAW);

    expect(snap?.target).toEqual({ kind: "pipe", id: 10, version: 3 });
    const [lng = 0, lat = 0] = snap?.position ?? [];
    const { x, y } = view.project(lng, lat);
    expect(x).toBeCloseTo(60, 3);
    expect(y).toBeCloseTo(100, 3);
  });

  it("does not snap to a Pipe more than 10 px away", () => {
    expect(index.snap({ x: 60, y: 111 }, view, DRAW)).toBeNull();
  });

  it("prefers a Node to the Pipe it ends", () => {
    expect(index.snap({ x: 195, y: 103 }, view, DRAW)?.target).toEqual({ kind: "node", id: 2 });
  });

  it("never snaps to a Valve that already has 2 Pipes, but to the Pipe through it", () => {
    const snap = index.snap({ x: 302, y: 302 }, view, DRAW);

    expect(snap?.target).toEqual({ kind: "pipe", id: 11, version: 1 });
  });

  it("snaps only to Pipes when Nodes are not wanted (Place Node on Pipe)", () => {
    const snap = index.snap({ x: 3, y: 102 }, view, { tolerance: 10, nodes: false });

    expect(snap?.target).toEqual({ kind: "pipe", id: 10, version: 3 });
  });

  it("rounds positions to 9 decimals, the precision terra-draw accepts", () => {
    const [lng = 0, lat = 0] = index.snap({ x: 61.234567, y: 104 }, view, DRAW)?.position ?? [];

    expect(Number(lng.toFixed(9))).toBe(lng);
    expect(Number(lat.toFixed(9))).toBe(lat);
  });

  it("an empty index never snaps", () => {
    expect(new SnapIndex([], []).snap({ x: 0, y: 0 }, view, DRAW)).toBeNull();
  });
});
