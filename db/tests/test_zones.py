"""network.zones: common columns (docs/spec/schema.md § Common columns)."""

import psycopg
import pytest

from .network import raises_rule


@pytest.mark.usefixtures("fixture_zones")
def test_update_bumps_version(db: psycopg.Connection) -> None:
    row = db.execute(
        "UPDATE network.zones SET name = 'Karawaci Baru' WHERE code = 'ZN-01' RETURNING version"
    ).fetchone()
    assert row == (2,)


def test_new_zone_starts_at_version_1(db: psycopg.Connection) -> None:
    row = db.execute(
        """
        INSERT INTO network.zones (code, name, supply_zone, geom)
        VALUES ('ZN-99', 'Test', 'Zona 2',
                ST_Multi(ST_GeomFromText('POLYGON((0 0, 0 10, 10 10, 10 0, 0 0))', 32748)))
        RETURNING version
        """
    ).fetchone()
    assert row == (1,)


def add_zone(db: psycopg.Connection, code: str, xmin: float, xmax: float) -> None:
    db.execute(
        "INSERT INTO network.zones (code, name, geom) VALUES (%s, %s,"
        " ST_Multi(ST_MakeEnvelope(%s, 9316000, %s, 9317000, 32748)))",
        (code, code, xmin, xmax),
    )


def test_overlapping_zones_are_rejected(db: psycopg.Connection) -> None:
    add_zone(db, "ZN-A", 676000, 677000)

    with raises_rule("ZONE_OVERLAP"):
        add_zone(db, "ZN-B", 676900, 678000)


def test_zone_inside_another_is_rejected(db: psycopg.Connection) -> None:
    add_zone(db, "ZN-A", 676000, 677000)

    with raises_rule("ZONE_OVERLAP"):
        add_zone(db, "ZN-B", 676200, 676800)


def test_moving_a_zone_onto_another_is_rejected(db: psycopg.Connection) -> None:
    add_zone(db, "ZN-A", 676000, 677000)
    add_zone(db, "ZN-B", 678000, 679000)

    with raises_rule("ZONE_OVERLAP"):
        db.execute(
            "UPDATE network.zones SET geom = ST_Translate(geom, -1500, 0) WHERE code = 'ZN-B'"
        )


def test_adjoining_zones_are_allowed(db: psycopg.Connection) -> None:
    add_zone(db, "ZN-A", 676000, 677000)
    add_zone(db, "ZN-B", 677000, 678000)


@pytest.mark.usefixtures("fixture_zones")
def test_the_zone_fixture_can_be_loaded_twice(
    db: psycopg.Connection, fixture_zones_sql: str
) -> None:
    db.execute(fixture_zones_sql.encode())
    rows = db.execute("SELECT code, version FROM network.zones ORDER BY code").fetchall()
    assert rows == [("ZN-01", 1), ("ZN-02", 1)]
