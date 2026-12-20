import { api, type HistoryEntry } from "../api/client";
import type { Selection } from "../map/selection";
import type { FeatureDetail } from "./form";

/** The selected feature with its derived values (name and address are fetched, not tiled). */
export async function fetchFeature({ layer, id }: Selection): Promise<FeatureDetail | null> {
  const params = { params: { path: { feature_id: id } } };
  switch (layer) {
    case "pipes": {
      const { data } = await api.GET("/api/pipes/{feature_id}", params);
      return data ? { layer, feature: data } : null;
    }
    case "nodes": {
      const { data } = await api.GET("/api/nodes/{feature_id}", params);
      return data ? { layer, feature: data } : null;
    }
    case "customers": {
      const { data } = await api.GET("/api/customers/{feature_id}", params);
      return data ? { layer, feature: data } : null;
    }
    case "zones": {
      const { data } = await api.GET("/api/zones/{feature_id}", params);
      return data ? { layer, feature: data } : null;
    }
  }
}

/** The Edit History of the selected feature, newest first. */
export async function fetchHistory({ layer, id }: Selection): Promise<HistoryEntry[] | null> {
  const { data } = await api.GET("/api/{layer}/{feature_id}/history", {
    params: { path: { layer, feature_id: id } },
  });
  return data ?? null;
}
