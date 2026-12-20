"""Response bodies of GET /api/{layer}/{id}: the shape `network.feature()` returns.

Coded values are the spec's own words (schema.md § Coded values). Derived values come from
`db/`; `geometry` is GeoJSON in EPSG:4326.
"""

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from ninja import Schema


class ZoneRef(Schema):
    id: int
    code: str
    name: str


class NodeRef(Schema):
    id: int
    asset_code: str
    node_type: str


class PipeRef(Schema):
    id: int
    asset_code: str
    pipe_class: str


class GolonganTarifRef(Schema):
    id: int
    code: str
    name: str
    kelompok: str


class Feature(Schema):
    id: int
    version: int
    geometry: dict[str, Any]


class Asset(Feature):
    asset_code: str
    asset_status: str
    installation_year: int | None
    legacy_code: str | None
    notes: str | None


class PipeDetail(Asset):
    """A Pipe. Derived: length_m, start_node, end_node, customer_count, zone."""

    pipe_class: str
    distribution_order: str | None
    material: str
    nominal_diameter_mm: int
    length_m: float
    start_node: NodeRef
    end_node: NodeRef
    customer_count: int
    zone: ZoneRef | None


class NodeDetail(Asset):
    """A Node; only its type's own attributes are set. Derived: connected_pipes, zone."""

    node_type: str
    valve_kind: str | None
    normal_position: str | None
    operable: bool | None
    diameter_mm: int | None
    serial: str | None
    metered_zone: ZoneRef | None
    capacity_lps: float | None
    head_m: float | None
    capacity_m3: float | None
    reservoir_type: str | None
    name: str | None
    connected_pipes: list[PipeRef]
    zone: ZoneRef | None


class CustomerDetail(Feature):
    """A Customer, name and address included (never in tiles). Derived: zone."""

    nomor_sambungan: str
    name: str | None
    address: str | None
    golongan_tarif: GolonganTarifRef | None
    customer_status: str
    connection_date: date | None
    meter_serial: str | None
    meter_size: str | None
    meter_brand: str | None
    meter_installation_year: int | None
    pipe: PipeRef
    zone: ZoneRef | None
    legacy_code: str | None
    notes: str | None


class ZoneDetail(Feature):
    """A Zone (its attributes are edited in Django admin)."""

    code: str
    name: str
    supply_zone: str | None


class Layer(StrEnum):
    """A layer whose features can be selected."""

    PIPES = "pipes"
    NODES = "nodes"
    CUSTOMERS = "customers"
    ZONES = "zones"


class FieldChange(Schema):
    """One changed attribute, as text (NULL for an empty value)."""

    field: str
    old: str | None
    new: str | None


class HistoryEntry(Schema):
    """One Edit History entry. `change` is created, updated, deleted or loaded; `file` is the
    loaded file name on a loaded entry."""

    at: datetime
    actor: str
    operation: str
    change: Literal["created", "updated", "deleted", "loaded"]
    changes: list[FieldChange]
    geometry_changed: bool
    file: str | None
