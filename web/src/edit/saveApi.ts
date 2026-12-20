import { api, type NewHydrant, type NodeChanges, type PipeChanges } from "../api/client";
import type { Changes } from "../feature/editFields";
import type { FeatureDetail } from "../feature/form";
import { outcome, type WriteResult } from "./editApi";

type LngLat = [number, number];

/** A feature as the editor saw it: what a save or delete must name (rule 11). */
export interface Seen {
  id: number;
  version: number;
}

/** Intent: save this Pipe's changed attributes and/or its new line (endpoints unchanged). */
export async function updatePipe(
  pipe: Seen,
  change: { attributes?: PipeChanges; coordinates?: LngLat[] },
): Promise<WriteResult> {
  const { attributes, coordinates } = change;
  const { data, error } = await api.PATCH("/api/pipes/{feature_id}", {
    params: { path: { feature_id: pipe.id } },
    body: {
      version: pipe.version,
      attributes: attributes ?? null,
      geometry: coordinates ? { type: "LineString", coordinates } : null,
    },
  });
  return outcome(data, error);
}

/** Intent: save this Node's changed attributes and/or move it to `point` (its Pipes follow). */
export async function updateNode(
  node: Seen,
  change: { attributes?: NodeChanges; point?: LngLat },
): Promise<WriteResult> {
  const { data, error } = await api.PATCH("/api/nodes/{feature_id}", {
    params: { path: { feature_id: node.id } },
    body: {
      version: node.version,
      attributes: change.attributes ?? null,
      point: change.point ?? null,
    },
  });
  return outcome(data, error);
}

/** Intent: delete this Pipe or Node; `db/` merges, replaces or rejects (rules 5, 6, 10). */
export async function deleteFeature(layer: "pipes" | "nodes", seen: Seen): Promise<WriteResult> {
  const params = { params: { path: { feature_id: seen.id }, query: { version: seen.version } } };
  const { data, error } =
    layer === "pipes"
      ? await api.DELETE("/api/pipes/{feature_id}", params)
      : await api.DELETE("/api/nodes/{feature_id}", params);
  return outcome(data, error);
}

/** Intent: replace this dead-end Junction with a Hydrant (no split). */
export async function placeHydrant(junction: Seen, node: NewHydrant): Promise<WriteResult> {
  const { data, error } = await api.POST("/api/nodes/{feature_id}/place-hydrant", {
    params: { path: { feature_id: junction.id } },
    body: { version: junction.version, node },
  });
  return outcome(data, error);
}

/** Intent: save the form's changed attributes of the selected Pipe or Node. */
export function saveFeature(detail: FeatureDetail, changes: Changes): Promise<WriteResult> {
  const seen = { id: detail.feature.id, version: detail.feature.version };
  return detail.layer === "pipes"
    ? updatePipe(seen, { attributes: changes })
    : updateNode(seen, { attributes: changes });
}
