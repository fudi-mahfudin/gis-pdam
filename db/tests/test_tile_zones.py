"""network.tile_zones(z, x, y): the Zones vector tile (docs/spec/architecture.md § Tiles)."""

import mapbox_vector_tile
import psycopg
import pytest

# z11 tile holding both fixture Zones (lon 106.600..106.630, lat -6.190..-6.175).
TILE_OVER_FIXTURE = (11, 1630, 1059)
# z11 tile in the North Atlantic, far from any Zone.
TILE_ELSEWHERE = (11, 0, 0)


def tile_zones(db: psycopg.Connection, z: int, x: int, y: int) -> bytes:
    row = db.execute("SELECT network.tile_zones(%s, %s, %s)", (z, x, y)).fetchone()
    assert row is not None
    return bytes(row[0])


@pytest.mark.usefixtures("fixture_zones")
def test_tile_over_the_fixture_is_a_valid_mvt_with_both_zones(db: psycopg.Connection) -> None:
    decoded = mapbox_vector_tile.decode(tile_zones(db, *TILE_OVER_FIXTURE))

    features = decoded["zones"]["features"]
    assert sorted(f["properties"]["code"] for f in features) == ["ZN-01", "ZN-02"]
    assert {f["geometry"]["type"] for f in features} <= {"Polygon", "MultiPolygon"}


@pytest.mark.usefixtures("fixture_zones")
def test_tile_carries_id_version_name_and_supply_zone(db: psycopg.Connection) -> None:
    decoded = mapbox_vector_tile.decode(tile_zones(db, *TILE_OVER_FIXTURE))

    zone = next(f for f in decoded["zones"]["features"] if f["properties"]["code"] == "ZN-01")
    assert isinstance(zone["id"], int)
    assert zone["properties"]["version"] == 1
    assert zone["properties"]["name"] == "Karawaci"
    assert zone["properties"]["supply_zone"] == "Zona 2"


@pytest.mark.usefixtures("fixture_zones")
def test_tile_elsewhere_is_empty(db: psycopg.Connection) -> None:
    assert tile_zones(db, *TILE_ELSEWHERE) == b""


def test_tile_zones_is_stable(db: psycopg.Connection) -> None:
    row = db.execute(
        "SELECT provolatile FROM pg_proc"
        " WHERE oid = 'network.tile_zones(integer, integer, integer)'::regprocedure"
    ).fetchone()
    assert row == ("s",)
