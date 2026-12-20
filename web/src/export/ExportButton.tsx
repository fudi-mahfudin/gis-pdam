import { useState } from "react";
import { strings } from "../strings";
import { exportTable, type TableExport } from "./download";

interface Props {
  /** The dock table to export: its tab and the request that produced it. */
  request: TableExport;
  label?: string;
}

/** Export XLSX of a dock table (and Export list of Summary & Valves); shows a failure inline. */
export function ExportButton({ request, label = strings.exporting.xlsx }: Props) {
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  async function run() {
    setRunning(true);
    setFailed(null);
    const problem = await exportTable(request);
    setRunning(false);
    setFailed(problem);
  }

  return (
    <>
      <button type="button" disabled={running} onClick={() => void run()}>
        {running ? strings.exporting.running : label}
      </button>
      {failed && (
        <span role="alert" className="export-failed">
          {failed}
        </span>
      )}
    </>
  );
}
