import type { Map as MapLibreMap } from "maplibre-gl";
import type { ChangeSet, NewHydrant, NewNode, PipeAttributes } from "../api/client";
import { networkChanged } from "../analysis/networkChanges";
import type { Selection } from "../map/selection";
import { Drawing, type Tool } from "./drawing";
import { createPipe, insertNode, loadEditData, type WriteResult } from "./editApi";
import { EditData } from "./editData";
import { PointerTools } from "./pointerTools";
import { refreshAfterSelection, refreshNetwork } from "./refresh";
import type { Rejection } from "./rejection";
import { deleteFeature, placeHydrant, updateNode, updatePipe } from "./saveApi";
import type { SnapTarget } from "./snapping";

/** Below this zoom not every Pipe and Node is drawn (architecture.md § Tiles), so no editing. */
export const EDIT_MIN_ZOOM = 14;

/** A Hydrant to place: it replaces a dead-end Junction (ui.md § Place Node on Pipe). */
export type HydrantSettings = NewHydrant & { node_type: "Hydrant" };

/** What the active tool creates (chosen in the sidebar). */
export interface ToolSettings {
  pipe: PipeAttributes;
  node: NewNode | HydrantSettings;
}

export interface SessionEvents {
  onRejection: (rejection: Rejection | null) => void;
  /** A Place Node click that was (true) or was not (false) on nothing it can go on. */
  onMissed: (missed: boolean) => void;
  onZoomedOut: (zoomedOut: boolean) => void;
  /** A write succeeded: select the feature it was about (null: it was deleted). */
  onSelect: (selection: Selection | null) => void;
}

const isHydrant = (node: ToolSettings["node"]): node is HydrantSettings =>
  node.node_type === "Hydrant";

/** The write's subject, unless the write deleted it. */
function subjectOf({ feature, deleted }: ChangeSet): Selection | null {
  const gone = (deleted as Record<string, number[] | undefined>)[feature.layer] ?? [];
  return gone.includes(feature.id) ? null : feature;
}

/**
 * One Edit Mode session on `map`: the viewport's Pipes and Nodes for snapping (reloaded on every
 * move), terra-draw, the Move and Delete tools, and the writes. Each write sends an intent and
 * applies the change set the api returns to the snapping data and the map (architecture.md
 * § Editing pipeline).
 */
export class EditSession {
  private data = new EditData([], []);
  private readonly drawing: Drawing;
  private readonly pointer: PointerTools;
  private loads = 0;
  private readonly onMove = () => void this.load();

  constructor(
    private readonly map: MapLibreMap,
    private readonly settings: () => ToolSettings,
    private readonly events: SessionEvents,
  ) {
    this.drawing = new Drawing(
      map,
      {
        onPipe: (pipe) => void this.write(createPipe(pipe, this.settings().pipe)),
        onPoint: (point, target) => {
          this.placeAt(point, target);
        },
      },
      () => isHydrant(this.settings().node),
    );
    this.pointer = new PointerTools(map, () => this.data, {
      onMoveNode: (node, point) => void this.write(updateNode(node, { point })),
      onMoveVertex: (pipe, coordinates) => void this.write(updatePipe(pipe, { coordinates })),
      onDelete: (layer, seen) => void this.write(deleteFeature(layer, seen)),
    });
    map.on("moveend", this.onMove);
    void this.load();
  }

  setTool(tool: Tool | null): void {
    this.drawing.setTool(tool);
    this.pointer.setTool(tool === "move" || tool === "delete" ? tool : null);
  }

  /** Reload the snapping data and the network tiles (after another editor's change). */
  reload(): void {
    refreshNetwork(this.map, null);
    void this.load();
  }

  /** Apply the outcome of a write (the form's Save); resolves to whether it succeeded. */
  async write(result: Promise<WriteResult>, unsaved?: string): Promise<boolean> {
    const outcome = await result;
    if ("rejection" in outcome) {
      this.events.onRejection({ ...outcome.rejection, unsaved });
      return false;
    }
    this.apply(outcome.changeSet);
    return true;
  }

  destroy(): void {
    this.map.off("moveend", this.onMove);
    this.pointer.destroy();
    this.drawing.destroy();
  }

  /** Place Node on Pipe: split the Pipe under the click, or put a Hydrant on the Node. */
  private placeAt(point: [number, number], target: SnapTarget | null): void {
    const node = this.settings().node;
    if (isHydrant(node)) {
      const version = target?.kind === "node" ? this.data.nodeVersion(target.id) : null;
      this.events.onMissed(version === null);
      if (target && version !== null) {
        void this.write(placeHydrant({ id: target.id, version }, node));
      }
      return;
    }
    this.events.onMissed(target?.kind !== "pipe");
    if (target?.kind === "pipe") void this.write(insertNode(target, point, node));
  }

  private setData(data: EditData): void {
    this.data = data;
    this.drawing.setData(data);
  }

  private async load(): Promise<void> {
    const ticket = ++this.loads;
    const zoomedOut = this.map.getZoom() < EDIT_MIN_ZOOM;
    this.events.onZoomedOut(zoomedOut);
    const bounds = this.map.getBounds().toArray().flat();
    const loaded = zoomedOut ? new EditData([], []) : await loadEditData(bounds);
    // A slower answer for an earlier view never overwrites a newer one.
    if (loaded && ticket === this.loads) this.setData(loaded);
  }

  private apply(changeSet: ChangeSet): void {
    this.events.onRejection(null);
    this.setData(this.data.apply(changeSet));
    // Any write by this user clears an open analysis result (ui.md § Edit Mode).
    networkChanged();
    this.events.onSelect(subjectOf(changeSet));
    refreshAfterSelection(this.map, changeSet);
  }
}
