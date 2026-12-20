import { expect, test } from "@playwright/test";
import {
  collectZoneCodes,
  expectAttribution,
  signIn,
  stubBasemaps,
  zoneColouredShare,
} from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
});

test("a Viewer sees the Zones over OSM", async ({ page }) => {
  const zoneCodes = collectZoneCodes(page);

  await signIn(page, "viewer");

  await expect(page.getByTestId("current-user")).toHaveText("viewer · Viewer");
  // ZN-01 and ZN-02 are in both the fixture Zones and the Karawaci dataset.
  await expect.poll(() => [...zoneCodes]).toEqual(expect.arrayContaining(["ZN-01", "ZN-02"]));
  await expect.poll(() => zoneColouredShare(page)).toBeGreaterThan(0.05);
  await expectAttribution(page, /OpenStreetMap/, /Esri/);
});

test("switching to Esri World Imagery shows Esri attribution", async ({ page }) => {
  await signIn(page, "viewer");

  await page.getByLabel("Esri World Imagery").check();

  await expectAttribution(page, /Esri/, /OpenStreetMap/);
});

test("with no basemap, no provider is credited", async ({ page }) => {
  await signIn(page, "viewer");

  await page.getByLabel("None").check();

  await expect(page.locator(".maplibregl-ctrl-attrib")).not.toContainText(/Esri|OpenStreetMap/);
});
