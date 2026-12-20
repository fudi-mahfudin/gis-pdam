import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { sql } from "./filtering";
import { aTertiaryBreak, count, dock, selectPipeAt } from "./isolating";
import { KARAWACI, signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

/** The newest export_log row of `actor`: table name and row counts. */
function lastExport(actor: string): string {
  const [row] = sql(
    `SELECT table_name || '|' || row_counts::text FROM network.export_log
     WHERE actor = '${actor}' ORDER BY id DESC LIMIT 1;`,
  );
  return row ?? "";
}

test("a Viewer exports the Affected Customers of an isolation from the dock", async ({ page }) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  const broken = aTertiaryBreak();
  await selectPipeAt(page, broken.lon, broken.lat);
  await expect(page.getByTestId("feature-title")).toHaveText(` · ${broken.assetCode}`);
  await page.getByRole("button", { name: "Isolate break on this Pipe" }).click();
  const customers = Number(await count(page, "customers").textContent());
  await dock(page)
    .getByRole("tab", { name: `Affected Customers (${String(customers)})` })
    .click();

  const download = page.waitForEvent("download");
  await dock(page).getByRole("button", { name: "Export XLSX" }).click();
  const file = await download;

  expect(file.suggestedFilename()).toMatch(/^pdam-export-\d{8}-\d{6}\.xlsx$/);
  const bytes = await readFile(await file.path());
  // An XLSX is a zip archive.
  expect(bytes.subarray(0, 2).toString()).toBe("PK");
  expect(lastExport("viewer")).toBe(
    `isolation_customers|{"Affected Customers": ${String(customers)}}`,
  );
});

test("the header Export writes a GeoPackage of the chosen layer", async ({ page }) => {
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Export" });
  await dialog.getByLabel("Zones").check();
  await dialog.getByLabel("GeoPackage").check();

  const download = page.waitForEvent("download");
  await dialog.getByRole("button", { name: "Export", exact: true }).click();
  const file = await download;

  expect(file.suggestedFilename()).toMatch(/\.gpkg$/);
  const bytes = await readFile(await file.path());
  expect(bytes.subarray(0, 15).toString()).toBe("SQLite format 3");
  await expect(dialog).toBeHidden();
});
