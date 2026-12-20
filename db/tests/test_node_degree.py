"""Rule 3: Node degree (a tee is always a Junction; a Hydrant ends one Pipe)."""

import psycopg

from .network import add_node, add_pipe, raises_rule


def test_third_pipe_on_a_valve_is_rejected(db: psycopg.Connection) -> None:
    valve = add_node(db, "Valve", 0, 0)
    west, east, north = (add_node(db, "Junction", x, y) for x, y in [(-50, 0), (50, 0), (0, 50)])
    add_pipe(db, west, valve, (-50, 0), (0, 0))
    add_pipe(db, valve, east, (0, 0), (50, 0))

    with raises_rule("NODE_DEGREE"):
        add_pipe(db, valve, north, (0, 0), (0, 50))


def test_second_pipe_on_a_hydrant_is_rejected(db: psycopg.Connection) -> None:
    hydrant = add_node(db, "Hydrant", 0, 0)
    west, east = add_node(db, "Junction", -50, 0), add_node(db, "Junction", 50, 0)
    add_pipe(db, west, hydrant, (-50, 0), (0, 0))

    with raises_rule("NODE_DEGREE"):
        add_pipe(db, hydrant, east, (0, 0), (50, 0))


def test_a_junction_takes_a_tee(db: psycopg.Connection) -> None:
    tee = add_node(db, "Junction", 0, 0)
    for x, y in [(-50, 0), (50, 0), (0, 50)]:
        add_pipe(db, tee, add_node(db, "Junction", x, y), (0, 0), (x, y))


def test_moving_a_pipe_end_onto_a_full_valve_is_rejected(db: psycopg.Connection) -> None:
    valve = add_node(db, "Valve", 0, 0)
    west, east, north = (add_node(db, "Junction", x, y) for x, y in [(-50, 0), (50, 0), (0, 50)])
    add_pipe(db, west, valve, (-50, 0), (0, 0))
    add_pipe(db, valve, east, (0, 0), (50, 0))
    stub = add_pipe(db, north, add_node(db, "Junction", 0, 10), (0, 50), (0, 10))

    with raises_rule("NODE_DEGREE"):
        db.execute(
            "UPDATE network.pipes SET end_node_id = %s,"
            " geom = ST_SetPoint(geom, -1, ST_SetSRID(ST_MakePoint(676000, 9316000), 32748))"
            " WHERE id = %s",
            (valve, stub),
        )


def test_turning_a_tee_junction_into_a_valve_is_rejected(db: psycopg.Connection) -> None:
    tee = add_node(db, "Junction", 0, 0)
    for x, y in [(-50, 0), (50, 0), (0, 50)]:
        add_pipe(db, tee, add_node(db, "Junction", x, y), (0, 0), (x, y))

    with raises_rule("NODE_DEGREE"):
        db.execute(
            "UPDATE network.nodes SET node_type = 'Valve', valve_kind = 'Gate',"
            " normal_position = 'Open', operable = true WHERE id = %s",
            (tee,),
        )
