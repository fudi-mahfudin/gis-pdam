import { expect, test, type Page } from "@playwright/test";
import {
  countTileRequests,
  filteredPipeIds,
  jumpTo,
  mapIdle,
  nextIdle,
  renderedPipeIds,
  savedSpecs,
  viewBbox,
} from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

// A z15 view of central Karawaci, where every Pipe is drawn (zoom gating, US-06).
const VIEW = [106.615, -6.1825, 15] as const;

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

function filterSection(page: Page, layer: string) {
  return page.getByRole("group", { name: `${layer} Filters` });
}

async function openFilter(page: Page, layer: string) {
  const section = filterSection(page, layer);
  await section.locator("summary").click();
  return section;
}

function customersFilter(page: Page) {
  return page.evaluate(() => window.pdamMap?.getFilter("customers"));
}

test("the Pipes filter shows exactly the Pipes pipes_filtered() returns", async ({ page }) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  await jumpTo(page, ...VIEW);
  const unfiltered = await renderedPipeIds(page);

  // The demo: ACP Pipes older than 1995.
  const pipes = await openFilter(page, "Pipes");
  await pipes.getByRole("group", { name: "Material" }).getByLabel("ACP").check();
  const idle = nextIdle(page);
  await pipes.getByRole("group", { name: "Installation Year" }).getByLabel("To").fill("1994");
  await idle;
  await mapIdle(page);

  const rendered = new Set(await renderedPipeIds(page));
  const spec = (await savedSpecs(page)).pipes;
  expect(spec).toEqual({ material: ["ACP"], installation_year: { max: 1994 } });
  // Lines just outside the view's edge may or may not be drawn: compare away from it.
  const surely = filteredPipeIds(spec, await viewBbox(page, -10));
  const possibly = new Set(filteredPipeIds(spec, await viewBbox(page, 10)));
  expect(surely.length).toBeGreaterThan(0);
  expect(rendered.size).toBeLessThan(unfiltered.length);
  expect(surely.filter((id) => !rendered.has(id))).toEqual([]);
  expect([...rendered].filter((id) => !possibly.has(id))).toEqual([]);
});

test("a filter survives a reload, and Reset clears it and the badge", async ({ page }) => {
  const customers = await openFilter(page, "Customers");
  const status = customers.getByRole("group", { name: "Customer Status" });
  await status.getByLabel("Temporarily Closed").check();
  await expect(customers.getByText("filtered", { exact: true })).toBeVisible();

  await page.reload();
  await mapIdle(page);

  const reloaded = filterSection(page, "Customers");
  await expect(reloaded.getByText("filtered", { exact: true })).toBeVisible();
  await expect.poll(() => customersFilter(page)).toBeTruthy();
  await reloaded.getByRole("button", { name: "Reset" }).click();

  await expect(reloaded.getByText("filtered", { exact: true })).toBeHidden();
  await expect.poll(() => customersFilter(page)).toBeFalsy();
  expect(await savedSpecs(page)).toEqual({});
  await reloaded.locator("summary").click();
  await expect(reloaded.getByLabel("Temporarily Closed")).not.toBeChecked();
});

test("changing a filter requests no tiles", async ({ page }) => {
  await jumpTo(page, ...VIEW);
  const tiles = countTileRequests(page);

  const pipes = await openFilter(page, "Pipes");
  const filtered = nextIdle(page);
  await pipes.getByRole("group", { name: "Material" }).getByLabel("PVC").check();
  await filtered;
  const reset = nextIdle(page);
  await pipes.getByRole("button", { name: "Reset" }).click();
  await reset;

  expect(tiles.count).toBe(0);
});
