import { useState } from "react";
import type { SearchResult } from "../api/client";
import type { DockTab } from "../dock/ResultsDock";
import type { MapFocus } from "../map/focus";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import type { LatLon } from "./coordinates";
import { fetchSearch, RESULTS_TAB_ROWS } from "./fetchSearch";
import { SearchResultsTable } from "./SearchResultsTable";

/**
 * What the search box does to the map: picking a result (or a row of the Search results tab)
 * zooms to it and `select`s it, Enter opens the tab with `openTab`, and a typed position gets
 * a marker. `focus` is where the map should go next, and `goTo` zooms to any feature.
 */
export function useSearchResults(
  select: (selection: Selection | null) => void,
  openTab: (tab: DockTab) => void,
) {
  const [focus, setFocus] = useState<MapFocus | null>(null);

  function goTo(result: Pick<SearchResult, "layer" | "id" | "bbox">) {
    setFocus({ kind: "bounds", bbox: result.bbox });
    select({ layer: result.layer, id: result.id });
  }

  return {
    focus,
    /** Zoom to a feature and select it (also a Validation row's click). */
    goTo,
    /** The search box's callbacks. */
    searchBox: {
      onPick: goTo,
      onPosition: ({ lat, lon }: LatLon) => {
        setFocus({ kind: "point", lat, lon });
      },
      onEnter: (q: string) => {
        void fetchSearch(q, RESULTS_TAB_ROWS).then((results) => {
          if (!results) return;
          // One Search results tab: the next Enter replaces it (ui.md § Search).
          openTab({
            id: "search",
            title: strings.search.resultsTab(results.length),
            exportTable: { table: "search", q },
            content: <SearchResultsTable results={results} onRowClick={goTo} />,
          });
        });
      },
    },
  };
}
