"""S7 editing: draw a Pipe, place a Node on a Pipe, and the snapping GeoJSON (US-10, US-11)."""

from typing import Any

import pytest
from django.db import connection
from django.test import Client

from accounts.roles import Role
from tests.conftest import FIXTURES, client_for
from tests.test_features import feature_id

NEW_PIPE = {
    "pipe_class": "Distribution",
    "distribution_order": "Tertiary",
    "material": "HDPE",
    "nominal_diameter_mm": 63,
    "asset_status": "In Service",
}
VALVE = {
    "node_type": "Valve",
    "asset_status": "In Service",
    "valve_kind": "Gate",
    "normal_position": "Open",
    "operable": True,
}


def lon_lat(x: float, y: float) -> list[float]:
    """A point x m east, y m north of the fixture origin (db/fixtures/network.sql), in lon/lat."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ST_X(p), ST_Y(p) FROM ST_Transform(ST_Translate(ST_Transform("
            "ST_SetSRID(ST_MakePoint(106.603, -6.188), 4326), 32748), %s, %s), 4326) AS p",
            [x, y],
        )
        row = cursor.fetchone()
    assert row is not None
    return [float(row[0]), float(row[1])]


def post(client: Client, path: str, body: dict[str, Any]) -> Any:
    return client.post(path, body, content_type="application/json")


def junctions() -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM network.nodes WHERE node_type = 'Junction'")
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


def draw(client: Client, start: dict[str, Any], end: dict[str, Any], *coords: list[float]) -> Any:
    geometry = {"type": "LineString", "coordinates": list(coords)}
    body = {"attributes": NEW_PIPE, "geometry": geometry, "start": start, "end": end}
    return post(client, "/api/pipes", body)


@pytest.fixture
def loaded_network(db: None) -> None:
    """The fixture network as a Load writes it (no audit rows), so the edit labels its own
    transaction (one audit_tx per transaction)."""
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL ROLE network_loader")
        cursor.execute("SELECT set_config('app.skip_audit', 'on', true)")
        cursor.execute((FIXTURES / "zones.sql").read_text())
        cursor.execute((FIXTURES / "network.sql").read_text())
        cursor.execute("SELECT set_config('app.skip_audit', '', true)")
        cursor.execute("RESET ROLE")


@pytest.mark.usefixtures("loaded_network")
def test_a_free_end_gets_a_junction_in_the_same_transaction() -> None:
    j5 = feature_id("nodes", "FIX-J5")
    editor = client_for(Role.EDITOR)

    response = draw(editor, {"node_id": j5}, {}, lon_lat(200, 300), lon_lat(260, 340))

    assert response.status_code == 200, response.content
    change_set = response.json()
    [junction] = change_set["created"]["nodes"]
    assert junction["properties"]["node_type"] == "Junction"
    [pipe] = change_set["created"]["pipes"]
    assert change_set["feature"] == {"layer": "pipes", "id": pipe["id"]}
    assert pipe["properties"]["start_node_id"] == j5
    assert pipe["properties"]["end_node_id"] == junction["id"]
    history = client_for(Role.VIEWER).get(f"/api/nodes/{junction['id']}/history").json()
    assert [(e["actor"], e["operation"]) for e in history] == [("user-editor", "create-pipe")]


@pytest.mark.usefixtures("fixture_network")
def test_a_rejected_drawing_leaves_no_junction_behind() -> None:
    full_valve = feature_id("nodes", "FIX-V1")
    before = junctions()

    response = draw(
        client_for(Role.EDITOR), {}, {"node_id": full_valve}, lon_lat(50, 250), lon_lat(50, 200)
    )

    assert response.status_code == 422
    assert response.json()["rule"] == "NODE_DEGREE"
    assert junctions() == before


@pytest.mark.usefixtures("fixture_network")
def test_drawing_into_the_middle_of_a_pipe_makes_a_tee() -> None:
    j5 = feature_id("nodes", "FIX-J5")
    target = feature_id("pipes", "FIX-P-J2-J3")

    response = draw(
        client_for(Role.ADMIN),
        {"node_id": j5},
        {"pipe_id": target, "version": 1},
        lon_lat(200, 300),
        lon_lat(100, 240),
    )

    assert response.status_code == 200, response.content
    change_set = response.json()
    assert [p["id"] for p in change_set["updated"]["pipes"]] == [target]
    assert len(change_set["created"]["pipes"]) == 2
    [tee] = change_set["created"]["nodes"]
    connected = client_for(Role.VIEWER).get(f"/api/nodes/{tee['id']}").json()["connected_pipes"]
    assert len(connected) == 3


@pytest.mark.usefixtures("fixture_network")
def test_two_editors_splitting_the_same_pipe_the_second_is_refused_as_stale() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")
    first, second = client_for(Role.EDITOR), client_for(Role.ADMIN)
    body = {"version": 1, "point": lon_lat(130, 300), "node": VALVE}

    assert post(first, f"/api/pipes/{pipe}/insert-node", body).status_code == 200
    response = post(second, f"/api/pipes/{pipe}/insert-node", body | {"point": lon_lat(170, 300)})

    assert response.status_code == 409
    assert response.json()["rule"] == "STALE_VERSION"
    assert response.json()["feature_ids"] == [pipe]


@pytest.mark.usefixtures("fixture_network")
def test_splitting_a_pipe_that_is_gone_is_feature_not_found() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM network.customers WHERE pipe_id = %s", [pipe])
        cursor.execute("DELETE FROM network.pipes WHERE id = %s", [pipe])
    body = {"version": 1, "point": lon_lat(130, 300), "node": VALVE}

    response = post(client_for(Role.EDITOR), f"/api/pipes/{pipe}/insert-node", body)

    assert response.status_code == 422
    assert response.json() == {
        "rule": "FEATURE_NOT_FOUND",
        "message": f"Pipe {pipe} no longer exists",
        "feature_ids": [pipe],
    }


@pytest.mark.usefixtures("fixture_network")
def test_placing_a_valve_returns_the_change_set_and_selects_the_valve() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")
    body = {"version": 1, "point": lon_lat(130, 300), "node": VALVE}

    response = post(client_for(Role.EDITOR), f"/api/pipes/{pipe}/insert-node", body)

    assert response.status_code == 200, response.content
    change_set = response.json()
    [valve] = change_set["created"]["nodes"]
    assert change_set["feature"] == {"layer": "nodes", "id": valve["id"]}
    assert valve["properties"]["asset_code"].startswith("VLV-")
    assert change_set["updated"]["pipes"][0]["properties"]["version"] == 2


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("layer", ["pipes", "nodes"])
def test_editors_get_the_features_in_a_bbox(layer: str) -> None:
    west, south = lon_lat(-10, 190)
    east, north = lon_lat(110, 310)

    bbox = f"{west},{south},{east},{north}"

    response = client_for(Role.EDITOR).get(f"/api/{layer}", {"bbox": bbox})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) >= 4


@pytest.mark.django_db
@pytest.mark.parametrize("layer", ["pipes", "nodes"])
def test_viewers_get_no_snapping_geojson(layer: str) -> None:
    response = client_for(Role.VIEWER).get(f"/api/{layer}", {"bbox": "106.6,-6.2,106.61,-6.19"})

    assert response.status_code == 403


@pytest.mark.django_db
def test_without_a_session_editing_is_401() -> None:
    assert Client().get("/api/pipes", {"bbox": "106.6,-6.2,106.61,-6.19"}).status_code == 401
    assert Client().post("/api/pipes", {}, content_type="application/json").status_code == 401


@pytest.mark.django_db
def test_every_role_reads_the_coded_values() -> None:
    body = client_for(Role.VIEWER).get("/api/coded-values").json()

    assert body["pipe_class"] == ["Transmission", "Distribution", "Service"]
    assert "In Service" in body["asset_status"]
