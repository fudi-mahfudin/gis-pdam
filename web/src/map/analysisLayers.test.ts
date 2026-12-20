import { describe, expect, it } from "vitest";
import { analysisFilters, analysisLayers } from "./analysisLayers";

describe("analysisFilters", () => {
  it("draws each highlight on exactly its features", () => {
    const filters = analysisFilters({
      isolatedPipes: [10, 11],
      unsuppliedPipes: [12],
      valves: [1],
      failedValves: [3],
      customers: [7],
    });

    expect(filters["analysis-isolated-pipes"]).toEqual(["in", ["id"], ["literal", [10, 11]]]);
    expect(filters["analysis-unsupplied-pipes"]).toEqual(["in", ["id"], ["literal", [12]]]);
    expect(filters["analysis-valves"]).toEqual(["in", ["id"], ["literal", [1]]]);
    expect(filters["analysis-failed-valves"]).toEqual(["in", ["id"], ["literal", [3]]]);
    expect(filters["analysis-customers"]).toEqual(["in", ["id"], ["literal", [7]]]);
  });

  it("draws nothing without a result", () => {
    const filters = analysisFilters(null);

    expect(Object.keys(filters).sort()).toEqual(
      analysisLayers()
        .map(({ id }) => id)
        .sort(),
    );
    for (const filter of Object.values(filters))
      expect(filter).toEqual(["in", ["id"], ["literal", []]]);
  });
});
