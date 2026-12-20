"""S9 Customers: add, save, move, Reassign and delete them, the nearest eligible Pipe, the
Customers on a Pipe, and the move-to-nearest fix (US-13, US-15, US-16).

`db/` checks rule 7 and the Customer rules, picks the nearest eligible Pipe and moves Customers
(`network.create_customer`, `update_customer`, `delete_customer`, `nearest_pipe`,
`pipe_customers`, `move_customers_to_nearest`). This module checks roles, runs each write with
`network_write` and serialises (ADR 0003).
"""

import json
from typing import Any

from django.db import connection
from django.http import HttpRequest
from ninja import Query, Router, Schema

from accounts.auth import Roles
from accounts.roles import ALL_ROLES
from endpoints.analysis import AnalysisCustomer
from endpoints.customer_schemas import (
    CustomerCollection,
    CustomerPatch,
    MovedAndRetried,
    MoveToNearest,
    NearestPipe,
    NewCustomer,
    RetryDelete,
)
from endpoints.editing import EDITORS, WRITE_RESPONSES, bbox_features, change_set
from endpoints.rules import Rejection
from network.writes import network_write

router = Router(tags=["editing"])
TO_UTM = "ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 32748)"


class Bbox(Schema):
    bbox: str  # "west,south,east,north" in lon/lat


class LonLat(Schema):
    lon: float
    lat: float


@router.get("/customers", auth=EDITORS, response=CustomerCollection, operation_id="listCustomers")
def list_customers(request: HttpRequest, query: Query[Bbox]) -> Any:
    """The Customers in `bbox` (west,south,east,north) for the Move and Delete tools.

    Roles: editor, admin.
    """
    return bbox_features("customers", query.bbox)


@router.get(
    "/customers/nearest-pipe",
    auth=EDITORS,
    response=NearestPipe | None,
    operation_id="nearestPipe",
)
def nearest_pipe(request: HttpRequest, query: Query[LonLat]) -> Any:
    """The eligible Pipe (Distribution or Service, In Service) nearest `lon`, `lat`, or null:
    Add Customer's pre-fill and the Reassign hint. Roles: editor, admin."""
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT pipe_id, asset_code, distance_m FROM network.nearest_pipe({TO_UTM}, NULL)",
            [query.lon, query.lat],
        )
        row = cursor.fetchone()
    return None if row is None else {"pipe_id": row[0], "asset_code": row[1], "distance_m": row[2]}


@router.post("/customers", auth=EDITORS, response=WRITE_RESPONSES, operation_id="createCustomer")
def create_customer(request: HttpRequest, body: NewCustomer) -> Any:
    """Add a Customer at its meter `point`. Returns the change set, or 422 with the rule code
    (e.g. NOMOR_SAMBUNGAN_TAKEN). Roles: editor, admin."""
    lon, lat = body.point
    with network_write(request.user.get_username(), "create-customer") as cursor:
        cursor.execute(
            f"SELECT network.create_customer(%s::jsonb, {TO_UTM})::text",
            [body.attributes.model_dump_json(exclude_unset=True), lon, lat],
        )
        return change_set(cursor)


@router.post(
    "/customers/move-to-nearest",
    auth=EDITORS,
    response={200: MovedAndRetried, 409: Rejection, 422: Rejection},
    operation_id="moveCustomersToNearest",
)
def move_to_nearest(request: HttpRequest, body: MoveToNearest) -> Any:
    """Move every Customer on the Pipe to the nearest eligible Pipe (50 m limit), then retry
    the rejected delete or save of that Pipe, in one transaction: either both happen or
    neither. Returns the moved Customers and both change sets, or 422/409 with the rule code
    (NO_PIPE_NEARBY names the Customers too far from any Pipe). Roles: editor, admin."""
    retry = body.retry
    with network_write(request.user.get_username(), "move-customers") as cursor:
        cursor.execute("SELECT network.move_customers_to_nearest(%s)::text", [body.pipe_id])
        moved = change_set(cursor)
        if isinstance(retry, RetryDelete):
            cursor.execute(
                "SELECT network.delete_pipe(%s, %s)::text", [body.pipe_id, retry.version]
            )
        else:
            cursor.execute(
                "SELECT network.update_pipe(%s, %s, %s::jsonb, NULL)::text",
                [
                    body.pipe_id,
                    retry.version,
                    json.dumps(retry.attributes.model_dump(exclude_unset=True)),
                ],
            )
        return {"moved": moved["moved"], "move": moved["change_set"], "retry": change_set(cursor)}


def update_customer(request: HttpRequest, feature_id: int, body: CustomerPatch) -> Any:
    """Save a Customer's attributes (`pipe_id`: Reassign) and/or move it to `point` (`version`
    as seen); a moved Customer keeps its Pipe. Returns the change set, or 422/409 with the rule
    code. Roles: editor, admin."""
    attrs = body.attributes.model_dump_json(exclude_unset=True) if body.attributes else "{}"
    lon, lat = body.point or (None, None)
    with network_write(request.user.get_username(), "edit") as cursor:
        cursor.execute(
            f"SELECT network.update_customer(%s, %s, %s::jsonb, {TO_UTM})::text",
            [feature_id, body.version, attrs, lon, lat],
        )
        return change_set(cursor)


def delete_customer(request: HttpRequest, feature_id: int, version: int) -> Any:
    """Delete a Customer (`version` as seen). Returns the change set, or 422/409 with the rule
    code. Roles: editor, admin."""
    with network_write(request.user.get_username(), "delete-customer") as cursor:
        cursor.execute("SELECT network.delete_customer(%s, %s)::text", [feature_id, version])
        return change_set(cursor)


def pipe_customers(request: HttpRequest, feature_id: int) -> Any:
    """Every Customer on the Pipe, whatever its Customer Status: the *Show Customers* tab.

    Roles: all.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT network.pipe_customers(%s)::text", [feature_id])
        row = cursor.fetchone()
    return json.loads(row[0]) if row else []


def add_customer_routes(features: Router) -> None:
    """Add the Customer save and delete, and a Pipe's Customers, to the feature router (their
    paths are shared with the feature reads, see `endpoints.saving`)."""
    common: dict[str, Any] = {"auth": EDITORS, "tags": ["editing"], "response": WRITE_RESPONSES}
    features.add_api_operation(
        "/customers/{feature_id}",
        ["PATCH"],
        update_customer,
        operation_id="updateCustomer",
        **common,
    )
    features.add_api_operation(
        "/customers/{feature_id}",
        ["DELETE"],
        delete_customer,
        operation_id="deleteCustomer",
        **common,
    )
    features.add_api_operation(
        "/pipes/{feature_id}/customers",
        ["GET"],
        pipe_customers,
        auth=Roles(*ALL_ROLES),
        tags=["features"],
        response=list[AnalysisCustomer],
        operation_id="listPipeCustomers",
    )
