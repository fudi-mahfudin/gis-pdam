import { describe, expect, it } from "vitest";
import type { ChangeSet, CustomerFeature, NodeFeature, PipeFeature } from "../api/client";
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

function customer(id: number, version: number, coordinates: number[]): CustomerFeature {
  const properties = { id, version, pipe_id: 10 };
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
      [],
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
    const data = new EditData([], [node(1, [0, 0], true)], []);

    expect(data.index().snap({ x: 0, y: 0 }, view, { tolerance: 10, nodes: true })).toBeNull();
  });
});

describe("EditData's Customers", () => {
  it("keeps Customers current: a moved one is picked with its new version, a deleted one not", () => {
    const data = new EditData([], [], [customer(20, 1, [0.001, 0]), customer(21, 1, [0.002, 0])]);
    const next = data.apply({
      created: empty,
      updated: { ...empty, customers: [customer(20, 2, [0.0015, 0])] },
      deleted: { ...empty, customers: [21] },
      feature: { layer: "customers", id: 20 },
    });

    const pick = (x: number) => next.hit({ x, y: 0 }, view, { tolerance: 10, vertices: true });
    expect(pick(150)).toMatchObject({ kind: "customer", id: 20, version: 2 });
    expect(pick(200)).toBeNull();
  });

  it("finds the Pipe under a click for Pick on map, with its Asset Code", () => {
    const line = [
      [0, 0],
      [0.002, 0],
    ];
    const data = new EditData([pipe(10, 3, line)], [node(1, [0, 0])], []);

    expect(data.pipeAt({ x: 100, y: 4 }, view, 10)).toEqual({ id: 10, asset_code: "PIP-10" });
    expect(data.pipeAt({ x: 100, y: 40 }, view, 10)).toBeNull();
  });
});
