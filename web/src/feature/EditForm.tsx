import { useEffect, useId, useState } from "react";
import { api } from "../api/client";
import { strings } from "../strings";
import {
  changesOf,
  draftOf,
  editFields,
  shownFields,
  type Changes,
  type EditField,
} from "./editFields";
import { formRows, type FeatureDetail, type FormRow } from "./form";
import { useLoaded } from "./useLoaded";

type CodedValues = Record<string, string[] | undefined>;

const label = (key: string) => strings.feature.fields[key] ?? key;
const BOOLEAN = [
  { value: "true", label: strings.feature.yes },
  { value: "false", label: strings.feature.no },
];

interface InputProps {
  field: EditField;
  value: string;
  options: readonly string[];
  onChange: (value: string) => void;
}

function Input({ field, value, options, onChange }: InputProps) {
  const id = useId();
  const change = (event: { target: { value: string } }) => {
    onChange(event.target.value);
  };
  const choices =
    field.kind === "boolean"
      ? BOOLEAN
      : field.kind === "coded"
        ? options.map((option) => ({ value: option, label: option }))
        : null;
  return (
    <div className="form-row">
      <label htmlFor={id}>{label(field.key)}</label>
      {choices ? (
        <select id={id} value={value} onChange={change}>
          <option value="" />
          {choices.map((choice) => (
            <option key={choice.value} value={choice.value}>
              {choice.label}
            </option>
          ))}
        </select>
      ) : (
        <input
          id={id}
          value={value}
          inputMode={field.kind === "text" ? "text" : "decimal"}
          onChange={change}
        />
      )}
    </div>
  );
}

function ReadOnlyRow({ row }: { row: FormRow }) {
  const id = useId();
  return (
    <div className="form-row">
      <label htmlFor={id}>{row.label}</label>
      <input id={id} readOnly value={row.value} />
      {row.derived && <em className="derived">{strings.feature.derived}</em>}
    </div>
  );
}

/** The changed fields as "Label: value" text, for the banner if the save is rejected. */
function unsavedText(changes: Changes): string {
  return Object.entries(changes)
    .map(([key, value]) => `${label(key)}: ${value === null ? "" : String(value)}`)
    .join("; ");
}

/** Tells `onDirty` whether the form holds unsaved input, and that it holds none once gone. */
function useReportDirty(dirty: boolean, onDirty: (dirty: boolean) => void): void {
  useEffect(() => {
    onDirty(dirty);
  }, [dirty, onDirty]);
  useEffect(
    () => () => {
      onDirty(false);
    },
    [onDirty],
  );
}

function FormActions({ dirty, onCancel }: { dirty: boolean; onCancel: () => void }) {
  return (
    <div className="form-actions">
      <button type="submit" disabled={!dirty}>
        {strings.edit.save}
      </button>
      <button type="button" disabled={!dirty} onClick={onCancel}>
        {strings.edit.cancel}
      </button>
    </div>
  );
}

interface Props {
  detail: FeatureDetail;
  /** Save the changed attributes; resolves to whether the save succeeded. */
  onSave: (changes: Changes, unsaved: string) => Promise<boolean>;
  /** Whether the form holds unsaved input (ui.md § Edit Mode: "Discard changes?"). */
  onDirty: (dirty: boolean) => void;
}

/**
 * The attribute form in Edit Mode (ui.md § Edit Mode): coded-value dropdowns and inputs for the
 * editable attributes, the read-only and derived ones as in the Viewer's form, and Save (one
 * PATCH carrying `version`) and Cancel. A rejected save keeps the input in the form.
 */
export function EditForm({ detail, onSave, onDirty }: Props) {
  const fields = editFields(detail);
  const [initial] = useState(() => draftOf(detail, fields));
  const [draft, setDraft] = useState(initial);
  const values = useLoaded(
    "coded-values",
    async () => (await api.GET("/api/coded-values")).data ?? null,
  );
  const coded: CodedValues = values.state === "done" ? values.value : {};
  const changes = changesOf(fields, initial, draft);
  const dirty = Object.keys(changes).length > 0;
  useReportDirty(dirty, onDirty);
  const editable = new Set(fields.map((field) => field.key));
  return (
    <form
      className="feature-form editing"
      aria-label={strings.edit.mode}
      onSubmit={(event) => {
        event.preventDefault();
        void onSave(changes, unsavedText(changes));
      }}
    >
      {shownFields(fields, draft).map((field) => (
        <Input
          key={field.key}
          field={field}
          value={draft[field.key] ?? ""}
          options={coded[field.key] ?? []}
          onChange={(value) => {
            setDraft({ ...draft, [field.key]: value });
          }}
        />
      ))}
      {formRows(detail)
        .filter((row) => !editable.has(row.key))
        .map((row) => (
          <ReadOnlyRow key={row.key} row={row} />
        ))}
      <FormActions
        dirty={dirty}
        onCancel={() => {
          setDraft(initial);
        }}
      />
    </form>
  );
}
