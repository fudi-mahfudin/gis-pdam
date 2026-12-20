import type { SearchResult } from "../api/client";
import type { DockTab, FeatureTarget } from "../dock/dock";
import { strings } from "../strings";

/** Where picking `result` goes: zoom to its extent and select it. */
export function searchTarget(result: SearchResult): FeatureTarget {
  return { selection: { layer: result.layer, id: result.id }, bbox: result.bbox };
}

/** The *Search results (n)* dock tab (ui.md § Search). */
export function searchResultsTab(results: readonly SearchResult[]): DockTab {
  return {
    id: "search",
    title: strings.search.resultsTab(results.length),
    columns: strings.search.columns,
    rows: results.map((result) => ({
      key: `${result.layer}/${String(result.id)}`,
      cells: [
        strings.search.types[result.layer],
        result.code,
        result.label ?? "",
        strings.search.keys[result.matched] ?? result.matched,
        result.matched_value,
      ],
      target: searchTarget(result),
    })),
  };
}
