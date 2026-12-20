import { describe, expect, it } from "vitest";
import type { HistoryEntry } from "../api/client";
import { historyDetails } from "./history";

const entry: HistoryEntry = {
  at: "2026-12-20T09:30:00Z",
  actor: "x",
  operation: "direct",
  change: "updated",
  changes: [],
  geometry_changed: false,
  file: null,
};

const date = (at: string) => new Date(at).toLocaleDateString();

describe("historyDetails", () => {
  it("lists each changed field as old → new, with its form label", () => {
    const changes = [
      { field: "material", old: "PVC", new: "HDPE" },
      { field: "notes", old: null, new: "relined" },
    ];

    expect(historyDetails({ ...entry, changes })).toEqual([
      "Material: PVC → HDPE",
      "Notes:  → relined",
    ]);
  });

  it("shows a geometry change only as 'geometry changed'", () => {
    expect(historyDetails({ ...entry, geometry_changed: true })).toEqual(["geometry changed"]);
  });

  it("shows a loaded feature as 'Loaded from <file> on <date>'", () => {
    const loaded = {
      ...entry,
      operation: "load",
      change: "loaded",
      file: "karawaci.gpkg",
    } as const;

    expect(historyDetails(loaded)).toEqual([`Loaded from karawaci.gpkg on ${date(entry.at)}`]);
  });

  it("names a created or deleted feature", () => {
    expect(historyDetails({ ...entry, change: "created" })).toEqual(["created"]);
    expect(historyDetails({ ...entry, change: "deleted" })).toEqual(["deleted"]);
  });
});
