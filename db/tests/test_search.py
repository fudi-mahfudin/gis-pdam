"""network.search(q, limit): one box over the 7 search keys (slices.md § S13, ui.md § Search).

Case-insensitive substring matching, exact code matches first, Customers of every status.
"""

from typing import Any

import psycopg
import pytest

from .network import add_customer, add_node, add_pipe


def search(db: psycopg.Connection, q: str, limit: int = 10) -> list[dict[str, Any]]:
    cursor = db.execute("SELECT * FROM network.search(%s, %s)", (q, limit))
    columns = [column.name for column in cursor.description or []]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def codes(rows: list[dict[str, Any]]) -> list[str]:
    return [row["code"] for row in rows]


@pytest.fixture
def pipe(db: psycopg.Connection) -> int:
    start, end = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    return add_pipe(db, start, end, (0, 0), (100, 0))


def test_a_nomor_sambungan_returns_that_customer_first(db: psycopg.Connection, pipe: int) -> None:
    add_customer(db, pipe, "KRW-03-000124")
    add_customer(db, pipe, "KRW-03-001230", legacy_code="krw-03-000123-old")
    wanted = add_customer(db, pipe, "KRW-03-000123")

    rows = search(db, "krw-03-000123")

    assert (rows[0]["layer"], rows[0]["id"]) == ("customers", wanted)
    assert codes(rows) == ["KRW-03-000123", "KRW-03-001230"]


def test_a_partial_name_returns_case_insensitive_substring_matches(
    db: psycopg.Connection, pipe: int
) -> None:
    add_customer(db, pipe, "KRW-03-000001", name="Budi Santoso")
    add_customer(db, pipe, "KRW-03-000002", name="SANTOSA Wijaya")
    add_customer(db, pipe, "KRW-03-000003", name="Dewi Lestari")

    rows = search(db, "santos")

    assert codes(rows) == ["KRW-03-000002", "KRW-03-000001"]
    assert [(row["matched"], row["matched_value"]) for row in rows] == [
        ("name", "SANTOSA Wijaya"),
        ("name", "Budi Santoso"),
    ]


def test_an_asset_code_part_finds_valves_by_prefix_and_substring(db: psycopg.Connection) -> None:
    add_node(db, "Valve", 0, 0, asset_code="VLV-000012")
    add_node(db, "Valve", 10, 0, asset_code="VLV-000100")
    add_node(db, "Valve", 20, 0, asset_code="VLV-000200")
    add_node(db, "Junction", 30, 0, asset_code="JNC-000100", legacy_code="old VLV-000105")

    prefix = search(db, "VLV-0001")
    substring = search(db, "lv-0001")

    assert [(row["code"], row["label"]) for row in prefix] == [
        ("VLV-000100", "Valve"),
        ("JNC-000100", "Junction"),
    ]
    assert codes(substring) == ["JNC-000100", "VLV-000100"]


@pytest.mark.parametrize("status", ["Active", "Temporarily Closed", "Disconnected"])
def test_customers_of_every_status_are_found(
    db: psycopg.Connection, pipe: int, status: str
) -> None:
    customer = add_customer(db, pipe, "KRW-04-000777", customer_status=status)

    assert [row["id"] for row in search(db, "KRW-04-000777")] == [customer]


def test_every_search_key_is_searched(db: psycopg.Connection, pipe: int) -> None:
    add_customer(
        db,
        pipe,
        "KRW-05-000001",
        legacy_code="LC-CUST-9",
        meter_serial="AM12345678",
        name="Siti Rahma",
        address="Jalan Imam Bonjol No. 5",
    )
    db.execute("UPDATE network.pipes SET legacy_code = 'LC-PIPE-9' WHERE id = %s", (pipe,))
    db.execute(
        "INSERT INTO network.zones (code, name, geom) VALUES ('ZN-77', 'Bonjol Raya', "
        "'SRID=32748;MULTIPOLYGON(((676000 9316000, 676100 9316000, 676100 9316100, "
        "676000 9316000)))')"
    )

    found = {
        q: [(row["layer"], row["matched"]) for row in search(db, q)]
        for q in ["krw-05-000001", "LC-", "am1234", "rahma", "imam bonjol", "ZN-77", "bonjol"]
    }

    assert found == {
        "krw-05-000001": [("customers", "nomor_sambungan")],
        "LC-": [("pipes", "legacy_code"), ("customers", "legacy_code")],
        "am1234": [("customers", "meter_serial")],
        "rahma": [("customers", "name")],
        "imam bonjol": [("customers", "address")],
        "ZN-77": [("zones", "zone_code")],
        "bonjol": [("zones", "zone_name"), ("customers", "address")],
    }


def test_a_whole_value_match_ranks_before_a_prefix_before_a_substring(
    db: psycopg.Connection, pipe: int
) -> None:
    add_customer(db, pipe, "KRW-06-000001", address="Gang Melati No. 3")
    add_customer(db, pipe, "KRW-06-000002", address="Melati Indah No. 9")
    add_customer(db, pipe, "KRW-06-000003", address="Melati")

    assert codes(search(db, "melati")) == ["KRW-06-000003", "KRW-06-000002", "KRW-06-000001"]


def test_wildcards_are_literal_and_the_limit_caps_the_rows(
    db: psycopg.Connection, pipe: int
) -> None:
    for i in range(5):
        add_customer(db, pipe, f"KRW-07-00000{i}", name=f"Ani {i}")
    add_customer(db, pipe, "KRW-07-000100", name="100% Jaya")

    assert codes(search(db, "%")) == ["KRW-07-000100"]
    assert codes(search(db, "_")) == []
    assert len(search(db, "ani", 3)) == 3
    assert search(db, "  ") == []


def test_a_result_carries_the_bbox_to_zoom_to(db: psycopg.Connection, pipe: int) -> None:
    add_customer(db, pipe, "KRW-08-000001")
    (customer,) = search(db, "KRW-08-000001")
    (pipe_row,) = [row for row in search(db, "PIP-") if row["id"] == pipe]

    west, south, east, north = customer["bbox"]
    assert (west, south) == (east, north)
    assert 106.5 < west < 106.7
    assert -6.3 < south < -6.1
    pw, ps, pe, pn = pipe_row["bbox"]
    assert pw < pe
    assert ps == pytest.approx(pn, abs=1e-4)


def test_on_karawaci_a_nomor_sambungan_comes_first(karawaci: psycopg.Connection) -> None:
    rows = search(karawaci, "KRW-03-000123")

    assert rows[0]["code"] == "KRW-03-000123"
    assert rows[0]["layer"] == "customers"


def test_on_karawaci_jalan_fills_the_500_row_cap(karawaci: psycopg.Connection) -> None:
    rows = search(karawaci, "jalan", 500)

    assert len(rows) == 500
    assert all("jalan" in str(row["matched_value"]).lower() for row in rows)


def test_the_search_results_rows_are_the_matches_best_first(
    db: psycopg.Connection, pipe: int
) -> None:
    add_customer(db, pipe, "KRW-03-001230", legacy_code="krw-03-000123-old")
    add_customer(db, pipe, "KRW-03-000123")

    rows = db.execute("SELECT network.search_rows(%s, 500)", ("krw-03-000123",)).fetchone()

    assert rows is not None
    assert codes(rows[0]) == ["KRW-03-000123", "KRW-03-001230"]
    assert set(rows[0][0]) == {
        "layer", "id", "code", "label", "matched", "matched_value", "bbox",
    }  # fmt: skip
