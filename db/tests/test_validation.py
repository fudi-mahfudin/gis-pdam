"""network.validation_report(): the 8 checks (schema.md § Validation Report checks).

Each check breaks the clean network of db/tests/validation.py one way that triggers it, next to
a near miss that does not; the clean network itself is the fixture that triggers nothing.
"""

import psycopg
import pytest

from .network import add_customer, point, scalar
from .validation import Clean, build, found, node, pipe_between

SERVICE = {"pipe_class": "Service", "distribution_order": None, "nominal_diameter_mm": 25}
TRANSMISSION = {"pipe_class": "Transmission", "distribution_order": None}


@pytest.fixture
def net(db: psycopg.Connection) -> Clean:
    return build(db)


def test_the_clean_network_has_no_findings(db: psycopg.Connection, net: Clean) -> None:
    assert scalar(db, "SELECT count(*) FROM network.validation_report()") == 0


def test_the_validation_tab_rows_name_the_check_and_the_feature_code(
    db: psycopg.Connection, net: Clean
) -> None:
    node(db, net, "H", "Hydrant", 50, 100)

    [row] = scalar(db, "SELECT network.validation_rows()")

    assert row["code"].startswith("HYD-")
    assert {k: v for k, v in row.items() if k != "code"} == {
        "check_code": "NODE_WITHOUT_PIPES",
        "severity": "Warning",
        "layer": "nodes",
        "message": "Hydrant with no Pipes",
    }


def test_a_finding_names_its_feature_and_where_to_zoom(db: psycopg.Connection, net: Clean) -> None:
    node(db, net, "H", "Hydrant", 50, 100)

    check_code, severity, feature, message = (
        db.execute("SELECT * FROM network.validation_report()").fetchone() or ()
    )

    assert (check_code, severity, message) == (
        "NODE_WITHOUT_PIPES",
        "Warning",
        "Hydrant with no Pipes",
    )
    assert feature["layer"] == "nodes"
    assert feature["id"] == net.nodes["H"]
    assert feature["code"].startswith("HYD-")
    west, south, east, north = feature["bbox"]
    assert west == east
    assert south == north
    assert 106.5 < west < 106.7
    assert -6.3 < south < -6.1


def test_check_1_a_service_pipe_tapped_off_the_transmission_pipe(
    db: psycopg.Connection, net: Clean
) -> None:
    node(db, net, "T", "Junction", 10, 30)
    node(db, net, "S", "Junction", 40, 30)
    node(db, net, "B", "Bulk Meter", 30, 10)
    node(db, net, "D", "Junction", 60, 10)
    pipe_between(db, net, "SRC", "T", **TRANSMISSION, material="DCIP", nominal_diameter_mm=600)
    pipe_between(db, net, "T", "S", **SERVICE)
    # Near miss: a Distribution Pipe after a Bulk Meter on the Transmission Pipe.
    pipe_between(db, net, "SRC", "B", **TRANSMISSION, material="DCIP", nominal_diameter_mm=600)
    pipe_between(db, net, "B", "D")

    assert found(db, net, "PIPE_CLASS_ADJACENCY") == {"T-S"}


def test_check_2_features_outside_every_zone(db: psycopg.Connection, net: Clean) -> None:
    node(db, net, "X", "Junction", -60, 50)
    node(db, net, "Y", "Junction", -60, 150)
    pipe_between(db, net, "RSV", "X")
    pipe_between(db, net, "X", "Y")
    add_customer(db, net.pipes["X-Y"], "C-OUT", geom=point(-70, 100))
    # Near miss: a Customer just inside.
    add_customer(db, net.pipes["X-Y"], "C-IN", geom=point(1, 100))
    # The Source, outside every Zone by design (dummy-data.md), is found like any Node.
    db.execute(
        "UPDATE network.nodes SET geom = st_translate(geom, 0, -20) WHERE id = %s",
        (net.nodes["SRC"],),
    )

    # RSV-X has 10 m in Zone A, so it has a Zone; X-Y has none.
    assert found(db, net, "NO_ZONE") == {"SRC", "X", "Y", "X-Y", "C-OUT"}


def test_check_3_both_pipes_of_a_crossing_without_a_node(
    db: psycopg.Connection, net: Clean
) -> None:
    node(db, net, "K1", "Junction", 125, 140)
    node(db, net, "K2", "Junction", 125, 160)
    pipe_between(db, net, "K1", "K2")
    # Near miss: a Pipe ending on another one's line touches it, it does not cross.
    node(db, net, "T1", "Junction", 140, 150)
    node(db, net, "T2", "Junction", 140, 130)
    pipe_between(db, net, "T1", "T2")

    assert found(db, net, "PIPE_CROSSING") == {"J2-VC", "K1-K2"}


def test_check_4_a_customer_more_than_50_m_from_its_pipe(
    db: psycopg.Connection, net: Clean
) -> None:
    add_customer(db, net.pipes["J1-J2"], "C-FAR", geom=point(151, 100))
    add_customer(db, net.pipes["J1-J2"], "C-NEAR", geom=point(149, 100))

    assert found(db, net, "CUSTOMER_FAR_FROM_PIPE") == {"C-FAR"}


def test_check_5_in_service_pipes_the_source_cannot_reach(
    db: psycopg.Connection, net: Clean
) -> None:
    node(db, net, "L1", "Junction", 50, 120)
    node(db, net, "L2", "Junction", 50, 180)
    pipe_between(db, net, "L1", "L2")
    # Near miss: a lone Planned Pipe carries no supply and is not expected to.
    node(db, net, "P1", "Junction", 30, 120)
    node(db, net, "P2", "Junction", 30, 180)
    pipe_between(db, net, "P1", "P2", asset_status="Planned")
    # Behind the normally closed Valve, J6 is still fed round through the Bulk Meter, until
    # the Bulk Meter is taken out of service.
    assert found(db, net, "UNSUPPLIED_PIPE") == {"L1-L2"}

    db.execute(
        "UPDATE network.nodes SET asset_status = 'Abandoned' WHERE id = %s", (net.nodes["BMT"],)
    )

    assert found(db, net, "UNSUPPLIED_PIPE") == {"L1-L2", "BMT-J3", "J3-J6", "VC-J6"}


def test_check_5_everything_is_unsupplied_without_a_source_in_service(
    db: psycopg.Connection, net: Clean
) -> None:
    db.execute(
        "UPDATE network.nodes SET asset_status = 'Planned' WHERE id = %s", (net.nodes["SRC"],)
    )

    assert len(found(db, net, "UNSUPPLIED_PIPE")) == len(net.pipes)


def test_check_6_a_pipe_running_into_two_zones(db: psycopg.Connection, net: Clean) -> None:
    node(db, net, "W", "Junction", 150, 60)
    pipe_between(db, net, "J3", "W", **SERVICE)
    # Near miss: a Pipe clipping Zone A by 2 m is no crossing.
    node(db, net, "N", "Junction", 198, 10)
    pipe_between(db, net, "J3", "N", **SERVICE)

    assert found(db, net, "OPEN_ZONE_BOUNDARY") == {"J3-W"}


@pytest.mark.parametrize(
    ("node_type", "attrs"),
    [("Junction", {}), ("Valve", {"normal_position": "Open"})],
)
def test_check_6_pipes_of_two_zones_meeting_at_an_open_node(
    db: psycopg.Connection, net: Clean, node_type: str, attrs: dict[str, str]
) -> None:
    node(db, net, "OB", node_type, 199, 100, **attrs)
    node(db, net, "OJ", "Junction", 300, 100)
    pipe_between(db, net, "J1", "OB", **SERVICE)
    pipe_between(db, net, "OB", "OJ", **SERVICE)

    # The Bulk Meter and the Closed Valve of the clean network are the near misses.
    assert found(db, net, "OPEN_ZONE_BOUNDARY") == {"J1-OB", "OB-OJ"}


def test_check_7_nodes_with_no_pipes(db: psycopg.Connection, net: Clean) -> None:
    node(db, net, "H", "Hydrant", 50, 100)
    node(db, net, "V", "Valve", 60, 100)
    # Near miss: a Hydrant at the end of its stub.
    node(db, net, "H2", "Hydrant", 120, 170)
    pipe_between(db, net, "J2", "H2")

    assert found(db, net, "NODE_WITHOUT_PIPES") == {"H", "V"}


def test_check_8_a_junction_between_two_identical_pipes(db: psycopg.Connection, net: Clean) -> None:
    node(db, net, "M", "Junction", 180, 170)
    node(db, net, "D", "Junction", 120, 190)
    node(db, net, "E", "Junction", 90, 190)
    pipe_between(db, net, "J5", "M")
    # Near miss: a degree-2 Junction where the diameter changes (D), and a degree-2 Valve.
    node(db, net, "V", "Valve", 80, 160)
    pipe_between(db, net, "J2", "V")
    pipe_between(db, net, "V", "E")
    pipe_between(db, net, "E", "D", nominal_diameter_mm=90)
    pipe_between(db, net, "D", "J2")

    assert found(db, net, "MERGEABLE_JUNCTION") == {"J5"}
