import { execFileSync } from "node:child_process";
import type { Page } from "@playwright/test";

/** The Pipe style layers (styles/network.json). */
const PIPE_LAYERS = ["pipes-transmission", "pipes-distribution", "pipes-service"];

/** Runs SQL in the e2e stack's database (`just test-e2e` sets E2E_COMPOSE); rows as text. */
export function sql(query: string): string[] {
  const compose = process.env.E2E_COMPOSE;
  if (!compose) throw new Error("E2E_COMPOSE is not set: run the e2e tests with `just test-e2e`");
  const psql = `psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1`;
  const out = execFileSync("sh", ["-c", `${compose} exec -T db sh -c '${psql}'`], {
    cwd: "..",
    input: query,
    encoding: "utf8",
  });
  return out.split("\n").filter((line) => line !== "");
}

/** Waits until the map exists and has drawn every tile it asked for. */
export async function mapIdle(page: Page): Promise<void> {
  await page.waitForFunction(() =>
    Boolean(window.pdamMap?.loaded() && window.pdamMap.areTilesLoaded()),
  );
}

/** Resolves on the map's next `idle`; start it before the action that changes the map. */
export function nextIdle(page: Page): Promise<void> {
  return page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        window.pdamMap?.once("idle", () => {
          resolve();
        });
      }),
  );
}

export async function jumpTo(page: Page, lon: number, lat: number, zoom: number): Promise<void> {
  await mapIdle(page);
  const idle = nextIdle(page);
  await page.evaluate(({ center, z }) => window.pdamMap?.jumpTo({ center, zoom: z }), {
    center: [lon, lat] as [number, number],
    z: zoom,
  });
  await idle;
}

/** The ids of the Pipes the map draws now. */
export function renderedPipeIds(page: Page): Promise<number[]> {
  return page.evaluate((layers) => {
    const features = window.pdamMap?.queryRenderedFeatures({ layers }) ?? [];
    return [...new Set(features.map((feature) => Number(feature.id)))];
  }, PIPE_LAYERS);
}

type Bbox = [number, number, number, number];

/** The lon/lat box of the map's view, grown (or, when negative, shrunk) by `margin` pixels. */
export function viewBbox(page: Page, margin: number): Promise<Bbox> {
  return page.evaluate((px) => {
    const map = window.pdamMap;
    if (!map) throw new Error("no map");
    const { width, height } = map.getCanvas().getBoundingClientRect();
    const sw = map.unproject([-px, height + px]);
    const ne = map.unproject([width + px, -px]);
    return [sw.lng, sw.lat, ne.lng, ne.lat] as Bbox;
  }, margin);
}

/** The ids `network.pipes_filtered(spec)` returns among the Pipes crossing `bbox`. */
export function filteredPipeIds(spec: unknown, bbox: Bbox): number[] {
  const envelope = `st_makeenvelope(${bbox.map(String).join(", ")}, 4326)`;
  const quoted = `'${JSON.stringify(spec).replaceAll("'", "''")}'`;
  return sql(
    `SELECT p.id FROM network.pipes_filtered(${quoted}::jsonb) AS p
     WHERE st_intersects(p.geom, st_transform(${envelope}, 32748));`,
  ).map(Number);
}

/** The filter specs the app keeps in localStorage. */
export async function savedSpecs(page: Page): Promise<Record<string, unknown>> {
  const saved = await page.evaluate(() => window.localStorage.getItem("pdam.filters"));
  return JSON.parse(saved ?? "{}") as Record<string, unknown>;
}

/** Counts the tile requests the page makes from now on. */
export function countTileRequests(page: Page): { count: number } {
  const counter = { count: 0 };
  page.on("request", (request) => {
    if (request.url().includes("/tiles/")) counter.count++;
  });
  return counter;
}
