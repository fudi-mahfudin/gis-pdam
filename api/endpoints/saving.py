"""S8 editing: save, move and delete Pipes and Nodes, and Place Hydrant (US-12, US-13).

`db/` merges Pipes, puts Junctions in place of deleted inline assets, removes orphan Junctions
and moves Pipe ends with their Node (`network.update_pipe`, `update_node`, `delete_pipe`,
`delete_node`, `place_hydrant`). This module checks roles, runs each write with
`network_write` and serialises (ADR 0003).

The routes share their paths with the feature reads (`endpoints.features`), so they are added to
that router: Django routes a path to one view, which then dispatches on the method.
"""

import json
from typing import Any

from django.http import HttpRequest
from ninja import Router

from endpoints.editing import EDITORS, WRITE_RESPONSES, change_set
from endpoints.save_schemas import NodePatch, PipePatch, PlaceHydrant
from network.writes import network_write

TAGS = ["editing"]
TO_UTM = "ST_Transform(ST_SetSRID({}, 4326), 32748)"


def update_pipe(request: HttpRequest, feature_id: int, body: PipePatch) -> Any:
    """Save a Pipe's attributes and/or line (`version` as seen); its endpoints stay on its
    Nodes. Returns the change set, or 422/409 with the rule code. Roles: editor, admin."""
    attrs = body.attributes.model_dump(exclude_unset=True) if body.attributes else {}
    geometry = body.geometry.model_dump_json() if body.geometry else None
    with network_write(request.user.get_username(), "edit") as cursor:
        cursor.execute(
            "SELECT network.update_pipe(%s, %s, %s::jsonb,"
            f" {TO_UTM.format('ST_GeomFromGeoJSON(%s)')})::text",
            [feature_id, body.version, json.dumps(attrs), geometry],
        )
        return change_set(cursor)


def update_node(request: HttpRequest, feature_id: int, body: NodePatch) -> Any:
    """Save a Node's attributes and/or move it to `point` (`version` as seen); its Pipe ends
    follow. Returns the change set, or 422/409 with the rule code. Roles: editor, admin."""
    attrs = body.attributes.model_dump(exclude_unset=True) if body.attributes else {}
    lon, lat = body.point or (None, None)
    with network_write(request.user.get_username(), "edit") as cursor:
        cursor.execute(
            "SELECT network.update_node(%s, %s, %s::jsonb,"
            f" {TO_UTM.format('ST_MakePoint(%s, %s)')})::text",
            [feature_id, body.version, json.dumps(attrs), lon, lat],
        )
        return change_set(cursor)


def delete_pipe(request: HttpRequest, feature_id: int, version: int) -> Any:
    """Delete a Pipe (`version` as seen); a Junction it leaves with no Pipes goes too.
    Returns the change set, or 422/409 with the rule code. Roles: editor, admin."""
    with network_write(request.user.get_username(), "delete-pipe") as cursor:
        cursor.execute("SELECT network.delete_pipe(%s, %s)::text", [feature_id, version])
        return change_set(cursor)


def delete_node(request: HttpRequest, feature_id: int, version: int) -> Any:
    """Delete a Node (`version` as seen): its two Pipes merge if they match, else an inline
    asset becomes a Junction. Returns the change set, or 422/409 with the rule code.
    Roles: editor, admin."""
    with network_write(request.user.get_username(), "delete-node") as cursor:
        cursor.execute("SELECT network.delete_node(%s, %s)::text", [feature_id, version])
        return change_set(cursor)


def place_hydrant(request: HttpRequest, feature_id: int, body: PlaceHydrant) -> Any:
    """Replace a dead-end Junction (`version` as seen) with a Hydrant; no split. Returns the
    change set, or 422/409 with the rule code. Roles: editor, admin."""
    with network_write(request.user.get_username(), "place-hydrant") as cursor:
        cursor.execute(
            "SELECT network.place_hydrant(%s, %s, %s::jsonb)::text",
            [feature_id, body.version, body.node.model_dump_json(exclude_none=True)],
        )
        return change_set(cursor)


def add_write_routes(router: Router) -> None:
    """Add the save, delete and Place Hydrant operations to the feature `router`."""
    common: dict[str, Any] = {"auth": EDITORS, "tags": TAGS, "response": WRITE_RESPONSES}
    router.add_api_operation(
        "/pipes/{feature_id}", ["PATCH"], update_pipe, operation_id="updatePipe", **common
    )
    router.add_api_operation(
        "/nodes/{feature_id}", ["PATCH"], update_node, operation_id="updateNode", **common
    )
    router.add_api_operation(
        "/pipes/{feature_id}", ["DELETE"], delete_pipe, operation_id="deletePipe", **common
    )
    router.add_api_operation(
        "/nodes/{feature_id}", ["DELETE"], delete_node, operation_id="deleteNode", **common
    )
    router.add_api_operation(
        "/nodes/{feature_id}/place-hydrant",
        ["POST"],
        place_hydrant,
        operation_id="placeHydrant",
        **common,
    )
