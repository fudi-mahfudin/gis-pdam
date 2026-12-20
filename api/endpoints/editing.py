"""S7 editing: draw a Pipe and place a Node on a Pipe (US-10, US-11), plus the snapping GeoJSON.

The browser sends intents; `db/` splits, makes tees and auto-Junctions, and returns the change
set (`network.create_pipe`, `network.insert_node`). This module checks roles, runs the write
with `network_write` and serialises (ADR 0003).
"""

import json
from typing import Any

from django.db import connection
from django.http import HttpRequest
from ninja import Query, Router

from accounts.auth import Roles
from accounts.roles import ALL_ROLES, Role
from endpoints.edit_schemas import (
    Bbox,
    ChangeSet,
    InsertNode,
    NewPipe,
    NodeCollection,
    PipeCollection,
)
from endpoints.rules import Rejection
from network.calls import GEOJSON_UTM, POINT_UTM, fetch_json, query_json
from network.writes import network_write

router = Router(tags=["editing"])
EDITORS = Roles(Role.ADMIN, Role.EDITOR)
WRITE_RESPONSES = {200: ChangeSet, 409: Rejection, 422: Rejection}


def bbox_features(layer: str, query: Bbox) -> Any:
    """`network.edit_features()`: the `layer` features in the `query` bbox, as GeoJSON."""
    return query_json(
        "SELECT network.edit_features(%s, %s, %s, %s, %s)::text", [layer, *query.bounds()]
    )


@router.get("/pipes", auth=EDITORS, response=PipeCollection, operation_id="listPipes")
def list_pipes(request: HttpRequest, query: Query[Bbox]) -> Any:
    """The Pipes in `bbox` (west,south,east,north) for the snapping index. Roles: editor, admin."""
    return bbox_features("pipes", query)


@router.get("/nodes", auth=EDITORS, response=NodeCollection, operation_id="listNodes")
def list_nodes(request: HttpRequest, query: Query[Bbox]) -> Any:
    """The Nodes in `bbox` (west,south,east,north) for the snapping index. Roles: editor, admin."""
    return bbox_features("nodes", query)


@router.post("/pipes", auth=EDITORS, response=WRITE_RESPONSES, operation_id="createPipe")
def create_pipe(request: HttpRequest, body: NewPipe) -> Any:
    """Draw a Pipe. An end on a Pipe splits it at a tee Junction; a free end gets a Junction.

    Returns the change set, or 422/409 with the rule code. Roles: editor, admin.
    """
    ends = [end.model_dump(exclude_none=True) for end in (body.start, body.end)]
    with network_write(request.user.get_username(), "create-pipe") as cursor:
        return fetch_json(
            cursor,
            f"SELECT network.create_pipe(%s::jsonb, {GEOJSON_UTM}, %s::jsonb, %s::jsonb)::text",
            [
                body.attributes.model_dump_json(),
                body.geometry.model_dump_json(),
                json.dumps(ends[0]),
                json.dumps(ends[1]),
            ],
        )


@router.post(
    "/pipes/{pipe_id}/insert-node",
    auth=EDITORS,
    response=WRITE_RESPONSES,
    operation_id="insertNode",
)
def insert_node(request: HttpRequest, pipe_id: int, body: InsertNode) -> Any:
    """Place a Valve, Junction, Bulk Meter or Pump on a Pipe; `db/` splits the Pipe there.

    Returns the change set, or 422/409 with the rule code. Roles: editor, admin.
    """
    lon, lat = body.point
    with network_write(request.user.get_username(), "insert-node") as cursor:
        return fetch_json(
            cursor,
            f"SELECT network.insert_node(%s, %s, {POINT_UTM}, %s::jsonb)::text",
            [pipe_id, body.version, lon, lat, body.node.model_dump_json(exclude_none=True)],
        )


@router.get(
    "/coded-values",
    auth=Roles(*ALL_ROLES),
    response=dict[str, list[str]],
    operation_id="getCodedValues",
)
def coded_values(request: HttpRequest) -> dict[str, list[str]]:
    """Every coded-value domain with its values in spec order (`network.coded_values`).

    Roles: all.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT domain, value FROM network.coded_values ORDER BY domain, sort_order")
        domains: dict[str, list[str]] = {}
        for domain, value in cursor.fetchall():
            domains.setdefault(domain, []).append(value)
    return domains
