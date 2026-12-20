import { describe, expect, it } from "vitest";
import { attachmentName } from "./attachment";

describe("attachmentName", () => {
  it("reads the file name Django puts in Content-Disposition", () => {
    expect(attachmentName('attachment; filename="pdam-export-20261220-101500.xlsx"', "xlsx")).toBe(
      "pdam-export-20261220-101500.xlsx",
    );
  });

  it("falls back to a generic name without the header", () => {
    expect(attachmentName(null, "gpkg")).toBe("pdam-export.gpkg");
  });
});
