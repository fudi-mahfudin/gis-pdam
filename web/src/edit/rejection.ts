/** A write `db/` rejected (architecture.md § Editing pipeline, step 5). */
export interface Rejection {
  rule: string;
  message: string;
  featureIds: number[];
  /** The form input the rejected save carried, kept visible so it can be copied. */
  unsaved?: string | undefined;
  /** The feature has been reloaded since (the banner then offers no second reload). */
  reloaded?: boolean;
}

/** The rejection in a 409/422 response body, or null if it carries no rule code. */
export function rejectionOf(body: unknown): Rejection | null {
  if (typeof body !== "object" || body === null) return null;
  const { rule, message, feature_ids } = body as Record<string, unknown>;
  if (typeof rule !== "string") return null;
  return {
    rule,
    message: typeof message === "string" ? message : "",
    featureIds: Array.isArray(feature_ids)
      ? feature_ids.filter((id) => typeof id === "number")
      : [],
  };
}

/** Rule codes meaning someone else changed the network first: the banner offers a reload. */
const RELOAD_RULES = new Set(["STALE_VERSION", "FEATURE_NOT_FOUND"]);

/** Whether the rejection banner offers Reload for `rule` (ui.md § Rejection banner). */
export function offersReload(rule: string): boolean {
  return RELOAD_RULES.has(rule);
}
