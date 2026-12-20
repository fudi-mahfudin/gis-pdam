import {
  api,
  type ChangeSet,
  type NewNode,
  type PipeAttributes,
  type PipeEnd,
} from "../api/client";
import type { DrawnPipe } from "./drawing";
import { EditData } from "./editData";
import { rejectionOf, type Rejection } from "./rejection";
import type { SnapTarget } from "./snapping";

/** A write's outcome: the change set, or the rejection with its rule code. */
export type WriteResult = { changeSet: ChangeSet } | { rejection: Rejection };

type LngLat = [number, number];

export function outcome(data: ChangeSet | undefined, error: unknown): WriteResult {
  if (data) return { changeSet: data };
  return {
    rejection: rejectionOf(error) ?? {
      rule: "ERROR",
      message: JSON.stringify(error),
      featureIds: [],
    },
  };
}

function pipeEnd(target: SnapTarget | null): PipeEnd {
  if (target?.kind === "node") return { node_id: target.id };
  if (target?.kind === "pipe") return { pipe_id: target.id, version: target.version };
  return {};
}

/** Intent: draw this Pipe; `db/` makes the tees and free-end Junctions. */
export async function createPipe(
  drawn: DrawnPipe,
  attributes: PipeAttributes,
): Promise<WriteResult> {
  const { data, error } = await api.POST("/api/pipes", {
    body: {
      attributes,
      geometry: { type: "LineString", coordinates: drawn.coordinates },
      start: pipeEnd(drawn.start),
      end: pipeEnd(drawn.end),
    },
  });
  return outcome(data, error);
}

/** Intent: place this Node on Pipe `target` at `point`; `db/` splits the Pipe. */
export async function insertNode(
  target: { id: number; version: number },
  point: LngLat,
  node: NewNode,
): Promise<WriteResult> {
  const { data, error } = await api.POST("/api/pipes/{pipe_id}/insert-node", {
    params: { path: { pipe_id: target.id } },
    body: { version: target.version, point, node },
  });
  return outcome(data, error);
}

/** The Pipes and Nodes in the lon/lat `bbox` (west, south, east, north), for snapping, and the
 * Customers there `withCustomers` (only where the map draws them), for Move and Delete. */
export async function loadEditData(
  bbox: readonly number[],
  withCustomers: boolean,
): Promise<EditData | null> {
  const query = { params: { query: { bbox: bbox.join(",") } } };
  const [pipes, nodes, customers] = await Promise.all([
    api.GET("/api/pipes", query),
    api.GET("/api/nodes", query),
    withCustomers ? api.GET("/api/customers", query) : null,
  ]);
  const customerFeatures = customers ? customers.data?.features : [];
  if (!pipes.data || !nodes.data || !customerFeatures) return null;
  return new EditData(pipes.data.features, nodes.data.features, customerFeatures);
}
