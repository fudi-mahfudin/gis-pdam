import { useId, type ReactNode } from "react";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import { fetchFeature } from "./fetchFeature";
import { featureTitle, formRows, type FormRow } from "./form";
import { HistorySection } from "./HistorySection";
import { useLoaded } from "./useLoaded";

function Row({ row }: { row: FormRow }) {
  const id = useId();
  return (
    <div className="form-row">
      <label htmlFor={id}>{row.label}</label>
      <input id={id} readOnly value={row.value} />
      {row.derived && <em className="derived">{strings.feature.derived}</em>}
    </div>
  );
}

interface Props {
  selection: Selection | null;
  /** The actions for the selected feature (Isolate, …), shown under its form. */
  actions?: ReactNode;
}

/**
 * The sidebar's Feature section (docs/spec/ui.md § Selection and attribute form): the selected
 * feature's read-only form, its actions and its History.
 */
export function FeatureSection({ selection, actions }: Props) {
  const key = selection ? `${selection.layer}/${String(selection.id)}` : "";
  const detail = useLoaded(
    key,
    () => (selection ? fetchFeature(selection) : Promise.resolve(null)),
    selection !== null,
  );
  const title = detail.state === "done" ? featureTitle(detail.value) : null;
  return (
    <section className="feature" aria-label={strings.feature.title}>
      <h2>
        {strings.feature.title}
        {title && <span data-testid="feature-title"> · {title}</span>}
      </h2>
      {!selection && <p className="hint">{strings.feature.none}</p>}
      {selection && detail.state === "loading" && <p>{strings.feature.loading}</p>}
      {selection && detail.state === "failed" && <p>{strings.feature.failed}</p>}
      {selection && detail.state === "done" && (
        <>
          <form className="feature-form" aria-label={title ?? strings.feature.title}>
            {formRows(detail.value).map((row) => (
              <Row key={row.label} row={row} />
            ))}
          </form>
          {actions}
          <HistorySection key={key} selection={selection} />
        </>
      )}
    </section>
  );
}
