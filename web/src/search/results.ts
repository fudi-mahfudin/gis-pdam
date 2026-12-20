import type { Layer, SearchResult } from "../api/client";

/** The dropdown's type groups, in display order (ui.md § Search). */
const GROUP_ORDER: readonly Layer[] = ["customers", "pipes", "nodes", "zones"];

export interface ResultGroup {
  layer: Layer;
  results: SearchResult[];
}

/** Search results grouped by type (Customer / Pipe / Node / Zone), keeping their rank order. */
export function groupResults(results: readonly SearchResult[]): ResultGroup[] {
  return GROUP_ORDER.map((layer) => ({
    layer,
    results: results.filter((result) => result.layer === layer),
  })).filter((group) => group.results.length > 0);
}
