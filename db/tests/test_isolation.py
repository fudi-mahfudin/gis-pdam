"""network.isolate(pipe_id, failed_valve_ids): Valve Isolation (schema.md § Analysis semantics).

Expected answers are read off the drawing in db/fixtures/isolation.sql.
"""

from typing import Any

import psycopg
import pytest
from psycopg import sql

from .network import raises_rule, scalar

pytestmark = pytest.mark.usefixtures("fixture_isolation")


def node(db: psycopg.Connection, code: str) -> int:
    return int(scalar(db, "SELECT id FROM network.nodes WHERE legacy_code = %s", (f"ISO-{code}",)))


def pipe(db: psycopg.Connection, name: str) -> int:
    query = "SELECT id FROM network.pipes WHERE legacy_code = %s"
    return int(scalar(db, query, (f"ISO-P-{name}",)))


def isolate(db: psycopg.Connection, broken: str, failed: tuple[str, ...] = ()) -> dict[str, Any]:
    failed_ids = [node(db, code) for code in failed]
    result: dict[str, Any] = scalar(
        db, "SELECT network.isolate(%s, %s)", (pipe(db, broken), failed_ids)
    )
    return result


def legacy(db: psycopg.Connection, table: str, ids: list[int]) -> set[str]:
    query = sql.SQL("SELECT legacy_code FROM network.{} WHERE id = ANY(%s)").format(
        sql.Identifier(table)
    )
    rows = db.execute(query, (ids,)).fetchall()
    return {str(row[0]).removeprefix("ISO-").removeprefix("P-") for row in rows}


def answer(db: psycopg.Connection, result: dict[str, Any]) -> dict[str, set[str]]:
    """The result as fixture names: Valves, isolated and unsupplied Pipes, Customers."""
    return {
        "valves": legacy(db, "nodes", [v["id"] for v in result["valves"]]),
        "isolated_pipes": legacy(db, "pipes", [p["id"] for p in result["isolated_pipes"]]),
        "unsupplied_pipes": legacy(db, "pipes", [p["id"] for p in result["unsupplied_pipes"]]),
        "customers": legacy(db, "customers", [c["id"] for c in result["customers"]]),
    }


def test_a_break_in_the_loop_closes_its_bounding_valves_and_cuts_the_dead_end_branch(
    db: psycopg.Connection,
) -> None:
    result = answer(db, isolate(db, "V1-J2"))

    assert result["valves"] == {"V1", "V2", "V6"}
    assert result["isolated_pipes"] == {"V1-J2", "J2-V2", "J2-J6", "J6-V6"}
    # V7 is inoperable, so the whole branch beyond V6 loses supply; the rest of the loop is
    # still fed round through V5, V4 and V3.
    assert result["unsupplied_pipes"] == {"V6-J7", "J7-V7", "V7-J8"}


def test_an_inoperable_bounding_valve_is_passed_over_and_the_segment_grows(
    db: psycopg.Connection,
) -> None:
    db.execute("UPDATE network.nodes SET operable = true WHERE legacy_code = 'ISO-V7'")
    assert answer(db, isolate(db, "V6-J7"))["valves"] == {"V6", "V7"}

    db.execute("UPDATE network.nodes SET operable = false WHERE legacy_code = 'ISO-V7'")
    result = answer(db, isolate(db, "V6-J7"))

    assert result["valves"] == {"V6"}
    assert result["isolated_pipes"] == {"V6-J7", "J7-V7", "V7-J8"}
    assert result["unsupplied_pipes"] == set()


def test_marking_an_operable_valve_failed_is_the_same_as_making_it_inoperable(
    db: psycopg.Connection,
) -> None:
    failed = isolate(db, "V1-J2", failed=("V6",))
    db.execute("UPDATE network.nodes SET operable = false WHERE legacy_code = 'ISO-V6'")
    inoperable = isolate(db, "V1-J2")

    assert answer(db, failed) == answer(db, inoperable)
    assert answer(db, failed)["valves"] == {"V1", "V2"}
    assert answer(db, failed)["isolated_pipes"] == {
        "V1-J2",
        "J2-V2",
        "J2-J6",
        "J6-V6",
        "V6-J7",
        "J7-V7",
        "V7-J8",
    }
    assert [v["asset_code"] for v in failed["failed_valves"]] == [
        scalar(db, "SELECT asset_code FROM network.nodes WHERE legacy_code = 'ISO-V6'")
    ]


def test_a_normally_closed_valve_is_never_closed_and_what_it_cuts_off_never_loses_supply(
    db: psycopg.Connection,
) -> None:
    result = answer(db, isolate(db, "V4-J5"))

    assert result["valves"] == {"V4", "V5"}
    assert result["isolated_pipes"] == {"V4-J5", "J5-V5", "J5-V8"}
    # V8-J9 behind the normally closed V8 had no supply to lose, so neither it nor C5 is listed.
    assert result["unsupplied_pipes"] == set()
    assert result["customers"] == set()


def test_supply_comes_from_the_source_alone_and_a_reservoir_only_passes_it_on(
    db: psycopg.Connection,
) -> None:
    result = answer(db, isolate(db, "SRC-RSV"))

    assert result["valves"] == {"V0"}
    assert result["isolated_pipes"] == {"SRC-RSV", "RSV-V0"}
    assert "V0-J1" in result["unsupplied_pipes"]
    assert "V8-J9" not in result["unsupplied_pipes"]
    assert result["customers"] == {"C1", "C2", "C4"}


def test_disconnected_customers_are_never_affected(db: psycopg.Connection) -> None:
    result = isolate(db, "V1-J2")

    assert answer(db, result)["customers"] == {"C1", "C2", "C4"}
    c1 = next(c for c in result["customers"] if c["nomor_sambungan"] == "ISO-C1")
    assert c1["customer_status"] == "Active"
    assert c1["pipe"]["id"] == pipe(db, "V1-J2")
    assert c1["name"] == "Pelanggan C1"


def test_planned_and_abandoned_pipes_never_carry_supply(db: psycopg.Connection) -> None:
    # J8-J1 (Planned) and J8-J3 (Abandoned) would feed the branch past V6 round the break.
    assert answer(db, isolate(db, "V1-J2"))["unsupplied_pipes"] == {"V6-J7", "J7-V7", "V7-J8"}
    db.execute(
        "UPDATE network.pipes SET asset_status = 'In Service' WHERE legacy_code = 'ISO-P-J8-J1'"
    )
    assert answer(db, isolate(db, "V1-J2"))["unsupplied_pipes"] == set()


def test_a_break_on_a_pipe_out_of_service_isolates_nothing(db: psycopg.Connection) -> None:
    result = answer(db, isolate(db, "J8-J3"))

    assert result == {k: set() for k in result}


def test_a_valve_out_of_service_conducts_nothing(db: psycopg.Connection) -> None:
    db.execute("UPDATE network.nodes SET asset_status = 'Planned' WHERE legacy_code = 'ISO-V6'")
    result = answer(db, isolate(db, "V1-J2"))

    assert result["valves"] == {"V1", "V2"}
    assert result["isolated_pipes"] == {"V1-J2", "J2-V2", "J2-J6", "J6-V6"}
    assert result["unsupplied_pipes"] == set()


def test_an_unknown_pipe_is_feature_not_found(db: psycopg.Connection) -> None:
    with raises_rule("FEATURE_NOT_FOUND"):
        db.execute("SELECT network.isolate(-1, '{}')")


def test_pipes_carry_what_the_pipes_tab_shows(db: psycopg.Connection) -> None:
    result = isolate(db, "V1-J2")
    broken = next(p for p in result["isolated_pipes"] if p["id"] == pipe(db, "V1-J2"))

    assert broken["pipe_class"] == "Distribution"
    assert (broken["nominal_diameter_mm"], broken["material"]) == (100, "PVC")
    assert broken["customer_count"] == 3
    west, south, east, north = broken["bbox"]
    assert west < east
    assert south == pytest.approx(north, abs=1e-5)


def test_a_second_isolation_in_the_same_transaction_sees_an_edit_made_in_between(
    db: psycopg.Connection,
) -> None:
    # S17 builds the graph once per call into a temporary table: it must not be stale.
    assert "V6" in answer(db, isolate(db, "V1-J2"))["valves"]
    db.execute("UPDATE network.nodes SET operable = false WHERE id = %s", (node(db, "V6"),))

    assert "V6" not in answer(db, isolate(db, "V1-J2"))["valves"]
