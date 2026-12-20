"""Deleting a Node through `network.delete_node` (S8): rule 5 (merge), rule 10, rule 11."""

from typing import Any

import psycopg
import pytest

from .edits import delete_node, end_load, ids, loaded, this_operation
from .network import add_customer, add_node, add_pipe, point, raises_rule, scalar

MISMATCH = {"material": "HDPE"}


def valve_between(
    db: psycopg.Connection, west: dict[str, Any] | None = None, node_type: str = "Valve"
) -> tuple[int, int, int, int]:
    """J (0, 0) --60 m-- node (60, 0) --40 m-- J (100, 0); returns (node, west, east, east end)."""
    a, node, b = (
        add_node(db, "Junction", 0, 0),
        add_node(db, node_type, 60, 0),
        add_node(db, "Junction", 100, 0),
    )
    west_pipe = add_pipe(db, a, node, (0, 0), (30, 5), (60, 0), **(west or {}))
    east_pipe = add_pipe(db, node, b, (60, 0), (100, 0))
    return node, west_pipe, east_pipe, b


def test_deleting_a_valve_between_matching_pipes_merges_them_with_all_their_customers(
    db: psycopg.Connection,
) -> None:
    loaded(db)
    valve, west, east, east_end = valve_between(db)
    on_west = add_customer(db, west, "KRW-01-000001", geom=point(20, 8))
    on_east = add_customer(db, east, "KRW-01-000002", geom=point(90, 3))
    end_load(db)
    asset_code = scalar(db, "SELECT asset_code FROM network.pipes WHERE id = %s", (west,))

    change_set = delete_node(db, valve, 1)

    assert change_set["feature"] == {"layer": "pipes", "id": west}
    assert ids(change_set, "deleted", "nodes") == [valve]
    assert ids(change_set, "deleted", "pipes") == [east]
    assert ids(change_set, "updated", "pipes") == [west]
    assert ids(change_set, "updated", "customers") == [on_east]
    [merged] = change_set["updated"]["pipes"]
    assert merged["properties"]["asset_code"] == asset_code
    assert merged["properties"]["end_node_id"] == east_end
    assert scalar(db, "SELECT round(length_m) FROM network.pipes WHERE id = %s", (west,)) == 101
    assert scalar(db, "SELECT ST_NPoints(geom) FROM network.pipes WHERE id = %s", (west,)) == 4
    on_merged = "SELECT array_agg(id ORDER BY id) FROM network.customers WHERE pipe_id = %s"
    assert scalar(db, on_merged, (west,)) == [on_west, on_east]
    assert this_operation(db) == [("delete-node",)]


@pytest.mark.parametrize("node_type", ["Valve", "Bulk Meter", "Pump"])
def test_deleting_an_inline_asset_between_mismatched_pipes_leaves_a_junction(
    db: psycopg.Connection, node_type: str
) -> None:
    node, west, east, _ = valve_between(db, MISMATCH, node_type)

    change_set = delete_node(db, node, 1)

    [junction] = change_set["created"]["nodes"]
    assert junction["properties"]["node_type"] == "Junction"
    assert change_set["feature"] == {"layer": "nodes", "id": junction["id"]}
    assert ids(change_set, "deleted", "nodes") == [node]
    assert ids(change_set, "updated", "pipes") == sorted([west, east])
    ends = db.execute(
        "SELECT end_node_id, (SELECT start_node_id FROM network.pipes WHERE id = %s)"
        " FROM network.pipes WHERE id = %s",
        (east, west),
    ).fetchone()
    assert ends == (junction["id"], junction["id"])


def test_deleting_a_degree_2_junction_with_mismatched_pipes_is_rejected(
    db: psycopg.Connection,
) -> None:
    junction, *_ = valve_between(db, MISMATCH, "Junction")

    with raises_rule("MERGE_MISMATCH"):
        delete_node(db, junction, 1)


def test_deleting_a_degree_2_junction_with_matching_pipes_merges_them(
    db: psycopg.Connection,
) -> None:
    a, junction, b = (
        add_node(db, "Junction", 0, 0),
        add_node(db, "Junction", 30, 0),
        add_node(db, "Junction", 100, 0),
    )
    short = add_pipe(db, a, junction, (0, 0), (30, 0))
    # The longer Pipe starts at the Junction, so the merged Pipe starts at the shorter one's end.
    long = add_pipe(db, junction, b, (30, 0), (100, 0))

    change_set = delete_node(db, junction, 1)

    assert change_set["feature"] == {"layer": "pipes", "id": long}
    assert ids(change_set, "deleted", "pipes") == [short]
    [merged] = change_set["updated"]["pipes"]
    assert (merged["properties"]["start_node_id"], merged["properties"]["end_node_id"]) == (a, b)
    assert scalar(db, "SELECT round(length_m) FROM network.pipes WHERE id = %s", (long,)) == 100


def test_deleting_a_tee_junction_is_rejected(db: psycopg.Connection) -> None:
    tee, *_ = valve_between(db, None, "Junction")
    branch_end = add_node(db, "Junction", 60, 50)
    add_pipe(db, tee, branch_end, (60, 0), (60, 50))

    with raises_rule("NODE_HAS_PIPES"):
        delete_node(db, tee, 1)


def test_deleting_the_node_at_a_dead_end_is_rejected(db: psycopg.Connection) -> None:
    *_, dead_end = valve_between(db)

    with raises_rule("NODE_HAS_PIPES"):
        delete_node(db, dead_end, 1)


def test_a_node_with_no_pipes_is_deleted(db: psycopg.Connection) -> None:
    node = add_node(db, "Hydrant", 0, 0)

    change_set = delete_node(db, node, 1)

    assert ids(change_set, "deleted", "nodes") == [node]
    assert scalar(db, "SELECT count(*) FROM network.nodes WHERE id = %s", (node,)) == 0


def test_deleting_a_node_with_an_old_version_is_rejected_as_stale(db: psycopg.Connection) -> None:
    valve, *_ = valve_between(db)
    db.execute("UPDATE network.nodes SET notes = 'edited' WHERE id = %s", (valve,))

    with raises_rule("STALE_VERSION"):
        delete_node(db, valve, 1)


def test_deleting_a_node_that_is_gone_is_rejected(db: psycopg.Connection) -> None:
    node = add_node(db, "Junction", 0, 0)
    db.execute("DELETE FROM network.nodes WHERE id = %s", (node,))

    with raises_rule("FEATURE_NOT_FOUND"):
        delete_node(db, node, 1)
