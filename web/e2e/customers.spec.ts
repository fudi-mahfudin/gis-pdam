import { expect, test, type Page } from "@playwright/test";
import { clickMap } from "./editing";
import { sql } from "./filtering";
import { clearOf, drag, enterEditMode, responseTo, showSpot, spot, type Spot } from "./saving";
import { KARAWACI, signIn, stubBasemaps } from "./support";

// S9: Customers and the fixable rejections, on the Karawaci dataset (`admin` holds every
// Editor right). Spots are picked by ascending id, apart from S8's (descending).

test.beforeEach(async ({ page }) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  await stubBasemaps(page);
  await signIn(page, "admin");
});

function banner(page: Page) {
  return page.getByTestId("rejection-banner");
}

/** An In Service Distribution Pipe with exactly 3 Customers, all Active and each within 50 m
 * of another eligible Pipe, and a point on it with nothing else near. */
function aPipeWithThreeActiveCustomers(): Spot {
  const [row] = sql(`
    SELECT p.id, p.asset_code, st_x(st_transform(c.here, 4326)), st_y(st_transform(c.here, 4326))
    FROM network.pipes AS p
    CROSS JOIN LATERAL (SELECT st_lineinterpolatepoint(p.geom, 0.5) AS here) AS c
    WHERE p.pipe_class = 'Distribution' AND p.asset_status = 'In Service' AND p.length_m > 80
      AND (SELECT count(*) FROM network.customers AS k WHERE k.pipe_id = p.id) = 3
      AND NOT EXISTS (SELECT FROM network.customers AS k
            WHERE k.pipe_id = p.id AND k.customer_status <> 'Active')
      AND NOT EXISTS (SELECT FROM network.customers AS k
            LEFT JOIN LATERAL network.nearest_pipe(k.geom, p.id) AS n ON true
            WHERE k.pipe_id = p.id AND (n.pipe_id IS NULL OR n.distance_m > 50))
      AND ${clearOf("c.here", "p.id")}
    ORDER BY p.id
    LIMIT 1;`);
  return spot(row);
}

test("abandoning a Pipe with 3 Active Customers is fixed by moving them to the nearest Pipe", async ({
  page,
}) => {
  const pipe = aPipeWithThreeActiveCustomers();
  const point = await showSpot(page, pipe);
  await enterEditMode(page);
  await clickMap(page, point);
  await expect(page.getByTestId("feature-title")).toHaveText(` · ${pipe.code}`);

  await page.getByLabel("Asset Status", { exact: true }).selectOption("Abandoned");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(banner(page)).toContainText("PIPE_HAS_ACTIVE_CUSTOMERS");
  await expect(banner(page).getByRole("button", { name: "Show Customers (3)" })).toBeVisible();
  const moved = responseTo(page, "POST", /^\/api\/customers\/move-to-nearest$/);
  await banner(page)
    .getByRole("button", { name: "Move 3 Customers to nearest Pipe and retry" })
    .click();

  expect((await moved).status()).toBe(200);
  await expect(page.getByRole("tab", { name: "Moved Customers (3)" })).toBeVisible();
  await expect(
    page.getByRole("table", { name: "Moved Customers (3)" }).locator("tbody tr"),
  ).toHaveCount(3);
  await expect(banner(page)).toBeHidden();
  const id = String(pipe.id);
  expect(sql(`SELECT asset_status FROM network.pipes WHERE id = ${id};`)).toEqual(["Abandoned"]);
  expect(sql(`SELECT count(*) FROM network.customers WHERE pipe_id = ${id};`)).toEqual(["0"]);
});

/** A point (lon/lat) a few metres off an In Service Distribution Pipe with nothing else near. */
function aMeterSpot(): Spot {
  const [row] = sql(`
    SELECT p.id, p.asset_code, st_x(st_transform(c.here, 4326)), st_y(st_transform(c.here, 4326))
    FROM network.pipes AS p
    CROSS JOIN LATERAL (
      SELECT st_translate(st_lineinterpolatepoint(p.geom, 0.5), 0, 4) AS here
    ) AS c
    WHERE p.pipe_class = 'Distribution' AND p.asset_status = 'In Service' AND p.length_m > 80
      AND ${clearOf("c.here", "p.id")}
    ORDER BY p.id
    OFFSET 3 LIMIT 1;`);
  return spot(row);
}

test("Add Customer pre-fills the nearest eligible Pipe; a taken Nomor Sambungan is rejected", async ({
  page,
}) => {
  const meter = aMeterSpot();
  const point = await showSpot(page, meter);
  await enterEditMode(page);
  await page.getByRole("button", { name: "Add Customer" }).click();
  const nearest = responseTo(page, "GET", /^\/api\/customers\/nearest-pipe$/);
  await clickMap(page, point);
  await nearest;

  const form = page.getByRole("form", { name: "New Customer" });
  await expect(form.getByTestId("new-customer-pipe")).toHaveText(meter.code);
  const [taken] = sql("SELECT nomor_sambungan FROM network.customers ORDER BY id LIMIT 1;");
  await form.getByLabel("Nomor Sambungan").fill(taken ?? "");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(banner(page)).toContainText("NOMOR_SAMBUNGAN_TAKEN");

  const created = responseTo(page, "POST", /^\/api\/customers$/);
  await form.getByLabel("Nomor Sambungan").fill("KRW-E2E-000001");
  await form.getByRole("button", { name: "Save" }).click();
  expect((await created).status()).toBe(200);
  await expect(page.getByTestId("feature-title")).toHaveText(" · KRW-E2E-000001");
  expect(
    sql(`SELECT p.asset_code FROM network.customers AS c JOIN network.pipes AS p ON p.id = c.pipe_id
         WHERE c.nomor_sambungan = 'KRW-E2E-000001';`),
  ).toEqual([meter.code]);
});

/** A Customer with nothing within 15 m (≈13 px at z17), and the point (lon/lat) 3 m off the
 * nearest eligible Pipe other than its own, 30–150 m away. */
function aCustomerToMove(): { customer: Spot; target: Spot } {
  const [row] = sql(`
    SELECT k.id, k.nomor_sambungan, st_x(st_transform(k.geom, 4326)), st_y(st_transform(k.geom, 4326)),
           o.id, o.asset_code, st_x(st_transform(t.here, 4326)), st_y(st_transform(t.here, 4326))
    FROM network.customers AS k
    CROSS JOIN LATERAL network.nearest_pipe(k.geom, k.pipe_id) AS n
    INNER JOIN network.pipes AS o ON o.id = n.pipe_id
    CROSS JOIN LATERAL (
      SELECT st_translate(st_closestpoint(o.geom, k.geom), 0, 3) AS here
    ) AS t
    WHERE n.distance_m BETWEEN 30 AND 150
      AND NOT EXISTS (SELECT FROM network.customers AS c
            WHERE c.id <> k.id AND st_dwithin(c.geom, k.geom, 15))
      AND NOT EXISTS (SELECT FROM network.nodes AS d WHERE st_dwithin(d.geom, k.geom, 15))
      AND network.customer_needs_service(k.customer_status)
      AND (SELECT pipe_id FROM network.nearest_pipe(t.here, NULL)) = o.id
    ORDER BY k.id
    LIMIT 1;`);
  const [id, code, lon, lat, ...target] = (row ?? "").split("|");
  return {
    customer: spot([id, code, lon, lat].join("|")),
    target: spot(target.join("|")),
  };
}

test("a moved Customer keeps its Pipe, and Reassign puts it on the nearer one", async ({
  page,
}) => {
  const { customer, target } = aCustomerToMove();
  const from = await showSpot(page, customer);
  await enterEditMode(page);
  const to = await page.evaluate(([x, y]) => window.pdamMap?.project([x, y]) ?? null, [
    target.lon,
    target.lat,
  ] as const);
  const [before] = sql(`SELECT pipe_id FROM network.customers WHERE id = ${String(customer.id)};`);

  await page.getByRole("button", { name: "Move", exact: true }).click();
  const moved = responseTo(page, "PATCH", /^\/api\/customers\/\d+$/);
  await drag(page, from, (to?.x ?? 0) - from.x, (to?.y ?? 0) - from.y);
  expect((await moved).status()).toBe(200);

  const hint = page.getByTestId("reassign-hint");
  await expect(hint).toContainText(`Nearest Pipe is now ${target.code}`);
  const of = `SELECT pipe_id FROM network.customers WHERE id = ${String(customer.id)};`;
  expect(sql(of)).toEqual([before]);
  const reassigned = responseTo(page, "PATCH", /^\/api\/customers\/\d+$/);
  await hint.getByRole("button", { name: "Reassign" }).click();
  expect((await reassigned).status()).toBe(200);
  await expect(hint).toBeHidden();
  expect(sql(of)).toEqual([String(target.id)]);
});
