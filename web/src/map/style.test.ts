import { describe, expect, it } from "vitest";
import { basemapVisibility, networkStyle } from "./style";

describe("networkStyle", () => {
  it("serves app tiles from the page's own origin", () => {
    const style = networkStyle("https://gis.example.id");

    expect(style.sources.zones).toMatchObject({
      tiles: ["https://gis.example.id/tiles/zones/{z}/{x}/{y}.pbf"],
    });
  });

  it("leaves basemap provider URLs alone", () => {
    const style = networkStyle("https://gis.example.id");

    expect(style.sources.osm).toMatchObject({
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    });
  });
});

describe("basemapVisibility", () => {
  it("shows only the chosen basemap", () => {
    expect(basemapVisibility("esri")).toEqual({
      "basemap-osm": "none",
      "basemap-esri": "visible",
    });
  });

  it("hides every basemap for none", () => {
    expect(basemapVisibility("none")).toEqual({
      "basemap-osm": "none",
      "basemap-esri": "none",
    });
  });
});
