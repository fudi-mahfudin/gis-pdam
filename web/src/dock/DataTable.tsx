import { strings } from "../strings";

/** One column of a dock table: its header and the text of each row's cell. */
export interface Column<Row> {
  header: string;
  cell: (row: Row) => string;
}

interface Props<Row> {
  label: string;
  columns: readonly Column<Row>[];
  rows: readonly Row[];
  rowKey: (row: Row) => string | number;
  onRowClick: (row: Row) => void;
}

/** A dock table (QGIS attribute-table style); clicking a row zooms to and selects it. */
export function DataTable<Row>({ label, columns, rows, rowKey, onRowClick }: Props<Row>) {
  if (rows.length === 0) return <p className="hint">{strings.dock.noRows}</p>;
  return (
    <table className="dock-table" aria-label={label}>
      <thead>
        <tr>
          {columns.map(({ header }) => (
            <th key={header}>{header}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr
            key={rowKey(row)}
            onClick={() => {
              onRowClick(row);
            }}
          >
            {columns.map(({ header, cell }) => (
              <td key={header}>{cell(row)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
