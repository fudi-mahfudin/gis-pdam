import { strings } from "../strings";
import { withField } from "./filterStore";
import {
  FILTER_LAYERS,
  isFiltered,
  type FilterCatalogue,
  type FilterField,
  type FilterLayer,
  type FilterSpec,
  type OptionValue,
  type Range,
} from "./filters";

interface Props {
  catalogue: FilterCatalogue;
  specs: Partial<Record<FilterLayer, FilterSpec>>;
  onChange: (layer: FilterLayer, spec: FilterSpec) => void;
}

interface FieldProps {
  field: FilterField;
  wanted: OptionValue[] | Range | undefined;
  onChange: (wanted: OptionValue[] | Range) => void;
}

function optionLabel(value: OptionValue): string {
  if (typeof value === "boolean") return value ? strings.filters.yes : strings.filters.no;
  return String(value);
}

/** A multi-select: values within a field combine with OR. */
function ValuesField({ field, wanted, onChange }: FieldProps) {
  const chosen = Array.isArray(wanted) ? wanted : [];
  return (
    <fieldset className="filter-field">
      <legend>{strings.filters.fields[field.field] ?? field.field}</legend>
      {field.options.map(({ value }) => (
        <label key={String(value)}>
          <input
            type="checkbox"
            checked={chosen.includes(value)}
            onChange={(event) => {
              onChange(
                event.target.checked ? [...chosen, value] : chosen.filter((v) => v !== value),
              );
            }}
          />
          {optionLabel(value)}
        </label>
      ))}
    </fieldset>
  );
}

function bound(text: string): number | undefined {
  return text.trim() === "" || Number.isNaN(Number(text)) ? undefined : Number(text);
}

/** An inclusive range; either end may be left open. */
function RangeField({ field, wanted, onChange }: FieldProps) {
  const range: Range = wanted && !Array.isArray(wanted) ? wanted : {};
  const input = (end: "min" | "max", label: string) => (
    <label>
      {label}
      <input
        type="number"
        value={range[end] ?? ""}
        onChange={(event) => {
          const other = end === "min" ? "max" : "min";
          const next: Range = {};
          if (range[other] !== undefined) next[other] = range[other];
          const value = bound(event.target.value);
          if (value !== undefined) next[end] = value;
          onChange(next);
        }}
      />
    </label>
  );
  return (
    <fieldset className="filter-field filter-range">
      <legend>{strings.filters.fields[field.field] ?? field.field}</legend>
      {input("min", strings.filters.from)}
      {input("max", strings.filters.to)}
    </fieldset>
  );
}

function LayerFilter({
  layer,
  fields,
  spec,
  onChange,
}: {
  layer: FilterLayer;
  fields: FilterField[];
  spec: FilterSpec;
  onChange: (spec: FilterSpec) => void;
}) {
  const name = strings.filters.layers[layer];
  return (
    <details className="layer-filter" aria-label={`${name} ${strings.filters.title}`}>
      <summary>
        {name}
        {isFiltered(spec) && (
          <>
            <span className="filtered-badge">{strings.filters.filtered}</span>
            <button
              type="button"
              onClick={(event) => {
                // Inside <summary>: reset without toggling the section.
                event.preventDefault();
                onChange({});
              }}
            >
              {strings.filters.reset}
            </button>
          </>
        )}
      </summary>
      {fields.map((field) => {
        const Field = field.kind === "range" ? RangeField : ValuesField;
        return (
          <Field
            key={field.field}
            field={field}
            wanted={spec[field.field]}
            onChange={(wanted) => {
              onChange(withField(spec, field.field, wanted));
            }}
          />
        );
      })}
    </details>
  );
}

/** A collapsible Filter section per filter layer in Layers & legend (docs/spec/ui.md § Filters). */
export function LayerFilters({ catalogue, specs, onChange }: Props) {
  return (
    <fieldset>
      <legend>{strings.filters.title}</legend>
      {FILTER_LAYERS.filter((layer) => catalogue[layer]).map((layer) => (
        <LayerFilter
          key={layer}
          layer={layer}
          fields={catalogue[layer] ?? []}
          spec={specs[layer] ?? {}}
          onChange={(spec) => {
            onChange(layer, spec);
          }}
        />
      ))}
    </fieldset>
  );
}
