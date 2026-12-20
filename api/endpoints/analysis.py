"""Valve Isolation (S10, US-19/20) and trace (S11, US-21): `network.isolate()` behind
POST /api/analysis/isolation and `network.trace()` behind POST /api/analysis/trace.

The analysis itself lives in `db/` (ADR 0003); this module checks roles and serialises.
"""

import json
from typing import Any, Literal

from django.db import connection, transaction
from django.http import HttpRequest
from ninja import Router, Schema

from accounts.auth import Roles
from accounts.roles import ALL_ROLES
from endpoints.rules import Rejection

router = Router(tags=["analysis"], auth=Roles(*ALL_ROLES))


class IsolationRequest(Schema):
    """A break on `pipe_id`, with the Valves the user marked as failed to close."""

    pipe_id: int
    failed_valve_ids: list[int]


class AnalysisValve(Schema):
    id: int
    asset_code: str
    valve_kind: str
    diameter_mm: int | None
    lon: float
    lat: float


class AnalysisPipe(Schema):
    """`bbox` is [west, south, east, north] in EPSG:4326."""

    id: int
    asset_code: str
    pipe_class: str
    distribution_order: str | None
    nominal_diameter_mm: int
    material: str
    customer_count: int
    bbox: list[float]


class AnalysisPipeRef(Schema):
    id: int
    asset_code: str


class AnalysisCustomer(Schema):
    id: int
    nomor_sambungan: str
    name: str | None
    address: str | None
    golongan_tarif: str | None
    customer_status: str
    pipe: AnalysisPipeRef
    lon: float
    lat: float


class IsolationResult(Schema):
    """What closing the Valves around a break does (schema.md § Analysis semantics)."""

    pipe_id: int
    failed_valves: list[AnalysisValve]
    valves: list[AnalysisValve]
    isolated_pipes: list[AnalysisPipe]
    unsupplied_pipes: list[AnalysisPipe]
    customers: list[AnalysisCustomer]


@router.post(
    "/isolation",
    response={200: IsolationResult, 422: Rejection},
    operation_id="isolate",
)
def isolate(request: HttpRequest, body: IsolationRequest) -> Any:
    """Isolate a break on a Pipe: the Valves to close, the isolated Pipes, the Pipes that lose
    supply and the affected Customers. Analysis uses the whole network and ignores filters.

    422 FEATURE_NOT_FOUND if the Pipe no longer exists. Roles: all.
    """
    # A rejection rolls back only this call, never the surrounding transaction.
    with transaction.atomic(), connection.cursor() as cursor:
        # Django hands jsonb back as text.
        cursor.execute(
            "SELECT network.isolate(%s, %s)::text", [body.pipe_id, body.failed_valve_ids]
        )
        row = cursor.fetchone()
    return json.loads(row[0]) if row else {}


class TracedFeature(Schema):
    """A Pipe or a Node to trace from."""

    layer: Literal["pipes", "nodes"]
    id: int


class TraceRequest(Schema):
    feature: TracedFeature
    direction: Literal["upstream", "downstream"]


class AnalysisNode(Schema):
    id: int
    asset_code: str
    node_type: str
    lon: float
    lat: float


class TraceResult(Schema):
    """Upstream: the shortest path from each Source to the feature, `nodes` in path order from
    the Source. Downstream: the Pipes and Nodes that lose supply if the feature is cut."""

    feature: TracedFeature
    direction: Literal["upstream", "downstream"]
    pipes: list[AnalysisPipe]
    nodes: list[AnalysisNode]


@router.post("/trace", response={200: TraceResult, 422: Rejection}, operation_id="trace")
def trace(request: HttpRequest, body: TraceRequest) -> Any:
    """Trace Upstream (where a Pipe or Node gets its water) or Downstream (what loses supply if
    it is cut). Analysis uses the whole network and ignores filters.

    422 FEATURE_NOT_FOUND if the feature no longer exists. Roles: all.
    """
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "SELECT network.trace(%s, %s, %s)::text",
            [body.feature.layer, body.feature.id, body.direction],
        )
        row = cursor.fetchone()
    return json.loads(row[0]) if row else {}
