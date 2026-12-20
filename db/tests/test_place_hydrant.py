"""Place Hydrant (S8, ui.md § Place Node on Pipe): it replaces a dead-end Junction, no split."""

import psycopg
import pytest

from .edits import end_load, ids, loaded, place_hydrant, this_operation
from .network import add_node, add_pipe, raises_rule, scalar

HYDRANT = {"asset_status": "In Service", "diameter_mm": 100}


def test_a_hydrant_replaces_a_dead_end_junction_without_a_split(db: psycopg.Connection) -> None:
    loaded(db)
    tee, dead_end = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, tee, dead_end, (0, 0), (100, 0))
    end_load(db)

    change_set = place_hydrant(db, dead_end, 1, HYDRANT)

    [hydrant] = change_set["created"]["nodes"]
    assert change_set["feature"] == {"layer": "nodes", "id": hydrant["id"]}
    assert hydrant["properties"]["node_type"] == "Hydrant"
    assert hydrant["properties"]["asset_code"].startswith("HYD-")
    assert ids(change_set, "deleted", "nodes") == [dead_end]
    [updated] = change_set["updated"]["pipes"]
    assert updated["id"] == pipe
    assert updated["properties"]["end_node_id"] == hydrant["id"]
    assert change_set["created"]["pipes"] == []
    assert scalar(db, "SELECT round(length_m) FROM network.pipes WHERE id = %s", (pipe,)) == 100
    assert this_operation(db) == [("place-hydrant",)]


@pytest.mark.parametrize(("node_type", "pipes"), [("Junction", 2), ("Junction", 0), ("Valve", 1)])
def test_a_hydrant_on_anything_but_a_dead_end_junction_is_rejected(
    db: psycopg.Connection, node_type: str, pipes: int
) -> None:
    node = add_node(db, node_type, 0, 0)
    for i in range(pipes):
        add_pipe(db, node, add_node(db, "Junction", 100, 10 * i), (0, 0), (100, 10 * i))

    with raises_rule("HYDRANT_NOT_ON_DEAD_END"):
        place_hydrant(db, node, 1, HYDRANT)


def test_a_hydrant_on_a_junction_with_an_old_version_is_rejected(db: psycopg.Connection) -> None:
    tee, dead_end = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    add_pipe(db, tee, dead_end, (0, 0), (100, 0))
    db.execute("UPDATE network.nodes SET notes = 'edited' WHERE id = %s", (dead_end,))

    with raises_rule("STALE_VERSION"):
        place_hydrant(db, dead_end, 1, HYDRANT)
