"""Helpers for the db/ suite: write Nodes and Pipes the way a client would, through the triggers.

Coordinates are metres in EPSG:32748, offset from a point in Karawaci.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, LiteralString

import psycopg
import pytest
from psycopg import sql

ORIGIN = (676000.0, 9316000.0)
VALVE = {"valve_kind": "Gate", "normal_position": "Open", "operable": True}


def point(x: float, y: float) -> str:
    return f"SRID=32748;POINT({ORIGIN[0] + x} {ORIGIN[1] + y})"


def line(*coords: tuple[float, float]) -> str:
    vertices = ", ".join(f"{ORIGIN[0] + x} {ORIGIN[1] + y}" for x, y in coords)
    return f"SRID=32748;LINESTRING({vertices})"


def insert(db: psycopg.Connection, table: str, values: dict[str, Any]) -> int:
    """INSERT one row into network.<table> and return its id."""
    query = sql.SQL("INSERT INTO network.{} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(k) for k in values),
        sql.SQL(", ").join(sql.Placeholder() for _ in values),
    )
    row = db.execute(query, list(values.values())).fetchone()
    assert row is not None
    return int(row[0])


def add_node(db: psycopg.Connection, node_type: str, x: float, y: float, **attrs: Any) -> int:
    if node_type == "Valve":
        attrs = VALVE | attrs
    values = {"node_type": node_type, "geom": point(x, y), "asset_status": "In Service"}
    return insert(db, "nodes", values | attrs)


def add_pipe(
    db: psycopg.Connection,
    start: int | None,
    end: int | None,
    *coords: tuple[float, float],
    **attrs: Any,
) -> int:
    values = {
        "geom": line(*coords),
        "start_node_id": start,
        "end_node_id": end,
        "pipe_class": "Distribution",
        "distribution_order": "Tertiary",
        "material": "PVC",
        "nominal_diameter_mm": 100,
        "asset_status": "In Service",
    }
    return insert(db, "pipes", values | attrs)


def scalar(db: psycopg.Connection, query: LiteralString, params: tuple[Any, ...] = ()) -> Any:
    row = db.execute(query, params).fetchone()
    assert row is not None
    return row[0]


@dataclass
class Rejected:
    """The features a rejection names (`network.reject(rule, message, feature_ids)`)."""

    feature_ids: list[int] = field(default_factory=list)


@contextmanager
def raises_rule(code: str) -> Iterator[Rejected]:
    """Expect the write to be rejected with `code` in DETAIL (docs/spec/schema.md § Rule codes);
    the yielded `Rejected` holds the feature ids its HINT names once the block has run."""
    rejected = Rejected()
    with pytest.raises(psycopg.errors.RaiseException) as caught:
        yield rejected
    assert caught.value.diag.message_detail == code
    hint = caught.value.diag.message_hint
    rejected.feature_ids = (json.loads(hint)["feature_ids"] or []) if hint else []


def add_customer(db: psycopg.Connection, pipe: int, nomor: str, **attrs: Any) -> int:
    values = {
        "nomor_sambungan": nomor,
        "geom": point(50, 5),
        "pipe_id": pipe,
        "customer_status": "Active",
    }
    return insert(db, "customers", values | attrs)
