import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Session = components["schemas"]["Session"];
export type Role = components["schemas"]["Role"];
export type Layer = components["schemas"]["Layer"];
export type PipeDetail = components["schemas"]["PipeDetail"];
export type NodeDetail = components["schemas"]["NodeDetail"];
export type CustomerDetail = components["schemas"]["CustomerDetail"];
export type ZoneDetail = components["schemas"]["ZoneDetail"];
export type HistoryEntry = components["schemas"]["HistoryEntry"];
export type ChangeSet = components["schemas"]["ChangeSet"];
export type PipeFeature = components["schemas"]["PipeFeature"];
export type NodeFeature = components["schemas"]["NodeFeature"];
export type CustomerFeature = components["schemas"]["CustomerFeature"];
export type PipeAttributes = components["schemas"]["PipeAttributes"];
export type NewNode = components["schemas"]["NewNode"];
export type PipeEnd = components["schemas"]["PipeEnd"];
export type PipeChanges = components["schemas"]["PipeChanges"];
export type NodeChanges = components["schemas"]["NodeChanges"];
export type NewHydrant = components["schemas"]["NewHydrant"];
export type CustomerChanges = components["schemas"]["CustomerAttributes"];
export type NearestPipe = components["schemas"]["NearestPipe"];
export type MovedCustomer = components["schemas"]["MovedCustomer"];
export type MovedAndRetried = components["schemas"]["MovedAndRetried"];
export type IsolationResult = components["schemas"]["IsolationResult"];
export type AnalysisValve = components["schemas"]["AnalysisValve"];
export type AnalysisPipe = components["schemas"]["AnalysisPipe"];
export type AnalysisCustomer = components["schemas"]["AnalysisCustomer"];
export type TraceResult = components["schemas"]["TraceResult"];
export type TracedFeature = components["schemas"]["TracedFeature"];
export type SearchResult = components["schemas"]["SearchResult"];
export type Finding = components["schemas"]["Finding"];

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function cookie(name: string): string | undefined {
  const prefix = `${name}=`;
  return document.cookie
    .split("; ")
    .find((entry) => entry.startsWith(prefix))
    ?.slice(prefix.length);
}

/** Django's CSRF check: echo the `csrftoken` cookie in a header on unsafe requests. */
const csrf: Middleware = {
  onRequest({ request }) {
    const token = cookie("csrftoken");
    if (UNSAFE_METHODS.has(request.method) && token) {
      request.headers.set("X-CSRFToken", token);
    }
    return request;
  },
};

/**
 * The typed client for `/api`, generated from the api's OpenAPI document (`just gen-client`).
 * It is the only way web/ talks to `/api` (CODING_STANDARDS.md § web/ sends intents).
 */
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "same-origin",
});
api.use(csrf);
