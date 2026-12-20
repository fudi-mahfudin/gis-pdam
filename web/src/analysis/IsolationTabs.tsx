import type { Dispatch } from "react";
import type { AnalysisCustomer, IsolationResult } from "../api/client";
import type { components } from "../api/schema";
import { DataTable, type Column } from "../dock/DataTable";
import type { DockTab } from "../dock/ResultsDock";
import { ExportButton } from "../export/ExportButton";
import type { MapFocus } from "../map/focus";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import { ids } from "./highlight";
import { isolationCounts, pipeRows, valveChips, type PipeRow } from "./isolation";
import type { IsolationAction, IsolationState } from "./state";

/** Zoom to a feature and select it (a dock row click). */
export type ZoomTo = (selection: Selection, target: MapFocus) => void;

/** A point feature is zoomed to as a one-point extent (no marker: that is for typed positions). */
const at = ({ lon, lat }: { lon: number; lat: number }): MapFocus => ({
  kind: "bounds",
  bbox: [lon, lat, lon, lat],
});

const text = strings.isolation;

type IsolationTable = components["schemas"]["IsolationTable"]["table"];

/** The Customer columns of a dock table (Affected, Show and Moved Customers). */
export const CUSTOMER_COLUMNS: readonly Column<AnalysisCustomer>[] = [
  { header: text.columns.nomorSambungan, cell: (c) => c.nomor_sambungan },
  { header: text.columns.name, cell: (c) => c.name ?? "" },
  { header: text.columns.address, cell: (c) => c.address ?? "" },
  { header: text.columns.golonganTarif, cell: (c) => c.golongan_tarif ?? "" },
  { header: text.columns.customerStatus, cell: (c) => c.customer_status },
  { header: text.columns.pipe, cell: (c) => c.pipe.asset_code },
];

/** The Pipes tab's columns (isolation and trace). */
export const PIPE_COLUMNS: readonly Column<PipeRow>[] = [
  { header: text.columns.assetCode, cell: ({ pipe }) => pipe.asset_code },
  { header: text.columns.effect, cell: ({ effect }) => text.effects[effect] },
  { header: text.columns.pipeClass, cell: ({ pipe }) => pipe.pipe_class },
  { header: text.columns.diameter, cell: ({ pipe }) => String(pipe.nominal_diameter_mm) },
  { header: text.columns.material, cell: ({ pipe }) => pipe.material },
  { header: text.columns.customerCount, cell: ({ pipe }) => String(pipe.customer_count) },
];

interface SummaryProps {
  result: IsolationResult;
  failedValveIds: readonly number[];
  dispatch: Dispatch<IsolationAction>;
  zoomTo: ZoomTo;
}

/** The export request of an isolation table: the break and the Valves marked failed. */
function exported(result: IsolationResult, table: IsolationTable) {
  return { table, pipe_id: result.pipe_id, failed_valve_ids: ids(result.failed_valves) };
}

function Summary({ result, failedValveIds, dispatch, zoomTo }: SummaryProps) {
  const counts = isolationCounts(result);
  const broken = result.isolated_pipes.find(({ id }) => id === result.pipe_id);
  return (
    <div className="isolation-summary">
      {broken && <h3>{text.breakOn(broken.asset_code)}</h3>}
      <dl className="isolation-counts">
        {(Object.keys(counts) as (keyof typeof counts)[]).map((key) => (
          <div key={key} data-testid={`count-${key}`}>
            <dt>{text.counts[key]}</dt>
            <dd>{counts[key]}</dd>
          </div>
        ))}
      </dl>
      <ul className="valve-chips" aria-label={text.valves}>
        {valveChips(result, failedValveIds).map(({ valve, failed }) => (
          <li key={valve.id} className={failed ? "valve-chip failed" : "valve-chip"}>
            <button
              type="button"
              onClick={() => {
                zoomTo({ layer: "nodes", id: valve.id }, at(valve));
              }}
            >
              {valve.asset_code}
            </button>
            <label>
              <input
                type="checkbox"
                checked={failed}
                onChange={(event) => {
                  dispatch({ type: "toggle", valveId: valve.id, failed: event.target.checked });
                }}
              />
              {text.failedToClose}
            </label>
          </li>
        ))}
      </ul>
      <ExportButton request={exported(result, "isolation")} label={strings.exporting.list} />
      <button
        type="button"
        onClick={() => {
          dispatch({ type: "clear" });
        }}
      >
        {text.clear}
      </button>
    </div>
  );
}

/** The ids of the isolation dock tabs. */
export const ISOLATION_TABS = ["isolation-summary", "isolation-customers", "isolation-pipes"];

function customersTab(result: IsolationResult, zoomTo: ZoomTo): DockTab {
  const title = text.customersTab(result.customers.length);
  return {
    id: "isolation-customers",
    title,
    exportTable: exported(result, "isolation_customers"),
    content: (
      <DataTable
        label={title}
        columns={CUSTOMER_COLUMNS}
        rows={result.customers}
        rowKey={(c) => c.id}
        onRowClick={(c) => {
          zoomTo({ layer: "customers", id: c.id }, at(c));
        }}
      />
    ),
  };
}

function pipesTab(result: IsolationResult, zoomTo: ZoomTo): DockTab {
  const pipes = pipeRows(result);
  const title = text.pipesTab(pipes.length);
  return {
    id: "isolation-pipes",
    title,
    exportTable: exported(result, "isolation_pipes"),
    content: (
      <DataTable
        label={title}
        columns={PIPE_COLUMNS}
        rows={pipes}
        rowKey={({ pipe }) => pipe.id}
        onRowClick={({ pipe }) => {
          zoomTo({ layer: "pipes", id: pipe.id }, { kind: "bounds", bbox: pipe.bbox });
        }}
      />
    ),
  };
}

/** The dock tabs of a Valve Isolation result: Summary & Valves, Affected Customers, Pipes. */
export function isolationTabs(
  { result, request }: IsolationState,
  dispatch: Dispatch<IsolationAction>,
  zoomTo: ZoomTo,
): DockTab[] {
  if (!result) return [];
  const summary = (
    <Summary
      result={result}
      failedValveIds={request?.failedValveIds ?? []}
      dispatch={dispatch}
      zoomTo={zoomTo}
    />
  );
  return [
    { id: "isolation-summary", title: text.summaryTab, content: summary },
    customersTab(result, zoomTo),
    pipesTab(result, zoomTo),
  ];
}
