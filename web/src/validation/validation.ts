import type { Role } from "../api/client";
import { strings } from "../strings";

/** Editors and Admins run the Validation Report (US-18); Viewers never see Validate. */
export function mayValidate(role: Role): boolean {
  return role === "admin" || role === "editor";
}

/** A check's name as schema.md § Validation Report checks gives it; a new code shows as is. */
export function checkName(checkCode: string): string {
  return strings.validation.checks[checkCode] ?? checkCode;
}
