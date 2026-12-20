"""network.zones: common columns (docs/spec/schema.md § Common columns)."""

import psycopg
import pytest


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
