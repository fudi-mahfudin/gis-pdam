"""Bodies of the S8 editing endpoints: saving (PATCH) Pipes and Nodes, and Place Hydrant.

A PATCH names only the attributes it changes (an attribute sent as null is cleared); `db/`
checks them (rules 3 and 9) and the `version` (rule 11).
"""

from ninja import Schema

from endpoints.edit_schemas import LineString


class PipeChanges(Schema):
    """The Pipe attributes to change (ui.md § Selection and attribute form)."""

    pipe_class: str | None = None
    distribution_order: str | None = None
    material: str | None = None
    nominal_diameter_mm: int | None = None
    asset_status: str | None = None
    installation_year: int | None = None
    legacy_code: str | None = None
    notes: str | None = None


class PipePatch(Schema):
    """Save a Pipe: `version` as the client saw it, the changed attributes and/or the new line
    (its endpoints stay on the Pipe's Nodes; a Move of interior vertices)."""

    version: int
    attributes: PipeChanges | None = None
    geometry: LineString | None = None


class NodeChanges(Schema):
    """The Node attributes to change; only the node type's own attributes apply (schema.md)."""

    asset_status: str | None = None
    installation_year: int | None = None
    legacy_code: str | None = None
    notes: str | None = None
    valve_kind: str | None = None
    normal_position: str | None = None
    operable: bool | None = None
    diameter_mm: int | None = None
    serial: str | None = None
    capacity_lps: float | None = None
    head_m: float | None = None
    capacity_m3: float | None = None
    reservoir_type: str | None = None
    name: str | None = None


class NodePatch(Schema):
    """Save a Node: `version` as the client saw it, the changed attributes and/or the `point`
    ([lon, lat]) it moves to; its Pipe ends follow."""

    version: int
    attributes: NodeChanges | None = None
    point: tuple[float, float] | None = None


class NewHydrant(Schema):
    """A placed Hydrant's attributes."""

    asset_status: str
    installation_year: int | None = None
    diameter_mm: int | None = None


class PlaceHydrant(Schema):
    """Replace the dead-end Junction (its `version` as seen) with a Hydrant."""

    version: int
    node: NewHydrant
