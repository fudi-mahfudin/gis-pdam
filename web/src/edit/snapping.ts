import Flatbush from "flatbush";

type LngLat = [number, number];

/** A Node in the snapping index. `full`: it has the most Pipes its type takes (from `db/`). */
export interface SnapNode {
  id: number;
  lngLat: LngLat;
  full: boolean;
}

/** A Pipe in the snapping index, with the version the editor saw. */
export interface SnapPipe {
  id: number;
  version: number;
  coordinates: LngLat[];
}

/** What a position snapped to: a Node, or a point on a Pipe. */
export type SnapTarget =
  { kind: "node"; id: number } | { kind: "pipe"; id: number; version: number };

export interface Snap {
  position: LngLat;
  target: SnapTarget;
}

/** The map's lon/lat ↔ container-pixel conversion (terra-draw's `SnappableContext`). */
export interface Projection {
  project: (lng: number, lat: number) => { x: number; y: number };
  unproject: (x: number, y: number) => { lng: number; lat: number };
}

export interface SnapOptions {
  /** Pixels. */
  tolerance: number;
  /** Whether Nodes are targets (Draw Pipe) or only Pipes (Place Node on Pipe). */
  nodes: boolean;
}

interface Segment {
  pipe: SnapPipe;
  a: LngLat;
  b: LngLat;
}

/** terra-draw's coordinate precision: it rejects features with more decimals. */
const round = (value: number) => Math.round(value * 1e9) / 1e9;

function buildIndex<T>(items: readonly T[], box: (item: T) => [number, number, number, number]) {
  if (items.length === 0) return null;
  const index = new Flatbush(items.length);
  for (const item of items) index.add(...box(item));
  index.finish();
  return index;
}

/**
 * Our snapping module (ADR 0004): a flatbush index over the Nodes and Pipe segments loaded for
 * the viewport in Edit Mode. `snap` is fast enough for terra-draw's synchronous `toCustom`,
 * called on every pointer move: it snaps to the nearest Node within the tolerance (never one
 * that is `full`), else to the nearest point on a Pipe segment within it, else to nothing.
 */
export class SnapIndex {
  private readonly nodes: SnapNode[];
  private readonly segments: Segment[];
  private readonly nodeIndex: Flatbush | null;
  private readonly segmentIndex: Flatbush | null;

  constructor(nodes: readonly SnapNode[], pipes: readonly SnapPipe[]) {
    this.nodes = nodes.filter((node) => !node.full);
    this.segments = pipes.flatMap((pipe) =>
      pipe.coordinates.slice(1).map((b, i) => ({ pipe, a: pipe.coordinates[i] ?? b, b })),
    );
    this.nodeIndex = buildIndex(this.nodes, ({ lngLat: [x, y] }) => [x, y, x, y]);
    this.segmentIndex = buildIndex(this.segments, ({ a, b }) => [
      Math.min(a[0], b[0]),
      Math.min(a[1], b[1]),
      Math.max(a[0], b[0]),
      Math.max(a[1], b[1]),
    ]);
  }

  /** The snap for a pointer at `pixel` (container pixels), or null. */
  snap(pixel: { x: number; y: number }, view: Projection, options: SnapOptions): Snap | null {
    const { tolerance } = options;
    const corner1 = view.unproject(pixel.x - tolerance, pixel.y - tolerance);
    const corner2 = view.unproject(pixel.x + tolerance, pixel.y + tolerance);
    const box = [
      Math.min(corner1.lng, corner2.lng),
      Math.min(corner1.lat, corner2.lat),
      Math.max(corner1.lng, corner2.lng),
      Math.max(corner1.lat, corner2.lat),
    ] as const;
    const node = options.nodes ? this.nearestNode(pixel, view, tolerance, box) : null;
    return node ?? this.nearestSegment(pixel, view, tolerance, box);
  }

  private nearestNode(
    pixel: { x: number; y: number },
    view: Projection,
    tolerance: number,
    box: readonly [number, number, number, number],
  ): Snap | null {
    let best: Snap | null = null;
    let bestDistance = tolerance;
    for (const i of this.nodeIndex?.search(...box) ?? []) {
      const node = this.nodes[i];
      if (!node) continue;
      const { x, y } = view.project(...node.lngLat);
      const distance = Math.hypot(x - pixel.x, y - pixel.y);
      if (distance <= bestDistance) {
        bestDistance = distance;
        best = { position: node.lngLat, target: { kind: "node", id: node.id } };
      }
    }
    return best;
  }

  private nearestSegment(
    pixel: { x: number; y: number },
    view: Projection,
    tolerance: number,
    box: readonly [number, number, number, number],
  ): Snap | null {
    let best: Snap | null = null;
    let bestDistance = tolerance;
    for (const i of this.segmentIndex?.search(...box) ?? []) {
      const segment = this.segments[i];
      if (!segment) continue;
      const a = view.project(...segment.a);
      const b = view.project(...segment.b);
      const t = alongSegment(pixel, a, b);
      const distance = Math.hypot(a.x + t * (b.x - a.x) - pixel.x, a.y + t * (b.y - a.y) - pixel.y);
      if (distance <= bestDistance) {
        bestDistance = distance;
        const { pipe } = segment;
        best = {
          position: [
            round(segment.a[0] + t * (segment.b[0] - segment.a[0])),
            round(segment.a[1] + t * (segment.b[1] - segment.a[1])),
          ],
          target: { kind: "pipe", id: pipe.id, version: pipe.version },
        };
      }
    }
    return best;
  }
}

/** Where on segment a→b (0…1) the point nearest `p` lies, all in pixels. */
function alongSegment(
  p: { x: number; y: number },
  a: { x: number; y: number },
  b: { x: number; y: number },
): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const length2 = dx * dx + dy * dy;
  if (length2 === 0) return 0;
  return Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / length2));
}
