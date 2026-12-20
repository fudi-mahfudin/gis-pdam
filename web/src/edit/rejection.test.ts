import { describe, expect, it } from "vitest";
import { offersReload, rejectionOf } from "./rejection";

describe("rejectionOf", () => {
  it("reads the rule code, message and feature ids of a 409/422 body", () => {
    const body = { rule: "STALE_VERSION", message: "Pipe 4 has changed", feature_ids: [4] };

    expect(rejectionOf(body)).toEqual({
      rule: "STALE_VERSION",
      message: "Pipe 4 has changed",
      featureIds: [4],
    });
  });

  it("is null for a body without a rule code", () => {
    expect(rejectionOf({ detail: [{ msg: "field required" }] })).toBeNull();
    expect(rejectionOf(undefined)).toBeNull();
  });
});

describe("offersReload", () => {
  it("offers reload after another editor's change (STALE_VERSION, FEATURE_NOT_FOUND)", () => {
    expect(offersReload("STALE_VERSION")).toBe(true);
    expect(offersReload("FEATURE_NOT_FOUND")).toBe(true);
    expect(offersReload("NODE_DEGREE")).toBe(false);
  });
});
