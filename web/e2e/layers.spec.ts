import { expect, test } from "@playwright/test";
import { KARAWACI, primaryPipeShare, signIn, stubBasemaps, zoneColouredShare } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

test("switching Zones off in Layers & legend hides them, and on shows them again", async ({
  page,
}) => {
  const zones = page.getByRole("checkbox", { name: "Zones" });
  await expect.poll(() => zoneColouredShare(page)).toBeGreaterThan(0.05);

  await zones.uncheck();
  await expect.poll(() => zoneColouredShare(page)).toBeLessThan(0.01);

  await zones.check();
  await expect.poll(() => zoneColouredShare(page)).toBeGreaterThan(0.05);
});

test("switching Distribution Pipes off hides the Primary mains, and on shows them again", async ({
  page,
}) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  const distribution = page.getByRole("checkbox", { name: "Distribution Pipes" });
  await expect.poll(() => primaryPipeShare(page)).toBeGreaterThan(0.001);

  await distribution.uncheck();
  await expect.poll(() => primaryPipeShare(page)).toBe(0);

  await distribution.check();
  await expect.poll(() => primaryPipeShare(page)).toBeGreaterThan(0.001);
});
