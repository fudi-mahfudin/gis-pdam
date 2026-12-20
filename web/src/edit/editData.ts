import type { ChangeSet, CustomerFeature, NodeFeature, PipeFeature } from "../api/client";
import { hitFeature, type Hit, type HitCandidates, type HitOptions } from "./hits";
import { SnapIndex, type Projection } from "./snapping";

type LngLat = [number, number];

function lngLat(value: unknown): LngLat {
  const [lng, lat] = Array.isArray(value) ? (value as unknown[]) : [];
  return [Number(lng), Number(lat)];
}

function lineOf(pipe: PipeFeature): LngLat[] {
  const { coordinates } = pipe.geometry;
  return Array.isArray(coordinates) ? coordinates.map(lngLat) : [];
}

/** `features` keyed by id, with `changeSet`'s `layer` applied: deleted ones go, the server's
 * created and updated ones replace ours. */
function applied<F extends { id: number }>(
  features: ReadonlyMap<number, F>,
  deleted: readonly number[],
  changed: readonly F[],
): F[] {
  const next = new Map(features);
  for (const id of deleted) next.delete(id);
  for (const feature of changed) next.set(feature.id, feature);
  return [...next.values()];
}

const byId = <F extends { id: number }>(features: readonly F[]) =>
  new Map(features.map((f) => [f.id, f]));

/**
 * The Pipes, Nodes and Customers loaded for the viewport in Edit Mode, kept current by applying
 * change sets (never predicted: the server's features replace ours), and the snapping index
 * over the Pipes and Nodes.
 */
export class EditData {
  private readonly pipes: ReadonlyMap<number, PipeFeature>;
  private readonly nodes: ReadonlyMap<number, NodeFeature>;
  private readonly customers: ReadonlyMap<number, CustomerFeature>;
  private snapIndex: SnapIndex | null = null;

  constructor(
    pipes: readonly PipeFeature[],
    nodes: readonly NodeFeature[],
    customers: readonly CustomerFeature[],
  ) {
    this.pipes = byId(pipes);
    this.nodes = byId(nodes);
    this.customers = byId(customers);
  }

  /** This data with `changeSet` applied. */
  apply({ created, updated, deleted }: ChangeSet): EditData {
    return new EditData(
      applied(this.pipes, deleted.pipes, [...created.pipes, ...updated.pipes]),
      applied(this.nodes, deleted.nodes, [...created.nodes, ...updated.nodes]),
      applied(this.customers, deleted.customers, [...created.customers, ...updated.customers]),
    );
  }

  pipeIds(): number[] {
    return [...this.pipes.keys()].sort((a, b) => a - b);
  }

  nodeIds(): number[] {
    return [...this.nodes.keys()].sort((a, b) => a - b);
  }

  /** The version of Node `id` as loaded, or null if it is not in the data. */
  nodeVersion(id: number): number | null {
    return this.nodes.get(id)?.properties.version ?? null;
  }

  /** The Pipe a Customer is on, as loaded, or null if it is not in the data. */
  customerPipe(id: number): number | null {
    return this.customers.get(id)?.properties.pipe_id ?? null;
  }

  /** What the Move or Delete tool picks at `pixel` (container pixels). */
  hit(pixel: { x: number; y: number }, view: Projection, options: HitOptions): Hit | null {
    return hitFeature(pixel, view, this.candidates(), options);
  }

  /** The Pipe under `pixel` within `tolerance` px (Add Customer's Pick on map), or null. */
  pipeAt(
    pixel: { x: number; y: number },
    view: Projection,
    tolerance: number,
  ): { id: number; asset_code: string } | null {
    const candidates = { ...this.candidates(), nodes: [], customers: [] };
    const hit = hitFeature(pixel, view, candidates, { tolerance, vertices: false });
    const pipe = hit ? this.pipes.get(hit.id) : undefined;
    return pipe ? { id: pipe.id, asset_code: pipe.properties.asset_code } : null;
  }

  private candidates(): HitCandidates {
    const point = (f: NodeFeature | CustomerFeature) => ({
      id: f.id,
      version: f.properties.version,
      lngLat: lngLat(f.geometry.coordinates),
    });
    return {
      nodes: [...this.nodes.values()].map(point),
      customers: [...this.customers.values()].map(point),
      pipes: [...this.pipes.values()].map((pipe) => ({
        id: pipe.id,
        version: pipe.properties.version,
        coordinates: lineOf(pipe),
      })),
    };
  }

  /** The snapping index over this data (built once, on first use). */
  index(): SnapIndex {
    this.snapIndex ??= new SnapIndex(
      [...this.nodes.values()].map((node) => ({
        id: node.id,
        lngLat: lngLat(node.geometry.coordinates),
        full: node.properties.full,
      })),
      [...this.pipes.values()].map((pipe) => ({
        id: pipe.id,
        version: pipe.properties.version,
        coordinates: lineOf(pipe),
      })),
    );
    return this.snapIndex;
  }
}
