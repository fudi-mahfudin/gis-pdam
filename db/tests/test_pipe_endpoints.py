"""Rule 2: Pipe endpoints coincide with their Nodes within 1 cm and are rewritten to them."""

import psycopg

from .network import ORIGIN, add_node, add_pipe, raises_rule, scalar


def endpoints(db: psycopg.Connection, pipe_id: int) -> tuple[tuple[float, float], ...]:
    row = db.execute(
        "SELECT ST_X(ST_StartPoint(geom)), ST_Y(ST_StartPoint(geom)),"
        " ST_X(ST_EndPoint(geom)), ST_Y(ST_EndPoint(geom)) FROM network.pipes WHERE id = %s",
        (pipe_id,),
    ).fetchone()
    assert row is not None
    return ((row[0], row[1]), (row[2], row[3]))


def test_endpoint_5_mm_from_its_node_is_rewritten_to_the_node(db: psycopg.Connection) -> None:
    a = add_node(db, "Junction", 0, 0)
    b = add_node(db, "Junction", 100, 0)

    pipe = add_pipe(db, a, b, (0.005, 0), (50, 10), (100, -0.003))

    assert endpoints(db, pipe) == ((ORIGIN[0], ORIGIN[1]), (ORIGIN[0] + 100, ORIGIN[1]))


def test_endpoint_5_cm_from_its_node_is_rejected(db: psycopg.Connection) -> None:
    a = add_node(db, "Junction", 0, 0)
    b = add_node(db, "Junction", 100, 0)

    with raises_rule("ENDPOINT_WITHOUT_NODE"):
        add_pipe(db, a, b, (0, 0), (100.05, 0))


def test_moving_an_endpoint_away_from_its_node_is_rejected(db: psycopg.Connection) -> None:
    a = add_node(db, "Junction", 0, 0)
    b = add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, a, b, (0, 0), (100, 0))

    with raises_rule("ENDPOINT_WITHOUT_NODE"):
        db.execute(
            "UPDATE network.pipes SET geom = ST_Translate(geom, 1, 0) WHERE id = %s", (pipe,)
        )


def test_pipe_without_node_ids_takes_the_nodes_at_its_endpoints(db: psycopg.Connection) -> None:
    a = add_node(db, "Junction", 0, 0)
    b = add_node(db, "Junction", 100, 0)

    pipe = add_pipe(db, None, None, (0.004, 0), (100, 0))  # as a QGIS user digitises it

    row = db.execute(
        "SELECT start_node_id, end_node_id FROM network.pipes WHERE id = %s", (pipe,)
    ).fetchone()
    assert row == (a, b)
    assert (
        scalar(db, "SELECT ST_X(ST_StartPoint(geom)) FROM network.pipes WHERE id = %s", (pipe,))
        == ORIGIN[0]
    )


def test_free_endpoint_with_no_node_is_rejected(db: psycopg.Connection) -> None:
    a = add_node(db, "Junction", 0, 0)

    with raises_rule("ENDPOINT_WITHOUT_NODE"):
        add_pipe(db, a, None, (0, 0), (100, 0))
