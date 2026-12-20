import { expect, type Page } from "@playwright/test";
import { jumpTo, sql } from "./filtering";

/** A break to isolate in the Karawaci dataset, and where to click to select its Pipe. */
export interface Break {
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
export function aTertiaryBreak(): Break {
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

export async function selectPipeAt(page: Page, lon: number, lat: number): Promise<void> {
  await jumpTo(page, lon, lat, 17);
  const point = await page.evaluate(([x, y]) => window.pdamMap?.project([x, y]) ?? null, [
    lon,
    lat,
  ] as const);
  expect(point).not.toBeNull();
  await page.getByTestId("map").click({ position: { x: point?.x ?? 0, y: point?.y ?? 0 } });
}

export function count(page: Page, key: string) {
  return page.getByTestId(`count-${key}`).locator("dd");
}

/** The results dock. */
export function dock(page: Page) {
  return page.getByRole("region", { name: "Results" });
}
