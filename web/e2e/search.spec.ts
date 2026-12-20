import { expect, test, type Page } from "@playwright/test";
import { mapIdle } from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

function searchBox(page: Page) {
  return page.getByRole("searchbox", { name: "Search" });
}

/** Pastes `text` into the search box as the browser does (a `paste` event with clipboard data). */
async function paste(page: Page, text: string): Promise<void> {
  await searchBox(page).focus();
  await searchBox(page).evaluate((input, pasted) => {
    const data = new DataTransfer();
    data.setData("text/plain", pasted);
    input.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true }));
  }, text);
}

function mapView(page: Page) {
  return page.evaluate(() => {
    const map = window.pdamMap;
    if (!map) return null;
    const { lat, lng } = map.getCenter();
    return { lat, lng, zoom: map.getZoom() };
  });
}

test("pasting a decimal lat, lon zooms there and drops a marker, with no api call", async ({
  page,
}) => {
  await mapIdle(page);
  const searches: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/search")) searches.push(request.url());
  });

  await paste(page, "-6.18, 106.62");

  await expect(page.getByTestId("search-marker")).toBeVisible();
  const view = await mapView(page);
  expect(view?.lat).toBeCloseTo(-6.18, 4);
  expect(view?.lng).toBeCloseTo(106.62, 4);
  expect(view?.zoom).toBeGreaterThanOrEqual(16);
  // Past the dropdown's debounce: still nothing asked of the api.
  await page.waitForTimeout(1000);
  expect(searches).toEqual([]);
});

test("the dropdown groups matches by type, and picking a Zone zooms to it and selects it", async ({
  page,
}) => {
  await mapIdle(page);
  await searchBox(page).fill("ZN-01");

  const zones = page.getByRole("group", { name: "Zone" });
  await zones.getByRole("option").filter({ hasText: "ZN-01" }).click();

  await expect(page.getByTestId("feature-title")).toHaveText(/· ZN-01$/);
  await expect(searchBox(page)).toHaveValue("ZN-01");
});

test("Enter on jalan opens the Search results tab of at most 500 rows; a row selects its feature", async ({
  page,
}) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  await mapIdle(page);
  await searchBox(page).fill("jalan");
  await searchBox(page).press("Enter");

  const tab = page.getByRole("tab", { name: /^Search results \(\d+\)$/ });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  const n = Number((await tab.textContent())?.match(/\d+/)?.[0]);
  expect(n).toBeGreaterThan(0);
  expect(n).toBeLessThanOrEqual(500);
  const rows = page.getByRole("tabpanel").locator("tbody tr");
  await expect(rows).toHaveCount(n);

  const row = rows.nth(3);
  const code = await row.locator("td").nth(1).textContent();
  await row.click();

  await expect(page.getByTestId("feature-title")).toHaveText(new RegExp(`· ${code ?? "-"}$`));
  expect((await mapView(page))?.zoom).toBeGreaterThanOrEqual(17);
});
