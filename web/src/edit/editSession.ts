import type { Map as MapLibreMap, VectorTileSource } from "maplibre-gl";
import type { ChangeSet, NewNode, PipeAttributes } from "../api/client";
import { networkChanged } from "../analysis/networkChanges";
import type { Selection } from "../map/selection";
import { Drawing, type Tool } from "./drawing";
import { createPipe, insertNode, loadEditData, type WriteResult } from "./editApi";
import { EditData } from "./editData";
import type { Rejection } from "./rejection";

/** Below this zoom not every Pipe and Node is drawn (architecture.md § Tiles), so no editing. */
export const EDIT_MIN_ZOOM = 14;

/** What the active tool creates (chosen in the sidebar). */
export interface ToolSettings {
  pipe: PipeAttributes;
  node: NewNode;
}

export interface SessionEvents {
  onRejection: (rejection: Rejection | null) => void;
  /** A Place Node click that was (true) or was not (false) on no Pipe. */
  onMissed: (missed: boolean) => void;
  onZoomedOut: (zoomedOut: boolean) => void;
  /** A write succeeded: select the feature it was about. */
  onSelect: (selection: Selection) => void;
}

/**
 * Makes MapLibre fetch `source`'s tiles again. The server caches no tiles, but MapLibre keeps
 * loaded ones in memory; `refreshTiles` does not reload tiles shown above the source's maxzoom
 * (overzoomed, MapLibre 6.23), so the tile URL gets a new `v` parameter (the api ignores it).
 */
function reloadSource(map: MapLibreMap, source: string): void {
  const tiles = map.getSource<VectorTileSource>(source);
  if (!tiles) return;
  const version = String(Date.now());
  tiles.setTiles(tiles.tiles.map((url) => `${url.replace(/\?v=\d+$/, "")}?v=${version}`));
}

function refreshNetwork(map: MapLibreMap, changeSet: ChangeSet | null): void {
  reloadSource(map, "pipes");
  reloadSource(map, "nodes");
  if (!changeSet || changeSet.updated.customers.length > 0) reloadSource(map, "customers");
}

/** How long the screen takes to apply a new selection (React render, then setFilter). */
const SELECTION_SETTLES_MS = 150;

/**
 * Reloads the network tiles once the new selection is drawn. The selection highlight changes
 * layer filters, which makes MapLibre lay its loaded tiles out again from the data it holds; a
 * reload in flight at that moment can be overwritten with the old tile.
 */
function refreshAfterSelection(map: MapLibreMap, changeSet: ChangeSet): void {
  setTimeout(() => {
    refreshNetwork(map, changeSet);
  }, SELECTION_SETTLES_MS);
}

/**
 * One Edit Mode session on `map`: the viewport's Pipes and Nodes for snapping (reloaded on every
 * move), terra-draw, and the writes. Each write sends an intent and applies the change set the
 * api returns to the snapping data and the map (architecture.md § Editing pipeline).
 */
export class EditSession {
  private data = new EditData([], []);
  private readonly drawing: Drawing;
  private loads = 0;
  private readonly onMove = () => void this.load();

  constructor(
    private readonly map: MapLibreMap,
    private readonly settings: () => ToolSettings,
    private readonly events: SessionEvents,
  ) {
    this.drawing = new Drawing(map, {
      onPipe: (pipe) => void createPipe(pipe, this.settings().pipe).then(this.apply),
      onPoint: (point, target) => {
        events.onMissed(target?.kind !== "pipe");
        if (target?.kind === "pipe")
          void insertNode(target, point, this.settings().node).then(this.apply);
      },
    });
    map.on("moveend", this.onMove);
    void this.load();
  }

  setTool(tool: Tool | null): void {
    this.drawing.setTool(tool);
  }

  /** Reload the snapping data and the network tiles (after another editor's change). */
  reload(): void {
    this.events.onRejection(null);
    refreshNetwork(this.map, null);
    void this.load();
  }

  destroy(): void {
    this.map.off("moveend", this.onMove);
    this.drawing.destroy();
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

  private readonly apply = (result: WriteResult): void => {
    if ("rejection" in result) {
      this.events.onRejection(result.rejection);
      return;
    }
    this.events.onRejection(null);
    this.setData(this.data.apply(result.changeSet));
    // Any write by this user clears an open analysis result (ui.md § Edit Mode).
    networkChanged();
    this.events.onSelect(result.changeSet.feature);
    refreshAfterSelection(this.map, result.changeSet);
  };
}
