import { strings } from "../strings";
import { cellText, columnLabel, filtersApplied, type Report } from "./report";

/** A *Report: <name>* dock table: the rows, a total row and the filters that applied. */
export function ReportTable({ report }: { report: Report }) {
  return (
    <div className="report">
      <p className="report-filters">
        {strings.reports.filtersApplied} {filtersApplied(report.filters)}
      </p>
      <table>
        <thead>
          <tr>
            {report.columns.map((column) => (
              <th key={column} scope="col">
                {columnLabel(column)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {report.rows.map((row, i) => (
            // Rows are groups with no id of their own; the order is fixed by the server.
            <tr key={i}>
              {report.columns.map((column) => (
                <td key={column}>{cellText(column, row[column] ?? null)}</td>
              ))}
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            {report.columns.map((column, i) => (
              <td key={column}>
                {i === 0
                  ? strings.reports.total
                  : column in report.total
                    ? cellText(column, report.total[column] ?? null)
                    : ""}
              </td>
            ))}
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
