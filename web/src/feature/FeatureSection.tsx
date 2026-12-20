import { useId, type ReactNode } from "react";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import type { Changes } from "./editFields";
import { EditForm } from "./EditForm";
import { fetchFeature } from "./fetchFeature";
import { featureTitle, formRows, type FeatureDetail, type FormRow } from "./form";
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

/** Edit Mode's form: saving, and telling the screen about unsaved input. */
export interface FormEditing {
  /** Bumped after every write and reload: the feature is fetched again. */
  revision: number;
  onSave: (detail: FeatureDetail, changes: Changes, unsaved: string) => Promise<boolean>;
  onDirty: (dirty: boolean) => void;
}

interface Props {
  selection: Selection | null;
  /** The actions for the selected feature (Isolate, …), shown under its form. */
  actions?: ReactNode;
  /** Set in Edit Mode: Pipes and Nodes get the editable form. */
  editing?: FormEditing | null;
}

function Form({
  detail,
  editing,
  title,
}: {
  detail: FeatureDetail;
  editing: FormEditing | null;
  title: string;
}) {
  if (editing && (detail.layer === "pipes" || detail.layer === "nodes")) {
    return (
      <EditForm
        detail={detail}
        onSave={(changes, unsaved) => editing.onSave(detail, changes, unsaved)}
        onDirty={editing.onDirty}
      />
    );
  }
  return (
    <form className="feature-form" aria-label={title}>
      {formRows(detail).map((row) => (
        <Row key={row.label} row={row} />
      ))}
    </form>
  );
}

/**
 * The sidebar's Feature section (docs/spec/ui.md § Selection and attribute form): the selected
 * feature's form (read-only, or editable in Edit Mode), its actions and its History.
 */
export function FeatureSection({ selection, actions, editing = null }: Props) {
  const revision = editing?.revision ?? 0;
  const key = selection ? `${selection.layer}/${String(selection.id)}@${String(revision)}` : "";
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
          <Form
            key={key}
            detail={detail.value}
            editing={editing}
            title={title ?? strings.feature.title}
          />
          {actions}
          <HistorySection key={key} selection={selection} />
        </>
      )}
    </section>
  );
}
