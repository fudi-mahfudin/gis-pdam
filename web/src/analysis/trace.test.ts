import { describe, expect, it } from "vitest";
import type { TraceResult } from "../api/client";
import { traceHighlight, traceRows } from "./trace";

const pipe = (id: number, code: string) => ({
  id,
  asset_code: code,
  pipe_class: "Distribution",
  distribution_order: "Tertiary",
  nominal_diameter_mm: 100,
  material: "PVC",
  customer_count: 0,
  bbox: [106.6, -6.19, 106.61, -6.18],
});
const node = (id: number, code: string, type: string) => ({
  id,
  asset_code: code,
  node_type: type,
  lon: 106.6,
  lat: -6.18,
});

const upstream: TraceResult = {
  feature: { layer: "nodes", id: 5 },
  direction: "upstream",
  pipes: [pipe(20, "PIP-000020"), pipe(21, "PIP-000021")],
  nodes: [
    node(1, "SRC-000001", "Source"),
    node(2, "RSV-000001", "Reservoir"),
    node(5, "HYD-1", "Hydrant"),
  ],
};

describe("traceRows", () => {
  it("lists every Pipe with the direction as its effect", () => {
    expect(traceRows(upstream).map(({ pipe: p, effect }) => [p.id, effect])).toEqual([
      [20, "upstream"],
      [21, "upstream"],
    ]);
    expect(traceRows({ ...upstream, direction: "downstream" })[0]?.effect).toBe("downstream");
  });
});

describe("traceHighlight", () => {
  it("draws the traced Pipes and Nodes and nothing of an isolation", () => {
    expect(traceHighlight(upstream)).toEqual({
      isolatedPipes: [],
      unsuppliedPipes: [],
      valves: [],
      failedValves: [],
      customers: [],
      tracePipes: [20, 21],
      traceNodes: [1, 2, 5],
    });
  });
});
