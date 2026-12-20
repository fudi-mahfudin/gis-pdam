import type { Bbox } from "../map/focus";
import type { Selection } from "../map/selection";

/** The three dock heights (ui.md § Layout). */
export type DockHeight = "collapsed" | "mid" | "tall";

/** A feature a dock row stands for: clicking the row zooms to it and selects it. */
export interface FeatureTarget {
  selection: Selection;
  bbox: Bbox;
}

export interface DockRow {
  key: string;
  cells: readonly string[];
  target: FeatureTarget;
}

/** One tab of the results dock: an attribute table, QGIS style. */
export interface DockTab {
  id: string;
  title: string;
  columns: readonly string[];
  rows: readonly DockRow[];
}

export interface DockState {
  tabs: readonly DockTab[];
  active: string | null;
  height: DockHeight;
}

export const EMPTY_DOCK: DockState = { tabs: [], active: null, height: "collapsed" };

/** Opens `tab` (replacing one with the same id) as the active tab; a collapsed dock opens to mid. */
export function openTab(dock: DockState, tab: DockTab): DockState {
  const exists = dock.tabs.some((t) => t.id === tab.id);
  return {
    tabs: exists ? dock.tabs.map((t) => (t.id === tab.id ? tab : t)) : [...dock.tabs, tab],
    active: tab.id,
    height: dock.height === "collapsed" ? "mid" : dock.height,
  };
}

/** Closes tab `id`; the dock collapses when no tab is left. */
export function closeTab(dock: DockState, id: string): DockState {
  const index = dock.tabs.findIndex((t) => t.id === id);
  const tabs = dock.tabs.filter((t) => t.id !== id);
  if (tabs.length === 0) return EMPTY_DOCK;
  const neighbour = tabs[Math.min(Math.max(index, 0), tabs.length - 1)];
  return { ...dock, tabs, active: dock.active === id ? (neighbour?.id ?? null) : dock.active };
}
