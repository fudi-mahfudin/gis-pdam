"""Deleting a Pipe (S8): rule 6 (not with Customers), rule 10 (orphan Junctions go), rule 11."""

import psycopg

from .edits import delete_pipe, ids
from .network import add_customer, add_node, add_pipe, raises_rule, scalar


def test_deleting_a_pipe_with_customers_is_rejected(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, a, b, (0, 0), (100, 0))
    add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("PIPE_HAS_CUSTOMERS"):
        delete_pipe(db, pipe, 1)


def test_deleting_a_pipe_with_customers_directly_is_rejected(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, a, b, (0, 0), (100, 0))
    add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("PIPE_HAS_CUSTOMERS"):
        db.execute("DELETE FROM network.pipes WHERE id = %s", (pipe,))


def test_deleting_a_pipe_removes_the_junctions_it_leaves_with_no_pipes(
    db: psycopg.Connection,
) -> None:
    dead_end, tee, east, north = (
        add_node(db, "Junction", 0, 0),
        add_node(db, "Junction", 100, 0),
        add_node(db, "Junction", 200, 0),
        add_node(db, "Junction", 100, 50),
    )
    pipe = add_pipe(db, dead_end, tee, (0, 0), (100, 0))
    add_pipe(db, tee, east, (100, 0), (200, 0))
    add_pipe(db, tee, north, (100, 0), (100, 50))

    change_set = delete_pipe(db, pipe, 1)

    assert change_set["feature"] == {"layer": "pipes", "id": pipe}
    assert ids(change_set, "deleted", "pipes") == [pipe]
    assert ids(change_set, "deleted", "nodes") == [dead_end]
    assert ids(change_set, "updated", "nodes") == [tee]
    assert scalar(db, "SELECT count(*) FROM network.nodes WHERE id = %s", (dead_end,)) == 0


def test_a_valve_left_with_no_pipes_stays(db: psycopg.Connection) -> None:
    junction, valve = add_node(db, "Junction", 0, 0), add_node(db, "Valve", 100, 0)
    pipe = add_pipe(db, junction, valve, (0, 0), (100, 0))

    change_set = delete_pipe(db, pipe, 1)

    assert ids(change_set, "deleted", "nodes") == [junction]
    assert ids(change_set, "updated", "nodes") == [valve]


def test_deleting_a_pipe_with_an_old_version_is_rejected_as_stale(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, a, b, (0, 0), (100, 0))
    db.execute("UPDATE network.pipes SET notes = 'edited' WHERE id = %s", (pipe,))

    with raises_rule("STALE_VERSION"):
        delete_pipe(db, pipe, 1)


def test_deleting_a_node_with_pipes_directly_is_rejected(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    add_pipe(db, a, b, (0, 0), (100, 0))

    with raises_rule("NODE_HAS_PIPES"):
        db.execute("DELETE FROM network.nodes WHERE id = %s", (a,))


def test_deleting_a_pipe_directly_also_removes_the_junctions_it_leaves_with_no_pipes(
    db: psycopg.Connection,
) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, a, b, (0, 0), (100, 0))

    db.execute("DELETE FROM network.pipes WHERE id = %s", (pipe,))
    # A direct write's orphans go when the transaction commits, once any merge has finished.
    db.execute("SET CONSTRAINTS ALL IMMEDIATE")

    assert scalar(db, "SELECT count(*) FROM network.nodes WHERE id IN (%s, %s)", (a, b)) == 0
