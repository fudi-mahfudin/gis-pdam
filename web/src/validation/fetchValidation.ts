import { api, type Finding } from "../api/client";

/** `POST /api/validation`: every finding of the Validation Report, or null if it failed. */
export async function fetchValidation(): Promise<Finding[] | null> {
  const { data } = await api.POST("/api/validation");
  return data ?? null;
}
