import type { AnalysisCustomer, MovedCustomer } from "../api/client";
import { CUSTOMER_COLUMNS } from "../analysis/IsolationTabs";
import { DataTable, type Column } from "../dock/DataTable";
import type { DockTab } from "../dock/ResultsDock";
import type { Layer } from "../api/client";
import { strings } from "../strings";

/** Zooms the map to a feature and selects it (a dock row click). */
export type GoTo = (feature: { layer: Layer; id: number; bbox: number[] }) => void;

const text = strings.customers;

const MOVED_COLUMNS: readonly Column<MovedCustomer>[] = [
  ...CUSTOMER_COLUMNS.slice(0, -1),
  { header: text.columns.fromPipe, cell: (c) => c.from_pipe.asset_code },
  { header: strings.isolation.columns.pipe, cell: (c) => c.pipe.asset_code },
  { header: text.columns.distance, cell: (c) => c.distance_m.toFixed(1) },
];

function table<Row extends AnalysisCustomer>(
  title: string,
  columns: readonly Column<Row>[],
  rows: readonly Row[],
  goTo: GoTo,
): DockTab["content"] {
  return (
    <DataTable
      label={title}
      columns={columns}
      rows={rows}
      rowKey={(c) => c.id}
      onRowClick={({ id, lon, lat }) => {
        goTo({ layer: "customers", id, bbox: [lon, lat, lon, lat] });
      }}
    />
  );
}

/** The *Show Customers (n)* dock tab: every Customer on the rejected Pipe. */
export function showCustomersTab(
  pipeId: number,
  customers: readonly AnalysisCustomer[],
  goTo: GoTo,
): DockTab {
  const title = text.showTab(customers.length);
  return {
    id: "show-customers",
    title,
    content: table(title, CUSTOMER_COLUMNS, customers, goTo),
    exportTable: { table: "pipe_customers", pipe_id: pipeId },
  };
}

/** The *Moved Customers (n)* dock tab: what the fix moved, from which Pipe to which, for review. */
export function movedCustomersTab(moved: readonly MovedCustomer[], goTo: GoTo): DockTab {
  const title = text.movedTab(moved.length);
  return {
    id: "moved-customers",
    title,
    content: table(title, MOVED_COLUMNS, moved, goTo),
    // Every move is off one Pipe (the one the rejected write was on).
    exportTable: {
      table: "moved_customers",
      from_pipe: moved[0]?.from_pipe.asset_code ?? "",
      customer_ids: moved.map(({ id }) => id),
    },
  };
}
