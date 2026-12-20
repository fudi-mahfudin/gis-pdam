import type { Map as MapLibreMap } from "maplibre-gl";
import {
  TerraDraw,
  TerraDrawLineStringMode,
  TerraDrawPointMode,
  type SnapToCustom,
} from "terra-draw";
import { TerraDrawMapLibreGLAdapter } from "terra-draw-maplibre-gl-adapter";
import type { EditData } from "./editData";
import type { Projection, SnapTarget } from "./snapping";

type LngLat = [number, number];

/** The header tools that draw with terra-draw (ui.md § Edit Mode). */
export type DrawTool = "draw-pipe" | "place-node";
/** The edit tools that work on the map without terra-draw (`PointerTools`). */
export type PointerTool = "move" | "delete" | "add-customer";
/** The header's edit tools. */
export type Tool = DrawTool | PointerTool;

/** A finished drawing: its vertices and what each end snapped to (null: a free end). */
export interface DrawnPipe {
  coordinates: LngLat[];
  start: SnapTarget | null;
  end: SnapTarget | null;
}

export interface DrawingEvents {
  onPipe: (pipe: DrawnPipe) => void;
  /** A click with Place Node on Pipe; `target` is what it snapped to (null: nothing). */
  onPoint: (point: LngLat, target: SnapTarget | null) => void;
}

/** About 10 px (architecture.md § Coordinates and tolerances). */
export const SNAP_TOLERANCE = 10;
/** A snapped position is exactly on its target; this only absorbs float noise. */
const SAME_PLACE = 0.5;

const MODE: Record<Tool, string> = {
  "draw-pipe": "linestring",
  "place-node": "point",
  move: "static",
  delete: "static",
  "add-customer": "static",
};

/**
 * terra-draw on the map, used only for drawing (ADR 0004): our snapping module sits behind its
 * synchronous `toCustom`. A finished line or point is taken out of terra-draw at once and
 * reported with its snap targets; the map shows it again from the change set.
 */
export class Drawing {
  private readonly draw: TerraDraw;
  private data: EditData | null = null;

  /** `pointOnNodes`: whether a placed point snaps to Nodes (a Hydrant) rather than Pipes. */
  constructor(
    private readonly map: MapLibreMap,
    private readonly events: DrawingEvents,
    private readonly pointOnNodes: () => boolean,
  ) {
    const snapNodes = this.snapper(() => true);
    this.draw = new TerraDraw({
      adapter: new TerraDrawMapLibreGLAdapter({ map, prefixId: "td" }),
      modes: [
        new TerraDrawLineStringMode({ snapping: { toCustom: snapNodes }, editable: false }),
        new TerraDrawPointMode({ snapping: { toCustom: this.snapper(pointOnNodes) } }),
      ],
    });
    this.draw.start();
    this.draw.on("finish", (id, context) => {
      if (context.action === "draw") this.finished(id);
    });
  }

  /** The Pipes and Nodes snapping uses. */
  setData(data: EditData): void {
    this.data = data;
  }

  setTool(tool: Tool | null): void {
    this.draw.setMode(tool ? MODE[tool] : "static");
  }

  destroy(): void {
    this.draw.stop();
  }

  private snapper(nodes: () => boolean): SnapToCustom {
    return (event, context) =>
      this.data?.index().snap({ x: event.containerX, y: event.containerY }, context, {
        tolerance: SNAP_TOLERANCE,
        nodes: nodes(),
      })?.position;
  }

  private targetAt(position: LngLat | undefined, nodes: boolean): SnapTarget | null {
    if (!position || !this.data) return null;
    const view: Projection = {
      project: (lng, lat) => this.map.project([lng, lat]),
      unproject: (x, y) => this.map.unproject([x, y]),
    };
    const pixel = view.project(...position);
    return this.data.index().snap(pixel, view, { tolerance: SAME_PLACE, nodes })?.target ?? null;
  }

  private finished(id: string | number): void {
    const feature = this.draw.getSnapshotFeature(id);
    this.draw.removeFeatures([id]);
    if (feature?.geometry.type === "LineString") {
      const coordinates = feature.geometry.coordinates as LngLat[];
      this.events.onPipe({
        coordinates,
        start: this.targetAt(coordinates[0], true),
        end: this.targetAt(coordinates[coordinates.length - 1], true),
      });
    } else if (feature?.geometry.type === "Point") {
      const point = feature.geometry.coordinates as LngLat;
      this.events.onPoint(point, this.targetAt(point, this.pointOnNodes()));
    }
  }
}
