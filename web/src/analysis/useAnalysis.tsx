import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { Dock } from "../dock/ResultsDock";
import type { MapFocus } from "../map/focus";
import type { Selection } from "../map/selection";
import { AnalysisActions } from "./AnalysisActions";
import { ClearedToast } from "./ClearedToast";
import { isolationHighlight } from "./isolation";
import { ISOLATION_TABS, isolationTabs } from "./IsolationTabs";
import { useIsolation } from "./useIsolation";

/**
 * The analysis results of the screen (Valve Isolation): its tabs in the results dock, the map
 * highlights, the zoom a dock row asks for, the Feature section actions and the "cleared" toast.
 * `onSelect` selects a clicked row.
 */
export function useAnalysis(onSelect: (selection: Selection) => void, dock: Dock) {
  const { state, dispatch } = useIsolation();
  const [focus, setFocus] = useState<MapFocus | null>(null);
  const zoomTo = useCallback(
    (selection: Selection, target: MapFocus) => {
      onSelect(selection);
      // A new object each time, so a second click on the same row zooms again.
      setFocus({ ...target });
    },
    [onSelect],
  );
  const dismissToast = useCallback(() => {
    dispatch({ type: "dismissToast" });
  }, [dispatch]);

  // A new break opens Summary & Valves; a recomputed one (a Valve ticked) updates the tabs in
  // place, so the user stays on the tab they read. A layout effect, so a tick shows in the same
  // frame as the click.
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

  return {
    highlight: result ? isolationHighlight(result) : null,
    focus,
    actions: (selection: Selection | null) =>
      selection && (
        <AnalysisActions
          selection={selection}
          running={request !== null && result === null && !state.failed}
          failed={state.failed}
          onIsolate={(pipeId) => {
            dispatch({ type: "isolate", pipeId });
          }}
        />
      ),
    toast: state.toast && <ClearedToast onDismiss={dismissToast} />,
  };
}
