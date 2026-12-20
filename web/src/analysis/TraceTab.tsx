import type { Dispatch } from "react";
import type { TraceResult } from "../api/client";
import { DataTable } from "../dock/DataTable";
import type { DockTab } from "../dock/ResultsDock";
import { strings } from "../strings";
import { PIPE_COLUMNS, type ZoomTo } from "./IsolationTabs";
import { traceRows } from "./trace";
import type { TraceAction } from "./traceState";

/** The id of the trace dock tab. */
export const TRACE_TAB = "trace-pipes";

/** The dock tab of a trace: the Pipes (n) on the path or in the affected set, and Clear. */
export function traceTab(
  result: TraceResult,
  dispatch: Dispatch<TraceAction>,
  zoomTo: ZoomTo,
): DockTab {
  const rows = traceRows(result);
  const title = strings.isolation.pipesTab(rows.length);
  return {
    id: TRACE_TAB,
    title,
    exportTable: { table: "trace", feature: result.feature, direction: result.direction },
    content: (
      <div className="trace-result">
        <p>
          {strings.trace.heading[result.direction]}{" "}
          <button
            type="button"
            onClick={() => {
              dispatch({ type: "clear" });
            }}
          >
            {strings.isolation.clear}
          </button>
        </p>
        <DataTable
          label={title}
          columns={PIPE_COLUMNS}
          rows={rows}
          rowKey={({ pipe }) => pipe.id}
          onRowClick={({ pipe }) => {
            zoomTo({ layer: "pipes", id: pipe.id }, { kind: "bounds", bbox: pipe.bbox });
          }}
        />
      </div>
    ),
  };
}
