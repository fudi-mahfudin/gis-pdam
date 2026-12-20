import type { CustomerChanges, NodeChanges, PipeChanges } from "../api/client";
import type { FeatureDetail } from "./form";

/** How a field is typed in: a coded-value list, a number, free text, or yes/no. */
export type FieldKind = "coded" | "integer" | "number" | "text" | "boolean";

/** One editable attribute of the form in Edit Mode (ui.md § Edit Mode). */
export interface EditField {
  /** The attribute, also its strings.feature.fields key and (for coded ones) its domain. */
  key: string;
  kind: FieldKind;
}

/** The form's input: every field as typed text ("true"/"false" for yes/no, "" for none). */
export type Draft = Record<string, string>;

/** The attributes a save sends: only the changed ones, an emptied one as null. */
export type Changes = PipeChanges & NodeChanges & CustomerChanges;

type Value = string | number | boolean | null;

const coded = (key: string): EditField => ({ key, kind: "coded" });
const integer = (key: string): EditField => ({ key, kind: "integer" });
const text = (key: string): EditField => ({ key, kind: "text" });

const PIPE: EditField[] = [
  coded("pipe_class"),
  coded("distribution_order"),
  coded("material"),
  coded("nominal_diameter_mm"),
  coded("asset_status"),
  integer("installation_year"),
  text("legacy_code"),
  text("notes"),
];

/** A Customer's attributes; its Pipe changes by Reassign (ui.md § Move), not in the form. */
const CUSTOMER: EditField[] = [
  text("nomor_sambungan"),
  text("name"),
  text("address"),
  text("golongan_tarif"),
  coded("customer_status"),
  text("connection_date"),
  text("meter_serial"),
  coded("meter_size"),
  text("meter_brand"),
  integer("meter_installation_year"),
  text("legacy_code"),
  text("notes"),
];

/** Each node type's own attributes (schema.md § Node). */
const NODE_TYPE: Record<string, EditField[] | undefined> = {
  Valve: [
    coded("valve_kind"),
    coded("normal_position"),
    { key: "operable", kind: "boolean" },
    integer("diameter_mm"),
  ],
  Hydrant: [integer("diameter_mm")],
  "Bulk Meter": [integer("diameter_mm"), text("serial")],
  Pump: [
    { key: "capacity_lps", kind: "number" },
    { key: "head_m", kind: "number" },
  ],
  Reservoir: [{ key: "capacity_m3", kind: "number" }, coded("reservoir_type")],
  Source: [text("name"), { key: "capacity_lps", kind: "number" }],
};

/** The editable attributes of a selected Pipe, Node or Customer; none for Zones. */
export function editFields(detail: FeatureDetail): EditField[] {
  if (detail.layer === "pipes") return PIPE;
  if (detail.layer === "customers") return CUSTOMER;
  if (detail.layer !== "nodes") return [];
  return [
    coded("asset_status"),
    integer("installation_year"),
    ...(NODE_TYPE[detail.feature.node_type] ?? []),
    text("legacy_code"),
    text("notes"),
  ];
}

/** The form's starting input: the feature's saved values as text (a Golongan Tarif by code). */
export function draftOf(detail: FeatureDetail, fields: readonly EditField[]): Draft {
  const saved = { ...detail.feature } as unknown as Record<string, Value | undefined>;
  if (detail.layer === "customers") saved.golongan_tarif = detail.feature.golongan_tarif?.code;
  return Object.fromEntries(fields.map(({ key }) => [key, String(saved[key] ?? "")]));
}

/** The fields to show for `draft`: Distribution Order only for a Distribution Pipe. */
export function shownFields(fields: readonly EditField[], draft: Draft): EditField[] {
  return fields.filter(
    ({ key }) => key !== "distribution_order" || draft.pipe_class === "Distribution",
  );
}

function typed(kind: FieldKind, input: string): Value {
  if (input.trim() === "") return null;
  if (kind === "boolean") return input === "true";
  if (kind === "integer" || kind === "number") {
    return Number(input);
  }
  return input;
}

/** What a save sends for `draft`: the attributes that differ from `initial`, typed. */
export function changesOf(fields: readonly EditField[], initial: Draft, draft: Draft): Changes {
  const changes: Record<string, Value> = {};
  for (const { key, kind } of fields) {
    if (draft[key] === initial[key]) continue;
    changes[key] = typed(key === "nominal_diameter_mm" ? "integer" : kind, draft[key] ?? "");
  }
  // Rule 9: Distribution Order is for exactly the Distribution Pipes.
  if ("pipe_class" in changes && changes.pipe_class !== "Distribution") {
    changes.distribution_order = null;
  }
  return changes;
}
