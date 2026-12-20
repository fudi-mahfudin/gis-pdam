import { api } from "../api/client";
import type { components, paths } from "../api/schema";
import { strings } from "../strings";
import { attachmentName } from "./attachment";

/** A header Export: layers, scope, the active filters and the format (POST /api/export). */
export type LayersExport = components["schemas"]["ExportRequest"];
/** A dock table's export: the tab and the request that produced it (POST /api/export/table). */
export type TableExport =
  paths["/api/export/table"]["post"]["requestBody"]["content"]["application/json"];
export type ExportLayer = components["schemas"]["ExportLayer"];

function save(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

/** What a failed export shows: the rejection's message by rule code, or a generic text. */
function failure(error: unknown): string {
  const { rule, message } = (error ?? {}) as { rule?: string; message?: string };
  // EXPORT_TOO_LARGE carries the documented "narrow the filters/extent or use QGIS".
  return rule === "EXPORT_TOO_LARGE" && message ? message : strings.exporting.failed;
}

/** Download the result of the header Export; null when it worked, else what to show. */
export async function exportLayers(body: LayersExport): Promise<string | null> {
  const { data, error, response } = await api.POST("/api/export", { body, parseAs: "blob" });
  if (!data) return failure(error);
  save(data, attachmentName(response.headers.get("Content-Disposition"), body.format));
  return null;
}

/** Download a dock table as XLSX; null when it worked, else what to show. */
export async function exportTable(body: TableExport): Promise<string | null> {
  const { data, error, response } = await api.POST("/api/export/table", {
    body,
    parseAs: "blob",
  });
  if (!data) return failure(error);
  save(data, attachmentName(response.headers.get("Content-Disposition"), "xlsx"));
  return null;
}
