import { expect, type Page } from "@playwright/test";

interface Xy {
  x: number;
  y: number;
}
interface Feature {
  id: number;
  geometry: { coordinates: unknown };
  properties: Record<string, unknown>;
}
interface Collection {
  features: Feature[];
}
/** A Node or Pipe with its position(s) in map pixels. */
interface OnScreen {
  feature: Feature;
  at: Xy[];
}

/** A Junction and a point in the middle of a Distribution Pipe not on it, on screen. */
export interface TeeCase {
  junction: { id: number; at: Xy };
  pipe: { id: number; at: Xy; normal: Xy };
}

/** Room a target needs around it: nothing else within this many pixels. */
const CLEAR = 20;
const MARGIN = 80;

/** The editor's GeoJSON for the map's view, as the browser's Edit Mode loads it. */
async function viewFeatures(page: Page, layer: "pipes" | "nodes"): Promise<Collection> {
  const bbox = await page.evaluate(() => window.pdamMap?.getBounds().toArray().flat().join(","));
  const response = await page.request.get(`/api/${layer}?bbox=${bbox ?? ""}`);
  expect(response.status()).toBe(200);
  return (await response.json()) as Collection;
}

/** `features` with their coordinates projected to map pixels by the live map. */
function onScreen(page: Page, features: Feature[]): Promise<OnScreen[]> {
  return page.evaluate((list) => {
    const map = window.pdamMap;
    return list.map((feature) => {
      const raw = feature.geometry.coordinates as number[] | number[][];
      const line = typeof raw[0] === "number" ? [raw as number[]] : (raw as number[][]);
      return {
        feature,
        at: line.map(([lng = 0, lat = 0]) => map?.project([lng, lat]) ?? { x: 0, y: 0 }),
      };
    });
  }, features);
}

const dist = (a: Xy, b: Xy) => Math.hypot(a.x - b.x, a.y - b.y);
const mid = (a: Xy, b: Xy) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

function toSegment(p: Xy, a: Xy, b: Xy): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const l2 = dx * dx + dy * dy;
  const t = l2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2));
  return dist(p, { x: a.x + t * dx, y: a.y + t * dy });
}

class Scene {
  readonly segments: { pipe: Feature; a: Xy; b: Xy }[];

  constructor(
    readonly pipes: OnScreen[],
    readonly nodes: OnScreen[],
    readonly size: Xy,
  ) {
    this.segments = pipes.flatMap(({ feature, at }) =>
      at.slice(1).map((b, i) => ({ pipe: feature, a: at[i] ?? b, b })),
    );
  }

  inside(p: Xy): boolean {
    return p.x > MARGIN && p.y > MARGIN && p.x < this.size.x - MARGIN && p.y < this.size.y - MARGIN;
  }

  /** Nothing but the given Pipe and Node within CLEAR px of `p`. */
  clear(p: Xy, pipeId: number | null, nodeId: number | null): boolean {
    return (
      this.nodes.every(({ feature, at }) => feature.id === nodeId || dist(at[0] ?? p, p) > CLEAR) &&
      this.segments.every(({ pipe, a, b }) => pipe.id === pipeId || toSegment(p, a, b) > CLEAR)
    );
  }
}

function junctionFor(scene: Scene, pipe: Feature, middle: Xy): OnScreen | undefined {
  const ends = [pipe.properties.start_node_id, pipe.properties.end_node_id];
  return scene.nodes.find(({ feature, at: [at = middle] }) => {
    const span = dist(at, middle);
    return (
      feature.properties.node_type === "Junction" &&
      !feature.properties.full &&
      !ends.includes(feature.id) &&
      scene.inside(at) &&
      span > 80 &&
      span < 250 &&
      scene.nodes.every(
        ({ feature: other, at: [q = at] }) => other.id === feature.id || dist(q, at) > CLEAR,
      ) &&
      // The new Pipe's middle (where the Valve goes) must be clear of every other feature.
      scene.clear(mid(at, middle), null, null)
    );
  });
}

function pickTeeCase(scene: Scene): TeeCase | null {
  for (const { pipe, a, b } of scene.segments) {
    if (pipe.properties.pipe_class !== "Distribution" || dist(a, b) < 60) continue;
    const middle = mid(a, b);
    if (!scene.inside(middle) || !scene.clear(middle, pipe.id, null)) continue;
    const junction = junctionFor(scene, pipe, middle);
    if (!junction) continue;
    const length = dist(a, b);
    const normal = { x: -(b.y - a.y) / length, y: (b.x - a.x) / length };
    return {
      junction: { id: junction.feature.id, at: junction.at[0] ?? middle },
      pipe: { id: pipe.id, at: middle, normal },
    };
  }
  return null;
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
  const size = await page.evaluate(() => {
    const container = window.pdamMap?.getContainer();
    return { x: container?.clientWidth ?? 0, y: container?.clientHeight ?? 0 };
  });
  const scene = new Scene(
    await onScreen(page, pipes.features),
    await onScreen(page, nodes.features),
    size,
  );
  return pickTeeCase(scene);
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
