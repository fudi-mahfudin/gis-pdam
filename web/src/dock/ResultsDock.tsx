import { strings } from "../strings";
import type { DockHeight, DockState, DockTab, FeatureTarget } from "./dock";

interface Props {
  dock: DockState;
  onChange: (dock: DockState) => void;
  onClose: (id: string) => void;
  onRowClick: (target: FeatureTarget) => void;
}

const HEIGHTS: readonly DockHeight[] = ["collapsed", "mid", "tall"];
const HEIGHT_ICONS: Record<DockHeight, string> = { collapsed: "▁", mid: "▄", tall: "█" };

function DockBar({ dock, onChange, onClose }: Omit<Props, "onRowClick">) {
  return (
    <div className="dock-bar" role="tablist">
      {dock.tabs.map((t) => (
        <span key={t.id} className="dock-tab">
          <button
            type="button"
            role="tab"
            aria-selected={t.id === dock.active}
            onClick={() => {
              onChange({ ...dock, active: t.id });
            }}
          >
            {t.title}
          </button>
          <button
            type="button"
            aria-label={strings.dock.close}
            onClick={() => {
              onClose(t.id);
            }}
          >
            ×
          </button>
        </span>
      ))}
      <span className="spacer" />
      {HEIGHTS.map((height) => (
        <button
          key={height}
          type="button"
          aria-label={strings.dock.heights[height]}
          aria-pressed={dock.height === height}
          onClick={() => {
            onChange({ ...dock, height });
          }}
        >
          {HEIGHT_ICONS[height]}
        </button>
      ))}
    </div>
  );
}

function DockTable({ tab, onRowClick }: { tab: DockTab; onRowClick: Props["onRowClick"] }) {
  return (
    <div className="dock-table" role="tabpanel">
      <table aria-label={tab.title}>
        <thead>
          <tr>
            {tab.columns.map((column) => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tab.rows.map((row) => (
            <tr
              key={row.key}
              onClick={() => {
                onRowClick(row.target);
              }}
            >
              {row.cells.map((cell, i) => (
                <td key={tab.columns[i] ?? i}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * The results dock under the map (ui.md § Layout): one attribute table per tab, three heights.
 * Clicking a row zooms to and selects its feature.
 */
export function ResultsDock({ dock, onRowClick, ...bar }: Props) {
  if (dock.tabs.length === 0) return null;
  const tab = dock.tabs.find((t) => t.id === dock.active);
  return (
    <section className={`dock dock-${dock.height}`} aria-label={strings.dock.label}>
      <DockBar dock={dock} {...bar} />
      {tab && dock.height !== "collapsed" && <DockTable tab={tab} onRowClick={onRowClick} />}
    </section>
  );
}
