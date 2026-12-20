import { describe, expect, it } from "vitest";
import type { ChangeSet, NodeFeature, PipeFeature } from "../api/client";
import { EditData } from "./editData";

function pipe(id: number, version: number, coordinates: number[][]): PipeFeature {
  const properties = { id, version, asset_code: `PIP-${String(id)}`, pipe_class: "Distribution" };
  return {
    type: "Feature",
    id,
    geometry: { type: "LineString", coordinates },
    properties: { ...properties, start_node_id: 1, end_node_id: 2 },
  };
}

function node(id: number, coordinates: number[], full = false): NodeFeature {
  const properties = {
    id,
    version: 1,
    asset_code: `JCT-${String(id)}`,
    node_type: "Junction",
    full,
  };
  return { type: "Feature", id, geometry: { type: "Point", coordinates }, properties };
}

const empty = { pipes: [], nodes: [], customers: [] };
const view = {
  project: (lng: number, lat: number) => ({ x: lng * 1e5, y: -lat * 1e5 }),
  unproject: (x: number, y: number) => ({ lng: x / 1e5, lat: -y / 1e5 }),
};

const changeSet: ChangeSet = {
  created: {
    ...empty,
    nodes: [node(5, [0.001, 0])],
    pipes: [
      pipe(12, 1, [
        [0, 0],
        [0.001, 0],
      ]),
    ],
  },
  updated: {
    ...empty,
    pipes: [
      pipe(10, 2, [
        [0.001, 0],
        [0.002, 0],
      ]),
    ],
  },
  deleted: { ...empty, pipes: [11] },
  feature: { layer: "nodes", id: 5 },
};

describe("EditData", () => {
  it("applies a change set: created and updated features replace, deleted ones go", () => {
    const data = new EditData(
      [
        pipe(10, 1, [
          [0, 0],
          [0.002, 0],
        ]),
        pipe(11, 1, [
          [0, 0.001],
          [0.002, 0.001],
        ]),
      ],
      [node(1, [0, 0])],
    );
    const next = data.apply(changeSet);

    expect(next.pipeIds()).toEqual([10, 12]);
    expect(next.nodeIds()).toEqual([1, 5]);
    const snap = next.index().snap({ x: 50, y: 0 }, view, { tolerance: 10, nodes: false });
    expect(snap?.target).toEqual({ kind: "pipe", id: 12, version: 1 });
    expect(
      next.index().snap({ x: 150, y: 0 }, view, { tolerance: 10, nodes: false })?.target,
    ).toEqual({
      kind: "pipe",
      id: 10,
      version: 2,
    });
  });

  it("leaves full Nodes out of the snapping index", () => {
    const data = new EditData([], [node(1, [0, 0], true)]);

    expect(data.index().snap({ x: 0, y: 0 }, view, { tolerance: 10, nodes: true })).toBeNull();
  });
});
