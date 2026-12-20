"""The editor's GeoJSON for the snapping index (`network.edit_features`, S7)."""

from typing import Any

import psycopg

from .network import add_customer, add_node, add_pipe, point, scalar


def features(db: psycopg.Connection, layer: str, bbox: tuple[float, ...]) -> list[dict[str, Any]]:
    collection = scalar(db, "SELECT network.edit_features(%s, %s, %s, %s, %s)", (layer, *bbox))
    assert collection["type"] == "FeatureCollection"
    found: list[dict[str, Any]] = collection["features"]
    return found


def lon_lat_bbox(
    db: psycopg.Connection, x0: float, y0: float, x1: float, y1: float
) -> tuple[float, ...]:
    """The lon/lat bbox of a box given in metres from the test origin."""
    row = db.execute(
        "SELECT ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b) FROM ST_Transform("
        "ST_MakeEnvelope(676000 + %s, 9316000 + %s, 676000 + %s, 9316000 + %s, 32748), 4326) AS b",
        (x0, y0, x1, y1),
    ).fetchone()
    assert row is not None
    return tuple(float(v) for v in row)


def test_nodes_with_their_most_pipes_are_full(db: psycopg.Connection) -> None:
    valve, hydrant = add_node(db, "Valve", 0, 0), add_node(db, "Hydrant", 100, 0)
    west, east = add_node(db, "Junction", -50, 0), add_node(db, "Junction", 50, 0)
    add_pipe(db, west, valve, (-50, 0), (0, 0))
    add_pipe(db, valve, east, (0, 0), (50, 0))
    add_pipe(db, east, hydrant, (50, 0), (100, 0))

    found = features(db, "nodes", lon_lat_bbox(db, -60, -10, 110, 10))

    full = {f["id"]: f["properties"]["full"] for f in found}
    assert full == {valve: True, hydrant: True, west: False, east: False}


def test_only_features_in_the_bbox_are_returned(db: psycopg.Connection) -> None:
    a, b, c = (
        add_node(db, "Junction", 0, 0),
        add_node(db, "Junction", 50, 0),
        add_node(db, "Junction", 5000, 0),
    )
    near = add_pipe(db, a, b, (0, 0), (50, 0))
    add_pipe(db, b, c, (50, 0), (5000, 0))

    found = features(db, "pipes", lon_lat_bbox(db, -10, -10, 40, 10))

    assert [f["id"] for f in found] == [near]
    assert found[0]["geometry"]["type"] == "LineString"
    assert found[0]["properties"]["version"] == 1


def test_customers_in_the_bbox_carry_their_pipe(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    pipe = add_pipe(db, a, b, (0, 0), (100, 0))
    inside = add_customer(db, pipe, "KRW-01-000001", geom=point(20, 5))
    add_customer(db, pipe, "KRW-01-000002", geom=point(90, 5))

    found = features(db, "customers", lon_lat_bbox(db, 0, 0, 40, 10))

    assert [(f["id"], f["properties"]["pipe_id"]) for f in found] == [(inside, pipe)]
