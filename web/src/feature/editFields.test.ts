import { describe, expect, it } from "vitest";
import type { CustomerDetail, NodeDetail, PipeDetail } from "../api/client";
import { changesOf, draftOf, editFields, shownFields } from "./editFields";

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
  version: 2,
  geometry,
  nomor_sambungan: "KRW-01-000001",
  name: "Budi Santoso",
  address: null,
  golongan_tarif: { id: 4, code: "R2", name: "Rumah Tangga 2", kelompok: "II" },
  customer_status: "Active",
  connection_date: "2019-03-01",
  meter_serial: null,
  meter_size: '½"',
  meter_brand: null,
  meter_installation_year: 2019,
  pipe: { id: 7, asset_code: "PIP-000007", pipe_class: "Distribution" },
  zone,
  legacy_code: null,
  notes: null,
};

const pipeDetail = { layer: "pipes", feature: pipe } as const;
const customerDetail = { layer: "customers", feature: customer } as const;
const valveDetail = { layer: "nodes", feature: valve } as const;

describe("editFields", () => {
  it("lists a Pipe's editable attributes with their kinds, Asset Code excluded", () => {
    expect(editFields(pipeDetail).map((f) => `${f.key}:${f.kind}`)).toEqual([
      "pipe_class:coded",
      "distribution_order:coded",
      "material:coded",
      "nominal_diameter_mm:coded",
      "asset_status:coded",
      "installation_year:integer",
      "legacy_code:text",
      "notes:text",
    ]);
  });

  it("lists a Valve's own attributes after the common ones", () => {
    expect(editFields(valveDetail).map((f) => f.key)).toEqual([
      "asset_status",
      "installation_year",
      "valve_kind",
      "normal_position",
      "operable",
      "diameter_mm",
      "legacy_code",
      "notes",
    ]);
  });

  it("lists a Customer's attributes; its Pipe is changed by Reassign, not in the form", () => {
    expect(editFields(customerDetail).map((f) => `${f.key}:${f.kind}`)).toEqual([
      "nomor_sambungan:text",
      "name:text",
      "address:text",
      "golongan_tarif:text",
      "customer_status:coded",
      "connection_date:text",
      "meter_serial:text",
      "meter_size:coded",
      "meter_brand:text",
      "meter_installation_year:integer",
      "legacy_code:text",
      "notes:text",
    ]);
  });

  it("shows Distribution Order only while the Pipe Class is Distribution", () => {
    const fields = editFields(pipeDetail);
    const draft = { ...draftOf(pipeDetail, fields), pipe_class: "Service" };

    expect(shownFields(fields, draft).map((f) => f.key)).not.toContain("distribution_order");
  });
});

describe("changesOf", () => {
  it("is empty for an untouched form", () => {
    const fields = editFields(valveDetail);
    const draft = draftOf(valveDetail, fields);

    expect(changesOf(fields, draft, draft)).toEqual({});
  });

  it("sends only the changed attributes, typed, and an emptied one as null", () => {
    const fields = editFields(valveDetail);
    const initial = draftOf(valveDetail, fields);
    const draft = { ...initial, operable: "true", diameter_mm: "200", installation_year: "" };

    expect(changesOf(fields, initial, { ...draft, notes: "checked" })).toEqual({
      operable: true,
      diameter_mm: 200,
      notes: "checked",
    });
    expect(changesOf(fields, initial, { ...initial, diameter_mm: "" })).toEqual({
      diameter_mm: null,
    });
  });

  it("clears Distribution Order when the Pipe Class leaves Distribution", () => {
    const fields = editFields(pipeDetail);
    const initial = draftOf(pipeDetail, fields);

    expect(changesOf(fields, initial, { ...initial, pipe_class: "Service" })).toEqual({
      pipe_class: "Service",
      distribution_order: null,
    });
  });
});

describe("a Customer's form", () => {
  it("starts from its Golongan Tarif code and sends a changed one as a code", () => {
    const fields = editFields(customerDetail);
    const initial = draftOf(customerDetail, fields);

    expect(initial.golongan_tarif).toBe("R2");
    expect(changesOf(fields, initial, { ...initial, golongan_tarif: "R3" })).toEqual({
      golongan_tarif: "R3",
    });
  });
});
