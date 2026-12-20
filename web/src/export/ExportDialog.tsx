import { useState } from "react";
import type { FilterSpecs } from "../map/filters";
import { strings } from "../strings";
import { exportLayers } from "./download";
import { EXPORT_LAYERS, layersExport, type ExportChoice } from "./request";

const text = strings.exporting;

interface Props {
  /** The active filter specs: they always apply. */
  specs: FilterSpecs;
  /** The map's current extent [west, south, east, north], or null before the map loads. */
  extent: () => number[] | null;
}

function Radios<V extends string>(props: {
  legend: string;
  value: V;
  options: readonly { value: V; label: string }[];
  onChange: (value: V) => void;
}) {
  return (
    <fieldset className="dialog-field">
      <legend>{props.legend}</legend>
      {props.options.map((option) => (
        <label key={option.value}>
          <input
            type="radio"
            checked={props.value === option.value}
            onChange={() => {
              props.onChange(option.value);
            }}
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  );
}

function LayerChoice({ choice, onChange }: { choice: ExportChoice; onChange: Change }) {
  return (
    <fieldset className="dialog-field">
      <legend>{text.layers}</legend>
      {EXPORT_LAYERS.map((layer) => (
        <label key={layer}>
          <input
            type="checkbox"
            checked={choice.layers.includes(layer)}
            onChange={(event) => {
              const others = choice.layers.filter((l) => l !== layer);
              onChange({ ...choice, layers: event.target.checked ? [...others, layer] : others });
            }}
          />
          {text.layerNames[layer]}
        </label>
      ))}
    </fieldset>
  );
}

type Change = (choice: ExportChoice) => void;

function ScopeAndFormat({ choice, onChange }: { choice: ExportChoice; onChange: Change }) {
  return (
    <>
      <Radios
        legend={text.scope}
        value={choice.scope}
        options={[
          { value: "whole", label: text.whole },
          { value: "extent", label: text.extent },
        ]}
        onChange={(scope) => {
          onChange({ ...choice, scope });
        }}
      />
      <Radios
        legend={text.format}
        value={choice.format}
        options={[
          { value: "gpkg", label: text.formats.gpkg },
          { value: "xlsx", label: text.formats.xlsx },
        ]}
        onChange={(format) => {
          onChange({ ...choice, format });
        }}
      />
    </>
  );
}

/** The header Export dialog (all roles): layers, scope and format (ui.md § Export). */
function ExportDialog({ specs, extent, onClose }: Props & { onClose: () => void }) {
  const [choice, setChoice] = useState<ExportChoice>({
    layers: [],
    scope: "whole",
    format: "gpkg",
  });
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  async function run() {
    setRunning(true);
    setFailed(null);
    const problem = await exportLayers(layersExport(choice, specs, extent()));
    setRunning(false);
    if (problem) setFailed(problem);
    else onClose();
  }

  return (
    <div className="dialog-backdrop">
      <form
        role="dialog"
        aria-modal="true"
        aria-label={text.title}
        className="dialog"
        onSubmit={(event) => {
          event.preventDefault();
          void run();
        }}
      >
        <h2>{text.title}</h2>
        <LayerChoice choice={choice} onChange={setChoice} />
        <ScopeAndFormat choice={choice} onChange={setChoice} />
        <p className="hint">{text.filtersApply}</p>
        {failed && <p role="alert">{failed}</p>}
        <div className="dialog-actions">
          <button type="submit" disabled={running || choice.layers.length === 0}>
            {running ? text.running : text.run}
          </button>
          <button type="button" onClick={onClose}>
            {text.cancel}
          </button>
        </div>
      </form>
    </div>
  );
}

/** The header's Export button and its dialog. */
export function ExportControl(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setOpen(true);
        }}
      >
        {text.button}
      </button>
      {open && (
        <ExportDialog
          {...props}
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
    </>
  );
}
