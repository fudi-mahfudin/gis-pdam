import {
  api,
  type AnalysisCustomer,
  type CustomerChanges,
  type MovedAndRetried,
  type NearestPipe,
  type PipeChanges,
} from "../api/client";
import { outcome, type WriteResult } from "./editApi";
import { rejectionOf, type Rejection } from "./rejection";
import type { Seen } from "./saveApi";

type LngLat = [number, number];

/** The operation a PIPE_HAS_CUSTOMERS / PIPE_HAS_ACTIVE_CUSTOMERS rejection retries once the
 * Pipe's Customers have moved (ui.md § Rejection banner). */
export type Retry =
  | { operation: "deletePipe"; version: number }
  | { operation: "updatePipe"; version: number; attributes: PipeChanges };

/** Intent: add a Customer at its meter `point`. */
export async function createCustomer(
  attributes: CustomerChanges,
  point: LngLat,
): Promise<WriteResult> {
  const { data, error } = await api.POST("/api/customers", { body: { attributes, point } });
  return outcome(data, error);
}

/** Intent: save this Customer's changed attributes (`pipe_id`: Reassign) and/or move it. */
export async function updateCustomer(
  customer: Seen,
  change: { attributes?: CustomerChanges; point?: LngLat },
): Promise<WriteResult> {
  const { data, error } = await api.PATCH("/api/customers/{feature_id}", {
    params: { path: { feature_id: customer.id } },
    body: {
      version: customer.version,
      attributes: change.attributes ?? null,
      point: change.point ?? null,
    },
  });
  return outcome(data, error);
}

/** The eligible Pipe nearest `point` (Distribution or Service, In Service), or null. */
export async function nearestPipe([lon, lat]: LngLat): Promise<NearestPipe | null> {
  const { data } = await api.GET("/api/customers/nearest-pipe", {
    params: { query: { lon, lat } },
  });
  return data ?? null;
}

/** Every Customer on Pipe `pipeId` (the *Show Customers* tab), or null if it failed. */
export async function pipeCustomers(pipeId: number): Promise<AnalysisCustomer[] | null> {
  const { data } = await api.GET("/api/pipes/{feature_id}/customers", {
    params: { path: { feature_id: pipeId } },
  });
  return data ?? null;
}

/** Intent: move every Customer on Pipe `pipeId` to the nearest eligible Pipe and `retry`. */
export async function moveToNearest(
  pipeId: number,
  retry: Retry,
): Promise<{ moved: MovedAndRetried } | { rejection: Rejection }> {
  const { data, error } = await api.POST("/api/customers/move-to-nearest", {
    body: { pipe_id: pipeId, retry },
  });
  if (data) return { moved: data };
  return {
    rejection: rejectionOf(error) ?? {
      rule: "ERROR",
      message: JSON.stringify(error),
      featureIds: [],
    },
  };
}
