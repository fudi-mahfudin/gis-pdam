import { useState, type ReactNode } from "react";
import type { TableExport } from "../export/download";
import { ExportButton } from "../export/ExportButton";
import { strings } from "../strings";

/** One tab of the results dock: a dock table such as *Report: <name>*. */
export interface DockTab {
  /** Opening a tab with the id of an open one replaces it. */
  id: string;
  title: string;
  content: ReactNode;
  /** A tabular tab's Export XLSX: the request that produced the table (ui.md § Layout). */
  exportTable?: TableExport;
}

export type DockHeight = "collapsed" | "mid" | "tall";

const HEIGHTS: readonly DockHeight[] = ["collapsed", "mid", "tall"];

/** The open dock tabs, the active one and the dock's height (docs/spec/ui.md § Layout). */
export function useDock() {
  const [tabs, setTabs] = useState<DockTab[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [height, setHeight] = useState<DockHeight>("mid");

  /** Adds a tab, or updates the open one in place, without switching to it. */
  function put(tab: DockTab) {
    setTabs((current) => {
      const at = current.findIndex((t) => t.id === tab.id);
      return at < 0 ? [...current, tab] : current.map((t, i) => (i === at ? tab : t));
    });
  }

  /** Shows a result: its tab becomes active and the dock opens to mid height. */
  function open(tab: DockTab) {
    put(tab);
    setActive(tab.id);
    setHeight("mid");
  }

  function close(id: string) {
    setTabs((current) => {
      const rest = current.filter((t) => t.id !== id);
      setActive((shown) => (shown === id ? (rest.at(-1)?.id ?? null) : shown));
      return rest;
    });
  }

  return { tabs, active, height, open, put, close, setActive, setHeight };
}

/** The dock as `useDock` returns it. */
export type Dock = ReturnType<typeof useDock>;

type Props = Dock;

const HEIGHT_ICONS: Record<DockHeight, string> = { collapsed: "▁", mid: "▄", tall: "█" };

function TabBar({ tabs, shown, close, setActive }: Props & { shown: DockTab | undefined }) {
  return (
    <div role="tablist">
      {tabs.map((tab) => (
        <span key={tab.id} className="dock-tab">
          <button
            type="button"
            role="tab"
            aria-selected={tab.id === shown?.id}
            onClick={() => {
              setActive(tab.id);
            }}
          >
            {tab.title}
          </button>
          <button
            type="button"
            aria-label={`${strings.dock.close} ${tab.title}`}
            onClick={() => {
              close(tab.id);
            }}
          >
            ×
          </button>
        </span>
      ))}
    </div>
  );
}

/** The results dock below the sidebar and map: attribute-table tabs in three heights. */
export function ResultsDock(props: Props) {
  const { tabs, active, height, setHeight } = props;
  if (tabs.length === 0) return null;
  const shown = tabs.find((tab) => tab.id === active) ?? tabs[0];
  return (
    <section className={`dock dock-${height}`} aria-label={strings.dock.title}>
      <div className="dock-bar">
        <TabBar {...props} shown={shown} />
        <span className="spacer" />
        {shown?.exportTable && <ExportButton key={shown.id} request={shown.exportTable} />}
        {HEIGHTS.map((h) => (
          <button
            key={h}
            type="button"
            aria-pressed={h === height}
            aria-label={strings.dock.heights[h]}
            onClick={() => {
              setHeight(h);
            }}
          >
            {HEIGHT_ICONS[h]}
          </button>
        ))}
      </div>
      {shown && height !== "collapsed" && (
        <div role="tabpanel" aria-label={shown.title} className="dock-content">
          {shown.content}
        </div>
      )}
    </section>
  );
}
