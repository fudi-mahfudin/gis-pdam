import { useId } from "react";
import type { FilterSpecs } from "../map/filters";
import { strings } from "../strings";
import { columnLabel, type Report, type ReportOptions, type ReportRequest } from "./report";
import { useReportChoice, type Choice } from "./useReportChoice";

/** A Zone the report can be scoped to: its id and code. */
export interface ZoneOption {
  id: number;
  code: string;
}

interface Props {
  /** The user's active filter specs; the server applies the ones each report uses. */
  specs: FilterSpecs;
  zones: readonly ZoneOption[];
  onResult: (report: Report, request: ReportRequest) => void;
  onClose: () => void;
}

interface SelectProps {
  label: string;
  value: string;
  options: readonly { value: string; label: string }[];
  onChange: (value: string) => void;
}

function Select({ label, value, options, onChange }: SelectProps) {
  // A label beside the select, not around it: its name must not take in the option texts.
  const id = useId();
  return (
    <div className="dialog-field">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

function fieldOptions(fields: readonly string[], optional: boolean) {
  const none = optional ? [{ value: "", label: strings.reports.noSecond }] : [];
  return [...none, ...fields.map((field) => ({ value: field, label: columnLabel(field) }))];
}

/** Group-by 1–2 fields, where the report takes them. */
function GroupBys(props: {
  report: ReportOptions;
  choice: Choice;
  onChange: (choice: Choice) => void;
}) {
  const { report, choice, onChange } = props;
  const rest = report.group_by.filter((field) => field !== choice.first);
  return (
    <>
      {report.max_group_by > 0 && (
        <Select
          label={strings.reports.groupBy}
          value={choice.first}
          options={fieldOptions(report.group_by, report.min_group_by === 0)}
          onChange={(first) => {
            onChange({ ...choice, first, second: "" });
          }}
        />
      )}
      {report.max_group_by > 1 && choice.first !== "" && (
        <Select
          label={strings.reports.thenBy}
          value={choice.second}
          options={fieldOptions(rest, true)}
          onChange={(second) => {
            onChange({ ...choice, second });
          }}
        />
      )}
    </>
  );
}

function scopeOptions(zones: readonly ZoneOption[]) {
  const each = zones.map((zone) => ({ value: String(zone.id), label: zone.code }));
  return [{ value: "", label: strings.reports.wholeNetwork }, ...each];
}

/** The header Reports dialog: report, group-by (1–2 where it applies), scope (ui.md § Reports). */
export function ReportsDialog({ specs, zones, onResult, onClose }: Props) {
  const { options, current, choice, setChoice, pick, run, error } = useReportChoice(
    specs,
    onResult,
  );
  const reports = options.map((o) => ({ value: o.name, label: strings.reports.names[o.name] }));
  const scopes = scopeOptions(zones);
  return (
    <div className="dialog-backdrop">
      <form
        role="dialog"
        aria-modal="true"
        aria-label={strings.reports.title}
        className="dialog"
        onSubmit={(event) => {
          event.preventDefault();
          void run();
        }}
      >
        <h2>{strings.reports.title}</h2>
        <Select
          label={strings.reports.report}
          value={choice.name}
          options={reports}
          onChange={pick}
        />
        {current && <GroupBys report={current} choice={choice} onChange={setChoice} />}
        <Select
          label={strings.reports.scope}
          value={choice.zone}
          options={scopes}
          onChange={(zone) => {
            setChoice({ ...choice, zone });
          }}
        />
        {error && <p role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="submit" disabled={!current}>
            {strings.reports.run}
          </button>
          <button type="button" onClick={onClose}>
            {strings.reports.cancel}
          </button>
        </div>
      </form>
    </div>
  );
}
