import { useState } from "react";
import type { SearchResult } from "../api/client";
import { closeTab, EMPTY_DOCK, openTab, type DockState, type FeatureTarget } from "../dock/dock";
import type { MapFocus } from "../map/focus";
import type { Selection } from "../map/selection";
import type { LatLon } from "./coordinates";
import { fetchSearch, RESULTS_TAB_ROWS } from "./fetchSearch";
import { searchResultsTab, searchTarget } from "./searchTab";

/**
 * What the search box and the results dock do to the map: picking a result (or a dock row)
 * zooms to it and selects it, Enter opens the Search results tab, a typed position gets a
 * marker. `select` sets the map's selection.
 */
export function useSearchResults(select: (selection: Selection | null) => void) {
  const [focus, setFocus] = useState<MapFocus | null>(null);
  const [dock, setDock] = useState<DockState>(EMPTY_DOCK);

  function goTo(target: FeatureTarget) {
    setFocus({ kind: "bounds", bbox: target.bbox });
    select(target.selection);
  }

  return {
    focus,
    dock,
    setDock,
    goTo,
    closeTab: (id: string) => {
      setDock((current) => closeTab(current, id));
    },
    /** The search box's callbacks. */
    searchBox: {
      onPick: (result: SearchResult) => {
        goTo(searchTarget(result));
      },
      onPosition: ({ lat, lon }: LatLon) => {
        setFocus({ kind: "point", lat, lon });
      },
      onEnter: (q: string) => {
        void fetchSearch(q, RESULTS_TAB_ROWS).then((results) => {
          if (results) setDock((current) => openTab(current, searchResultsTab(results)));
        });
      },
    },
  };
}
