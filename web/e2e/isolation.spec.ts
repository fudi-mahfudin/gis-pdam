import { expect, test, type Page } from "@playwright/test";
import { jumpTo, mapIdle, sql } from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  // `admin` holds every Editor right (deploy/tests/seed.sh seeds no plain Editor).
  await signIn(page, "admin");
});

interface Break {
  pipeId: number;
  assetCode: string;
  lon: number;
  lat: number;
  valves: number;
}

/**
 * A Tertiary Pipe whose isolation closes at least two Valves and affects Customers, with a
 * point on it that no Node or Customer is near (a click there selects the Pipe).
 */
function aTertiaryBreak(): Break {
  const [row] = sql(`
    SELECT p.id, p.asset_code, st_x(c.pt), st_y(c.pt), jsonb_array_length(r.result -> 'valves')
    FROM network.pipes AS p
    CROSS JOIN LATERAL (
        SELECT st_transform(st_lineinterpolatepoint(p.geom, f), 4326) AS pt,
               st_lineinterpolatepoint(p.geom, f) AS here
        FROM unnest(ARRAY[0.5, 0.3, 0.7]) AS f
    ) AS c
    CROSS JOIN LATERAL (SELECT network.isolate(p.id, '{}') AS result) AS r
    WHERE p.distribution_order = 'Tertiary' AND p.asset_status = 'In Service'
      AND p.length_m > 60
      AND NOT EXISTS (SELECT FROM network.nodes AS n WHERE st_dwithin(n.geom, c.here, 15))
      AND NOT EXISTS (SELECT FROM network.customers AS k WHERE st_dwithin(k.geom, c.here, 15))
      AND jsonb_array_length(r.result -> 'valves') >= 2
      AND jsonb_array_length(r.result -> 'customers') >= 1
    ORDER BY p.id
    LIMIT 1;`);
  const [id, assetCode, lon, lat, valves] = (row ?? "").split("|");
  return {
    pipeId: Number(id),
    assetCode: assetCode ?? "",
    lon: Number(lon),
    lat: Number(lat),
    valves: Number(valves),
  };
}

async function selectPipeAt(page: Page, lon: number, lat: number): Promise<void> {
  await jumpTo(page, lon, lat, 17);
  const point = await page.evaluate(([x, y]) => window.pdamMap?.project([x, y]) ?? null, [
    lon,
    lat,
  ] as const);
  expect(point).not.toBeNull();
  await page.getByTestId("map").click({ position: { x: point?.x ?? 0, y: point?.y ?? 0 } });
}

function count(page: Page, key: string) {
  return page.getByTestId(`count-${key}`).locator("dd");
}

async function highlighted(page: Page, layer: string): Promise<unknown> {
  await mapIdle(page);
  return page.evaluate((id) => window.pdamMap?.getFilter(id), layer);
}

function dock(page: Page) {
  return page.getByRole("region", { name: "Results" });
}

async function isolateAndCheck(page: Page, broken: Break): Promise<void> {
  await selectPipeAt(page, broken.lon, broken.lat);
  await expect(page.getByTestId("feature-title")).toHaveText(` · ${broken.assetCode}`);
  await page.getByRole("button", { name: "Isolate break on this Pipe" }).click();

  await expect(dock(page).getByRole("tab", { name: "Summary & Valves" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(count(page, "valves")).toHaveText(String(broken.valves));
  expect(Number(await count(page, "customers").textContent())).toBeGreaterThan(0);
  const isolated = (await highlighted(page, "analysis-isolated-pipes")) as unknown[];
  expect((isolated[2] as [string, number[]])[1]).toContain(broken.pipeId);
}

/** Ticking a Valve recomputes at once: it is passed over and the segment grows. */
async function failOneValve(page: Page): Promise<void> {
  const before = Number(await count(page, "isolatedPipes").textContent());
  const chips = dock(page).getByRole("list", { name: "Valves to close" }).getByRole("listitem");
  await chips.first().getByLabel("failed to close").check();

  await expect
    .poll(async () => Number(await count(page, "isolatedPipes").textContent()))
    .toBeGreaterThan(before);
  await expect(dock(page).getByRole("checkbox", { checked: true })).toHaveCount(1);
  const failed = (await highlighted(page, "analysis-failed-valves")) as unknown[];
  expect((failed[2] as [string, number[]])[1]).toHaveLength(1);
}

function customerLonLat(nomor: string): number[] {
  const [row] = sql(
    `SELECT st_x(g) || '|' || st_y(g) FROM (SELECT st_transform(geom, 4326) AS g
     FROM network.customers WHERE nomor_sambungan = '${nomor}') AS c;`,
  );
  return (row ?? "0|0").split("|").map(Number);
}

/** The Affected Customers table lists them all; clicking a row zooms to and selects it. */
async function zoomToACustomer(page: Page): Promise<void> {
  const customers = Number(await count(page, "customers").textContent());
  await dock(page)
    .getByRole("tab", { name: `Affected Customers (${String(customers)})` })
    .click();
  const rows = dock(page).getByRole("table").locator("tbody tr");
  await expect(rows).toHaveCount(customers);

  const nomor = (await rows.first().locator("td").first().textContent()) ?? "";
  await rows.first().click();

  await expect(page.getByTestId("feature-title")).toHaveText(` · ${nomor}`);
  const [lon = 0, lat = 0] = customerLonLat(nomor);
  const view = await page.evaluate(() => {
    const map = window.pdamMap;
    return map ? { zoom: map.getZoom(), lng: map.getCenter().lng, lat: map.getCenter().lat } : null;
  });
  expect(view?.zoom).toBeGreaterThanOrEqual(15);
  expect(view?.lng).toBeCloseTo(lon, 4);
  expect(view?.lat).toBeCloseTo(lat, 4);
}

test("an Editor isolates a Tertiary Pipe, ticks a Valve as failed and reads the Customers", async ({
  page,
}) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  const broken = aTertiaryBreak();

  await isolateAndCheck(page, broken);
  await failOneValve(page);
  await expect(dock(page).getByRole("tab", { name: /^Pipes \(\d+\)$/ })).toBeVisible();
  await zoomToACustomer(page);
});
