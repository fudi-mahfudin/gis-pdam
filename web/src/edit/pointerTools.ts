import type { GeoJSONSource, Map as MapLibreMap, MapMouseEvent } from "maplibre-gl";
import type { EditData } from "./editData";
import type { Hit } from "./hits";
import type { Seen } from "./saveApi";
import type { Projection } from "./snapping";

type LngLat = [number, number];

/** About 10 px, as for snapping (architecture.md § Coordinates and tolerances). */
const PICK_TOLERANCE = 10;
const PREVIEW = "edit-preview";
/** Pixels: a shorter drag is a click. */
const MIN_DRAG = 3;

export interface PointerEvents {
  /** A Node was dragged to `point`; `db/` moves its Pipe ends with it. */
  onMoveNode: (node: Seen, point: LngLat) => void;
  /** An inner vertex of a Pipe was dragged: its line now (endpoints unchanged). */
  onMoveVertex: (pipe: Seen, coordinates: LngLat[]) => void;
  /** A Node or Pipe was clicked with Delete. */
  onDelete: (layer: "pipes" | "nodes", seen: Seen) => void;
}

function previewOf(hit: Hit, at: LngLat): GeoJSON.Geometry {
  if (hit.kind === "vertex") {
    const coordinates = hit.coordinates.map((c, i) => (i === hit.index ? at : c));
    return { type: "LineString", coordinates };
  }
  return { type: "Point", coordinates: at };
}

/**
 * The Move and Delete tools (ui.md § Edit Mode) on `map`, picking from the loaded edit data:
 * Move drags a Node or an inner Pipe vertex (map panning is held off meanwhile), Delete clicks a
 * Node or a Pipe. They report intents; the change set redraws the map.
 */
export class PointerTools {
  private tool: "move" | "delete" | null = null;
  private dragging: Hit | null = null;
  private downAt = { x: 0, y: 0 };

  constructor(
    private readonly map: MapLibreMap,
    private readonly data: () => EditData,
    private readonly events: PointerEvents,
  ) {
    map.addSource(PREVIEW, { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    const common = { source: PREVIEW };
    map.addLayer({
      ...common,
      id: "edit-preview-line",
      type: "line",
      paint: { "line-color": "#ff00ff", "line-width": 3 },
    });
    map.addLayer({
      ...common,
      id: "edit-preview-point",
      type: "circle",
      paint: { "circle-color": "#ff00ff", "circle-radius": 6 },
    });
    map.on("mousedown", this.onDown);
    map.on("click", this.onClick);
  }

  setTool(tool: "move" | "delete" | null): void {
    this.tool = tool;
  }

  destroy(): void {
    this.map.off("mousedown", this.onDown);
    this.map.off("click", this.onClick);
    this.map.off("mousemove", this.onDrag);
    this.map.off("mouseup", this.onUp);
    if (this.map.getLayer("edit-preview-line")) this.map.removeLayer("edit-preview-line");
    if (this.map.getLayer("edit-preview-point")) this.map.removeLayer("edit-preview-point");
    if (this.map.getSource(PREVIEW)) this.map.removeSource(PREVIEW);
  }

  private view(): Projection {
    return {
      project: (lng, lat) => this.map.project([lng, lat]),
      unproject: (x, y) => this.map.unproject([x, y]),
    };
  }

  private show(geometry: GeoJSON.Geometry | null): void {
    const features: GeoJSON.Feature[] = geometry
      ? [{ type: "Feature", geometry, properties: {} }]
      : [];
    void this.map
      .getSource<GeoJSONSource>(PREVIEW)
      ?.setData({ type: "FeatureCollection", features });
  }

  private readonly onDown = (event: MapMouseEvent): void => {
    if (this.tool !== "move") return;
    const hit = this.data().hit(event.point, this.view(), {
      tolerance: PICK_TOLERANCE,
      vertices: true,
    });
    if (!hit) return;
    // Holds off the map's drag-pan for this gesture.
    event.preventDefault();
    this.dragging = hit;
    this.downAt = event.point;
    this.map.on("mousemove", this.onDrag);
    this.map.on("mouseup", this.onUp);
  };

  private readonly onDrag = (event: MapMouseEvent): void => {
    if (this.dragging) this.show(previewOf(this.dragging, event.lngLat.toArray()));
  };

  private readonly onUp = (event: MapMouseEvent): void => {
    this.map.off("mousemove", this.onDrag);
    this.map.off("mouseup", this.onUp);
    const hit = this.dragging;
    this.dragging = null;
    this.show(null);
    // A click without a drag moves nothing.
    const { x, y } = event.point;
    if (!hit || Math.hypot(x - this.downAt.x, y - this.downAt.y) < MIN_DRAG) return;
    const at = event.lngLat.toArray();
    const seen = { id: hit.id, version: hit.version };
    if (hit.kind === "node") this.events.onMoveNode(seen, at);
    else if (hit.kind === "vertex") {
      this.events.onMoveVertex(
        seen,
        hit.coordinates.map((c, i) => (i === hit.index ? at : c)),
      );
    }
  };

  private readonly onClick = (event: MapMouseEvent): void => {
    if (this.tool !== "delete") return;
    const hit = this.data().hit(event.point, this.view(), {
      tolerance: PICK_TOLERANCE,
      vertices: false,
    });
    if (hit) {
      this.events.onDelete(hit.kind === "node" ? "nodes" : "pipes", {
        id: hit.id,
        version: hit.version,
      });
    }
  };
}
