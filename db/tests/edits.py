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


def delete_node(db: psycopg.Connection, node: int, node_version: int) -> dict[str, Any]:
    """`network.delete_node`: the change set of deleting `node` (merge or Junction, rule 5)."""
    result: dict[str, Any] = scalar(db, "SELECT network.delete_node(%s, %s)", (node, node_version))
    return result


def delete_pipe(db: psycopg.Connection, pipe: int, pipe_version: int) -> dict[str, Any]:
    """`network.delete_pipe`: the change set of deleting `pipe` (rules 6 and 10)."""
    result: dict[str, Any] = scalar(db, "SELECT network.delete_pipe(%s, %s)", (pipe, pipe_version))
    return result


def update_pipe(
    db: psycopg.Connection,
    pipe: int,
    pipe_version: int,
    attrs: dict[str, Any],
    geom: str | None = None,
) -> dict[str, Any]:
    """`network.update_pipe`: the change set of saving `attrs` and/or a new line (a PATCH)."""
    result: dict[str, Any] = scalar(
        db,
        "SELECT network.update_pipe(%s, %s, %s, %s::geometry)",
        (pipe, pipe_version, Jsonb(attrs), geom),
    )
    return result


def update_node(
    db: psycopg.Connection,
    node: int,
    node_version: int,
    attrs: dict[str, Any],
    at: str | None = None,
) -> dict[str, Any]:
    """`network.update_node`: the change set of saving `attrs` and/or moving the Node to `at`."""
    result: dict[str, Any] = scalar(
        db,
        "SELECT network.update_node(%s, %s, %s, %s::geometry)",
        (node, node_version, Jsonb(attrs), at),
    )
    return result


def place_hydrant(
    db: psycopg.Connection, junction: int, junction_version: int, node: dict[str, Any]
) -> dict[str, Any]:
    """`network.place_hydrant`: the change set of a Hydrant replacing a dead-end Junction."""
    result: dict[str, Any] = scalar(
        db,
        "SELECT network.place_hydrant(%s, %s, %s)",
        (junction, junction_version, Jsonb(node)),
    )
    return result


def this_operation(db: psycopg.Connection) -> list[tuple[str]]:
    """The audit_tx operation(s) of the current transaction."""
    rows: list[tuple[str]] = db.execute(
        "SELECT operation FROM network.audit_tx WHERE txid = pg_current_xact_id()::text::bigint"
    ).fetchall()
    return rows


def move_customers_to_nearest(db: psycopg.Connection, pipe: int) -> dict[str, Any]:
    """`network.move_customers_to_nearest`: `{moved, change_set}` of moving every Customer on
    `pipe` to the nearest eligible Pipe other than it (the fix for rules 6 and 7)."""
    result: dict[str, Any] = scalar(db, "SELECT network.move_customers_to_nearest(%s)", (pipe,))
    return result


def create_customer(
    db: psycopg.Connection, attrs: dict[str, Any], x: float, y: float
) -> dict[str, Any]:
    """`network.create_customer`: the change set of adding a Customer at (x, y)."""
    result: dict[str, Any] = scalar(
        db, "SELECT network.create_customer(%s, %s::geometry)", (Jsonb(attrs), point(x, y))
    )
    return result


def update_customer(
    db: psycopg.Connection,
    customer: int,
    customer_version: int,
    attrs: dict[str, Any],
    at: str | None = None,
) -> dict[str, Any]:
    """`network.update_customer`: the change set of saving `attrs` and/or moving it to `at`."""
    result: dict[str, Any] = scalar(
        db,
        "SELECT network.update_customer(%s, %s, %s, %s::geometry)",
        (customer, customer_version, Jsonb(attrs), at),
    )
    return result


def delete_customer(db: psycopg.Connection, customer: int, customer_version: int) -> dict[str, Any]:
    """`network.delete_customer`: the change set of deleting a Customer."""
    result: dict[str, Any] = scalar(
        db, "SELECT network.delete_customer(%s, %s)", (customer, customer_version)
    )
    return result
