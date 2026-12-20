"""db/fixtures/network.sql: the small hand-made network later slices build on."""

import psycopg
import pytest

from .network import scalar

pytestmark = pytest.mark.usefixtures("fixture_network")


def degree(db: psycopg.Connection, legacy_code: str) -> int:
    return int(
        scalar(
            db,
            "SELECT count(*) FROM network.pipes AS p JOIN network.nodes AS n"
            " ON n.id IN (p.start_node_id, p.end_node_id) WHERE n.legacy_code = %s",
            (legacy_code,),
        )
    )


def test_it_has_a_loop_tees_a_dead_end_and_a_valve(db: psycopg.Connection) -> None:
    assert [degree(db, code) for code in ["FIX-J1", "FIX-J3", "FIX-J5", "FIX-V1"]] == [3, 3, 1, 2]
    assert scalar(db, "SELECT count(*) FROM network.pipes WHERE legacy_code LIKE 'FIX-%%'") == 8


def test_it_has_one_customer_on_the_dead_end_pipe(db: psycopg.Connection) -> None:
    row = db.execute(
        "SELECT c.nomor_sambungan, p.legacy_code FROM network.customers AS c"
        " JOIN network.pipes AS p ON p.id = c.pipe_id WHERE c.legacy_code = %s",
        ("FIX-C1",),
    ).fetchall()
    assert row == [("KRW-01-000001", "FIX-P-J3-J5")]


def test_it_can_be_loaded_twice(db: psycopg.Connection, fixture_network_sql: str) -> None:
    db.execute(fixture_network_sql.encode())
    assert scalar(db, "SELECT count(*) FROM network.pipes WHERE legacy_code LIKE 'FIX-%%'") == 8
