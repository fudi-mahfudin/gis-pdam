import { useId } from "react";
import { api, type NewNode, type PipeAttributes } from "../api/client";
import { useLoaded } from "../feature/useLoaded";
import { strings } from "../strings";
import type { Tool } from "./drawing";
import type { ToolSettings } from "./useEditing";

type CodedValues = Record<string, string[] | undefined>;

/** What a new Pipe or Node is until the editor picks otherwise (the spec leaves it open). */
export const DEFAULT_SETTINGS: ToolSettings = {
  pipe: {
    pipe_class: "Distribution",
    distribution_order: "Tertiary",
    material: "PVC",
    nominal_diameter_mm: 100,
    asset_status: "In Service",
  },
  node: {
    node_type: "Valve",
    asset_status: "In Service",
    valve_kind: "Gate",
    normal_position: "Open",
    operable: true,
  },
};

/** Inline assets split the Pipe; a Hydrant replaces a dead-end Junction instead. */
const PLACED_NODE_TYPES = ["Valve", "Junction", "Bulk Meter", "Pump", "Hydrant"] as const;

interface ChoiceProps {
  label: string;
  value: string;
  options: readonly string[];
  onChange: (value: string) => void;
}

function Choice({ label, value, options, onChange }: ChoiceProps) {
  const id = useId();
  return (
    <div className="form-row">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      >
        {options.map((option) => (
          <option key={option}>{option}</option>
        ))}
      </select>
    </div>
  );
}

const field = strings.feature.fields;
const label = (key: string) => field[key] ?? key;

function PipeChoices({
  values,
  pipe,
  onChange,
}: {
  values: CodedValues;
  pipe: PipeAttributes;
  onChange: (pipe: PipeAttributes) => void;
}) {
  const choice = (key: "pipe_class" | "material" | "asset_status") => (
    <Choice
      label={label(key)}
      value={pipe[key]}
      options={values[key] ?? []}
      onChange={(value) => {
        const next = { ...pipe, [key]: value };
        if (key === "pipe_class")
          next.distribution_order = value === "Distribution" ? "Tertiary" : null;
        onChange(next);
      }}
    />
  );
  return (
    <fieldset>
      <legend>{strings.edit.newPipe}</legend>
      {choice("pipe_class")}
      {pipe.pipe_class === "Distribution" && (
        <Choice
          label={label("distribution_order")}
          value={pipe.distribution_order ?? ""}
          options={values.distribution_order ?? []}
          onChange={(value) => {
            onChange({ ...pipe, distribution_order: value });
          }}
        />
      )}
      {choice("material")}
      <Choice
        label={label("nominal_diameter_mm")}
        value={String(pipe.nominal_diameter_mm)}
        options={values.nominal_diameter_mm ?? []}
        onChange={(value) => {
          onChange({ ...pipe, nominal_diameter_mm: Number(value) });
        }}
      />
      {choice("asset_status")}
    </fieldset>
  );
}

type PlacedNode = ToolSettings["node"];

interface NodeChoicesProps {
  values: CodedValues;
  node: PlacedNode;
  onChange: (node: PlacedNode) => void;
}

function ValveChoices({
  values,
  node,
  onChange,
}: {
  values: CodedValues;
  node: NewNode;
  onChange: (node: NewNode) => void;
}) {
  return (
    <>
      <Choice
        label={label("valve_kind")}
        value={node.valve_kind ?? ""}
        options={values.valve_kind ?? []}
        onChange={(value) => {
          onChange({ ...node, valve_kind: value });
        }}
      />
      <Choice
        label={label("normal_position")}
        value={node.normal_position ?? ""}
        options={values.normal_position ?? []}
        onChange={(value) => {
          onChange({ ...node, normal_position: value });
        }}
      />
      <Choice
        label={label("operable")}
        value={node.operable ? strings.feature.yes : strings.feature.no}
        options={[strings.feature.yes, strings.feature.no]}
        onChange={(value) => {
          onChange({ ...node, operable: value === strings.feature.yes });
        }}
      />
    </>
  );
}

function NodeChoices({ values, node, onChange }: NodeChoicesProps) {
  return (
    <fieldset>
      <legend>{strings.edit.newNode}</legend>
      <Choice
        label={strings.edit.nodeType}
        value={node.node_type}
        options={PLACED_NODE_TYPES}
        onChange={(value) => {
          const type = value as PlacedNode["node_type"];
          onChange(
            type === "Valve"
              ? { ...DEFAULT_SETTINGS.node, asset_status: node.asset_status }
              : { node_type: type, asset_status: node.asset_status },
          );
        }}
      />
      {node.node_type === "Valve" && (
        <ValveChoices values={values} node={node} onChange={onChange} />
      )}
      <Choice
        label={label("asset_status")}
        value={node.asset_status}
        options={values.asset_status ?? []}
        onChange={(value) => {
          onChange({ ...node, asset_status: value });
        }}
      />
    </fieldset>
  );
}

interface Props {
  tool: Tool | null;
  settings: ToolSettings;
  onChange: (settings: ToolSettings) => void;
  notice: string | null;
}

/** The active tool's one-line hint at the top of the sidebar, and what it will create. */
export function ToolPanel({ tool, settings, onChange, notice }: Props) {
  const values = useLoaded(
    "coded-values",
    async () => (await api.GET("/api/coded-values")).data ?? null,
  );
  const coded: CodedValues = values.state === "done" ? values.value : {};
  return (
    <section className="tool-panel" aria-label={strings.edit.mode}>
      <p className="hint" data-testid="tool-hint">
        {strings.edit.hints[tool ?? "none"]}
      </p>
      {notice && <p className="notice">{notice}</p>}
      {tool === "draw-pipe" && (
        <PipeChoices
          values={coded}
          pipe={settings.pipe}
          onChange={(pipe) => {
            onChange({ ...settings, pipe });
          }}
        />
      )}
      {tool === "place-node" && (
        <NodeChoices
          values={coded}
          node={settings.node}
          onChange={(node) => {
            onChange({ ...settings, node });
          }}
        />
      )}
    </section>
  );
}
