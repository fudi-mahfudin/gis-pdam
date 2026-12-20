"""network.tile_<layer>(z, x, y): zoom gating and properties (slices.md § S5b).

The network is db/fixtures/network.sql plus one Service Pipe off its dead end.
"""

import psycopg
import pytest

from .network import add_node, add_pipe, scalar
from .tiles import LAYERS, features

# lon/lat bbox around the fixture network (origin 106.603 E, 6.188 S, up to 330 m away).
FIXTURE_BBOX = (106.6025, -6.1885, 106.6055, -6.1845)

T, PRIMARY = ("T", None), ("D", "P")
SECONDARY, TERTIARY, SERVICE = ("D", "S"), ("D", "T"), ("S", None)


def fixture_xy(db: psycopg.Connection, legacy_code: str) -> tuple[float, float]:
    """A fixture Node's position in the metres used by tests/network.py (from its ORIGIN)."""
    row = db.execute(
        "SELECT st_x(geom) - 676000, st_y(geom) - 9316000 FROM network.nodes"
        " WHERE legacy_code = %s",
        (legacy_code,),
    ).fetchone()
    assert row is not None
    return float(row[0]), float(row[1])


@pytest.fixture
def network(db: psycopg.Connection, fixture_network: None) -> None:
    """The fixture network with a Service Pipe from its dead end J5 to a new Junction."""
    j5 = scalar(db, "SELECT id FROM network.nodes WHERE legacy_code = 'FIX-J5'")
    x, y = fixture_xy(db, "FIX-J5")
    end = add_node(db, "Junction", x, y + 25)
    add_pipe(
        db, j5, end, (x, y), (x, y + 25),
        pipe_class="Service", distribution_order=None, nominal_diameter_mm=32,
    )  # fmt: skip


def pipe_classes(db: psycopg.Connection, z: int) -> set[tuple[str, str | None]]:
    return {
        (f["properties"]["cls"], f["properties"].get("ord"))
        for f in features(db, "pipes", FIXTURE_BBOX, z)
    }


@pytest.mark.usefixtures("network")
@pytest.mark.parametrize(
    ("z", "classes", "nodes", "customers"),
    [
        (11, set(), False, False),
        (12, {T, PRIMARY}, False, False),
        (13, {T, PRIMARY}, False, False),
        (14, {T, PRIMARY, SECONDARY, TERTIARY}, True, False),
        (15, {T, PRIMARY, SECONDARY, TERTIARY, SERVICE}, True, True),
        (16, {T, PRIMARY, SECONDARY, TERTIARY, SERVICE}, True, True),
    ],
)
def test_detail_appears_as_you_zoom_in(
    db: psycopg.Connection,
    z: int,
    classes: set[tuple[str, str | None]],
    nodes: bool,
    customers: bool,
) -> None:
    assert len(features(db, "zones", FIXTURE_BBOX, z)) >= 1
    assert pipe_classes(db, z) == classes
    assert bool(features(db, "nodes", FIXTURE_BBOX, z)) is nodes
    assert bool(features(db, "customers", FIXTURE_BBOX, z)) is customers


@pytest.mark.usefixtures("network")
def test_customer_tiles_carry_the_filter_fields_and_no_name_or_address(
    db: psycopg.Connection,
) -> None:
    zone = scalar(db, "SELECT id FROM network.zones WHERE code = 'ZN-01'")
    (customer,) = features(db, "customers", FIXTURE_BBOX, 15)

    assert isinstance(customer["id"], int)
    assert customer["properties"] == {
        "version": 1, "st": "A", "gt": "R2", "kel": "II", "meter": "1/2", "zone": zone,
    }  # fmt: skip


@pytest.mark.usefixtures("network")
def test_pipe_tiles_carry_the_filter_fields_as_short_codes(db: psycopg.Connection) -> None:
    zone = scalar(db, "SELECT id FROM network.zones WHERE code = 'ZN-01'")
    pipe_id = scalar(db, "SELECT id FROM network.pipes WHERE legacy_code = 'FIX-P-RSV-J1'")

    by_id = {f["id"]: f["properties"] for f in features(db, "pipes", FIXTURE_BBOX, 14)}

    assert by_id[pipe_id] == {
        "version": 1, "cls": "D", "ord": "P", "mat": "DCIP", "dn": 300, "year": 2005,
        "st": "I", "zone": zone,
    }  # fmt: skip


@pytest.mark.usefixtures("network")
def test_node_tiles_carry_the_node_type_and_filter_fields(db: psycopg.Connection) -> None:
    zone = scalar(db, "SELECT id FROM network.zones WHERE code = 'ZN-01'")
    valve_id = scalar(db, "SELECT id FROM network.nodes WHERE legacy_code = 'FIX-V1'")
    junction_id = scalar(db, "SELECT id FROM network.nodes WHERE legacy_code = 'FIX-J1'")

    by_id = {f["id"]: f["properties"] for f in features(db, "nodes", FIXTURE_BBOX, 14)}

    assert by_id[valve_id] == {
        "version": 1, "type": "V", "st": "I", "zone": zone, "vk": "G", "np": "O", "op": True,
    }  # fmt: skip
    assert by_id[junction_id] == {"version": 1, "type": "J", "st": "I", "zone": zone}


@pytest.mark.usefixtures("network")
def test_a_feature_outside_every_zone_has_no_zone_property(db: psycopg.Connection) -> None:
    # The fixture Zones span lat -6.190..-6.175, so the Source at 6.188 S is inside; move it out.
    db.execute(
        "UPDATE network.zones SET geom = st_multi(st_buffer(st_centroid(geom), 1))"
        " WHERE code = 'ZN-01'"
    )
    source_id = scalar(db, "SELECT id FROM network.nodes WHERE legacy_code = 'FIX-SRC'")

    by_id = {f["id"]: f["properties"] for f in features(db, "nodes", FIXTURE_BBOX, 14)}

    assert "zone" not in by_id[source_id]


@pytest.mark.parametrize("layer", LAYERS)
def test_every_tile_function_is_stable(db: psycopg.Connection, layer: str) -> None:
    row = db.execute(
        "SELECT provolatile FROM pg_proc"
        f" WHERE oid = 'network.tile_{layer}(integer, integer, integer)'::regprocedure"
    ).fetchone()
    assert row == ("s",)


@pytest.mark.usefixtures("fixture_zones")
def test_a_pipe_across_a_zone_boundary_takes_the_zone_holding_most_of_its_length(
    db: psycopg.Connection,
) -> None:
    # ZN-01 | ZN-02 meet at 106.615 E; the Pipe runs 10 m in ZN-01 and 30 m in ZN-02.
    row = db.execute(
        "SELECT st_x(p) - 676000, st_y(p) - 9316000"
        " FROM st_transform(st_setsrid(st_makepoint(106.615, -6.182), 4326), 32748) AS p"
    ).fetchone()
    assert row is not None
    x, y = float(row[0]), float(row[1])
    start, end = add_node(db, "Junction", x - 10, y), add_node(db, "Junction", x + 30, y)
    pipe_id = add_pipe(db, start, end, (x - 10, y), (x + 30, y))
    zn02 = scalar(db, "SELECT id FROM network.zones WHERE code = 'ZN-02'")

    by_id = {
        f["id"]: f["properties"]
        for f in features(db, "pipes", (106.614, -6.183, 106.616, -6.181), 14)
    }

    assert by_id[pipe_id]["zone"] == zn02
