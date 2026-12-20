import { describe, expect, it } from "vitest";
import { cellText, filtersApplied } from "./report";

describe("filtersApplied", () => {
  it("is none when no filter applied to the report", () => {
    expect(filtersApplied({})).toBe("none");
  });

  it("names each layer, field and its values or range", () => {
    const text = filtersApplied({
      customers: { customer_status: ["Active", "Temporarily Closed"] },
      pipes: {
        material: ["ACP"],
        installation_year: { max: 1994 },
        nominal_diameter: { min: 100 },
      },
      valves: { operable: [false], nominal_diameter: { min: 50, max: 100 } },
    });

    expect(text).toBe(
      "Customers: Customer Status = Active, Temporarily Closed; " +
        "Pipes: Material = ACP, Installation Year ≤ 1994, Nominal Diameter (mm) ≥ 100; " +
        "Valves: Operable = No, Nominal Diameter (mm) 50–100",
    );
  });
});

describe("cellText", () => {
  it("shows km with two decimals and counts with thousands separators", () => {
    expect(cellText("length_km", 1234.5678)).toBe("1,234.57");
    expect(cellText("pipe_km", 0)).toBe("0.00");
    expect(cellText("count", 16004)).toBe("16,004");
  });

  it("shows a missing value as a dash, booleans as Yes/No, and years without separators", () => {
    expect(cellText("distribution_order", null)).toBe("–");
    expect(cellText("operable", true)).toBe("Yes");
    expect(cellText("installation_decade", 1990)).toBe("1990s");
    expect(cellText("nominal_diameter", 1000)).toBe("1000");
  });
});
