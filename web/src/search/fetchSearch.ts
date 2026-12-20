import { api, type SearchResult } from "../api/client";

/** Rows in the dropdown, and the cap of the Search results tab (ui.md § Search). */
export const DROPDOWN_ROWS = 10;
export const RESULTS_TAB_ROWS = 500;

/** `GET /api/search`: the best `limit` matches of `q`, or null if the request failed. */
export async function fetchSearch(q: string, limit: number): Promise<SearchResult[] | null> {
  const { data } = await api.GET("/api/search", { params: { query: { q, limit } } });
  return data ?? null;
}
