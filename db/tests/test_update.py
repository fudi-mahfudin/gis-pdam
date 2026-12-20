"""Saving a Pipe or Node (S8): attributes and geometry with rule 11's version check, Node moves
that take their Pipe ends along, and vertex edits that keep a Pipe's endpoints bound (rule 2)."""

import psycopg
import pytest

from .edits import end_load, ids, loaded, this_operation, update_node, update_pipe
from .network import add_customer, add_node, add_pipe, line, point, raises_rule, scalar


def a_pipe(db: psycopg.Connection) -> tuple[int, int, int]:
    """J (0, 0) -> J (100, 0) with a vertex at (50, 10); returns (pipe, start, end)."""
    west, east = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    return add_pipe(db, west, east, (0, 0), (50, 10), (100, 0)), west, east


def test_saving_a_pipe_s_material_returns_it_with_its_new_version(db: psycopg.Connection) -> None:
    loaded(db)
    pipe, _, _ = a_pipe(db)
    end_load(db)

    change_set = update_pipe(db, pipe, 1, {"material": "HDPE", "notes": "relined"})

    assert change_set["feature"] == {"layer": "pipes", "id": pipe}
    [updated] = change_set["updated"]["pipes"]
    assert updated["properties"]["version"] == 2
    assert scalar(db, "SELECT material FROM network.pipes WHERE id = %s", (pipe,)) == "HDPE"
    assert scalar(db, "SELECT notes FROM network.pipes WHERE id = %s", (pipe,)) == "relined"
    assert this_operation(db) == [("edit",)]


def test_saving_a_pipe_with_an_old_version_is_rejected_as_stale(db: psycopg.Connection) -> None:
    pipe, _, _ = a_pipe(db)
    update_pipe(db, pipe, 1, {"material": "HDPE"})

    with raises_rule("STALE_VERSION"):
        update_pipe(db, pipe, 1, {"material": "DCIP"})


@pytest.mark.parametrize("field", ["asset_code", "start_node_id", "length_m", "version"])
def test_a_read_only_pipe_field_is_rejected(db: psycopg.Connection, field: str) -> None:
    pipe, _, _ = a_pipe(db)

    with raises_rule("INVALID_VALUE"):
        update_pipe(db, pipe, 1, {field: 7})


def test_a_pipe_switched_off_distribution_drops_its_distribution_order(
    db: psycopg.Connection,
) -> None:
    pipe, _, _ = a_pipe(db)

    update_pipe(db, pipe, 1, {"pipe_class": "Service", "distribution_order": None})

    assert scalar(db, "SELECT distribution_order FROM network.pipes WHERE id = %s", (pipe,)) is None


def test_moving_an_interior_vertex_keeps_the_endpoints(db: psycopg.Connection) -> None:
    pipe, _, _ = a_pipe(db)

    change_set = update_pipe(db, pipe, 1, {}, line((0, 0), (50, -20), (100, 0)))

    [updated] = change_set["updated"]["pipes"]
    assert updated["properties"]["version"] == 2
    wkt = scalar(
        db,
        "SELECT ST_AsText(ST_Translate(geom, -676000, -9316000)) FROM network.pipes WHERE id = %s",
        (pipe,),
    )
    assert wkt == "LINESTRING(0 0,50 -20,100 0)"


def test_a_line_whose_endpoint_left_its_node_is_rejected(db: psycopg.Connection) -> None:
    pipe, _, _ = a_pipe(db)

    with raises_rule("ENDPOINT_WITHOUT_NODE"):
        update_pipe(db, pipe, 1, {}, line((0, 0), (50, 10), (100, 5)))


def test_moving_a_node_moves_the_ends_of_all_its_pipes(db: psycopg.Connection) -> None:
    loaded(db)
    hub = add_node(db, "Junction", 0, 0)
    ends = [add_node(db, "Junction", x, y) for x, y in [(100, 0), (0, 100), (-100, 0)]]
    starts_there = add_pipe(db, hub, ends[0], (0, 0), (100, 0))
    ends_there = add_pipe(db, ends[1], hub, (0, 100), (0, 0))
    third = add_pipe(db, hub, ends[2], (0, 0), (-100, 0))
    customer = add_customer(db, starts_there, "KRW-01-000001")
    end_load(db)

    change_set = update_node(db, hub, 1, {}, point(10, -5))

    assert change_set["feature"] == {"layer": "nodes", "id": hub}
    assert ids(change_set, "updated", "nodes") == [hub]
    assert ids(change_set, "updated", "pipes") == sorted([starts_there, ends_there, third])
    off = scalar(
        db,
        "SELECT max(ST_Distance(n.geom, CASE WHEN p.start_node_id = n.id"
        " THEN ST_StartPoint(p.geom) ELSE ST_EndPoint(p.geom) END))"
        " FROM network.nodes n JOIN network.pipes p ON n.id IN (p.start_node_id, p.end_node_id)"
        " WHERE n.id = %s",
        (hub,),
    )
    assert off == 0
    assert scalar(db, "SELECT ST_X(geom) - 676000 FROM network.nodes WHERE id = %s", (hub,)) == 10
    assert scalar(db, "SELECT version FROM network.customers WHERE id = %s", (customer,)) == 1
    assert this_operation(db) == [("move-node",)]


def test_moving_a_node_with_an_old_version_is_rejected_as_stale(db: psycopg.Connection) -> None:
    node = add_node(db, "Junction", 0, 0)
    update_node(db, node, 1, {"notes": "first"})

    with raises_rule("STALE_VERSION"):
        update_node(db, node, 1, {}, point(10, 0))


def test_saving_a_valve_s_attributes(db: psycopg.Connection) -> None:
    valve = add_node(db, "Valve", 0, 0)

    change_set = update_node(db, valve, 1, {"operable": False, "normal_position": "Closed"})

    [updated] = change_set["updated"]["nodes"]
    assert updated["properties"]["version"] == 2
    row = db.execute(
        "SELECT operable, normal_position FROM network.nodes WHERE id = %s", (valve,)
    ).fetchone()
    assert row == (False, "Closed")


@pytest.mark.parametrize("attrs", [{"node_type": "Junction"}, {"asset_code": "VLV-000001"}])
def test_a_read_only_node_field_is_rejected(db: psycopg.Connection, attrs: dict[str, str]) -> None:
    valve = add_node(db, "Valve", 0, 0)

    with raises_rule("INVALID_VALUE"):
        update_node(db, valve, 1, attrs)
