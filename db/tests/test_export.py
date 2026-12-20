"""network.export_features(): what the header Export writes per layer (slices.md § S16).

Built on network.<layer>_filtered(), scoped to the whole network or a lon/lat extent, and
capped per layer with EXPORT_TOO_LARGE.
"""

from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb

from .network import ORIGIN, add_customer, add_node, add_pipe, point, raises_rule, scalar

CAP = 1000


def exported(
    db: psycopg.Connection,
    layer: str,
    spec: Any,
    bbox: list[float] | None = None,
    cap: int = CAP,
) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT properties, geometry FROM network.export_features(%s, %s, %s, %s)",
        (layer, Jsonb(spec), bbox, cap),
    ).fetchall()
    return [{**properties, "_geometry": geometry} for properties, geometry in rows]


def lon_lat(db: psycopg.Connection, x: float, y: float) -> tuple[float, float]:
    row = db.execute(
        "SELECT st_x(g), st_y(g) FROM st_transform(st_setsrid(st_makepoint(%s, %s), 32748),"
        " 4326) AS g",
        (ORIGIN[0] + x, ORIGIN[1] + y),
    ).fetchone()
    assert row is not None
    return float(row[0]), float(row[1])


@pytest.fixture
def three_pipes(db: psycopg.Connection) -> dict[str, int]:
    """West (x 0) and middle (x 100) ACP Pipes and an east (x 1000) one; the middle one PVC."""
    ids = {}
    for name, x, material in (("west", 0, "ACP"), ("middle", 100, "PVC"), ("east", 1000, "ACP")):
        start, end = add_node(db, "Junction", x, 0), add_node(db, "Junction", x, 10)
        ids[name] = add_pipe(db, start, end, (x, 0), (x, 10), material=material)
    return ids


def test_pipes_in_an_extent_with_a_material_filter(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    west, _ = lon_lat(db, -50, -50)
    east, _ = lon_lat(db, 500, 50)
    _, south = lon_lat(db, 0, -50)
    _, north = lon_lat(db, 0, 50)

    rows = exported(db, "pipes", {"material": ["ACP"]}, [west, south, east, north])

    assert [row["id"] for row in rows] == [three_pipes["west"]]


def test_the_whole_network_without_a_filter(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    assert {row["id"] for row in exported(db, "pipes", {})} == set(three_pipes.values())


def test_more_features_than_the_cap_is_export_too_large(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    assert len(exported(db, "pipes", {}, cap=3)) == 3

    with raises_rule("EXPORT_TOO_LARGE"):
        exported(db, "pipes", {}, cap=2)


LAYERS = (
    *("pipes", "customers", "zones", "valves", "junctions", "hydrants", "bulk_meters"),
    *("pumps", "reservoirs", "sources"),
)


@pytest.mark.parametrize("layer", LAYERS)
def test_every_row_has_exactly_the_layer_columns(
    db: psycopg.Connection, fixture_network: None, layer: str
) -> None:
    columns = db.execute("SELECT network.export_columns(%s)", (layer,)).fetchone()
    assert columns is not None

    for row in exported(db, layer, {}):
        assert set(row) - {"_geometry"} == set(columns[0])


def test_a_point_carries_lon_lat_and_its_type_attributes_only(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    add_node(db, "Valve", 500, 500, diameter_mm=150)

    (valve,) = exported(db, "valves", {})

    assert (valve["lon"], valve["lat"]) == pytest.approx(lon_lat(db, 500, 500))
    assert valve["valve_kind"] == "Gate"
    assert valve["diameter_mm"] == 150
    assert "capacity_m3" not in valve
    assert valve["_geometry"]["type"] == "Point"
    assert valve["_geometry"]["coordinates"] == pytest.approx([ORIGIN[0] + 500, ORIGIN[1] + 500])


def test_a_customer_carries_its_personal_data_golongan_tarif_and_pipe(
    db: psycopg.Connection, fixture_network: None
) -> None:
    (customer,) = exported(db, "customers", {})

    assert customer["nomor_sambungan"] == "KRW-01-000001"
    assert customer["pipe"].startswith("PIP-")
    assert customer["zone"] == "ZN-01"
    assert {"name", "address"} <= set(customer)


def test_a_pipe_carries_its_length_and_nodes(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    pipe = exported(db, "pipes", {"material": ["PVC"]})[0]

    assert pipe["length_m"] == pytest.approx(10.0)
    assert pipe["start_node"].startswith("JCT-")


def test_zones_take_no_filter_fields(db: psycopg.Connection, fixture_zones: None) -> None:
    assert [z["code"] for z in exported(db, "zones", {})] == ["ZN-01", "ZN-02"]

    with raises_rule("INVALID_FILTER"):
        exported(db, "zones", {"zone": ["ZN-01"]})


def test_a_customer_with_no_golongan_tarif_is_still_exported(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    add_customer(db, three_pipes["west"], "KRW-09-000001")

    (customer,) = exported(db, "customers", {})

    assert customer["golongan_tarif"] is None


def test_moved_customers_carry_the_distance_to_their_pipe(
    db: psycopg.Connection, three_pipes: dict[str, int]
) -> None:
    # 7 m east of the west Pipe (x 0, y 0-10).
    customer = add_customer(db, three_pipes["west"], "KRW-09-000001", geom=point(7, 5))

    rows = scalar(db, "SELECT network.moved_customer_rows(%s::bigint[])", ([customer],))

    assert [(r["nomor_sambungan"], r["distance_m"]) for r in rows] == [
        ("KRW-09-000001", pytest.approx(7.0))
    ]


def test_an_export_is_logged_and_only_the_api_may_log_one(db: psycopg.Connection) -> None:
    log = (
        "SELECT network.log_export(%s, 'table', NULL, 'search', 'xlsx', %s, '{}', %s)",
        ("editor-1", Jsonb({"q": "PIP"}), Jsonb({"Search results": 3})),
    )

    row = scalar(db, *log)

    assert (row["actor"], row["table_name"], row["row_counts"]) == (
        "editor-1", "search", {"Search results": 3},
    )  # fmt: skip
    db.execute("SET LOCAL ROLE network_editor")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute(*log)
