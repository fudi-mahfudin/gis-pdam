"""Rule 4 (split) through `network.insert_node`, with rule 11's version check (S7)."""

import psycopg
import pytest

from .edits import VALVE_NODE, end_load, ids, insert_node, loaded
from .network import add_customer, add_node, add_pipe, point, raises_rule, scalar


def a_pipe(db: psycopg.Connection) -> int:
    """A 100 m Pipe from (0, 0) to (100, 0)."""
    west, east = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    return add_pipe(db, west, east, (0, 0), (100, 0))


def test_a_valve_30_percent_along_splits_the_pipe_and_customers_go_to_the_nearer_piece(
    db: psycopg.Connection,
) -> None:
    loaded(db)
    pipe = a_pipe(db)
    for i in range(10):
        add_customer(
            db, pipe, f"KRW-01-{i:06d}", geom=f"SRID=32748;POINT({676005 + 10 * i} 9316005)"
        )
    end_load(db)
    asset_code = scalar(db, "SELECT asset_code FROM network.pipes WHERE id = %s", (pipe,))

    change_set = insert_node(db, pipe, 1, 30, 0, VALVE_NODE)

    [short] = ids(change_set, "created", "pipes")
    assert scalar(db, "SELECT asset_code FROM network.pipes WHERE id = %s", (pipe,)) == asset_code
    assert scalar(db, "SELECT round(length_m) FROM network.pipes WHERE id = %s", (pipe,)) == 70
    assert scalar(db, "SELECT round(length_m) FROM network.pipes WHERE id = %s", (short,)) == 30
    assert scalar(db, "SELECT asset_code FROM network.pipes WHERE id = %s", (short,)) != asset_code
    on_short = db.execute(
        "SELECT nomor_sambungan FROM network.customers WHERE pipe_id = %s ORDER BY 1", (short,)
    ).fetchall()
    assert [row[0] for row in on_short] == ["KRW-01-000000", "KRW-01-000001", "KRW-01-000002"]
    assert scalar(db, "SELECT count(*) FROM network.customers WHERE pipe_id = %s", (pipe,)) == 7
    operations = db.execute(
        "SELECT operation FROM network.feature_history('pipes', %s) WHERE change <> 'loaded'",
        (pipe,),
    ).fetchall()
    assert operations == [("insert-node",)]
    this_tx = db.execute(
        "SELECT operation FROM network.audit_tx WHERE txid = pg_current_xact_id()::text::bigint"
    ).fetchall()
    assert this_tx == [("insert-node",)]


def test_a_split_with_an_old_version_is_rejected_as_stale(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)
    db.execute("UPDATE network.pipes SET notes = 'edited' WHERE id = %s", (pipe,))

    with raises_rule("STALE_VERSION"):
        insert_node(db, pipe, 1, 30, 0, VALVE_NODE)


def test_a_second_split_with_the_version_the_first_saw_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)
    insert_node(db, pipe, 1, 30, 0, VALVE_NODE)

    with raises_rule("STALE_VERSION"):
        insert_node(db, pipe, 1, 60, 0, VALVE_NODE)


def test_a_split_of_a_pipe_that_no_longer_exists_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)
    db.execute("DELETE FROM network.pipes WHERE id = %s", (pipe,))

    with raises_rule("FEATURE_NOT_FOUND"):
        insert_node(db, pipe, 1, 30, 0, VALVE_NODE)


@pytest.mark.parametrize(("x", "y"), [(50, 5), (0, 0), (100.005, 0)])
def test_a_point_off_the_pipe_or_on_its_nodes_is_rejected(
    db: psycopg.Connection, x: float, y: float
) -> None:
    pipe = a_pipe(db)

    with raises_rule("POINT_NOT_ON_PIPE"):
        insert_node(db, pipe, 1, x, y, VALVE_NODE)


def test_the_change_set_holds_the_new_node_both_pieces_and_the_moved_customers(
    db: psycopg.Connection,
) -> None:
    pipe = a_pipe(db)
    near_west = add_customer(db, pipe, "KRW-01-000001", geom=point(10, 3))
    add_customer(db, pipe, "KRW-01-000002", geom=point(90, 3))

    change_set = insert_node(db, pipe, 1, 40, 0.5, VALVE_NODE)

    [node] = change_set["created"]["nodes"]
    assert change_set["feature"] == {"layer": "nodes", "id": node["id"]}
    assert node["properties"]["node_type"] == "Valve"
    assert node["properties"]["full"] is True
    assert node["geometry"]["type"] == "Point"
    [updated] = change_set["updated"]["pipes"]
    assert updated["id"] == pipe
    assert updated["properties"]["version"] == 2
    assert updated["properties"]["start_node_id"] == node["id"]
    [created] = change_set["created"]["pipes"]
    assert created["properties"]["end_node_id"] == node["id"]
    assert ids(change_set, "updated", "customers") == [near_west]
    assert change_set["deleted"] == {"pipes": [], "nodes": [], "customers": []}


def test_the_node_lands_on_the_pipe_and_both_pieces_end_on_it(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)

    change_set = insert_node(db, pipe, 1, 40, 0.5, VALVE_NODE)

    node = change_set["feature"]["id"]
    off = scalar(
        db,
        "SELECT ST_Distance(n.geom, ST_EndPoint(s.geom))"
        " + ST_Distance(n.geom, ST_StartPoint(l.geom))"
        " FROM network.nodes n, network.pipes s, network.pipes l"
        " WHERE n.id = %s AND s.end_node_id = n.id AND l.start_node_id = n.id",
        (node,),
    )
    assert off == 0
    assert scalar(db, "SELECT ST_Y(geom) FROM network.nodes WHERE id = %s", (node,)) == 9316000
