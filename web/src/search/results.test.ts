import { describe, expect, it } from "vitest";
import type { SearchResult } from "../api/client";
import { groupResults } from "./results";

function hit(layer: SearchResult["layer"], code: string): SearchResult {
  return { layer, id: code.length, code, label: null, matched: "x", matched_value: code, bbox: [] };
}

describe("groupResults", () => {
  it("groups the dropdown by type: Customer, Pipe, Node, Zone, keeping the order within", () => {
    const results = [
      hit("zones", "ZN-01"),
      hit("nodes", "VLV-000001"),
      hit("customers", "KRW-01-000002"),
      hit("customers", "KRW-01-000001"),
      hit("nodes", "JNC-000001"),
    ];

    expect(
      groupResults(results).map(({ layer, results: r }) => [layer, r.map((x) => x.code)]),
    ).toEqual([
      ["customers", ["KRW-01-000002", "KRW-01-000001"]],
      ["nodes", ["VLV-000001", "JNC-000001"]],
      ["zones", ["ZN-01"]],
    ]);
  });
});
