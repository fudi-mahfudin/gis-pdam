import { expect, test } from "@playwright/test";
import { mapIdle } from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
});

test("a Viewer sees no Validate button (nor Edit Mode)", async ({ page }) => {
  await signIn(page, "viewer");
  await mapIdle(page);

  await expect(page.getByRole("button", { name: "Reports" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Validate" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Edit Mode" })).toHaveCount(0);
});

test("Validate opens the Validation tab, and a Pipes crossing row zooms to its Pipe", async ({
  page,
}) => {
  await signIn(page, "admin");
  await mapIdle(page);
  // Validate sits in the Edit Mode header (ui.md § Validation).
  await expect(page.getByRole("button", { name: "Validate" })).toHaveCount(0);
  await page.getByRole("button", { name: "Edit Mode" }).click();

  await page.getByRole("button", { name: "Validate" }).click();

  // Karawaci holds the generator's 13 deliberate findings (more once the editing tests have
  // run on the same stack); the fixture Zones hold none.
  const tab = page.getByRole("tab", { name: KARAWACI ? /^Validation \(\d+\)$/ : "Validation (0)" });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  const n = Number((await tab.textContent())?.match(/\d+/)?.[0]);
  expect(n).toBeGreaterThanOrEqual(KARAWACI ? 13 : 0);
  test.skip(!KARAWACI, "the crossing needs the Karawaci dataset (run `just fetch-data`)");
  const row = page
    .getByRole("tabpanel")
    .locator("tbody tr")
    .filter({ hasText: "Pipes crossing without a Node" })
    .first();
  const feature = (await row.locator("td").nth(2).textContent()) ?? "";
  await row.click();

  await expect(page.getByTestId("feature-title")).toHaveText(
    new RegExp(`· ${feature.replace(/^Pipe /, "")}$`),
  );
  const zoom = await page.evaluate(() => window.pdamMap?.getZoom() ?? 0);
  expect(zoom).toBeGreaterThanOrEqual(15);
});
