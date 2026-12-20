import { expect, test, type Browser, type Page } from "@playwright/test";
import { clickMap, csrfToken } from "./editing";
import { sql } from "./filtering";
import {
  aJunctionSpot,
  aPipeSpot,
  aVertexSpot,
  drag,
  enterEditMode,
  responseTo,
  showSpot,
  type Spot,
} from "./saving";
import { KARAWACI, signIn, stubBasemaps } from "./support";

// S8: save, move and delete in Edit Mode, on the Karawaci dataset (`admin` holds every Editor
// right; deploy/tests/seed.sh seeds no plain Editor).

test.beforeEach(async ({ page }) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  await stubBasemaps(page);
  await signIn(page, "admin");
});

function banner(page: Page) {
  return page.getByTestId("rejection-banner");
}

/** Shows the spot, turns Edit Mode on and selects the feature there with a click. */
async function selectInEditMode(page: Page, at: Spot): Promise<{ x: number; y: number }> {
  const point = await showSpot(page, at);
  await enterEditMode(page);
  await clickMap(page, point);
  await expect(page.getByTestId("feature-title")).toHaveText(` · ${at.code}`);
  return point;
}

test("deleting a Pipe with Customers is rejected, and the banner shows the rule code", async ({
  page,
}) => {
  const pipe = aPipeSpot(true, 0);
  const point = await showSpot(page, pipe);
  await enterEditMode(page);

  await page.getByRole("button", { name: "Delete", exact: true }).click();
  const deleted = responseTo(page, "DELETE", /^\/api\/pipes\/\d+$/);
  await clickMap(page, { x: point.x + 3, y: point.y + 2 });

  expect((await deleted).status()).toBe(422);
  await expect(banner(page)).toContainText("PIPE_HAS_CUSTOMERS");
  expect(sql(`SELECT count(*) FROM network.pipes WHERE id = ${String(pipe.id)};`)).toEqual(["1"]);
});

/** Another Editor saves the Pipe in their own session. */
async function anotherEditorSaves(browser: Browser, baseURL: string, pipe: Spot): Promise<void> {
  const other = await browser.newContext({ baseURL, ignoreHTTPSErrors: true });
  const theirs = await other.newPage();
  await stubBasemaps(theirs);
  await signIn(theirs, "admin");
  await expect(theirs.getByTestId("current-user")).toBeVisible();
  const [version] = sql(`SELECT version FROM network.pipes WHERE id = ${String(pipe.id)};`);
  const response = await theirs.request.patch(`/api/pipes/${String(pipe.id)}`, {
    // Django checks the Referer of an HTTPS write, as a browser sends it.
    headers: { "X-CSRFToken": await csrfToken(theirs), Referer: `${baseURL}/` },
    data: { version: Number(version), attributes: { notes: "saved by Editor B" } },
  });
  expect(response.status()).toBe(200);
  await other.close();
}

test("a save after another Editor's is STALE_VERSION; Reload keeps the typed input visible", async ({
  page,
  browser,
  baseURL,
}) => {
  const pipe = aPipeSpot(false, 1);
  await selectInEditMode(page, pipe);
  const material = page.getByLabel("Material", { exact: true });
  const typed = (await material.inputValue()) === "HDPE" ? "DCIP" : "HDPE";
  await material.selectOption(typed);

  await anotherEditorSaves(browser, baseURL ?? "", pipe);
  const saved = responseTo(page, "PATCH", /^\/api\/pipes\/\d+$/);
  await page.getByRole("button", { name: "Save" }).click();

  expect((await saved).status()).toBe(409);
  await expect(banner(page)).toContainText("STALE_VERSION");
  await expect(material).toHaveValue(typed);
  await expect(page.getByTestId("unsaved-input")).toContainText(`Material: ${typed}`);
  await banner(page).getByRole("button", { name: "Reload feature" }).click();
  await expect(page.getByTestId("unsaved-input")).toContainText(`Material: ${typed}`);
  await expect(page.getByLabel("Notes", { exact: true })).toHaveValue("saved by Editor B");
});

/** The largest distance (m) between the Node and the ends of its Pipes on it. */
function pipeEndsOff(node: number): number {
  const [off] = sql(`
    SELECT max(st_distance(n.geom, CASE WHEN p.start_node_id = n.id
        THEN st_startpoint(p.geom) ELSE st_endpoint(p.geom) END))
    FROM network.nodes AS n
    INNER JOIN network.pipes AS p ON n.id IN (p.start_node_id, p.end_node_id)
    WHERE n.id = ${String(node)};`);
  return Number(off);
}

test("dragging a Node moves the ends of all its Pipes", async ({ page }) => {
  const junction = aJunctionSpot("through", 0);
  const where = `FROM network.nodes WHERE id = ${String(junction.id)}`;
  const [before] = sql(`SELECT st_astext(geom) ${where};`);
  const point = await showSpot(page, junction);
  await enterEditMode(page);

  await page.getByRole("button", { name: "Move", exact: true }).click();
  const moved = responseTo(page, "PATCH", /^\/api\/nodes\/\d+$/);
  await drag(page, { x: point.x + 2, y: point.y - 2 }, 30, 20);

  expect((await moved).status()).toBe(200);
  const [after] = sql(`SELECT st_astext(geom) ${where};`);
  expect(after).not.toBe(before);
  expect(pipeEndsOff(junction.id)).toBe(0);
});

test("dragging a Pipe's inner vertex never moves its endpoints", async ({ page }) => {
  const vertex = aVertexSpot();
  const ends = `SELECT st_astext(st_startpoint(geom)) || ' ' || st_astext(st_endpoint(geom)),
      st_astext(st_pointn(geom, ${String(vertex.index)}))
    FROM network.pipes WHERE id = ${String(vertex.id)};`;
  const [before] = sql(ends);
  const point = await showSpot(page, vertex);
  await enterEditMode(page);

  await page.getByRole("button", { name: "Move", exact: true }).click();
  const moved = responseTo(page, "PATCH", /^\/api\/pipes\/\d+$/);
  await drag(page, point, -25, 30);

  expect((await moved).status()).toBe(200);
  const [after] = sql(ends);
  const [endsBefore, vertexBefore] = (before ?? "").split("|");
  const [endsAfter, vertexAfter] = (after ?? "").split("|");
  expect(endsAfter).toBe(endsBefore);
  expect(vertexAfter).not.toBe(vertexBefore);
});

test("a Hydrant placed on a dead-end Junction replaces it, with no split", async ({ page }) => {
  const junction = aJunctionSpot("dead-end", 0);
  const point = await showSpot(page, junction);
  await enterEditMode(page);

  await page.getByRole("button", { name: "Place Node on Pipe" }).click();
  await page.getByLabel("Node type").selectOption("Hydrant");
  const placed = responseTo(page, "POST", /^\/api\/nodes\/\d+\/place-hydrant$/);
  await clickMap(page, { x: point.x + 3, y: point.y + 3 });

  expect((await placed).status()).toBe(200);
  await expect(page.getByTestId("feature-title")).toHaveText(/HYD-\d{6}/);
  const gone = `SELECT count(*) FROM network.nodes WHERE id = ${String(junction.id)};`;
  expect(sql(gone)).toEqual(["0"]);
});

test("after the user's own edit, the isolation result is cleared and the toast is shown", async ({
  page,
}) => {
  const pipe = aPipeSpot(true, 1);
  const point = await showSpot(page, pipe);
  await clickMap(page, point);
  await expect(page.getByTestId("feature-title")).toHaveText(` · ${pipe.code}`);
  await page.getByRole("button", { name: "Isolate break on this Pipe" }).click();
  const summary = page.getByRole("tab", { name: "Summary & Valves" });
  await expect(summary).toBeVisible();

  await enterEditMode(page);
  await page.getByLabel("Notes", { exact: true }).fill("checked after the break");
  const saved = responseTo(page, "PATCH", /^\/api\/pipes\/\d+$/);
  await page.getByRole("button", { name: "Save" }).click();

  expect((await saved).status()).toBe(200);
  await expect(page.getByRole("status")).toContainText(
    "Analysis cleared because the network changed",
  );
  await expect(summary).toHaveCount(0);
});
