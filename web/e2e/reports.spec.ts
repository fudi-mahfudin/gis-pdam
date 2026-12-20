import { expect, test, type Page } from "@playwright/test";
import { sql } from "./filtering";
import { signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

async function runReport(page: Page, report: string, groupBy: string) {
  await page.getByRole("button", { name: "Reports" }).click();
  const dialog = page.getByRole("dialog", { name: "Reports" });
  await dialog.getByLabel("Report", { exact: true }).selectOption({ label: report });
  await dialog.getByLabel("Group by", { exact: true }).selectOption({ label: groupBy });
  await dialog.getByRole("button", { name: "Run" }).click();
  await expect(dialog).toBeHidden();
  const tab = page.getByRole("tabpanel", { name: `Report: ${report}` });
  await expect(tab).toBeVisible();
  return tab;
}

function total(tab: ReturnType<Page["getByRole"]>) {
  return tab
    .getByRole("row", { name: /^Total/ })
    .getByRole("cell")
    .last();
}

test("an active Customer filter changes Customer Count and is named", async ({ page }) => {
  const [all, active] = sql(
    `SELECT count(*) FROM network.customers;
     SELECT count(*) FROM network.customers WHERE customer_status = 'Active';`,
  );

  const unfiltered = await runReport(page, "Customer Count", "Customer Status");
  await expect(total(unfiltered)).toHaveText(Number(all).toLocaleString("en"));
  await expect(unfiltered.getByText("Filters applied: none")).toBeVisible();

  const customers = page.getByRole("group", { name: "Customers Filters" });
  await customers.locator("summary").click();
  await customers.getByRole("group", { name: "Customer Status" }).getByLabel("Active").check();

  const filtered = await runReport(page, "Customer Count", "Customer Status");
  await expect(total(filtered)).toHaveText(Number(active).toLocaleString("en"));
  await expect(
    filtered.getByText("Filters applied: Customers: Customer Status = Active"),
  ).toBeVisible();
  // Only the Customer Status that passes the filter is left.
  await expect(filtered.getByRole("row")).toHaveCount(Number(active) > 0 ? 3 : 2);
});
