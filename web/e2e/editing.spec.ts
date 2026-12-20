import { expect, test, type Page, type Response } from "@playwright/test";
import { clickMap, csrfToken, findTeeCase, type TeeCase } from "./editing";
import { jumpTo, mapIdle } from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

// S7, the ADR 0004 gate: snapping, drawing into a Pipe (a tee) and Place Valve, in each browser.

interface ChangeSet {
  created: {
    pipes: { id: number; properties: Record<string, unknown> }[];
    nodes: { id: number; properties: Record<string, unknown> }[];
  };
  updated: { pipes: { id: number }[] };
  feature: { layer: string; id: number };
}

/** Views across Karawaci at z17, tried in turn until one holds a tee case. */
const VIEWS: [number, number][] = [
  [106.615, -6.1825],
  [106.61, -6.19],
  [106.62, -6.175],
  [106.607, -6.2],
  [106.625, -6.195],
];

async function teeCase(page: Page): Promise<TeeCase> {
  for (const [lon, lat] of VIEWS) {
    await jumpTo(page, lon, lat, 17);
    const found = await findTeeCase(page);
    if (found) return found;
  }
  throw new Error("no Junction near the middle of a Distribution Pipe in any view");
}

function changeSetOf(page: Page, path: RegExp): Promise<Response> {
  return page.waitForResponse(
    (r) => path.test(new URL(r.url()).pathname) && r.request().method() === "POST",
  );
}

async function enterEditMode(page: Page): Promise<void> {
  const loaded = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/nodes");
  await page.getByRole("button", { name: "Edit Mode" }).click();
  await expect(page.getByRole("button", { name: "Edit Mode" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await loaded;
}

async function renderedPipeIdsNow(page: Page): Promise<number[]> {
  await mapIdle(page);
  return page.evaluate(() => {
    const features =
      window.pdamMap?.queryRenderedFeatures().filter((f) => f.source === "pipes") ?? [];
    return [...new Set(features.map((f) => Number(f.id)))];
  });
}

test("an Editor draws a Pipe from a Junction into a Pipe (a tee), then places a Valve on it", async ({
  page,
}) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  await stubBasemaps(page);
  await signIn(page, "admin");
  await mapIdle(page);
  const found = await teeCase(page);
  await enterEditMode(page);

  // Snapping: both clicks land 6 px off their target, and the server sees them on it.
  await page.getByRole("button", { name: "Draw Pipe" }).click();
  await clickMap(page, { x: found.junction.at.x + 5, y: found.junction.at.y - 3 });
  const off = {
    x: found.pipe.at.x + 6 * found.pipe.normal.x,
    y: found.pipe.at.y + 6 * found.pipe.normal.y,
  };
  const drawn = changeSetOf(page, /^\/api\/pipes$/);
  await clickMap(page, off);
  await clickMap(page, off);
  const response = await drawn;
  expect(response.status(), await response.text()).toBe(200);
  const tee = (await response.json()) as ChangeSet;

  const [junction] = tee.created.nodes;
  expect(junction?.properties.node_type).toBe("Junction");
  expect(tee.updated.pipes.map((p) => p.id)).toEqual([found.pipe.id]);
  const newPipe = tee.created.pipes.find((p) => p.id === tee.feature.id);
  expect(newPipe?.properties.start_node_id).toBe(found.junction.id);
  expect(newPipe?.properties.end_node_id).toBe(junction?.id);
  const threePipes = [found.pipe.id, ...tee.created.pipes.map((p) => p.id)];
  expect(threePipes).toHaveLength(3);
  await expect.poll(() => renderedPipeIdsNow(page)).toEqual(expect.arrayContaining(threePipes));
  await expect(page.getByTestId("feature-title")).toHaveText(/PIP-\d{6}/);

  // Place Valve: the middle of the new Pipe, 4 px off it.
  await page.getByRole("button", { name: "Place Node on Pipe" }).click();
  const teePx = { x: found.pipe.at.x, y: found.pipe.at.y };
  const middle = {
    x: (found.junction.at.x + teePx.x) / 2 + 3,
    y: (found.junction.at.y + teePx.y) / 2 + 2,
  };
  const placed = changeSetOf(page, /^\/api\/pipes\/\d+\/insert-node$/);
  await clickMap(page, middle);
  const valveResponse = await placed;
  expect(valveResponse.status(), await valveResponse.text()).toBe(200);
  const split = (await valveResponse.json()) as ChangeSet;
  expect(split.updated.pipes.map((p) => p.id)).toEqual([newPipe?.id]);
  expect(split.feature.layer).toBe("nodes");
  await expect(page.getByTestId("feature-title")).toHaveText(/VLV-\d{6}/);
  await page.getByText("History", { exact: true }).click();
  await expect(page.getByRole("list", { name: "History" })).toContainText("insert-node");
});

test("a Viewer sees no Edit Mode toggle, and their write calls are refused", async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
  await expect(page.getByTestId("current-user")).toContainText("Viewer");

  await expect(page.getByRole("button", { name: "Edit Mode" })).toHaveCount(0);
  const headers = { "X-CSRFToken": await csrfToken(page) };
  const draw = await page.request.post("/api/pipes", { headers, data: {} });
  const place = await page.request.post("/api/pipes/1/insert-node", { headers, data: {} });
  const snapping = await page.request.get("/api/pipes?bbox=106.6,-6.2,106.61,-6.19");
  expect([draw.status(), place.status(), snapping.status()]).toEqual([403, 403, 403]);
});
