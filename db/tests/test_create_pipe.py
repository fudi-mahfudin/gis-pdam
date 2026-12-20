"""Drawing a Pipe through `network.create_pipe` (S7): Node ends, tees (rule 4), free ends."""

import psycopg

from .edits import NEW_PIPE, VALVE_NODE, create_pipe, ids, insert_node
from .network import add_node, add_pipe, line, raises_rule, scalar


def a_pipe(db: psycopg.Connection) -> int:
    """A 100 m Pipe from (0, 0) to (100, 0)."""
    west, east = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    return add_pipe(db, west, east, (0, 0), (100, 0))


def node_at(db: psycopg.Connection, node: int) -> tuple[float, float]:
    row = db.execute(
        "SELECT ST_X(geom) - 676000, ST_Y(geom) - 9316000 FROM network.nodes WHERE id = %s",
        (node,),
    ).fetchone()
    assert row is not None
    return round(float(row[0]), 3), round(float(row[1]), 3)


def test_a_pipe_between_two_nodes_connects_them(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 0, 50)

    change_set = create_pipe(db, line((0, 0), (5, 20), (0, 50)), {"node_id": a}, {"node_id": b})

    [pipe] = change_set["created"]["pipes"]
    assert change_set["feature"] == {"layer": "pipes", "id": pipe["id"]}
    assert pipe["properties"]["start_node_id"] == a
    assert pipe["properties"]["end_node_id"] == b
    assert pipe["properties"]["asset_code"].startswith("PIP-")
    assert ids(change_set, "updated", "nodes") == sorted([a, b])
    assert change_set["created"]["nodes"] == []
    material = scalar(db, "SELECT material FROM network.pipes WHERE id = %s", (pipe["id"],))
    assert material == NEW_PIPE["material"]


def test_a_free_end_gets_a_junction_in_the_same_transaction(db: psycopg.Connection) -> None:
    a = add_node(db, "Junction", 0, 0)

    change_set = create_pipe(db, line((0, 0), (40, 30)), {"node_id": a}, None)

    [junction] = change_set["created"]["nodes"]
    assert junction["properties"]["node_type"] == "Junction"
    assert node_at(db, junction["id"]) == (40, 30)
    [pipe] = change_set["created"]["pipes"]
    assert pipe["properties"]["end_node_id"] == junction["id"]
    status = scalar(db, "SELECT asset_status FROM network.nodes WHERE id = %s", (junction["id"],))
    assert status == NEW_PIPE["asset_status"]


def test_a_free_end_on_an_existing_node_connects_to_it(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 40, 30)

    change_set = create_pipe(db, line((0, 0), (40.004, 30)), {"node_id": a}, None)

    assert change_set["created"]["nodes"] == []
    assert change_set["created"]["pipes"][0]["properties"]["end_node_id"] == b


def test_ending_on_a_pipe_makes_a_tee(db: psycopg.Connection) -> None:
    target = a_pipe(db)
    start = add_node(db, "Junction", 30, 50)

    change_set = create_pipe(
        db, line((30, 50), (30.2, 0.3)), {"node_id": start}, {"pipe_id": target, "version": 1}
    )

    [tee] = change_set["created"]["nodes"]
    assert tee["properties"]["node_type"] == "Junction"
    assert node_at(db, tee["id"]) == (30.2, 0)
    new_pipe = change_set["feature"]["id"]
    assert (
        scalar(db, "SELECT end_node_id FROM network.pipes WHERE id = %s", (new_pipe,)) == tee["id"]
    )
    assert ids(change_set, "updated", "pipes") == [target]
    assert len(change_set["created"]["pipes"]) == 2
    pipes_on_tee = scalar(db, "SELECT network.node_degree(%s)", (tee["id"],))
    assert pipes_on_tee == 3


def test_ending_on_a_pipe_seen_at_an_old_version_is_rejected(db: psycopg.Connection) -> None:
    target = a_pipe(db)
    insert_node(db, target, 1, 70, 0, VALVE_NODE)

    with raises_rule("STALE_VERSION"):
        create_pipe(db, line((30, 50), (30, 0)), None, {"pipe_id": target, "version": 1})


def test_ending_on_a_pipe_that_is_gone_is_rejected(db: psycopg.Connection) -> None:
    target = a_pipe(db)
    db.execute("DELETE FROM network.pipes WHERE id = %s", (target,))

    with raises_rule("FEATURE_NOT_FOUND"):
        create_pipe(db, line((30, 50), (30, 0)), None, {"pipe_id": target, "version": 1})


def test_both_ends_on_the_same_pipe_make_two_tees(db: psycopg.Connection) -> None:
    target = a_pipe(db)

    change_set = create_pipe(
        db,
        line((20, 0), (20, 30), (80, 30), (80, 0)),
        {"pipe_id": target, "version": 1},
        {"pipe_id": target, "version": 1},
    )

    tees = [node["id"] for node in change_set["created"]["nodes"]]
    assert sorted(node_at(db, tee) for tee in tees) == [(20, 0), (80, 0)]
    assert all(scalar(db, "SELECT network.node_degree(%s)", (tee,)) == 3 for tee in tees)


def test_ending_on_a_full_valve_is_rejected(db: psycopg.Connection) -> None:
    target = a_pipe(db)
    valve = insert_node(db, target, 1, 50, 0, VALVE_NODE)["feature"]["id"]

    with raises_rule("NODE_DEGREE"):
        create_pipe(db, line((50, 50), (50, 0)), None, {"node_id": valve})
