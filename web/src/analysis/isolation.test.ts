import { describe, expect, it } from "vitest";
import type { IsolationResult } from "../api/client";
import { isolationCounts, isolationHighlight, pipeRows, valveChips, withFailed } from "./isolation";

const valve = (id: number, code: string) => ({
  id,
  asset_code: code,
  valve_kind: "Gate",
  diameter_mm: null,
  lon: 106.6,
  lat: -6.18,
});
const pipe = (id: number, code: string) => ({
  id,
  asset_code: code,
  pipe_class: "Distribution",
  distribution_order: "Tertiary",
  nominal_diameter_mm: 100,
  material: "PVC",
  customer_count: 2,
  bbox: [106.6, -6.19, 106.61, -6.18],
});
const customer = (id: number, nomor: string) => ({
  id,
  nomor_sambungan: nomor,
  name: null,
  address: null,
  golongan_tarif: "R2",
  customer_status: "Active",
  pipe: { id: 10, asset_code: "PIP-000010" },
  lon: 106.6,
  lat: -6.18,
});

const result: IsolationResult = {
  pipe_id: 10,
  failed_valves: [valve(3, "VLV-000003")],
  valves: [valve(1, "VLV-000001"), valve(4, "VLV-000004")],
  isolated_pipes: [pipe(10, "PIP-000010"), pipe(11, "PIP-000011")],
  unsupplied_pipes: [pipe(12, "PIP-000012")],
  customers: [customer(7, "KRW-01-000007")],
};

describe("isolationCounts", () => {
  it("counts Valves to close, Pipes isolated, Pipes losing supply and Customers affected", () => {
    expect(isolationCounts(result)).toEqual({
      valves: 2,
      isolatedPipes: 2,
      unsuppliedPipes: 1,
      customers: 1,
    });
  });
});

describe("valveChips", () => {
  it("lists the Valves to close and the failed ones (ticked), in Asset Code order", () => {
    expect(valveChips(result, [3]).map(({ valve, failed }) => [valve.asset_code, failed])).toEqual([
      ["VLV-000001", false],
      ["VLV-000003", true],
      ["VLV-000004", false],
    ]);
  });

  it("shows a tick at once, before the recomputed result arrives", () => {
    expect(valveChips(result, [1, 3]).map(({ failed }) => failed)).toEqual([true, true, false]);
  });
});

describe("withFailed", () => {
  it("ticks and unticks a Valve", () => {
    expect(withFailed([3], 1, true)).toEqual([1, 3]);
    expect(withFailed([1, 3], 3, false)).toEqual([1]);
    expect(withFailed([1], 1, true)).toEqual([1]);
  });
});

describe("pipeRows", () => {
  it("lists isolated Pipes, then the Pipes that lose supply, with their effect", () => {
    expect(pipeRows(result).map(({ pipe, effect }) => [pipe.id, effect])).toEqual([
      [10, "isolated"],
      [11, "isolated"],
      [12, "unsupplied"],
    ]);
  });
});

describe("isolationHighlight", () => {
  it("gives the ids each map highlight draws", () => {
    expect(isolationHighlight(result)).toEqual({
      isolatedPipes: [10, 11],
      unsuppliedPipes: [12],
      valves: [1, 4],
      failedValves: [3],
      customers: [7],
      tracePipes: [],
      traceNodes: [],
    });
  });
});
