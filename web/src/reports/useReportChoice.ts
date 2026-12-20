import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { FilterSpecs } from "../map/filters";
import { strings } from "../strings";
import type { Report, ReportName, ReportOptions, ReportRequest } from "./report";

/** What the Reports dialog has chosen: report, up to two group-bys ("" for none), Zone id. */
export interface Choice {
  name: ReportName | "";
  first: string;
  second: string;
  zone: string;
}

/** The choice for a newly picked report: its first group-by when it needs one. */
function picked(options: ReportOptions | undefined, zone: string): Choice {
  const first = options && options.min_group_by > 0 ? (options.group_by[0] ?? "") : "";
  return { name: options?.name ?? "", first, second: "", zone };
}

/**
 * The Reports dialog's state: the report catalogue (GET /api/reports), the choice, and `run`,
 * which asks the server for the report with the user's filter specs.
 */
export function useReportChoice(
  specs: FilterSpecs,
  onResult: (report: Report, request: ReportRequest) => void,
) {
  const [options, setOptions] = useState<ReportOptions[]>([]);
  const [choice, setChoice] = useState<Choice>({ name: "", first: "", second: "", zone: "" });
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void api.GET("/api/reports").then(({ data }) => {
      if (data) setOptions(data);
    });
  }, []);
  const current = options.find((o) => o.name === choice.name) ?? options[0];
  const effective = choice.name === "" ? picked(current, choice.zone) : choice;

  function pick(name: string) {
    setChoice(
      picked(
        options.find((o) => o.name === name),
        effective.zone,
      ),
    );
  }

  async function run() {
    if (!current) return;
    const groupBy = [effective.first, effective.second].filter((field) => field !== "");
    const zoneId = effective.zone === "" ? null : Number(effective.zone);
    const request: ReportRequest = {
      table: "report",
      name: current.name,
      group_by: groupBy,
      filters: specs,
      zone_id: zoneId,
    };
    const { data, error: rejected } = await api.GET("/api/reports/{name}", {
      params: {
        path: { name: current.name },
        query: {
          group_by: groupBy,
          filters: JSON.stringify(specs),
          zone_id: zoneId,
        },
      },
    });
    if (data) onResult(data, request);
    // A rejection is shown by its rule code (CODING_STANDARDS.md § Rejections); a 422 from
    // request validation has none.
    else setError((rejected as { rule?: string }).rule ?? strings.reports.failed);
  }

  return { options, current, choice: effective, setChoice, pick, run, error };
}
