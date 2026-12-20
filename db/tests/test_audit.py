"""Audit and version: every write to a network feature table is logged, append-only."""

from collections.abc import Callable
from typing import Any

import psycopg
import pytest
from psycopg import sql

from .network import add_customer, add_node, add_pipe, insert, scalar


def a_node(db: psycopg.Connection) -> int:
    return add_node(db, "Junction", 0, 0)


def a_pipe(db: psycopg.Connection) -> int:
    return add_pipe(db, a_node(db), add_node(db, "Junction", 100, 0), (0, 0), (100, 0))


def a_customer(db: psycopg.Connection) -> int:
    return add_customer(db, a_pipe(db), "KRW-01-000001")


def a_zone(db: psycopg.Connection) -> int:
    geom = "SRID=32748;MULTIPOLYGON(((0 0, 0 10, 10 10, 10 0, 0 0)))"
    return insert(db, "zones", {"code": "ZN-T", "name": "T", "geom": geom})


def a_golongan_tarif(db: psycopg.Connection) -> int:
    return insert(db, "golongan_tarif", {"code": "X1", "name": "X", "kelompok": "III"})


FEATURES: dict[str, Callable[[psycopg.Connection], int]] = {
    "nodes": a_node,
    "pipes": a_pipe,
    "customers": a_customer,
    "zones": a_zone,
    "golongan_tarif": a_golongan_tarif,
}


def update_notes(db: psycopg.Connection, table: str, feature_id: int) -> int:
    """UPDATE one text column (notes, or name where there is none) and return the new version."""
    column = "name" if table in ("zones", "golongan_tarif") else "notes"
    query = sql.SQL("UPDATE network.{} SET {} = 'edited' WHERE id = %s RETURNING version").format(
        sql.Identifier(table), sql.Identifier(column)
    )
    row = db.execute(query, (feature_id,)).fetchone()
    assert row is not None
    return int(row[0])


def audit_rows(db: psycopg.Connection, table: str, feature_id: int, op: str) -> list[Any]:
    return db.execute(
        "SELECT actor, old, new FROM network.audit_log"
        " WHERE table_name = %s AND feature_id = %s AND op = %s"
        " AND txid = pg_current_xact_id()::text::bigint",
        (table, feature_id, op),
    ).fetchall()


@pytest.mark.parametrize("table", FEATURES)
def test_update_bumps_version_and_logs_old_and_new(db: psycopg.Connection, table: str) -> None:
    feature = FEATURES[table](db)

    assert update_notes(db, table, feature) == 2

    [(_, old, new)] = audit_rows(db, table, feature, "U")
    column = "name" if table in ("zones", "golongan_tarif") else "notes"
    assert (old["version"], new["version"]) == (1, 2)
    assert new[column] == "edited"
    assert old[column] != "edited"


@pytest.mark.parametrize("table", ["nodes", "pipes", "customers", "zones"])
def test_audit_includes_geometry(db: psycopg.Connection, table: str) -> None:
    feature = FEATURES[table](db)
    update_notes(db, table, feature)

    [(_, old, new)] = audit_rows(db, table, feature, "U")
    assert old["geom"] == new["geom"]
    assert old["geom"]["type"] in ("Point", "LineString", "MultiPolygon")
    assert old["geom"]["coordinates"]


def test_insert_and_delete_are_logged(db: psycopg.Connection) -> None:
    node = a_node(db)
    db.execute("DELETE FROM network.nodes WHERE id = %s", (node,))

    [(_, old, new)] = audit_rows(db, "nodes", node, "I")
    assert old is None
    assert new["id"] == node
    [(_, old, new)] = audit_rows(db, "nodes", node, "D")
    assert old["id"] == node
    assert new is None


def test_actor_is_app_user_when_set(db: psycopg.Connection) -> None:
    db.execute("SELECT set_config('app.user', 'siti', true)")
    node = a_node(db)

    [(actor, _, _)] = audit_rows(db, "nodes", node, "I")
    assert actor == "siti"


def test_actor_is_current_user_otherwise(db: psycopg.Connection) -> None:
    # An earlier transaction on a pooled session leaves app.user as '' rather than unset.
    db.execute("SELECT set_config('app.user', '', false)")
    db.execute("SET LOCAL ROLE network_editor")
    node = a_node(db)

    [(actor, _, _)] = audit_rows(db, "nodes", node, "I")
    assert actor == "network_editor"


def test_transaction_is_labelled_direct_unless_the_writer_names_it(
    db: psycopg.Connection,
) -> None:
    a_node(db)
    tx = "SELECT operation FROM network.audit_tx WHERE txid = pg_current_xact_id()::text::bigint"
    assert scalar(db, tx) == "direct"

    db.rollback()
    db.execute("SELECT set_config('app.operation', 'insert-node', true)")
    a_node(db)
    assert scalar(db, tx) == "insert-node"
