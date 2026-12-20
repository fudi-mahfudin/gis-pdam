"""Rule 9: coded-value domains, and Distribution Order for exactly the Distribution Pipes."""

from typing import Any

import psycopg
import pytest

from .network import add_node, add_pipe, raises_rule


def two_junctions(db: psycopg.Connection) -> tuple[int, int]:
    return add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)


@pytest.mark.parametrize(
    "attrs",
    [
        {"pipe_class": "Sewer"},
        {"material": "Bamboo"},
        {"nominal_diameter_mm": 99},
        {"asset_status": "Broken"},
        {"distribution_order": "Quaternary"},
        {"material": None},
    ],
)
def test_pipe_value_outside_its_domain_is_rejected(
    db: psycopg.Connection, attrs: dict[str, Any]
) -> None:
    a, b = two_junctions(db)

    with raises_rule("INVALID_VALUE"):
        add_pipe(db, a, b, (0, 0), (100, 0), **attrs)


@pytest.mark.parametrize(
    "attrs",
    [
        {"pipe_class": "Distribution", "distribution_order": None},
        {"pipe_class": "Transmission", "distribution_order": "Primary"},
        {"pipe_class": "Service", "distribution_order": "Pelayanan"},
    ],
)
def test_distribution_order_inconsistent_with_pipe_class_is_rejected(
    db: psycopg.Connection, attrs: dict[str, Any]
) -> None:
    a, b = two_junctions(db)

    with raises_rule("INVALID_VALUE"):
        add_pipe(db, a, b, (0, 0), (100, 0), **attrs)


def test_service_and_transmission_pipes_have_no_distribution_order(
    db: psycopg.Connection,
) -> None:
    a, b = two_junctions(db)
    add_pipe(db, a, b, (0, 0), (100, 0), pipe_class="Service", distribution_order=None)
    add_pipe(
        db, a, b, (0, 0), (50, 9), (100, 0), pipe_class="Transmission", distribution_order=None
    )


@pytest.mark.parametrize(
    ("node_type", "attrs"),
    [
        ("Manhole", {}),
        ("Junction", {"asset_status": "Removed"}),
        ("Valve", {"valve_kind": "Ball"}),
        ("Valve", {"normal_position": "Half"}),
        ("Valve", {"operable": None}),
        ("Reservoir", {"reservoir_type": "Underground"}),
        ("Junction", {"valve_kind": "Gate"}),
        ("Hydrant", {"capacity_m3": 500}),
    ],
)
def test_node_value_outside_its_domain_is_rejected(
    db: psycopg.Connection, node_type: str, attrs: dict[str, Any]
) -> None:
    with raises_rule("INVALID_VALUE"):
        add_node(db, node_type, 0, 0, **attrs)


def test_every_node_type_takes_its_own_attributes(db: psycopg.Connection) -> None:
    zone = db.execute(
        "INSERT INTO network.zones (code, name, geom) VALUES ('ZN-T', 'T',"
        " ST_Multi(ST_MakeEnvelope(0, 0, 10, 10, 32748))) RETURNING id"
    ).fetchone()
    assert zone is not None
    add_node(
        db,
        "Valve",
        0,
        0,
        valve_kind="Butterfly",
        normal_position="Closed",
        operable=False,
        diameter_mm=300,
    )
    add_node(db, "Hydrant", 0, 1, diameter_mm=75)
    add_node(db, "Bulk Meter", 0, 2, diameter_mm=150, serial="BM-1", metered_zone_id=zone[0])
    add_node(db, "Pump", 0, 3, capacity_lps=120, head_m=30)
    add_node(db, "Reservoir", 0, 4, capacity_m3=5000, reservoir_type="Ground")
    add_node(db, "Source", 0, 5, name="IPA Sitanala", capacity_lps=500)


def test_golongan_tarif_kelompok_outside_its_domain_is_rejected(db: psycopg.Connection) -> None:
    with raises_rule("INVALID_VALUE"):
        db.execute(
            "INSERT INTO network.golongan_tarif (code, name, kelompok) VALUES ('X', 'X', 'IV')"
        )
