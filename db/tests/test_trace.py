"""network.trace(layer, id, direction): Upstream and Downstream (schema.md § Analysis semantics).

Expected answers are read off the drawing in db/fixtures/isolation.sql.
"""

from typing import Any

import psycopg
import pytest

from .network import raises_rule, scalar
from .test_isolation import legacy, node, pipe

pytestmark = pytest.mark.usefixtures("fixture_isolation")


def trace(db: psycopg.Connection, layer: str, name: str, direction: str) -> dict[str, Any]:
    feature_id = pipe(db, name) if layer == "pipes" else node(db, name)
    result: dict[str, Any] = scalar(
        db, "SELECT network.trace(%s, %s, %s)", (layer, feature_id, direction)
    )
    return result


def pipes(db: psycopg.Connection, result: dict[str, Any]) -> set[str]:
    return legacy(db, "pipes", [p["id"] for p in result["pipes"]])


def test_downstream_of_a_pipe_in_a_loop_is_empty(db: psycopg.Connection) -> None:
    # J2 is still fed round the loop through V5, V4, V3 and V2.
    assert pipes(db, trace(db, "pipes", "V1-J2", "downstream")) == set()


def test_downstream_of_the_only_pipe_into_a_dead_end_branch_is_the_whole_branch(
    db: psycopg.Connection,
) -> None:
    result = trace(db, "pipes", "J2-J6", "downstream")

    # The Planned J8-J1 and Abandoned J8-J3 carry nothing, so J2-J6 is the branch's only feed.
    assert pipes(db, result) == {"J6-V6", "V6-J7", "J7-V7", "V7-J8"}
    assert legacy(db, "nodes", [n["id"] for n in result["nodes"]]) == {"J6", "V6", "J7", "V7", "J8"}


def test_upstream_of_a_customers_pipe_starts_at_the_source_and_passes_the_reservoir(
    db: psycopg.Connection,
) -> None:
    result = trace(db, "pipes", "V7-J8", "upstream")  # C4's Pipe

    path = [n["id"] for n in result["nodes"]]
    assert path[0] == node(db, "SRC")
    assert path[1] == node(db, "RSV")
    assert path[-1] == node(db, "J8")
    # The shortest way round the loop is straight along J1-V1-J2, not round through V5.
    assert pipes(db, result) == {
        "SRC-RSV",
        "RSV-V0",
        "V0-J1",
        "J1-V1",
        "V1-J2",
        "J2-J6",
        "J6-V6",
        "V6-J7",
        "J7-V7",
        "V7-J8",
    }


def test_downstream_of_a_node_is_what_it_cuts_off(db: psycopg.Connection) -> None:
    result = trace(db, "nodes", "J6", "downstream")

    # J2-J6 is still fed from J2; everything past J6 is not.
    assert pipes(db, result) == {"J6-V6", "V6-J7", "J7-V7", "V7-J8"}
    assert legacy(db, "nodes", [n["id"] for n in result["nodes"]]) == {"V6", "J7", "V7", "J8"}


def test_downstream_of_the_reservoir_is_the_whole_network_past_it(db: psycopg.Connection) -> None:
    supplied = {
        str(code).removeprefix("ISO-P-")
        for (code,) in db.execute(
            "SELECT legacy_code FROM network.pipes WHERE legacy_code LIKE 'ISO-P-%'"
            " AND asset_status = 'In Service'"
        ).fetchall()
    }
    # V8-J9 is behind the normally closed V8: it had no supply to lose.
    lost = supplied - {"SRC-RSV", "V8-J9"}

    assert pipes(db, trace(db, "nodes", "RSV", "downstream")) == lost


def test_upstream_of_a_valve_ends_at_the_valve(db: psycopg.Connection) -> None:
    result = trace(db, "nodes", "V6", "upstream")

    assert pipes(db, result) == {"SRC-RSV", "RSV-V0", "V0-J1", "J1-V1", "V1-J2", "J2-J6", "J6-V6"}
    assert result["nodes"][-1]["id"] == node(db, "V6")


def test_upstream_of_the_pipe_leaving_the_source(db: psycopg.Connection) -> None:
    result = trace(db, "pipes", "SRC-RSV", "upstream")

    assert pipes(db, result) == {"SRC-RSV"}
    assert [n["id"] for n in result["nodes"]] == [node(db, "SRC"), node(db, "RSV")]


def test_a_feature_out_of_service_traces_nothing(db: psycopg.Connection) -> None:
    db.execute("UPDATE network.nodes SET asset_status = 'Planned' WHERE legacy_code = 'ISO-J6'")

    for layer, name in (("pipes", "J8-J3"), ("nodes", "J6")):
        for direction in ("upstream", "downstream"):
            result = trace(db, layer, name, direction)
            assert (result["pipes"], result["nodes"]) == ([], []), (layer, name, direction)


def test_a_pipe_behind_a_normally_closed_valve_has_no_upstream_and_no_downstream(
    db: psycopg.Connection,
) -> None:
    for direction in ("upstream", "downstream"):
        assert trace(db, "pipes", "V8-J9", direction)["pipes"] == []


def test_downstream_of_the_source_is_everything_it_feeds(db: psycopg.Connection) -> None:
    result = trace(db, "nodes", "SRC", "downstream")

    assert "SRC-RSV" in pipes(db, result)
    assert "V7-J8" in pipes(db, result)
    assert "V8-J9" not in pipes(db, result)


def test_the_result_names_the_feature_and_the_direction(db: psycopg.Connection) -> None:
    result = trace(db, "nodes", "J6", "upstream")

    assert result["feature"] == {"layer": "nodes", "id": node(db, "J6")}
    assert result["direction"] == "upstream"
    assert {"asset_code", "node_type", "lon", "lat"} <= result["nodes"][0].keys()
    assert result["nodes"][0]["node_type"] == "Source"


def test_an_unknown_feature_is_feature_not_found(db: psycopg.Connection) -> None:
    for layer in ("pipes", "nodes"):
        with raises_rule("FEATURE_NOT_FOUND"):
            db.execute("SELECT network.trace(%s, -1, 'upstream')", (layer,))
        db.rollback()
