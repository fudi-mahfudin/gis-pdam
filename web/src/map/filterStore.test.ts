import { describe, expect, it } from "vitest";
import { loadFilterSpecs, saveFilterSpecs, withField } from "./filterStore";

/** localStorage is a browser boundary: a Map stands in for it. */
function memoryStorage(): Pick<Storage, "getItem" | "setItem"> {
  const items = new Map<string, string>();
  return {
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
  };
}

describe("filter specs in localStorage", () => {
  it("reads back what was saved", () => {
    const storage = memoryStorage();
    const specs = { pipes: { material: ["ACP"], installation_year: { max: 1994 } } };

    saveFilterSpecs(storage, specs);

    expect(loadFilterSpecs(storage)).toEqual(specs);
  });

  it("drops layers left without a filter", () => {
    const storage = memoryStorage();

    saveFilterSpecs(storage, { pipes: {}, customers: { zone: ["ZN-01"] } });

    expect(loadFilterSpecs(storage)).toEqual({ customers: { zone: ["ZN-01"] } });
  });

  it("starts unfiltered when nothing, or something unreadable, is stored", () => {
    const storage = memoryStorage();
    expect(loadFilterSpecs(storage)).toEqual({});

    storage.setItem("pdam.filters", "{not json");
    expect(loadFilterSpecs(storage)).toEqual({});

    storage.setItem("pdam.filters", '["pipes"]');
    expect(loadFilterSpecs(storage)).toEqual({});
  });
});

describe("withField", () => {
  it("sets a field and keeps the others", () => {
    expect(withField({ material: ["ACP"] }, "zone", ["ZN-01"])).toEqual({
      material: ["ACP"],
      zone: ["ZN-01"],
    });
  });

  it("removes a field cleared to no values or an open range", () => {
    const spec = { material: ["ACP"], installation_year: { max: 1994 } };

    expect(withField(spec, "material", [])).toEqual({ installation_year: { max: 1994 } });
    expect(withField(spec, "installation_year", {})).toEqual({ material: ["ACP"] });
  });
});
