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

/**
 * Views across Karawaci at z17, tried in turn until one holds a tee case. Each browser project
 * has its own, since the projects run at once and must not split the same Pipe.
 */
const VIEWS: Record<string, [number, number][]> = {
  chromium: [
    [106.615, -6.1825],
    [106.61, -6.19],
    [106.62, -6.175],
  ],
  firefox: [
    [106.607, -6.2],
    [106.625, -6.195],
    [106.605, -6.165],
  ],
};

async function teeCase(page: Page, project: string): Promise<TeeCase> {
  for (const [lon, lat] of VIEWS[project] ?? []) {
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

/** Signs in as an Admin, finds a tee case, and turns Edit Mode on. */
async function editorAtATeeCase(page: Page, project: string): Promise<TeeCase> {
  await stubBasemaps(page);
  await signIn(page, "admin");
  await mapIdle(page);
  const found = await teeCase(page, project);
  await enterEditMode(page);
  return found;
}

/** Draws from just off the Junction to just off the Pipe's middle; returns the change set. */
async function drawTee(page: Page, found: TeeCase): Promise<ChangeSet> {
  await page.getByRole("button", { name: "Draw Pipe" }).click();
  await clickMap(page, { x: found.junction.at.x + 5, y: found.junction.at.y - 3 });
  const { at, normal } = found.pipe;
  const off = { x: at.x + 6 * normal.x, y: at.y + 6 * normal.y };
  const drawn = changeSetOf(page, /^\/api\/pipes$/);
  await clickMap(page, off);
  await clickMap(page, off); // the last vertex again finishes the line
  const response = await drawn;
  expect(response.status(), await response.text()).toBe(200);
  return (await response.json()) as ChangeSet;
}

/** Places a Valve with a click a few pixels off the middle of the new Pipe. */
async function placeValve(page: Page, found: TeeCase): Promise<ChangeSet> {
  await page.getByRole("button", { name: "Place Node on Pipe" }).click();
  const middle = {
    x: (found.junction.at.x + found.pipe.at.x) / 2 + 3,
    y: (found.junction.at.y + found.pipe.at.y) / 2 + 2,
  };
  const placed = changeSetOf(page, /^\/api\/pipes\/\d+\/insert-node$/);
  await clickMap(page, middle);
  const response = await placed;
  expect(response.status(), await response.text()).toBe(200);
  return (await response.json()) as ChangeSet;
}

test("an Editor draws a Pipe from a Junction into a Pipe (a tee), then places a Valve on it", async ({
  page,
}, testInfo) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  const found = await editorAtATeeCase(page, testInfo.project.name);

  // Snapping: both clicks land a few px off their targets, and the server sees them on them.
  const tee = await drawTee(page, found);
  const [junction] = tee.created.nodes;
  expect(junction?.properties.node_type).toBe("Junction");
  expect(tee.updated.pipes.map((p) => p.id)).toEqual([found.pipe.id]);
  const newPipe = tee.created.pipes.find((p) => p.id === tee.feature.id);
  expect(newPipe?.properties).toMatchObject({
    start_node_id: found.junction.id,
    end_node_id: junction?.id,
  });
  const threePipes = [found.pipe.id, ...tee.created.pipes.map((p) => p.id)];
  expect(threePipes).toHaveLength(3);
  await expect.poll(() => renderedPipeIdsNow(page)).toEqual(expect.arrayContaining(threePipes));
  await expect(page.getByTestId("feature-title")).toHaveText(/PIP-\d{6}/);

  const split = await placeValve(page, found);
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
