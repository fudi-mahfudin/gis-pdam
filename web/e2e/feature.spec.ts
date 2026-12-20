import { expect, test, type Page } from "@playwright/test";
import { mapIdle } from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

/** A point on the map (relative to it) inside a Distribution Pipe the map draws now. */
async function pointOnAPipe(page: Page): Promise<{ x: number; y: number } | null> {
  await mapIdle(page);
  return page.evaluate(() => {
    const map = window.pdamMap;
    const [pipe] = map?.queryRenderedFeatures({ layers: ["pipes-distribution"] }) ?? [];
    if (!map || pipe?.geometry.type !== "LineString") return null;
    const [a, b] = pipe.geometry.coordinates;
    if (!a || !b) return null;
    const middle = map.project([((a[0] ?? 0) + (b[0] ?? 0)) / 2, ((a[1] ?? 0) + (b[1] ?? 0)) / 2]);
    return { x: middle.x, y: middle.y };
  });
}

test("a Viewer clicks a Pipe and sees its attributes and derived values, all read-only", async ({
  page,
}) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  const onPipe = await pointOnAPipe(page);
  expect(onPipe).not.toBeNull();

  await page.getByTestId("map").click({ position: onPipe ?? { x: 0, y: 0 } });

  await expect(page.getByTestId("feature-title")).toHaveText(/PIP-\d{6}/);
  const form = page.locator(".feature-form");
  await expect(form.getByLabel("Pipe Class")).toHaveValue("Distribution");
  await expect(form.getByLabel("Distribution Order")).toHaveValue(/\w+/);
  await expect(form.getByLabel("Length")).toHaveValue(/^\d+\.\d m$/);
  await expect(form.getByLabel("Start Node")).toHaveValue(/^[A-Z]{3}-\d{6}$/);
  await expect(form.getByLabel("End Node")).toHaveValue(/^[A-Z]{3}-\d{6}$/);
  await expect(form.getByLabel("Customers on the Pipe")).toHaveValue(/^\d+$/);
  const fields = form.locator("input, select, textarea");
  expect(await fields.count()).toBeGreaterThan(10);
  for (const field of await fields.all()) {
    await expect(field).not.toBeEditable();
  }

  await page.getByText("History", { exact: true }).click();
  await expect(page.getByRole("list", { name: "History" })).toContainText(
    "Loaded from karawaci.gpkg on",
  );
});
