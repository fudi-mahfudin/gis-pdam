import { describe, expect, it } from "vitest";
import { checkName, mayValidate } from "./validation";

describe("Validation Report", () => {
  it("is for Editors and Admins only", () => {
    expect(mayValidate("admin")).toBe(true);
    expect(mayValidate("editor")).toBe(true);
    expect(mayValidate("viewer")).toBe(false);
  });

  it("names each check as schema.md does, and an unknown one by its code", () => {
    expect(checkName("PIPE_CROSSING")).toBe("Pipes crossing without a Node");
    expect(checkName("SOMETHING_NEW")).toBe("SOMETHING_NEW");
  });
});
