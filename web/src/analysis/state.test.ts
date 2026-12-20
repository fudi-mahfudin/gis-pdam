import { describe, expect, it, vi } from "vitest";
import type { IsolationResult } from "../api/client";
import { networkChanged, onNetworkChanged } from "./networkChanges";
import { initialIsolation, isolationReducer } from "./state";

const result = (pipe: number): IsolationResult => ({
  pipe_id: pipe,
  failed_valves: [],
  valves: [],
  isolated_pipes: [],
  unsupplied_pipes: [],
  customers: [],
});

describe("isolationReducer", () => {
  it("isolates a Pipe with no failed Valves and keeps the answer to the latest request", () => {
    let state = isolationReducer(initialIsolation, { type: "isolate", pipeId: 10 });
    expect(state.request).toEqual({ pipeId: 10, failedValveIds: [], seq: 1 });

    state = isolationReducer(state, { type: "toggle", valveId: 4, failed: true });
    expect(state.request).toEqual({ pipeId: 10, failedValveIds: [4], seq: 2 });

    const stale = isolationReducer(state, { type: "loaded", seq: 1, result: result(10) });
    expect(stale.result).toBeNull();
    const latest = isolationReducer(state, { type: "loaded", seq: 2, result: result(10) });
    expect(latest.result?.pipe_id).toBe(10);
  });

  it("a new break starts again with no failed Valves", () => {
    let state = isolationReducer(initialIsolation, { type: "isolate", pipeId: 10 });
    state = isolationReducer(state, { type: "toggle", valveId: 4, failed: true });
    state = isolationReducer(state, { type: "isolate", pipeId: 11 });

    expect(state.request?.failedValveIds).toEqual([]);
  });

  it("an own write to the network clears the result and says so; Clear does not", () => {
    let state = isolationReducer(initialIsolation, { type: "isolate", pipeId: 10 });
    state = isolationReducer(state, { type: "loaded", seq: 1, result: result(10) });

    const changed = isolationReducer(state, { type: "networkChanged" });
    expect(changed.request).toBeNull();
    expect(changed.result).toBeNull();
    expect(changed.toast).toBe(true);

    const cleared = isolationReducer(state, { type: "clear" });
    expect(cleared.result).toBeNull();
    expect(cleared.toast).toBe(false);
    expect(isolationReducer(initialIsolation, { type: "networkChanged" }).toast).toBe(false);
  });
});

describe("networkChanged", () => {
  it("tells every listener until it unsubscribes", () => {
    const listener = vi.fn();
    const unsubscribe = onNetworkChanged(listener);

    networkChanged();
    unsubscribe();
    networkChanged();

    expect(listener).toHaveBeenCalledTimes(1);
  });
});
