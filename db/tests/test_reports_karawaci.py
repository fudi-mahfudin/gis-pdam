"""On Karawaci, the Zone Summary counts every feature in its derived Zone: the Zone
network.pipe_zone_id() / network.point_zone_id() give it (schema.md § Relationships), the
reference here, one call per feature. S17 computes the report set-based for speed at city
scale; the answer must not change."""

from typing import Any

import psycopg
import pytest

ZONE_OF_PIPES = """
    SELECT zn.code, sum(p.length_m) / 1000
    FROM network.pipes AS p
    INNER JOIN network.zones AS zn ON zn.id = network.pipe_zone_id(p.geom)
    WHERE p.material = ANY(%(materials)s)
    GROUP BY zn.code
"""
ZONE_OF_CUSTOMERS = """
    SELECT zn.code, c.customer_status, count(*)
    FROM network.customers AS c
    INNER JOIN network.zones AS zn ON zn.id = network.point_zone_id(c.geom)
    WHERE c.customer_status = ANY(%(statuses)s)
    GROUP BY zn.code, c.customer_status
"""
ZONE_OF_NODES = """
    SELECT zn.code, n.node_type, count(*), count(*) FILTER (WHERE NOT n.operable)
    FROM network.nodes AS n
    INNER JOIN network.zones AS zn ON zn.id = network.point_zone_id(n.geom)
    WHERE n.node_type IN ('Valve', 'Bulk Meter')
    GROUP BY zn.code, n.node_type
"""
STATUS_COLUMN = {
    "Active": "customers_active",
    "Temporarily Closed": "customers_temporarily_closed",
    "Disconnected": "customers_disconnected",
}
MEASURES = [
    "pipe_km",
    "customers_active",
    "customers_temporarily_closed",
    "customers_disconnected",
    "valves",
    "inoperable_valves",
    "bulk_meters",
]


def reference(db: psycopg.Connection, materials: list[str], statuses: list[str]) -> dict[str, Any]:
    """Zone code → the measures, from one derived-Zone call per feature."""
    codes = [str(r[0]) for r in db.execute("SELECT code FROM network.zones").fetchall()]
    rows: dict[str, dict[str, Any]] = {c: dict.fromkeys(MEASURES, 0) for c in codes}
    args = {"materials": materials, "statuses": statuses}
    for code, km in db.execute(ZONE_OF_PIPES, args).fetchall():
        rows[code]["pipe_km"] = float(km)
    for code, status, n in db.execute(ZONE_OF_CUSTOMERS, args).fetchall():
        rows[code][STATUS_COLUMN[status]] = n
    for code, node_type, n, inoperable in db.execute(ZONE_OF_NODES).fetchall():
        if node_type == "Valve":
            rows[code]["valves"], rows[code]["inoperable_valves"] = n, inoperable
        else:
            rows[code]["bulk_meters"] = n
    return rows


def zone_summary(db: psycopg.Connection, filters: str, zone: str | None) -> dict[str, Any]:
    row = db.execute(
        "SELECT network.report_zone_summary(NULL, %s::jsonb, "
        "(SELECT id FROM network.zones WHERE code = %s))",
        [filters, zone],
    ).fetchone()
    assert row is not None
    return {r["zone"]: {m: r[m] for m in MEASURES} for r in row[0]["rows"]}


def assert_same(got: dict[str, Any], expected: dict[str, Any]) -> None:
    assert got.keys() == expected.keys()
    for code, measures in expected.items():
        assert got[code] == pytest.approx(measures), code


def test_the_whole_network_summary_counts_each_feature_in_its_derived_zone(
    karawaci: psycopg.Connection,
) -> None:
    materials = [str(m) for (m,) in karawaci.execute("SELECT DISTINCT material FROM network.pipes")]
    expected = reference(karawaci, materials, list(STATUS_COLUMN))

    assert_same(zone_summary(karawaci, "{}", None), expected)


def test_a_filtered_summary_of_one_zone_counts_the_same_as_its_reference_row(
    karawaci: psycopg.Connection,
) -> None:
    filters = '{"pipes": {"material": ["PVC"]}, "customers": {"customer_status": ["Active"]}}'
    expected = reference(karawaci, ["PVC"], ["Active"])

    got = zone_summary(karawaci, filters, "ZN-05")

    assert_same(got, {"ZN-05": expected["ZN-05"]})
