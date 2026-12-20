"""Bodies of the S7 editing endpoints: intents in, change sets out (architecture.md § Editing).

Features are the editor's GeoJSON of `network.edit_feature()` (EPSG:4326); coded values are the
spec's own words, checked by `db/` (rule 9).
"""

from enum import StrEnum
from typing import Any, Literal

from ninja import Schema


# The query of a viewport read (no docstring: it would change the OpenAPI document).
class Bbox(Schema):
    bbox: str  # "west,south,east,north" in lon/lat

    def bounds(self) -> list[float]:
        """[west, south, east, north]."""
        return [float(v) for v in self.bbox.split(",")]


class PipeProperties(Schema):
    id: int
    version: int
    asset_code: str
    pipe_class: str
    start_node_id: int
    end_node_id: int


class NodeProperties(Schema):
    """`full`: the Node has the most Pipes its type takes (rule 3), so nothing snaps to it."""

    id: int
    version: int
    asset_code: str
    node_type: str
    full: bool


class CustomerProperties(Schema):
    id: int
    version: int
    pipe_id: int


class PipeFeature(Schema):
    type: Literal["Feature"]
    id: int
    geometry: dict[str, Any]
    properties: PipeProperties


class NodeFeature(Schema):
    type: Literal["Feature"]
    id: int
    geometry: dict[str, Any]
    properties: NodeProperties


class CustomerFeature(Schema):
    type: Literal["Feature"]
    id: int
    geometry: dict[str, Any]
    properties: CustomerProperties


class PipeCollection(Schema):
    type: Literal["FeatureCollection"]
    features: list[PipeFeature]


class NodeCollection(Schema):
    type: Literal["FeatureCollection"]
    features: list[NodeFeature]


class ChangedFeatures(Schema):
    pipes: list[PipeFeature]
    nodes: list[NodeFeature]
    customers: list[CustomerFeature]


class DeletedIds(Schema):
    pipes: list[int]
    nodes: list[int]
    customers: list[int]


class Subject(Schema):
    """The feature a write was about; the editor selects it."""

    layer: Literal["pipes", "nodes", "customers"]
    id: int


class ChangeSet(Schema):
    """What a write changed, per layer, with each feature's new version."""

    created: ChangedFeatures
    updated: ChangedFeatures
    deleted: DeletedIds
    feature: Subject


class PipeAttributes(Schema):
    """A new Pipe's attributes. Distribution Order only (and always) for Distribution Pipes."""

    pipe_class: str
    distribution_order: str | None = None
    material: str
    nominal_diameter_mm: int
    asset_status: str
    installation_year: int | None = None
    legacy_code: str | None = None
    notes: str | None = None


class LineString(Schema):
    type: Literal["LineString"]
    coordinates: list[tuple[float, float]]


class PipeEnd(Schema):
    """Where a drawn Pipe ends: on a Node (`node_id`), on a Pipe (`pipe_id` and the `version`
    the client saw: it is split there at a tee Junction), or free (neither: a Junction is made)."""

    node_id: int | None = None
    pipe_id: int | None = None
    version: int | None = None


class NewPipe(Schema):
    attributes: PipeAttributes
    geometry: LineString
    start: PipeEnd
    end: PipeEnd


class InlineNodeType(StrEnum):
    """The node types the web places on a Pipe (ui.md § Place Node on Pipe)."""

    JUNCTION = "Junction"
    VALVE = "Valve"
    BULK_METER = "Bulk Meter"
    PUMP = "Pump"


class NewNode(Schema):
    """A placed Node's attributes; the Valve ones are required on a Valve (schema.md)."""

    node_type: InlineNodeType
    asset_status: str
    installation_year: int | None = None
    valve_kind: str | None = None
    normal_position: str | None = None
    operable: bool | None = None
    diameter_mm: int | None = None
    serial: str | None = None
    capacity_lps: float | None = None
    head_m: float | None = None


class InsertNode(Schema):
    """Place `node` on the Pipe at `point` ([lon, lat]); `version` is the Pipe's as seen."""

    version: int
    point: tuple[float, float]
    node: NewNode
