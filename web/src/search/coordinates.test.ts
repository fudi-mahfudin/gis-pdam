import { describe, expect, it } from "vitest";
import { parseLatLon } from "./coordinates";

describe("parseLatLon", () => {
  it("reads decimal lat, lon", () => {
    expect(parseLatLon("-6.18, 106.62")).toEqual({ lat: -6.18, lon: 106.62 });
    expect(parseLatLon("  -6.1825,106.615 ")).toEqual({ lat: -6.1825, lon: 106.615 });
    expect(parseLatLon("-6 106")).toEqual({ lat: -6, lon: 106 });
  });

  it("refuses text that is not a coordinate pair", () => {
    for (const text of ["KRW-03-000123", "VLV-0001", "jalan", "-6.18", "-6.18, 106.62, 3", ""]) {
      expect(parseLatLon(text)).toBeNull();
    }
  });

  it("refuses latitudes and longitudes out of range (lon, lat pasted the wrong way round)", () => {
    expect(parseLatLon("106.62, -6.18")).toBeNull();
    expect(parseLatLon("-6.18, 181")).toBeNull();
  });

  it("supports neither DMS nor UTM", () => {
    expect(parseLatLon("6°10'48\"S 106°37'12\"E")).toBeNull();
    expect(parseLatLon("48M 676000 9316000")).toBeNull();
  });
});
