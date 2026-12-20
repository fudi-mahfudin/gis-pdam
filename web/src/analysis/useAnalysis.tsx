import { useCallback, useLayoutEffect, useRef, useState, type Dispatch } from "react";
import type { TraceResult } from "../api/client";
import type { Dock } from "../dock/ResultsDock";
import type { MapFocus } from "../map/focus";
import type { Selection } from "../map/selection";
import { AnalysisActions } from "./AnalysisActions";
import { ClearedToast } from "./ClearedToast";
import { isolationHighlight } from "./isolation";
import { ISOLATION_TABS, isolationTabs, type ZoomTo } from "./IsolationTabs";
import type { IsolationAction, IsolationState } from "./state";
import { traceHighlight } from "./trace";
import type { TraceAction } from "./traceState";
import { TRACE_TAB, traceTab } from "./TraceTab";
import { useIsolation } from "./useIsolation";
import { useTrace } from "./useTrace";

/**
 * Keeps the isolation tabs in the dock: a new break opens Summary & Valves; a recomputed one (a
 * Valve ticked) updates the tabs in place, so the user stays on the tab they read. A layout
 * effect, so a tick shows in the same frame as the click.
 */
function useIsolationTabs(
  state: IsolationState,
  dispatch: Dispatch<IsolationAction>,
  zoomTo: ZoomTo,
  dock: Dock,
) {
  const opened = useRef(0);
  const { result, request, breaks } = state;
  useLayoutEffect(() => {
    if (!result) {
      for (const id of ISOLATION_TABS) dock.close(id);
      return;
    }
    const [summary, ...rest] = isolationTabs(state, dispatch, zoomTo);
    if (summary && opened.current !== breaks) dock.open(summary);
    else if (summary) dock.put(summary);
    for (const tab of rest) dock.put(tab);
    opened.current = breaks;
    // Runs per result and per tick: `dock` and `state` are new objects on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the result and request
  }, [result, request]);
}

/** Keeps the trace tab in the dock: each trace result opens its Pipes tab. */
function useTraceTab(
  result: TraceResult | null,
  dispatch: Dispatch<TraceAction>,
  zoomTo: ZoomTo,
  dock: Dock,
) {
  useLayoutEffect(() => {
    if (result) dock.open(traceTab(result, dispatch, zoomTo));
    else dock.close(TRACE_TAB);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the result
  }, [result]);
}

/**
 * The analysis results of the screen (Valve Isolation or a trace, one at a time): their tabs in
 * the results dock, the map highlights, the zoom a dock row asks for, the Feature section
 * actions and the "cleared" toast. `onSelect` selects a clicked row.
 */
export function useAnalysis(onSelect: (selection: Selection) => void, dock: Dock) {
  const isolation = useIsolation();
  const trace = useTrace();
  const [focus, setFocus] = useState<MapFocus | null>(null);
  const zoomTo = useCallback(
    (selection: Selection, target: MapFocus) => {
      onSelect(selection);
      // A new object each time, so a second click on the same row zooms again.
      setFocus({ ...target });
    },
    [onSelect],
  );
  const { dispatch: isolationDispatch } = isolation;
  const { dispatch: traceDispatch } = trace;
  const dismissToast = useCallback(() => {
    isolationDispatch({ type: "dismissToast" });
    traceDispatch({ type: "dismissToast" });
  }, [isolationDispatch, traceDispatch]);
  useIsolationTabs(isolation.state, isolationDispatch, zoomTo, dock);
  useTraceTab(trace.state.result, traceDispatch, zoomTo, dock);

  const isolated = isolation.state.result;
  const traced = trace.state.result;
  return {
    highlight: isolated ? isolationHighlight(isolated) : traced ? traceHighlight(traced) : null,
    focus,
    actions: (selection: Selection | null) =>
      selection && (
        <AnalysisActions
          selection={selection}
          running={isolation.state.request !== null && isolated === null && !isolation.state.failed}
          failed={isolation.state.failed}
          onIsolate={(pipeId) => {
            traceDispatch({ type: "clear" });
            isolationDispatch({ type: "isolate", pipeId });
          }}
          tracing={trace.state.request !== null && traced === null && !trace.state.failed}
          traceFailed={trace.state.failed}
          onTrace={(feature, direction) => {
            isolationDispatch({ type: "clear" });
            traceDispatch({ type: "trace", feature, direction });
          }}
        />
      ),
    toast: (isolation.state.toast || trace.state.toast) && (
      <ClearedToast onDismiss={dismissToast} />
    ),
  };
}
