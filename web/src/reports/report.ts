import type { components } from "../api/schema";
import { strings } from "../strings";

/** A report result as GET /api/reports/{name} returns it (network.report_<name>()). */
export type Report = components["schemas"]["Report"];
export type ReportName = components["schemas"]["ReportName"];
export type ReportOptions = components["schemas"]["ReportOptions"];
/** The request a report tab came from, as its Export XLSX sends it (POST /api/export/table). */
export type ReportRequest = components["schemas"]["ReportTable"];
type Cell = components["schemas"]["Cell"];

/** Measures in km: shown with two decimals. */
const KM = new Set(["length_km", "pipe_km"]);
/** Group values that are codes or years, never thousands-separated. */
const PLAIN_NUMBERS = new Set(["nominal_diameter", "installation_decade"]);

function label(field: string): string {
  return strings.filters.fields[field] ?? strings.reports.columns[field] ?? field;
}

function valueText(value: unknown): string {
  if (typeof value === "boolean") return value ? strings.filters.yes : strings.filters.no;
  return String(value);
}

function conditionText(field: string, wanted: unknown): string {
  if (Array.isArray(wanted)) return `${label(field)} = ${wanted.map(valueText).join(", ")}`;
  const { min, max } = (wanted ?? {}) as { min?: number; max?: number };
  if (min !== undefined && max !== undefined)
    return `${label(field)} ${String(min)}–${String(max)}`;
  if (min !== undefined) return `${label(field)} ≥ ${String(min)}`;
  return `${label(field)} ≤ ${String(max)}`;
}

/**
 * The "Filters applied: …" text of a report: the filter specs that applied to it (the result's
 * `filters`, layer → spec), or "none".
 */
export function filtersApplied(filters: Report["filters"]): string {
  const layers = Object.entries(filters).filter(([, spec]) => Object.keys(spec).length > 0);
  if (layers.length === 0) return strings.reports.none;
  return layers
    .map(([layer, spec]) => {
      const name = (strings.filters.layers as Partial<Record<string, string>>)[layer] ?? layer;
      const conditions = Object.entries(spec).map(([field, wanted]) =>
        conditionText(field, wanted),
      );
      return `${name}: ${conditions.join(", ")}`;
    })
    .join("; ");
}

/** A report cell as the dock table shows it. */
export function cellText(column: string, value: Cell): string {
  if (value === null) return "–";
  if (typeof value === "boolean") return valueText(value);
  if (typeof value === "string") return value;
  if (column === "installation_decade") return `${String(value)}s`;
  if (PLAIN_NUMBERS.has(column)) return String(value);
  const digits = KM.has(column) ? 2 : 0;
  return value.toLocaleString("en", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** A report column's heading. */
export function columnLabel(column: string): string {
  return label(column);
}
