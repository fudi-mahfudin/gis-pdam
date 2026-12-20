import { useEffect, useReducer } from "react";
import { api, type IsolationResult } from "../api/client";
import { onNetworkChanged } from "./networkChanges";
import { initialIsolation, isolationReducer, type IsolationRequest } from "./state";

async function isolate({
  pipeId,
  failedValveIds,
}: IsolationRequest): Promise<IsolationResult | null> {
  const { data } = await api.POST("/api/analysis/isolation", {
    body: { pipe_id: pipeId, failed_valve_ids: failedValveIds },
  });
  return data ?? null;
}

/**
 * Valve Isolation state for the screen: `dispatch({type: "isolate", pipeId})` runs it, ticking a
 * Valve chip reruns it, and any write by this user to the network clears it with a toast.
 */
export function useIsolation() {
  const [state, dispatch] = useReducer(isolationReducer, initialIsolation);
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
    isolate(request).then(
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
