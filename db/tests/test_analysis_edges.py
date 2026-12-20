"""network.analysis_edges: the analysis graph as a table the triggers keep current (issue 23).

After every write (an edit function, a direct write as QGIS would make, a Load) the table holds
exactly the edges network.analysis_edges_derived computes from the Pipes and Nodes now.
"""

from collections.abc import Callable
from typing import Any

import psycopg
import pytest

from .edits import (
    VALVE_NODE,
    create_pipe,
    delete_node,
    delete_pipe,
    insert_node,
    move_customers_to_nearest,
    place_hydrant,
    update_node,
    update_pipe,
)
from .network import add_customer, add_node, add_pipe, line, point, scalar
from .staging import load, stage_dataset

KEPT = "SELECT id, source, target, cost, valve_id, closable FROM network.analysis_edges"
DERIVED = "SELECT id, source, target, cost, valve_id, closable FROM network.analysis_edges_derived"


def assert_current(db: psycopg.Connection) -> None:
    kept = sorted(db.execute(KEPT).fetchall())
    derived = sorted(db.execute(DERIVED).fetchall())
    assert kept == derived


Network = dict[str, int]


def small_network(db: psycopg.Connection) -> Network:
    """J0 (0,0) -- V (100,0) -- J1 (200,0) -- J2 (300,0), a dead-end J3 (200,100) off J1, and
    a second line J4 (0,200) -- J5 (300,200); a Customer on V-J1."""
    n = {
        "J0": add_node(db, "Junction", 0, 0),
        "V": add_node(db, "Valve", 100, 0),
        "J1": add_node(db, "Junction", 200, 0),
        "J2": add_node(db, "Junction", 300, 0),
        "J3": add_node(db, "Junction", 200, 100),
        "J4": add_node(db, "Junction", 0, 200),
        "J5": add_node(db, "Junction", 300, 200),
    }
    n["J0-V"] = add_pipe(db, n["J0"], n["V"], (0, 0), (100, 0))
    n["V-J1"] = add_pipe(db, n["V"], n["J1"], (100, 0), (200, 0))
    n["J1-J2"] = add_pipe(db, n["J1"], n["J2"], (200, 0), (300, 0))
    n["J1-J3"] = add_pipe(db, n["J1"], n["J3"], (200, 0), (200, 100))
    n["J4-J5"] = add_pipe(db, n["J4"], n["J5"], (0, 200), (300, 200))
    n["C"] = add_customer(db, n["V-J1"], "KRW-01-000001", geom=point(150, 5))
    return n


EDITS: dict[str, Callable[[psycopg.Connection, Network], Any]] = {
    "create a Pipe between two Nodes": lambda db, n: create_pipe(
        db, line((300, 0), (300, 200)), {"node_id": n["J2"]}, {"node_id": n["J5"]}
    ),
    "create a Pipe onto a Pipe (split)": lambda db, n: create_pipe(
        db,
        line((150, 200), (150, 0)),
        {"pipe_id": n["J4-J5"], "version": 1},
        {"pipe_id": n["V-J1"], "version": 1},
    ),
    "insert a Valve": lambda db, n: insert_node(db, n["J1-J2"], 1, 250, 0, VALVE_NODE),
    "close a Valve": lambda db, n: update_node(db, n["V"], 1, {"normal_position": "Closed"}),
    "make a Valve inoperable": lambda db, n: update_node(db, n["V"], 1, {"operable": False}),
    "take a Node out of service": lambda db, n: update_node(
        db, n["J1"], 1, {"asset_status": "Abandoned"}
    ),
    "take a Pipe out of service": lambda db, n: update_pipe(
        db, n["J0-V"], 1, {"asset_status": "Abandoned"}
    ),
    "reshape a Pipe": lambda db, n: update_pipe(
        db, n["J1-J2"], 1, {}, line((200, 0), (250, 30), (300, 0))
    ),
    "delete the first Pipe on a Valve": lambda db, n: delete_pipe(db, n["J0-V"], 1),
    "delete a Valve (merge)": lambda db, n: delete_node(db, n["V"], 1),
    "place a Hydrant": lambda db, n: place_hydrant(
        db, n["J3"], 1, {"node_type": "Hydrant", "asset_status": "In Service"}
    ),
    "move Customers to the nearest Pipe": lambda db, n: move_customers_to_nearest(db, n["V-J1"]),
}


def test_the_graph_is_a_table(db: psycopg.Connection) -> None:
    kind = "SELECT relkind FROM pg_class WHERE oid = 'network.analysis_edges'::regclass"
    assert scalar(db, kind) == "r"


@pytest.mark.parametrize("edit", EDITS.values(), ids=EDITS.keys())
def test_every_edit_keeps_the_graph_current(
    db: psycopg.Connection, edit: Callable[[psycopg.Connection, Network], Any]
) -> None:
    n = small_network(db)
    assert_current(db)

    edit(db, n)

    assert_current(db)


@pytest.mark.usefixtures("fixture_isolation")
def test_direct_writes_keep_the_graph_current(db: psycopg.Connection) -> None:
    # The fixture itself is a direct write of many rows per statement.
    assert scalar(db, "SELECT count(*) FROM network.analysis_edges") > 0
    assert_current(db)
    writes = [
        "UPDATE network.nodes SET operable = NOT operable WHERE node_type = 'Valve'",
        "UPDATE network.nodes SET normal_position = 'Closed' WHERE legacy_code = 'ISO-V2'",
        "UPDATE network.nodes SET asset_status = 'Abandoned' WHERE legacy_code = 'ISO-J2'",
        "UPDATE network.pipes SET asset_status = 'In Service' WHERE legacy_code = 'ISO-P-J8-J1'",
        "UPDATE network.pipes SET asset_status = 'Abandoned' WHERE legacy_code = 'ISO-P-J1-V1'",
        "DELETE FROM network.customers WHERE legacy_code = 'ISO-C5'",
        "DELETE FROM network.pipes WHERE legacy_code = 'ISO-P-V8-J9'",
        "DELETE FROM network.nodes WHERE legacy_code = 'ISO-J9'",
    ]
    for write in writes:
        db.execute(write.encode())
        assert_current(db)


def test_a_load_fills_the_graph_and_a_replace_refreshes_it(db: psycopg.Connection) -> None:
    stage_dataset(db)
    load(db)
    # Two Pipes and the valve edge of the Valve between them.
    assert scalar(db, "SELECT count(*) FROM network.analysis_edges") == 3
    assert_current(db)

    db.execute("DELETE FROM staging.pipes WHERE asset_code = 'PIP-000002'")
    db.execute("DELETE FROM staging.customers")
    load(db, replace=True)

    assert scalar(db, "SELECT count(*) FROM network.analysis_edges") == 1
    assert_current(db)


def test_only_the_loader_may_defer_the_graph(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    db.execute("SET LOCAL ROLE network_editor")
    db.execute("SELECT set_config('app.defer_analysis_edges', 'on', true)")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        add_pipe(db, a, b, (0, 0), (100, 0))


def test_no_client_writes_the_graph_directly(db: psycopg.Connection) -> None:
    db.execute("SET LOCAL ROLE network_editor")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("DELETE FROM network.analysis_edges")


def test_the_karawaci_load_leaves_the_graph_current(karawaci: psycopg.Connection) -> None:
    assert scalar(karawaci, "SELECT count(*) FROM network.analysis_edges") > 10_000
    assert_current(karawaci)
