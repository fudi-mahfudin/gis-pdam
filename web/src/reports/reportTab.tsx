import type { DockTab } from "../dock/ResultsDock";
import type { FilterCatalogue } from "../map/filters";
import { strings } from "../strings";
import { ReportTable } from "./ReportTable";
import type { Report, ReportRequest } from "./report";
import type { ZoneOption } from "./ReportsDialog";

/** The *Report: <name>* dock tab of a result; a rerun of the same report replaces it. */
export function reportTab(report: Report, request: ReportRequest): DockTab {
  return {
    id: `report:${report.report}`,
    title: strings.reports.tab(strings.reports.names[report.report]),
    exportTable: request,
    content: <ReportTable report={report} />,
  };
}

/** The Zones a report can be scoped to, from the filter catalogue's Zone options. */
export function zoneOptions(catalogue: FilterCatalogue | null): ZoneOption[] {
  const zone = catalogue?.customers?.find((field) => field.field === "zone");
  return (zone?.options ?? []).flatMap(({ value, code }) =>
    typeof value === "string" && typeof code === "number" ? [{ id: code, code: value }] : [],
  );
}
