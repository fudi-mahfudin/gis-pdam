import { describe, expect, it } from "vitest";
import type { TraceResult } from "../api/client";
import { initialTrace, traceReducer } from "./traceState";

const result = (id: number): TraceResult => ({
  feature: { layer: "pipes", id },
  direction: "upstream",
  pipes: [],
  nodes: [],
});

describe("traceReducer", () => {
  it("traces a feature and keeps the answer to the latest request", () => {
    let state = traceReducer(initialTrace, {
      type: "trace",
      feature: { layer: "pipes", id: 10 },
      direction: "upstream",
    });
    state = traceReducer(state, {
      type: "trace",
      feature: { layer: "nodes", id: 3 },
      direction: "downstream",
    });
    expect(state.request).toEqual({
      feature: { layer: "nodes", id: 3 },
      direction: "downstream",
      seq: 2,
    });

    expect(traceReducer(state, { type: "loaded", seq: 1, result: result(10) }).result).toBeNull();
    const latest = traceReducer(state, { type: "loaded", seq: 2, result: result(3) });
    expect(latest.result?.feature.id).toBe(3);
    expect(latest.traces).toBe(2);
  });

  it("a failed request says so", () => {
    const state = traceReducer(initialTrace, {
      type: "trace",
      feature: { layer: "pipes", id: 10 },
      direction: "upstream",
    });
    expect(traceReducer(state, { type: "loaded", seq: 1, result: null }).failed).toBe(true);
  });

  it("an own write to the network clears the result and says so; Clear does not", () => {
    let state = traceReducer(initialTrace, {
      type: "trace",
      feature: { layer: "pipes", id: 10 },
      direction: "upstream",
    });
    state = traceReducer(state, { type: "loaded", seq: 1, result: result(10) });

    const changed = traceReducer(state, { type: "networkChanged" });
    expect([changed.request, changed.result, changed.toast]).toEqual([null, null, true]);

    const cleared = traceReducer(state, { type: "clear" });
    expect([cleared.request, cleared.result, cleared.toast]).toEqual([null, null, false]);
    expect(traceReducer(initialTrace, { type: "networkChanged" }).toast).toBe(false);
  });
});
