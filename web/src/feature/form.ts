import type { CustomerDetail, NodeDetail, PipeDetail, ZoneDetail } from "../api/client";
import { strings } from "../strings";

/** A selected feature as the api returns it, tagged with its layer. */
export type FeatureDetail =
  | { layer: "pipes"; feature: PipeDetail }
  | { layer: "nodes"; feature: NodeDetail }
  | { layer: "customers"; feature: CustomerDetail }
  | { layer: "zones"; feature: ZoneDetail };

/** One line of the read-only attribute form. `derived` values are computed by the DB. */
export interface FormRow {
  /** The attribute (strings.feature.fields key). */
  key: string;
  label: string;
  value: string;
  derived: boolean;
}

type Value = string | number | boolean | null | undefined;

/** A field: its strings.feature.fields key, its value, and whether it is derived. */
type Field = readonly [key: string, value: Value, derived?: boolean];

function text(value: Value): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value ? strings.feature.yes : strings.feature.no;
  return String(value);
}

function toRows(fields: readonly Field[]): FormRow[] {
  return fields.map(([key, value, derived = false]) => ({
    key,
    label: strings.feature.fields[key] ?? key,
    value: text(value),
    derived,
  }));
}

function pipeFields(pipe: PipeDetail): Field[] {
  return [
    ["asset_code", pipe.asset_code],
    ["pipe_class", pipe.pipe_class],
    // ui.md § Selection: Distribution Order is shown only for Distribution Pipes.
    ...(pipe.pipe_class === "Distribution"
      ? [["distribution_order", pipe.distribution_order] as const]
      : []),
    ["material", pipe.material],
    ["nominal_diameter_mm", pipe.nominal_diameter_mm],
    ["asset_status", pipe.asset_status],
    ["installation_year", pipe.installation_year],
    ["length_m", `${pipe.length_m.toFixed(1)} ${strings.feature.metres}`, true],
    ["start_node", pipe.start_node.asset_code, true],
    ["end_node", pipe.end_node.asset_code, true],
    ["customer_count", pipe.customer_count, true],
    ["zone", pipe.zone?.code, true],
    ["legacy_code", pipe.legacy_code],
    ["notes", pipe.notes],
  ];
}

/** The type-specific attributes of each node type (schema.md § Node). */
function nodeTypeFields(node: NodeDetail): Field[] {
  const diameter: Field = ["diameter_mm", node.diameter_mm];
  switch (node.node_type) {
    case "Valve":
      return [
        ["valve_kind", node.valve_kind],
        ["normal_position", node.normal_position],
        ["operable", node.operable],
        diameter,
      ];
    case "Hydrant":
      return [diameter];
    case "Bulk Meter":
      return [diameter, ["serial", node.serial], ["metered_zone", node.metered_zone?.code]];
    case "Pump":
      return [
        ["capacity_lps", node.capacity_lps],
        ["head_m", node.head_m],
      ];
    case "Reservoir":
      return [
        ["capacity_m3", node.capacity_m3],
        ["reservoir_type", node.reservoir_type],
      ];
    case "Source":
      return [
        ["name", node.name],
        ["capacity_lps", node.capacity_lps],
      ];
    default:
      return [];
  }
}

function nodeFields(node: NodeDetail): Field[] {
  const pipes = node.connected_pipes.map((pipe) => pipe.asset_code).join(", ");
  return [
    ["asset_code", node.asset_code],
    ["node_type", node.node_type],
    ["asset_status", node.asset_status],
    ["installation_year", node.installation_year],
    ...nodeTypeFields(node),
    ["connected_pipes", pipes, true],
    ["zone", node.zone?.code, true],
    ["legacy_code", node.legacy_code],
    ["notes", node.notes],
  ];
}

function customerFields(customer: CustomerDetail): Field[] {
  const tarif = customer.golongan_tarif;
  return [
    ["nomor_sambungan", customer.nomor_sambungan],
    ["name", customer.name],
    ["address", customer.address],
    ["golongan_tarif", tarif ? `${tarif.code} · ${tarif.name}` : null],
    ["customer_status", customer.customer_status],
    ["connection_date", customer.connection_date],
    ["meter_serial", customer.meter_serial],
    ["meter_size", customer.meter_size],
    ["meter_brand", customer.meter_brand],
    ["meter_installation_year", customer.meter_installation_year],
    ["pipe", customer.pipe.asset_code, true],
    ["zone", customer.zone?.code, true],
    ["legacy_code", customer.legacy_code],
    ["notes", customer.notes],
  ];
}

/**
 * The rows of the read-only attribute form for a selected feature (docs/spec/ui.md § Selection
 * and attribute form): its attributes in schema order, then the derived values, marked.
 */
export function formRows(detail: FeatureDetail): FormRow[] {
  switch (detail.layer) {
    case "pipes":
      return toRows(pipeFields(detail.feature));
    case "nodes":
      return toRows(nodeFields(detail.feature));
    case "customers":
      return toRows(customerFields(detail.feature));
    case "zones":
      return toRows([
        ["code", detail.feature.code],
        ["name", detail.feature.name],
        ["supply_zone", detail.feature.supply_zone],
      ]);
  }
}

/** The heading of the Feature section: Asset Code, Nomor Sambungan or Zone code. */
export function featureTitle(detail: FeatureDetail): string {
  switch (detail.layer) {
    case "customers":
      return detail.feature.nomor_sambungan;
    case "zones":
      return detail.feature.code;
    default:
      return detail.feature.asset_code;
  }
}
