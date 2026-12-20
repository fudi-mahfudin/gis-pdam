"""Helpers for the Load tests: fill the `staging` tables as ogr2ogr would (db/STAGING_CONTRACT.md).

A small valid dataset: one Zone, a Junction - Valve - Junction line with two Pipes, and a
Customer on the second Pipe. Coordinates are metres in EPSG:32748 (see network.py).
"""

from typing import Any

import psycopg
import pytest
from psycopg import sql

from .network import line, point

ZONE = (
    "SRID=32748;MULTIPOLYGON(((675900 9315900, 676300 9315900, 676300 9316100,"
    " 675900 9316100, 675900 9315900)))"
)


def stage(db: psycopg.Connection, table: str, **values: Any) -> int:
    """INSERT one row into staging.<table> and return its fid."""
    query = sql.SQL("INSERT INTO staging.{} ({}) VALUES ({}) RETURNING fid").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(k) for k in values),
        sql.SQL(", ").join(sql.Placeholder() for _ in values),
    )
    row = db.execute(query, list(values.values())).fetchone()
    assert row is not None
    return int(row[0])


def stage_node(
    db: psycopg.Connection, code: str | None, node_type: str, x: float, **attrs: Any
) -> int:
    if node_type == "Valve":
        attrs = {"valve_kind": "Gate", "normal_position": "Open", "operable": True} | attrs
    values = {"asset_code": code, "node_type": node_type, "asset_status": "In Service"}
    return stage(db, "nodes", **values, geom=point(x, 0), **attrs)


def stage_pipe(
    db: psycopg.Connection,
    code: str | None,
    start: str | None,
    end: str | None,
    x0: float,
    x1: float,
    **attrs: Any,
) -> int:
    values = {
        "asset_code": code,
        "start_node": start,
        "end_node": end,
        "pipe_class": "Distribution",
        "distribution_order": "Tertiary",
        "material": "PVC",
        "nominal_diameter_mm": 100,
        "asset_status": "In Service",
        "geom": line((x0, 0), (x1, 0)),
    }
    return stage(db, "pipes", **(values | attrs))


def stage_customer(
    db: psycopg.Connection, nomor: str | None, pipe: str | None = "PIP-000002", **attrs: Any
) -> int:
    values = {
        "nomor_sambungan": nomor,
        "customer_status": "Active",
        "golongan_tarif": "R2",
        "pipe": pipe,
        "geom": point(150, 10),
    }
    return stage(db, "customers", **(values | attrs))


def stage_dataset(db: psycopg.Connection) -> None:
    stage(db, "zones", code="ZN-01", name="Karawaci", supply_zone="Zona 2", geom=ZONE)
    stage_node(db, "JCT-000001", "Junction", 0)
    stage_node(db, "VLV-000001", "Valve", 100)
    stage_node(db, "JCT-000002", "Junction", 200)
    stage_pipe(db, "PIP-000001", "JCT-000001", "VLV-000001", 0, 100)
    stage_pipe(db, "PIP-000002", "VLV-000001", "JCT-000002", 100, 200)
    stage_customer(db, "KRW-01-000001")


def load(db: psycopg.Connection, replace: bool = False) -> dict[str, int]:
    """Run the Load as the loader role; returns the feature count per table."""
    db.execute("SET LOCAL ROLE network_loader")
    rows = db.execute(
        "SELECT layer, features FROM network.load_from_staging(%s, %s)",
        ("test.gpkg sha256:abc", replace),
    ).fetchall()
    db.execute("RESET ROLE")
    return {str(layer): int(n) for layer, n in rows}


def rejected_load(db: psycopg.Connection, code: str) -> str:
    """Run the Load expecting rejection `code` (rolled back to a savepoint); returns its MESSAGE."""
    with pytest.raises(psycopg.errors.RaiseException) as caught, db.transaction():
        load(db)
    assert caught.value.diag.message_detail == code
    return str(caught.value.diag.message_primary)
