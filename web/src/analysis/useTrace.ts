import { useEffect, useReducer } from "react";
import { api, type TraceResult } from "../api/client";
import { onNetworkChanged } from "./networkChanges";
import { initialTrace, traceReducer, type TraceRequest } from "./traceState";

async function trace({ feature, direction }: TraceRequest): Promise<TraceResult | null> {
  const { data } = await api.POST("/api/analysis/trace", { body: { feature, direction } });
  return data ?? null;
}

/**
 * Trace state for the screen: `dispatch({type: "trace", feature, direction})` runs it, and any
 * write by this user to the network clears it with a toast.
 */
export function useTrace() {
  const [state, dispatch] = useReducer(traceReducer, initialTrace);
  useEffect(
    () =>
      onNetworkChanged(() => {
        dispatch({ type: "networkChanged" });
      }),
    [],
  );
  const { request } = state;
  useEffect(() => {
    if (!request) return;
    const { seq } = request;
    trace(request).then(
      (result) => {
        dispatch({ type: "loaded", seq, result });
      },
      () => {
        dispatch({ type: "loaded", seq, result: null });
      },
    );
  }, [request]);
  return { state, dispatch };
}
