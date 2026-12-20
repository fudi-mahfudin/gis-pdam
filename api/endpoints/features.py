"""Select a feature: its attributes with derived values, and its Edit History (S6, US-07/08).

Both come from `db/` (`network.feature()`, `network.feature_history()`); this module only
checks roles and serialises.
"""

import json
from typing import Any

from django.db import connection
from django.http import HttpRequest
from ninja import Router
from ninja.errors import HttpError

from accounts.auth import Roles
from accounts.roles import ALL_ROLES
from endpoints.feature_schemas import (
    CustomerDetail,
    HistoryEntry,
    Layer,
    NodeDetail,
    PipeDetail,
    ZoneDetail,
)

router = Router(tags=["features"], auth=Roles(*ALL_ROLES))


def feature(layer: str, feature_id: int) -> dict[str, Any]:
    """`network.feature(layer, id)`, or 404 if there is no such feature."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT network.feature(%s, %s)", [layer, feature_id])
        row = cursor.fetchone()
    if row is None or row[0] is None:
        raise HttpError(404, f"No {layer} feature {feature_id}.")
    # Django's psycopg setup hands jsonb over as text.
    body: dict[str, Any] = json.loads(row[0])
    return body


@router.get("/pipes/{feature_id}", response=PipeDetail, operation_id="getPipe")
def get_pipe(request: HttpRequest, feature_id: int) -> dict[str, Any]:
    """One Pipe with its length, Start/End Node, Customer count and Zone. Roles: all."""
    return feature("pipes", feature_id)


@router.get("/nodes/{feature_id}", response=NodeDetail, operation_id="getNode")
def get_node(request: HttpRequest, feature_id: int) -> dict[str, Any]:
    """One Node with its connected Pipes and Zone. Roles: all."""
    return feature("nodes", feature_id)


@router.get("/customers/{feature_id}", response=CustomerDetail, operation_id="getCustomer")
def get_customer(request: HttpRequest, feature_id: int) -> dict[str, Any]:
    """One Customer with name, address, Golongan Tarif, Pipe and Zone. Roles: all."""
    return feature("customers", feature_id)


@router.get("/zones/{feature_id}", response=ZoneDetail, operation_id="getZone")
def get_zone(request: HttpRequest, feature_id: int) -> dict[str, Any]:
    """One Zone. Roles: all."""
    return feature("zones", feature_id)


@router.get("/{layer}/{feature_id}/history", response=list[HistoryEntry], operation_id="getHistory")
def get_history(request: HttpRequest, layer: Layer, feature_id: int) -> list[dict[str, Any]]:
    """The Edit History of one feature, newest first; 404 if it has none. Roles: all."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT at, actor, operation, change, changes, geometry_changed, file"
            " FROM network.feature_history(%s, %s)",
            [layer.value, feature_id],
        )
        columns = [column.name for column in cursor.description or []]
        rows = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    if not rows:
        raise HttpError(404, f"No {layer.value} feature {feature_id}.")
    return [row | {"changes": json.loads(row["changes"])} for row in rows]
