import type { ChangeSet, NodeFeature, PipeFeature } from "../api/client";
import { hitFeature, type Hit, type HitOptions } from "./hits";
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

/**
 * The Pipes and Nodes loaded for the viewport in Edit Mode, kept current by applying change
 * sets (never predicted: the server's features replace ours), and the snapping index over them.
 */
export class EditData {
  private readonly pipes: ReadonlyMap<number, PipeFeature>;
  private readonly nodes: ReadonlyMap<number, NodeFeature>;
  private snapIndex: SnapIndex | null = null;

  constructor(pipes: readonly PipeFeature[], nodes: readonly NodeFeature[]) {
    this.pipes = new Map(pipes.map((pipe) => [pipe.id, pipe]));
    this.nodes = new Map(nodes.map((node) => [node.id, node]));
  }

  /** This data with `changeSet` applied. */
  apply(changeSet: ChangeSet): EditData {
    const pipes = new Map(this.pipes);
    const nodes = new Map(this.nodes);
    for (const id of changeSet.deleted.pipes) pipes.delete(id);
    for (const id of changeSet.deleted.nodes) nodes.delete(id);
    for (const pipe of [...changeSet.created.pipes, ...changeSet.updated.pipes])
      pipes.set(pipe.id, pipe);
    for (const node of [...changeSet.created.nodes, ...changeSet.updated.nodes])
      nodes.set(node.id, node);
    return new EditData([...pipes.values()], [...nodes.values()]);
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

  /** What the Move or Delete tool picks at `pixel` (container pixels). */
  hit(pixel: { x: number; y: number }, view: Projection, options: HitOptions): Hit | null {
    const nodes = [...this.nodes.values()].map((node) => ({
      id: node.id,
      version: node.properties.version,
      lngLat: lngLat(node.geometry.coordinates),
    }));
    const pipes = [...this.pipes.values()].map((pipe) => ({
      id: pipe.id,
      version: pipe.properties.version,
      coordinates: lineOf(pipe),
    }));
    return hitFeature(pixel, view, nodes, pipes, options);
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
