import type { TracedFeature, TraceResult } from "../api/client";
import type { Direction } from "./trace";

/** The trace the user asked for; `seq` tells a stale answer from the latest one. */
export interface TraceRequest {
  feature: TracedFeature;
  direction: Direction;
  seq: number;
}

export interface TraceState {
  request: TraceRequest | null;
  result: TraceResult | null;
  failed: boolean;
  /** Show "Analysis cleared because the network changed". */
  toast: boolean;
  seq: number;
  /** Counts the traces asked for, so each new one opens its dock tab. */
  traces: number;
}

export type TraceAction =
  | { type: "trace"; feature: TracedFeature; direction: Direction }
  | { type: "loaded"; seq: number; result: TraceResult | null }
  | { type: "clear" }
  | { type: "networkChanged" }
  | { type: "dismissToast" };

export const initialTrace: TraceState = {
  request: null,
  result: null,
  failed: false,
  toast: false,
  seq: 0,
  traces: 0,
};

/** Trace Upstream / Downstream in the UI: one trace at a time. */
export function traceReducer(state: TraceState, action: TraceAction): TraceState {
  switch (action.type) {
    case "trace": {
      const seq = state.seq + 1;
      const { feature, direction } = action;
      return {
        ...state,
        request: { feature, direction, seq },
        result: null,
        failed: false,
        toast: false,
        seq,
        traces: state.traces + 1,
      };
    }
    case "loaded":
      if (action.seq !== state.request?.seq) return state;
      return { ...state, result: action.result, failed: action.result === null };
    case "clear":
      return { ...initialTrace, seq: state.seq, traces: state.traces };
    case "networkChanged":
      if (!state.request) return state;
      return { ...initialTrace, seq: state.seq, traces: state.traces, toast: true };
    case "dismissToast":
      return { ...state, toast: false };
  }
}
