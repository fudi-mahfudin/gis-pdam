import type { Map as MapLibreMap } from "maplibre-gl";
import type { ChangeSet, MovedCustomer, NewHydrant, NewNode, PipeAttributes } from "../api/client";
import { networkChanged } from "../analysis/networkChanges";
import type { Selection } from "../map/selection";
import { moveToNearest, nearestPipe, updateCustomer } from "./customerApi";
import { Drawing, type Tool } from "./drawing";
import { createPipe, insertNode, loadEditData, type WriteResult } from "./editApi";
import { EditData } from "./editData";
import { PointerTools } from "./pointerTools";
import { refreshAfterSelection, refreshNetwork } from "./refresh";
import type { CustomerFix, Rejection } from "./rejection";
import { deleteFeature, placeHydrant, updateNode, updatePipe, type Seen } from "./saveApi";
import type { SnapTarget } from "./snapping";

/** Below this zoom not every Pipe and Node is drawn (architecture.md § Tiles), so no editing. */
export const EDIT_MIN_ZOOM = 14;
/** Customers are drawn from this zoom (architecture.md § Tiles), so Move and Delete pick them. */
const CUSTOMERS_MIN_ZOOM = 15;

type LngLat = [number, number];

/** After a Customer moved: a Pipe other than its own is now the nearest (ui.md § Move). */
export interface ReassignHint {
  customer: Seen;
  pipe: { id: number; asset_code: string };
}

/** What a write carries besides its intent, for the banner if it is rejected. */
export interface WriteContext {
  /** The form input of a rejected save, kept visible so it can be copied. */
  unsaved?: string | undefined;
  /** The write on a Pipe to retry after moving its Customers. */
  fix?: CustomerFix | undefined;
}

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
  /** A click with Add Customer, and the Pipe under it, if any. */
  onAddCustomer: (point: LngLat, pipe: { id: number; asset_code: string } | null) => void;
  /** A moved Customer's nearest Pipe is another one (or null: it is not). */
  onReassign: (hint: ReassignHint | null) => void;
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
  private data = new EditData([], [], []);
  private readonly drawing: Drawing;
  private readonly pointer: PointerTools;
  private loads = 0;
  private hint: ReassignHint | null = null;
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
      onMoveCustomer: (customer, point) => void this.moveCustomer(customer, point),
      onDelete: (layer, seen) => {
        const fix: CustomerFix | undefined =
          layer === "pipes"
            ? { pipeId: seen.id, retry: { operation: "deletePipe", version: seen.version } }
            : undefined;
        void this.write(deleteFeature(layer, seen), { fix });
      },
      onAddCustomer: (point, pipe) => {
        events.onAddCustomer(point, pipe);
      },
    });
    map.on("moveend", this.onMove);
    void this.load();
  }

  setTool(tool: Tool | null): void {
    this.drawing.setTool(tool);
    const pointer = tool === "move" || tool === "delete" || tool === "add-customer";
    this.pointer.setTool(pointer ? tool : null);
  }

  /** Marks the meter of the Customer being added (null: none). */
  markNewCustomer(point: LngLat | null): void {
    this.pointer.mark(point);
  }

  /** Reload the snapping data and the network tiles (after another editor's change). */
  reload(): void {
    refreshNetwork(this.map, null);
    void this.load();
  }

  /** Apply the outcome of a write (the form's Save); resolves to whether it succeeded. */
  async write(result: Promise<WriteResult>, context: WriteContext = {}): Promise<boolean> {
    return (await this.applied(result, context)) !== null;
  }

  /** The fix: move the Pipe's Customers to the nearest eligible Pipe and retry the rejected
   * write; resolves to the moved Customers, or null if it was rejected. */
  async moveCustomers({ pipeId, retry }: CustomerFix): Promise<MovedCustomer[] | null> {
    const outcome = await moveToNearest(pipeId, retry);
    if ("rejection" in outcome) {
      this.events.onRejection(outcome.rejection);
      return null;
    }
    this.data = this.data.apply(outcome.moved.move);
    this.apply(outcome.moved.retry);
    return outcome.moved.moved;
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

  /** Applies the write's change set, or shows its rejection; resolves to the change set. */
  private async applied(
    result: Promise<WriteResult>,
    { unsaved, fix }: WriteContext,
  ): Promise<ChangeSet | null> {
    const outcome = await result;
    if ("rejection" in outcome) {
      this.events.onRejection({ ...outcome.rejection, unsaved, fix });
      return null;
    }
    this.apply(outcome.changeSet);
    return outcome.changeSet;
  }

  /** Reassign the Customer of the shown hint to the nearer Pipe. */
  async reassign(): Promise<void> {
    const hint = this.hint;
    if (!hint) return;
    this.offer(null);
    await this.write(updateCustomer(hint.customer, { attributes: { pipe_id: hint.pipe.id } }));
  }

  private offer(hint: ReassignHint | null): void {
    this.hint = hint;
    this.events.onReassign(hint);
  }

  /** Move a Customer (it keeps its Pipe), then offer Reassign if another Pipe is now nearest. */
  private async moveCustomer(customer: Seen, point: LngLat): Promise<void> {
    this.offer(null);
    const changeSet = await this.applied(updateCustomer(customer, { point }), {});
    const [moved] = changeSet?.updated.customers ?? [];
    if (!moved) return;
    const nearest = await nearestPipe(point);
    if (nearest && nearest.pipe_id !== moved.properties.pipe_id) {
      this.offer({
        customer: { id: moved.id, version: moved.properties.version },
        pipe: { id: nearest.pipe_id, asset_code: nearest.asset_code },
      });
    }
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
    const withCustomers = this.map.getZoom() >= CUSTOMERS_MIN_ZOOM;
    const loaded = zoomedOut ? new EditData([], [], []) : await loadEditData(bounds, withCustomers);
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
