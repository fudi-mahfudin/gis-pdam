"""S7 editing: draw a Pipe and place a Node on a Pipe (US-10, US-11), plus the snapping GeoJSON.

The browser sends intents; `db/` splits, makes tees and auto-Junctions, and returns the change
set (`network.create_pipe`, `network.insert_node`). This module checks roles, runs the write
with `network_write` and serialises (ADR 0003).
"""

import json
from typing import Any

from django.db import connection
from django.http import HttpRequest
from ninja import Query, Router, Schema

from accounts.auth import Roles
from accounts.roles import ALL_ROLES, Role
from endpoints.edit_schemas import ChangeSet, InsertNode, NewPipe, NodeCollection, PipeCollection
from network.rules import RejectionBody
from network.writes import network_write

router = Router(tags=["editing"])
EDITORS = Roles(Role.ADMIN, Role.EDITOR)
WRITE_RESPONSES = {200: ChangeSet, 409: RejectionBody, 422: RejectionBody}


class Bbox(Schema):
    bbox: str  # "west,south,east,north" in lon/lat


def bbox_features(layer: str, bbox: str) -> Any:
    west, south, east, north = (float(v) for v in bbox.split(","))
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT network.edit_features(%s, %s, %s, %s, %s)::text",
            [layer, west, south, east, north],
        )
        row = cursor.fetchone()
    return json.loads(row[0]) if row else None


@router.get("/pipes", auth=EDITORS, response=PipeCollection, operation_id="listPipes")
def list_pipes(request: HttpRequest, query: Query[Bbox]) -> Any:
    """The Pipes in `bbox` (west,south,east,north) for the snapping index. Roles: editor, admin."""
    return bbox_features("pipes", query.bbox)


@router.get("/nodes", auth=EDITORS, response=NodeCollection, operation_id="listNodes")
def list_nodes(request: HttpRequest, query: Query[Bbox]) -> Any:
    """The Nodes in `bbox` (west,south,east,north) for the snapping index. Roles: editor, admin."""
    return bbox_features("nodes", query.bbox)


def change_set(cursor: Any) -> Any:
    row = cursor.fetchone()
    return json.loads(row[0])


@router.post("/pipes", auth=EDITORS, response=WRITE_RESPONSES, operation_id="createPipe")
def create_pipe(request: HttpRequest, body: NewPipe) -> Any:
    """Draw a Pipe. An end on a Pipe splits it at a tee Junction; a free end gets a Junction.

    Returns the change set, or 422/409 with the rule code. Roles: editor, admin.
    """
    ends = [end.model_dump(exclude_none=True) for end in (body.start, body.end)]
    with network_write(request.user.get_username(), "create-pipe") as cursor:
        cursor.execute(
            "SELECT network.create_pipe(%s::jsonb,"
            " ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 32748),"
            " %s::jsonb, %s::jsonb)::text",
            [
                body.attributes.model_dump_json(),
                body.geometry.model_dump_json(),
                json.dumps(ends[0]),
                json.dumps(ends[1]),
            ],
        )
        return change_set(cursor)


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
        cursor.execute(
            "SELECT network.insert_node(%s, %s,"
            " ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 32748), %s::jsonb)::text",
            [pipe_id, body.version, lon, lat, body.node.model_dump_json(exclude_none=True)],
        )
        return change_set(cursor)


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
