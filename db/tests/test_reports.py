"""The four reports, network.report_<name>(group_by, filters, zone_id) (slices.md § S15).

Each returns one JSON document: the group-by `columns` and measures, the `rows`, the `total`
row and the `filters` that applied (docs/spec/ui.md § Reports).
"""

from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb

from .network import add_customer, raises_rule, scalar

pytestmark = pytest.mark.usefixtures("fixture_network")


def report(
    db: psycopg.Connection,
    name: str,
    group_by: list[str],
    filters: Any = None,
    zone_id: int | None = None,
) -> dict[str, Any]:
    row = db.execute(
        f"SELECT network.report_{name}(%s, %s, %s)",
        (group_by, Jsonb({} if filters is None else filters), zone_id),
    ).fetchone()
    assert row is not None
    result: dict[str, Any] = row[0]
    return result


def zone_id(db: psycopg.Connection, code: str) -> int:
    return int(scalar(db, "SELECT id FROM network.zones WHERE code = %s", (code,)))


def test_pipe_length_by_material_sums_to_the_total_network_km(db: psycopg.Connection) -> None:
    network_km = scalar(db, "SELECT sum(length_m) / 1000 FROM network.pipes")

    result = report(db, "pipe_length", ["material"])

    by_material = {row["material"]: row["length_km"] for row in result["rows"]}
    assert set(by_material) == {"DCIP", "PVC"}
    # The fixture: SRC-RSV (100 m) and RSV-J1 (100 m) are DCIP, the rest (500 m) PVC.
    assert by_material["DCIP"] == pytest.approx(0.2)
    assert by_material["PVC"] == pytest.approx(0.5)
    assert sum(by_material.values()) == pytest.approx(network_km)
    assert result["total"]["length_km"] == pytest.approx(network_km)
    assert result["columns"] == ["material", "length_km"]


def test_pipe_length_by_material_and_installation_decade(db: psycopg.Connection) -> None:
    db.execute("UPDATE network.pipes SET installation_year = 1987 WHERE material = 'DCIP'")

    result = report(db, "pipe_length", ["material", "installation_decade"])

    assert result["columns"] == ["material", "installation_decade", "length_km"]
    assert [
        (row["material"], row["installation_decade"], round(row["length_km"], 3))
        for row in result["rows"]
    ] == [("DCIP", 1980, 0.2), ("PVC", 2000, 0.5)]


def test_a_pipe_filter_and_a_zone_scope_narrow_pipe_length(db: psycopg.Connection) -> None:
    filters = {"pipes": {"pipe_class": ["Distribution"]}, "customers": {}}

    result = report(db, "pipe_length", ["zone"], filters, zone_id(db, "ZN-01"))

    # SRC-RSV is the one Transmission Pipe; the whole fixture lies in ZN-01.
    assert result["rows"] == [{"zone": "ZN-01", "length_km": pytest.approx(0.6)}]
    assert result["filters"] == {"pipes": {"pipe_class": ["Distribution"]}}
    assert report(db, "pipe_length", ["zone"], {}, zone_id(db, "ZN-02"))["rows"] == []


@pytest.mark.parametrize(
    ("name", "group_by"),
    [
        ("pipe_length", []),
        ("pipe_length", ["material", "zone", "asset_status"]),
        ("pipe_length", ["material", "material"]),
        ("pipe_length", ["customer_status"]),
        ("pipe_length", ["material; DROP TABLE network.pipes"]),
        ("customer_count", ["material"]),
        ("zone_summary", ["zone"]),
    ],
)
def test_a_group_by_the_report_does_not_offer_is_invalid_group_by(
    db: psycopg.Connection, name: str, group_by: list[str]
) -> None:
    with raises_rule("INVALID_GROUP_BY"):
        report(db, name, group_by)


@pytest.mark.parametrize(
    "filters",
    [["pipes"], {"roads": {}}, {"pipes": {"colour": ["red"]}}, {"customers": {"zone": "ZN-01"}}],
)
def test_malformed_report_filters_are_invalid_filter(db: psycopg.Connection, filters: Any) -> None:
    with raises_rule("INVALID_FILTER"):
        report(db, "pipe_length", ["material"], filters)


def pipe_id(db: psycopg.Connection, legacy_code: str) -> int:
    return int(scalar(db, "SELECT id FROM network.pipes WHERE legacy_code = %s", (legacy_code,)))


@pytest.fixture
def customers(db: psycopg.Connection, fixture_network: None) -> None:
    """Besides KRW-01-000001 (Active, R2): two more at its meter, with no Golongan Tarif."""
    first = scalar(db, "SELECT geom FROM network.customers WHERE nomor_sambungan = 'KRW-01-000001'")
    dead_end = pipe_id(db, "FIX-P-J3-J5")
    add_customer(db, dead_end, "KRW-01-000002", geom=first, customer_status="Disconnected")
    add_customer(db, dead_end, "KRW-01-000003", geom=first, customer_status="Active")


@pytest.mark.usefixtures("customers")
def test_a_customer_filter_changes_customer_count(db: psycopg.Connection) -> None:
    unfiltered = report(db, "customer_count", ["customer_status"])
    filters = {"customers": {"golongan_tarif": ["R2"]}}
    filtered = report(db, "customer_count", ["customer_status"], filters)

    assert unfiltered["columns"] == ["customer_status", "count"]
    assert unfiltered["rows"] == [
        {"customer_status": "Active", "count": 2},
        {"customer_status": "Disconnected", "count": 1},
    ]
    assert unfiltered["total"] == {"count": 3}
    assert filtered["rows"] == [{"customer_status": "Active", "count": 1}]
    assert filtered["total"] == {"count": 1}
    assert filtered["filters"] == filters


@pytest.mark.usefixtures("customers")
def test_customer_count_by_zone_and_golongan_tarif(db: psycopg.Connection) -> None:
    result = report(db, "customer_count", ["zone", "golongan_tarif"])

    # A Customer without a Golongan Tarif has no value for it: null, not left out.
    assert result["rows"] == [
        {"zone": "ZN-01", "golongan_tarif": "R2", "count": 1},
        {"zone": "ZN-01", "golongan_tarif": None, "count": 2},
    ]


def test_asset_count_counts_nodes_per_type(db: psycopg.Connection) -> None:
    result = report(db, "asset_count", [])

    assert result["columns"] == ["node_type", "count"]
    assert result["rows"] == [
        {"node_type": "Junction", "count": 5},
        {"node_type": "Reservoir", "count": 1},
        {"node_type": "Source", "count": 1},
        {"node_type": "Valve", "count": 1},
    ]
    assert result["total"] == {"count": 8}


def test_asset_count_by_operable_applies_each_node_types_filter(db: psycopg.Connection) -> None:
    filters = {"valves": {"operable": [False]}, "junctions": {"zone": ["ZN-02"]}}

    result = report(db, "asset_count", ["operable"], filters)

    # The one Valve is operable and every Junction lies in ZN-01: both are filtered out.
    assert result["rows"] == [
        {"node_type": "Reservoir", "operable": None, "count": 1},
        {"node_type": "Source", "operable": None, "count": 1},
    ]
    assert result["filters"] == filters


ZONE_SUMMARY_COLUMNS = [
    "zone",
    "zone_name",
    "supply_zone",
    "pipe_km",
    "customers_active",
    "customers_temporarily_closed",
    "customers_disconnected",
    "valves",
    "inoperable_valves",
    "bulk_meters",
]


@pytest.mark.usefixtures("customers")
def test_zone_summary_has_one_row_per_zone_with_the_documented_columns(
    db: psycopg.Connection,
) -> None:
    result = report(db, "zone_summary", [])

    assert result["columns"] == ZONE_SUMMARY_COLUMNS
    zn01, zn02 = result["rows"]
    assert zn01 == {
        "zone": "ZN-01",
        "zone_name": "Karawaci",
        "supply_zone": "Zona 2",
        "pipe_km": pytest.approx(0.7),
        "customers_active": 2,
        "customers_temporarily_closed": 0,
        "customers_disconnected": 1,
        "valves": 1,
        "inoperable_valves": 0,
        "bulk_meters": 0,
    }
    assert zn02["zone"] == "ZN-02"
    assert zn02["pipe_km"] == 0
    assert result["total"]["pipe_km"] == pytest.approx(0.7)
    assert result["total"]["customers_active"] == 2


def test_zone_summary_for_one_zone_applies_the_filters(db: psycopg.Connection) -> None:
    db.execute("UPDATE network.nodes SET operable = false WHERE node_type = 'Valve'")
    filters = {"pipes": {"material": ["DCIP"]}, "customers": {"customer_status": ["Disconnected"]}}

    result = report(db, "zone_summary", [], filters, zone_id(db, "ZN-01"))

    (zn01,) = result["rows"]
    assert zn01["pipe_km"] == pytest.approx(0.2)
    assert zn01["customers_active"] == 0
    assert (zn01["valves"], zn01["inoperable_valves"]) == (1, 1)
    assert result["filters"] == filters


def test_report_options_list_each_report_with_its_group_bys(db: psycopg.Connection) -> None:
    options = scalar(db, "SELECT network.report_options()")

    assert [o["name"] for o in options] == [
        "pipe_length",
        "customer_count",
        "asset_count",
        "zone_summary",
    ]
    customer_count = options[1]
    assert customer_count == {
        "name": "customer_count",
        "group_by": ["zone", "customer_status", "golongan_tarif", "kelompok", "meter_size"],
        "min_group_by": 1,
        "max_group_by": 2,
        "filter_layers": ["customers"],
    }
