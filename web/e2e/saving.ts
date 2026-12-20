import { expect, type Page, type Response } from "@playwright/test";
import { jumpTo, mapIdle, sql } from "./filtering";

/** A feature and a point on it (lon/lat) that nothing else is near, picked in the database. */
export interface Spot {
  id: number;
  code: string;
  lon: number;
  lat: number;
}

/** Nothing else within this many metres of a spot (≈40 px at z17): a click there is unambiguous. */
const CLEAR_M = 25;

export function spot(row: string | undefined): Spot {
  const [id, code, lon, lat] = (row ?? "").split("|");
  if (!id) throw new Error("no feature in the dataset fits this test");
  return { id: Number(id), code: code ?? "", lon: Number(lon), lat: Number(lat) };
}

/** No Node, Customer or other Pipe near `here` (a geometry expression), but `pipe`. */
export function clearOf(here: string, pipe: string, node = "0"): string {
  return `NOT EXISTS (SELECT FROM network.nodes AS n
            WHERE n.id <> ${node} AND st_dwithin(n.geom, ${here}, ${String(CLEAR_M)}))
      AND NOT EXISTS (SELECT FROM network.customers AS k WHERE st_dwithin(k.geom, ${here}, ${String(CLEAR_M)}))
      AND NOT EXISTS (SELECT FROM network.pipes AS o
            WHERE o.id <> ${pipe} AND st_dwithin(o.geom, ${here}, ${String(CLEAR_M)}))`;
}

/**
 * A Distribution Pipe (with or without Customers) and a point on it with nothing else near;
 * `offset` picks another one, so tests on one stack each get their own.
 */
export function aPipeSpot(withCustomers: boolean, offset: number): Spot {
  const customers = withCustomers ? "EXISTS" : "NOT EXISTS";
  const [row] = sql(`
    SELECT p.id, p.asset_code, st_x(st_transform(c.here, 4326)), st_y(st_transform(c.here, 4326))
    FROM network.pipes AS p
    CROSS JOIN LATERAL (SELECT st_lineinterpolatepoint(p.geom, 0.5) AS here) AS c
    WHERE p.pipe_class = 'Distribution' AND p.asset_status = 'In Service' AND p.length_m > 80
      AND ${customers} (SELECT FROM network.customers AS k WHERE k.pipe_id = p.id)
      AND ${clearOf("c.here", "p.id")}
    ORDER BY p.id DESC
    OFFSET ${String(offset)} LIMIT 1;`);
  return spot(row);
}

/** A Junction with `degree` Pipes (or `minDegree` and more) and nothing else near it. */
export function aJunctionSpot(degree: "dead-end" | "through", offset: number): Spot {
  const test = degree === "dead-end" ? "= 1" : ">= 2";
  const [row] = sql(`
    SELECT n.id, n.asset_code, st_x(st_transform(n.geom, 4326)), st_y(st_transform(n.geom, 4326))
    FROM network.nodes AS n
    WHERE n.node_type = 'Junction' AND network.node_degree(n.id) ${test}
      AND NOT EXISTS (SELECT FROM network.nodes AS o
            WHERE o.id <> n.id AND st_dwithin(o.geom, n.geom, ${String(CLEAR_M * 2)}))
      AND NOT EXISTS (SELECT FROM network.customers AS k WHERE st_dwithin(k.geom, n.geom, ${String(CLEAR_M)}))
      AND NOT EXISTS (SELECT FROM network.pipes AS o
            WHERE n.id NOT IN (o.start_node_id, o.end_node_id)
              AND st_dwithin(o.geom, n.geom, ${String(CLEAR_M * 2)}))
    ORDER BY n.id DESC
    OFFSET ${String(offset)} LIMIT 1;`);
  return spot(row);
}

/** A Pipe with an inner vertex (lon/lat in the spot) that nothing else is near. */
export function aVertexSpot(): Spot & { index: number } {
  const [row] = sql(`
    SELECT p.id, p.asset_code, st_x(st_transform(v.geom, 4326)), st_y(st_transform(v.geom, 4326)),
           v.path[1]
    FROM network.pipes AS p
    CROSS JOIN LATERAL st_dumppoints(p.geom) AS v
    WHERE st_npoints(p.geom) >= 3 AND v.path[1] NOT IN (1, st_npoints(p.geom))
      AND st_distance(v.geom, st_startpoint(p.geom)) > ${String(CLEAR_M * 2)}
      AND st_distance(v.geom, st_endpoint(p.geom)) > ${String(CLEAR_M * 2)}
      AND ${clearOf("v.geom", "p.id")}
    ORDER BY p.id DESC
    LIMIT 1;`);
  const index = Number((row ?? "").split("|")[4]);
  return { ...spot(row), index };
}

/** Jumps to the spot at z17 and returns its position in map pixels. */
export async function showSpot(page: Page, at: Spot): Promise<{ x: number; y: number }> {
  await jumpTo(page, at.lon, at.lat, 17);
  await mapIdle(page);
  const point = await page.evaluate(([x, y]) => window.pdamMap?.project([x, y]) ?? null, [
    at.lon,
    at.lat,
  ] as const);
  expect(point).not.toBeNull();
  return { x: point?.x ?? 0, y: point?.y ?? 0 };
}

/** Drags on the map from `from` by (`dx`, `dy`) pixels, as a user does with the mouse. */
export async function drag(
  page: Page,
  from: { x: number; y: number },
  dx: number,
  dy: number,
): Promise<void> {
  const box = await page.getByTestId("map").boundingBox();
  const x = (box?.x ?? 0) + from.x;
  const y = (box?.y ?? 0) + from.y;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + dx, y + dy, { steps: 10 });
  await page.mouse.up();
}

/** The next response to `method` on a path matching `path`. */
export function responseTo(page: Page, method: string, path: RegExp): Promise<Response> {
  return page.waitForResponse(
    (r) => path.test(new URL(r.url()).pathname) && r.request().method() === method,
  );
}

/** Turns Edit Mode on and waits for the snapping data of the view. */
export async function enterEditMode(page: Page): Promise<void> {
  const loaded = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/nodes");
  await page.getByRole("button", { name: "Edit Mode" }).click();
  await loaded;
}
