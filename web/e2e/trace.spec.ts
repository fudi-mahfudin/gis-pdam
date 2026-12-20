import { expect, test, type Page } from "@playwright/test";
import { mapIdle, sql } from "./filtering";
import { KARAWACI, signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

interface Hydrant {
  id: number;
  assetCode: string;
  sourceId: number;
  pipes: number;
}

/** A Hydrant with an Upstream path, and the Source that path starts at. */
function aHydrant(): Hydrant {
  const [row] = sql(`
    SELECT n.id, n.asset_code,
           (SELECT s.id FROM network.nodes AS s WHERE s.node_type = 'Source' ORDER BY s.id LIMIT 1),
           jsonb_array_length(t.result -> 'pipes')
    FROM network.nodes AS n
    CROSS JOIN LATERAL (SELECT network.trace('nodes', n.id, 'upstream') AS result) AS t
    WHERE n.node_type = 'Hydrant' AND jsonb_array_length(t.result -> 'pipes') > 0
    ORDER BY n.id
    LIMIT 1;`);
  const [id, assetCode, sourceId, pipes] = (row ?? "").split("|");
  return {
    id: Number(id),
    assetCode: assetCode ?? "",
    sourceId: Number(sourceId),
    pipes: Number(pipes),
  };
}

/** Selects a Node by its Asset Code from the header search (a Hydrant sits metres off its tee). */
async function selectByCode(page: Page, code: string): Promise<void> {
  await page.getByRole("searchbox", { name: "Search" }).fill(code);
  await page
    .getByRole("group", { name: "Node" })
    .getByRole("option")
    .filter({ hasText: code })
    .click();
  await expect(page.getByTestId("feature-title")).toHaveText(` · ${code}`);
}

async function highlightedIds(page: Page, layer: string) {
  await mapIdle(page);
  const filter = (await page.evaluate((id) => window.pdamMap?.getFilter(id), layer)) as unknown[];
  return (filter[2] as [string, number[]])[1];
}

test("from a Hydrant, Upstream draws a green path to the Source", async ({ page }) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  const hydrant = aHydrant();

  await selectByCode(page, hydrant.assetCode);
  await page.getByRole("button", { name: "↑ Upstream" }).click();

  const dock = page.getByRole("region", { name: "Results" });
  const tab = dock.getByRole("tab", { name: `Pipes (${String(hydrant.pipes)})` });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  await expect(dock.getByRole("table").locator("tbody tr").first()).toContainText("Upstream");

  expect(await highlightedIds(page, "analysis-trace-pipes")).toHaveLength(hydrant.pipes);
  const nodes = await highlightedIds(page, "analysis-trace-nodes");
  expect(nodes[0]).toBe(hydrant.sourceId);
  expect(nodes.at(-1)).toBe(hydrant.id);
  const colour = await page.evaluate(() =>
    window.pdamMap?.getPaintProperty("analysis-trace-pipes", "line-color"),
  );
  expect(colour).toBe("#00c853");
});
