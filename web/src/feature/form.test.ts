import { describe, expect, it } from "vitest";
import type { CustomerDetail, NodeDetail, PipeDetail } from "../api/client";
import { featureTitle, formRows } from "./form";

const geometry = { type: "Point", coordinates: [106.6, -6.18] };
const zone = { id: 1, code: "ZN-01", name: "Karawaci" };

const pipe: PipeDetail = {
  id: 7,
  version: 3,
  geometry,
  asset_code: "PIP-000007",
  asset_status: "In Service",
  installation_year: 2005,
  legacy_code: null,
  notes: null,
  pipe_class: "Distribution",
  distribution_order: "Tertiary",
  material: "PVC",
  nominal_diameter_mm: 100,
  length_m: 123.456,
  start_node: { id: 1, asset_code: "JCT-000001", node_type: "Junction" },
  end_node: { id: 2, asset_code: "VLV-000002", node_type: "Valve" },
  customer_count: 4,
  zone,
};

const valve: NodeDetail = {
  id: 2,
  version: 1,
  geometry,
  asset_code: "VLV-000002",
  asset_status: "In Service",
  installation_year: null,
  legacy_code: null,
  notes: null,
  node_type: "Valve",
  valve_kind: "Gate",
  normal_position: "Open",
  operable: false,
  diameter_mm: 150,
  serial: null,
  metered_zone: null,
  capacity_lps: null,
  head_m: null,
  capacity_m3: null,
  reservoir_type: null,
  name: null,
  connected_pipes: [
    { id: 7, asset_code: "PIP-000007", pipe_class: "Distribution" },
    { id: 8, asset_code: "PIP-000008", pipe_class: "Distribution" },
  ],
  zone,
};

const customer: CustomerDetail = {
  id: 9,
  version: 1,
  geometry,
  nomor_sambungan: "KRW-01-000001",
  name: "Budi Santoso",
  address: "Jl. Fixture No. 1",
  golongan_tarif: { id: 4, code: "R2", name: "Rumah Tangga 2", kelompok: "II" },
  customer_status: "Active",
  connection_date: "2019-04-01",
  meter_serial: null,
  meter_size: '½"',
  meter_brand: null,
  meter_installation_year: null,
  pipe: { id: 7, asset_code: "PIP-000007", pipe_class: "Distribution" },
  zone: null,
  legacy_code: null,
  notes: null,
};

function row(rows: ReturnType<typeof formRows>, label: string) {
  return rows.find((candidate) => candidate.label === label);
}

describe("formRows", () => {
  it("shows a Pipe's length, Start/End Node and Customer count, marked derived", () => {
    const rows = formRows({ layer: "pipes", feature: pipe });

    expect(row(rows, "Length")).toEqual({
      key: "length_m",
      label: "Length",
      value: "123.5 m",
      derived: true,
    });
    expect(row(rows, "Start Node")?.value).toBe("JCT-000001");
    expect(row(rows, "End Node")?.value).toBe("VLV-000002");
    expect(row(rows, "Customers on the Pipe")).toMatchObject({ value: "4", derived: true });
    expect(row(rows, "Material")).toMatchObject({ value: "PVC", derived: false });
  });

  it("shows Distribution Order only on a Distribution Pipe", () => {
    const transmission = { ...pipe, pipe_class: "Transmission", distribution_order: null };

    expect(row(formRows({ layer: "pipes", feature: pipe }), "Distribution Order")?.value).toBe(
      "Tertiary",
    );
    expect(row(formRows({ layer: "pipes", feature: transmission }), "Distribution Order")).toBe(
      undefined,
    );
  });

  it("shows a Valve's own attributes and its connected Pipes, not another type's", () => {
    const rows = formRows({ layer: "nodes", feature: valve });

    expect(row(rows, "Valve Kind")?.value).toBe("Gate");
    expect(row(rows, "Operable")?.value).toBe("No");
    expect(row(rows, "Connected Pipes")).toMatchObject({
      value: "PIP-000007, PIP-000008",
      derived: true,
    });
    expect(row(rows, "Capacity (l/s)")).toBe(undefined);
  });

  it("shows a Customer's name, address, Golongan Tarif and Pipe", () => {
    const rows = formRows({ layer: "customers", feature: customer });

    expect(row(rows, "Name")?.value).toBe("Budi Santoso");
    expect(row(rows, "Address")?.value).toBe("Jl. Fixture No. 1");
    expect(row(rows, "Golongan Tarif")?.value).toBe("R2 · Rumah Tangga 2");
    expect(row(rows, "Pipe")).toMatchObject({ value: "PIP-000007", derived: true });
    expect(row(rows, "Zone")).toMatchObject({ value: "", derived: true });
  });
});

describe("featureTitle", () => {
  it("names a feature by its Asset Code, Nomor Sambungan or Zone code", () => {
    expect(featureTitle({ layer: "pipes", feature: pipe })).toBe("PIP-000007");
    expect(featureTitle({ layer: "customers", feature: customer })).toBe("KRW-01-000001");
  });
});
