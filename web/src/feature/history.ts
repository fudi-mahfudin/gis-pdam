import type { HistoryEntry } from "../api/client";
import { strings } from "../strings";

/**
 * The detail lines of one Edit History entry (docs/spec/ui.md § Selection): each changed field
 * as old → new, "geometry changed" in place of coordinates, or "Loaded from <file> on <date>".
 */
export function historyDetails(entry: HistoryEntry): string[] {
  switch (entry.change) {
    case "loaded":
      return [
        strings.history.loadedFrom(entry.file ?? "", new Date(entry.at).toLocaleDateString()),
      ];
    case "created":
      return [strings.history.created];
    case "deleted":
      return [strings.history.deleted];
    case "updated":
      return [
        ...entry.changes.map(
          ({ field, old, new: value }) =>
            `${strings.feature.fields[field] ?? field}: ${old ?? ""} → ${value ?? ""}`,
        ),
        ...(entry.geometry_changed ? [strings.history.geometryChanged] : []),
      ];
  }
}
