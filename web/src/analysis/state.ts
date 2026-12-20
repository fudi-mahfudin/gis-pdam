import type { IsolationResult } from "../api/client";
import { withFailed } from "./isolation";

/** The isolation the user asked for; `seq` tells a stale answer from the latest one. */
export interface IsolationRequest {
  pipeId: number;
  failedValveIds: number[];
  seq: number;
}

export interface IsolationState {
  request: IsolationRequest | null;
  result: IsolationResult | null;
  failed: boolean;
  /** Show "Analysis cleared because the network changed". */
  toast: boolean;
  seq: number;
  /** Counts the breaks isolated, so a new one can open the results dock. */
  breaks: number;
}

export type IsolationAction =
  | { type: "isolate"; pipeId: number }
  | { type: "toggle"; valveId: number; failed: boolean }
  | { type: "loaded"; seq: number; result: IsolationResult | null }
  | { type: "clear" }
  | { type: "networkChanged" }
  | { type: "dismissToast" };

export const initialIsolation: IsolationState = {
  request: null,
  result: null,
  failed: false,
  toast: false,
  seq: 0,
  breaks: 0,
};

function ask(state: IsolationState, pipeId: number, failedValveIds: number[]): IsolationState {
  const seq = state.seq + 1;
  return { ...state, request: { pipeId, failedValveIds, seq }, failed: false, seq };
}

/** Valve Isolation in the UI: one break at a time, recomputed when a Valve chip is ticked. */
export function isolationReducer(state: IsolationState, action: IsolationAction): IsolationState {
  switch (action.type) {
    case "isolate":
      return {
        ...ask(state, action.pipeId, []),
        result: null,
        toast: false,
        breaks: state.breaks + 1,
      };
    case "toggle": {
      if (!state.request) return state;
      const failed = withFailed(state.request.failedValveIds, action.valveId, action.failed);
      return ask(state, state.request.pipeId, failed);
    }
    case "loaded":
      if (action.seq !== state.request?.seq) return state;
      return { ...state, result: action.result, failed: action.result === null };
    case "clear":
      return { ...initialIsolation, seq: state.seq, breaks: state.breaks };
    case "networkChanged":
      if (!state.request) return state;
      return { ...initialIsolation, seq: state.seq, breaks: state.breaks, toast: true };
    case "dismissToast":
      return { ...state, toast: false };
  }
}
