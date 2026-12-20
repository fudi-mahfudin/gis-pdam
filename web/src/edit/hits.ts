import type { Projection } from "./snapping";

type LngLat = [number, number];

/** A screen point (px). */
export interface Xy {
  x: number;
  y: number;
}

/** A Node or Customer the Move and Delete tools can pick, with the version the editor saw. */
export interface HitPoint {
  id: number;
  version: number;
  lngLat: LngLat;
}

/** A Pipe the Move and Delete tools can pick, with the version the editor saw. */
export interface HitPipe {
  id: number;
  version: number;
  coordinates: LngLat[];
}

/** What the Move and Delete tools pick from. */
export interface HitCandidates {
  nodes: readonly HitPoint[];
  customers: readonly HitPoint[];
  pipes: readonly HitPipe[];
}

/** What a pointer picked: a Node, a Customer, an inner vertex of a Pipe (Move), or a Pipe
 * (Delete). */
export type Hit =
  | { kind: "node" | "customer"; id: number; version: number; lngLat: LngLat }
  | { kind: "vertex"; id: number; version: number; index: number; coordinates: LngLat[] }
  | { kind: "pipe"; id: number; version: number };

export interface HitOptions {
  /** Pixels. */
  tolerance: number;
  /** Pick a Pipe by an inner vertex (Move) rather than anywhere on its line (Delete). */
  vertices: boolean;
}

/** The distance between two screen points (px). */
export const distance = (a: Xy, b: Xy) => Math.hypot(a.x - b.x, a.y - b.y);

function toSegment(p: Xy, a: Xy, b: Xy): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const length2 = dx * dx + dy * dy;
  const t =
    length2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / length2));
  return distance(p, { x: a.x + t * dx, y: a.y + t * dy });
}

/** The distance from `p` to the polyline through `at` (px). */
export function toLine(p: Xy, at: readonly Xy[]): number {
  return Math.min(...at.slice(1).map((b, i) => toSegment(p, at[i] ?? b, b)));
}

/** The nearest of `candidates` within `tolerance`, by `measure`. */
function nearest<T>(candidates: T[], measure: (c: T) => number, tolerance: number): T | null {
  let best: T | null = null;
  let bestDistance = tolerance;
  for (const candidate of candidates) {
    const d = measure(candidate);
    if (d <= bestDistance) {
      best = candidate;
      bestDistance = d;
    }
  }
  return best;
}

/**
 * What the Move or Delete tool picks at `pixel`: the nearest Node within the tolerance (full
 * ones too: they move and delete like any other), else the nearest Customer (it sits on top of
 * its Pipe), else the nearest inner Pipe vertex (Move) or Pipe line (Delete). A Pipe's endpoints
 * are its Nodes, so Move never drags one on its own.
 */
export function hitFeature(
  pixel: Xy,
  view: Projection,
  { nodes, customers, pipes }: HitCandidates,
  options: HitOptions,
): Hit | null {
  const { tolerance } = options;
  const toPoint = (p: HitPoint) => distance(pixel, view.project(...p.lngLat));
  const node = nearest([...nodes], toPoint, tolerance);
  if (node) return { kind: "node", ...node };
  const customer = nearest([...customers], toPoint, tolerance);
  if (customer) return { kind: "customer", ...customer };
  const screen = pipes.map((pipe) => ({
    pipe,
    at: pipe.coordinates.map((c) => view.project(...c)),
  }));
  if (options.vertices) {
    const vertices = screen.flatMap(({ pipe, at }) =>
      at.slice(1, -1).map((xy, i) => ({ pipe, xy, index: i + 1 })),
    );
    const vertex = nearest(vertices, ({ xy }) => distance(pixel, xy), tolerance);
    if (!vertex) return null;
    const { id, version, coordinates } = vertex.pipe;
    return { kind: "vertex", id, version, index: vertex.index, coordinates };
  }
  const measure = ({ at }: (typeof screen)[number]) => toLine(pixel, at);
  const line = nearest(screen, measure, tolerance);
  return line ? { kind: "pipe", id: line.pipe.id, version: line.pipe.version } : null;
}
