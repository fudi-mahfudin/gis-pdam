import { expect, type Page } from "@playwright/test";

type Xy = { x: number; y: number };
type Position = number[];
interface Feature {
  id: number;
  geometry: { coordinates: Position | Position[] };
  properties: Record<string, unknown>;
}
interface Collection {
  features: Feature[];
}

/** A Junction and a point in the middle of a Distribution Pipe not on it, on screen. */
export interface TeeCase {
  junction: { id: number; at: Xy };
  pipe: { id: number; at: Xy; normal: Xy };
}

/** The editor's GeoJSON for the map's view, as the browser's Edit Mode loads it. */
async function viewFeatures(page: Page, layer: "pipes" | "nodes"): Promise<Collection> {
  const bbox = await page.evaluate(() => window.pdamMap?.getBounds().toArray().flat().join(","));
  const response = await page.request.get(`/api/${layer}?bbox=${bbox ?? ""}`);
  expect(response.status()).toBe(200);
  return (await response.json()) as Collection;
}

/**
 * Finds a tee case in the current view: a Junction with free room around it, and the middle of
 * a long Distribution Pipe segment 80–250 px away with no Node or other Pipe within 20 px, so a
 * click a few pixels off either can only snap to the intended feature.
 */
export async function findTeeCase(page: Page): Promise<TeeCase | null> {
  const [pipes, nodes] = await Promise.all([
    viewFeatures(page, "pipes"),
    viewFeatures(page, "nodes"),
  ]);
  return page.evaluate(
    ({ pipes, nodes }) => {
      const map = window.pdamMap;
      if (!map) return null;
      const px = (p: Position): Xy => map.project([p[0] ?? 0, p[1] ?? 0]);
      const dist = (a: Xy, b: Xy) => Math.hypot(a.x - b.x, a.y - b.y);
      const toSegment = (p: Xy, a: Xy, b: Xy) => {
        const dx = b.x - a.x,
          dy = b.y - a.y,
          l2 = dx * dx + dy * dy;
        const t =
          l2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2));
        return dist(p, { x: a.x + t * dx, y: a.y + t * dy });
      };
      const { clientWidth: width, clientHeight: height } = map.getContainer();
      const inside = (p: Xy) => p.x > 80 && p.y > 80 && p.x < width - 80 && p.y < height - 80;
      const nodePx = nodes.features.map((n) => ({ n, at: px(n.geometry.coordinates as Position) }));
      const segments = pipes.features.flatMap((p) => {
        const line = (p.geometry.coordinates as Position[]).map(px);
        return line.slice(1).map((b, i) => ({ p, a: line[i] ?? b, b }));
      });
      const clearOf = (at: Xy, pipeId: number | null, nodeId: number | null) =>
        nodePx.every(({ n, at: q }) => n.id === nodeId || dist(q, at) > 20) &&
        segments.every(({ p, a, b }) => p.id === pipeId || toSegment(at, a, b) > 20);
      const junctions = nodePx.filter(
        ({ n, at }) => n.properties.node_type === "Junction" && !n.properties.full && inside(at),
      );
      for (const { p, a, b } of segments) {
        if (p.properties.pipe_class !== "Distribution" || dist(a, b) < 60) continue;
        const middle = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
        if (!inside(middle) || !clearOf(middle, p.id, null)) continue;
        const ends = [p.properties.start_node_id, p.properties.end_node_id];
        const junction = junctions.find(
          ({ n, at }) =>
            !ends.includes(n.id) &&
            dist(at, middle) > 80 &&
            dist(at, middle) < 250 &&
            nodePx.every(({ n: other, at: q }) => other.id === n.id || dist(q, at) > 20),
        );
        if (!junction) continue;
        const length = dist(a, b);
        const normal = { x: -(b.y - a.y) / length, y: (b.x - a.x) / length };
        return {
          junction: { id: junction.n.id, at: junction.at },
          pipe: { id: p.id, at: middle, normal },
        };
      }
      return null;
    },
    { pipes, nodes },
  );
}

/** A click as a user makes it: the pointer travels there first (terra-draw snaps on move). */
export async function clickMap(page: Page, at: Xy): Promise<void> {
  const box = await page.getByTestId("map").boundingBox();
  const x = (box?.x ?? 0) + at.x;
  const y = (box?.y ?? 0) + at.y;
  await page.mouse.move(x - 30, y - 20);
  await page.mouse.move(x, y, { steps: 8 });
  await page.mouse.down();
  await page.mouse.up();
}

/** The csrftoken cookie, for write calls made by the test itself. */
export async function csrfToken(page: Page): Promise<string> {
  const cookies = await page.context().cookies();
  return cookies.find((cookie) => cookie.name === "csrftoken")?.value ?? "";
}
