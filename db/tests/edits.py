"""Helpers for the editing tests (S7): call the topology operations the way api/ does."""

from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from .network import point, scalar

VALVE_NODE = {
    "node_type": "Valve",
    "asset_status": "In Service",
    "valve_kind": "Gate",
    "normal_position": "Open",
    "operable": True,
}
NEW_PIPE = {
    "pipe_class": "Distribution",
    "distribution_order": "Tertiary",
    "material": "HDPE",
    "nominal_diameter_mm": 63,
    "asset_status": "In Service",
}


def insert_node(
    db: psycopg.Connection, pipe: int, version: int, x: float, y: float, node: dict[str, Any]
) -> dict[str, Any]:
    """`network.insert_node`: the change set of placing `node` on `pipe` at (x, y)."""
    result: dict[str, Any] = scalar(
        db,
        "SELECT network.insert_node(%s, %s, %s::geometry, %s)",
        (pipe, version, point(x, y), Jsonb(node)),
    )
    return result


def create_pipe(
    db: psycopg.Connection,
    geom: str,
    start_at: dict[str, Any] | None,
    end_at: dict[str, Any] | None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """`network.create_pipe`: the change set of drawing a Pipe; an end is a Node, a Pipe (with
    the version the client saw) or None (free)."""
    result: dict[str, Any] = scalar(
        db,
        "SELECT network.create_pipe(%s, %s::geometry, %s, %s)",
        (Jsonb(attrs or NEW_PIPE), geom, Jsonb(start_at or {}), Jsonb(end_at or {})),
    )
    return result


def ids(change_set: dict[str, Any], kind: str, layer: str) -> list[int]:
    """The ids of `layer` features under `kind` (created, updated, deleted) in a change set."""
    entries = change_set[kind][layer]
    return sorted(e if isinstance(e, int) else int(e["id"]) for e in entries)


def version(db: psycopg.Connection, table: str, feature_id: int) -> int:
    query = sql.SQL("SELECT version FROM network.{} WHERE id = %s").format(sql.Identifier(table))
    row = db.execute(query, (feature_id,)).fetchone()
    assert row is not None
    return int(row[0])


def loaded(db: psycopg.Connection) -> None:
    """Make the rest of this test's writes look like a Load: no per-row audit."""
    db.execute("SET LOCAL ROLE network_loader")
    db.execute("SELECT set_config('app.skip_audit', 'on', true)")


def end_load(db: psycopg.Connection) -> None:
    db.execute("SELECT set_config('app.skip_audit', '', true)")
    db.execute("RESET ROLE")
